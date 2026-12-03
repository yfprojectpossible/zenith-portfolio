#!/usr/bin/env python3
"""Write prices.json from the latest completed daily closes.

Quotes come from Yahoo Finance's public chart endpoint. No API key.

This script never invents a price. It does not read buyIn or shares. If a
fetch fails, the previous close, previous session, and currency are kept and
the quote is marked stale. A holding with no saved close is left blank.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
HOLDINGS_PATH = ROOT / "holdings.json"
PRICES_PATH = ROOT / "prices.json"
MYT = ZoneInfo("Asia/Kuala_Lumpur")
UA = (
    "Mozilla/5.0 (compatible; ZenithPortfolio/1.0; "
    "+https://github.com/yfprojectpossible/zenith-portfolio)"
)
HOSTS = (
    "https://query1.finance.yahoo.com",
    "https://query2.finance.yahoo.com",
)


class FetchError(Exception):
    """A quote could not be downloaded. The caller keeps the last close."""


def yahoo_symbol(ticker: str, market: str) -> str:
    """Map a holding to a Yahoo chart symbol.

    Bursa codes become ``5398.KL``, Singapore codes ``D05.SI``, and Hong Kong
    codes are zero-padded to four digits (``700`` -> ``0700.HK``). A suffix
    the file already includes is not added twice.
    """
    symbol = (ticker or "").strip().upper()
    venue = (market or "").strip().upper()
    if not symbol:
        raise ValueError("missing ticker")
    if venue == "US":
        return symbol
    if venue == "MY":
        return symbol if symbol.endswith(".KL") else f"{symbol}.KL"
    if venue == "SG":
        return symbol if symbol.endswith(".SI") else f"{symbol}.SI"
    if venue == "HK":
        base = symbol[:-3] if symbol.endswith(".HK") else symbol
        if base.isdigit():
            base = base.zfill(4)
        return f"{base}.HK"
    return symbol


def quote_symbol(holding: dict) -> str:
    """Yahoo symbol for a holding.

    ``symbol`` overrides the market rule, so a Malaysia label such as
    ``0270.MY`` can still be fetched as ``0270.KL``.
    """
    explicit = str(holding.get("symbol") or "").strip()
    if explicit:
        return explicit.upper()
    return yahoo_symbol(str(holding.get("ticker") or ""), str(holding.get("market") or ""))


def parse_chart(payload: dict, now: datetime | None = None) -> dict:
    """Return the last completed daily close.

    A candle inside a session that has not ended yet is a live price, not an
    official close, so it is dropped. The session date is the exchange date.
    """
    chart = payload.get("chart") or {}
    result = chart.get("result")
    if not result:
        error = chart.get("error") or {}
        description = error.get("description") or error.get("code") or "empty chart"
        raise ValueError(str(description))

    block = result[0]
    meta = block.get("meta") or {}
    quote = ((block.get("indicators") or {}).get("quote") or [{}])[0]
    timestamps = block.get("timestamp") or []
    closes = quote.get("close") or []
    pairs = []
    for stamp, close in zip(timestamps, closes):
        if stamp is None or close is None:
            continue
        pairs.append((int(stamp), float(close)))

    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    pairs = _drop_open_session(pairs, meta, moment)
    if not pairs:
        raise ValueError("no completed daily close")

    hint = meta.get("priceHint")
    last_stamp, last_close = pairs[-1]
    if len(pairs) >= 2:
        previous = pairs[-2][1]
    else:
        previous = meta.get("previousClose")
        if previous is None:
            previous = meta.get("chartPreviousClose")
        if previous is None:
            raise ValueError("no previous close")

    currency = meta.get("currency")
    if not isinstance(currency, str) or not currency.strip():
        raise ValueError("chart has no currency")

    session_date = datetime.fromtimestamp(last_stamp, _exchange_zone(meta)).date().isoformat()
    return {
        "close": _round_price(last_close, hint),
        "previousClose": _round_price(float(previous), hint),
        "date": session_date,
        "currency": currency.strip().upper(),
    }


def _drop_open_session(pairs: list[tuple[int, float]], meta: dict, now: datetime) -> list[tuple[int, float]]:
    """Drop a bar from a regular session that has not ended.

    Bursa's 17:30 Malaysia run is after the 17:00 close, so that day's bar
    stays. The same clock time is 04:30 in New York, before the cash open, so
    a same-day US bar (including one stamped before 09:30) is not a close.
    """
    period = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
    start = period.get("start")
    end = period.get("end")
    if not pairs or not _is_epoch(start) or not _is_epoch(end):
        return pairs
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if now.timestamp() >= float(end):
        return pairs
    exchange_tz = _exchange_zone(meta)
    session_day = datetime.fromtimestamp(float(start), exchange_tz).date()
    last_stamp = pairs[-1][0]
    last_day = datetime.fromtimestamp(last_stamp, exchange_tz).date()
    if last_day == session_day or last_stamp >= float(start):
        return pairs[:-1]
    return pairs


def _is_epoch(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _exchange_zone(meta: dict):
    tz_name = meta.get("exchangeTimezoneName") or "UTC"
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return timezone.utc


def _round_price(value: float, hint: object) -> float:
    places = hint if isinstance(hint, int) and not isinstance(hint, bool) and 0 <= hint <= 6 else 4
    return round(float(value), places)


def fetch_chart(symbol: str, timeout: int = 20) -> dict:
    """Download a chart payload. Raises FetchError with a short reason."""
    errors: list[str] = []
    quoted = urllib.parse.quote(symbol)
    query = "range=1mo&interval=1d&includePrePost=false"
    for host in HOSTS:
        url = f"{host}/v8/finance/chart/{quoted}?{query}"
        try:
            return _get_json(url, timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise FetchError("symbol not found") from exc
            if exc.code in (401, 403):
                try:
                    return _fetch_with_crumb(symbol, host, timeout)
                except FetchError as crumb_error:
                    errors.append(str(crumb_error))
                    continue
            if exc.code == 429:
                errors.append("rate limited")
                continue
            errors.append(f"HTTP {exc.code}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            errors.append("network error")
    raise FetchError(errors[-1] if errors else "network error")


def _fetch_with_crumb(symbol: str, host: str, timeout: int) -> dict:
    import http.cookiejar

    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    prime = urllib.request.Request("https://fc.yahoo.com", headers={"User-Agent": UA})
    try:
        with opener.open(prime, timeout=timeout) as response:
            response.read()
    except urllib.error.HTTPError:
        pass
    except urllib.error.URLError as exc:
        raise FetchError("network error") from exc

    crumb_url = f"{host}/v1/test/getcrumb"
    try:
        crumb = _get_text(crumb_url, timeout, opener).strip()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise FetchError("unauthorized") from exc
    if not crumb or crumb.startswith("<") or crumb.startswith("{"):
        raise FetchError("unauthorized")

    query = urllib.parse.urlencode(
        {
            "range": "1mo",
            "interval": "1d",
            "includePrePost": "false",
            "crumb": crumb,
        }
    )
    url = f"{host}/v8/finance/chart/{urllib.parse.quote(symbol)}?{query}"
    try:
        return _get_json(url, timeout, opener)
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise FetchError("network error") from exc


def _request(url: str, timeout: int, opener=None):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept": "application/json,text/plain,*/*"},
    )
    open_fn = opener.open if opener is not None else urllib.request.urlopen
    return open_fn(request, timeout=timeout)


def _get_json(url: str, timeout: int, opener=None) -> dict:
    with _request(url, timeout, opener) as response:
        return json.loads(response.read().decode("utf-8"))


def _get_text(url: str, timeout: int, opener=None) -> str:
    with _request(url, timeout, opener) as response:
        return response.read().decode("utf-8")


def load_holdings(path: Path) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SystemExit(f"could not read {path.name}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path.name} is not valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise SystemExit(f"{path.name} must be a list of holdings")
    return data


def load_prices(path: Path) -> dict:
    if not path.exists():
        return {"quotes": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{path.name} is unreadable ({exc}); keeping no previous quotes", file=sys.stderr)
        return {"quotes": []}
    if not isinstance(data, dict):
        return {"quotes": []}
    if not isinstance(data.get("quotes"), list):
        data["quotes"] = []
    return data


def build_prices(holdings: list, previous: dict, fetch, now: datetime | None = None) -> dict:
    """Merge fresh closes into the previous file.

    ``fetch`` is called with a Yahoo symbol and returns a chart payload or
    raises. Tests pass a fake. The real job passes ``fetch_chart``.
    """
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    updated_at = moment.astimezone(MYT).isoformat(timespec="seconds")

    saved: dict[tuple[str, str], dict] = {}
    for quote in previous.get("quotes") or []:
        if not isinstance(quote, dict):
            continue
        ticker = str(quote.get("ticker") or "").strip().upper()
        market = str(quote.get("market") or "").strip().upper()
        if ticker and market:
            saved[(ticker, market)] = quote

    quotes = []
    seen: set[tuple[str, str]] = set()
    for holding in holdings:
        if not isinstance(holding, dict):
            print("skipping a holding that is not an object", file=sys.stderr)
            continue
        ticker = str(holding.get("ticker") or "").strip()
        market = str(holding.get("market") or "").strip().upper()
        if not ticker or not market:
            print(f"skipping a holding with no ticker or market: {holding!r}", file=sys.stderr)
            continue
        key = (ticker.upper(), market)
        if key in seen:
            continue
        seen.add(key)
        prior = saved.get(key)
        label = f"{key[0]} ({market})"
        try:
            symbol = quote_symbol(holding)
        except ValueError as exc:
            quotes.append(_failed_quote(key[0], market, None, prior, _clean_reason(exc)))
            _log_failure(label, prior, _clean_reason(exc))
            continue
        try:
            parsed = parse_chart(fetch(symbol), now=moment)
        except Exception as exc:
            reason = _clean_reason(exc)
            quotes.append(_failed_quote(key[0], market, symbol, prior, reason))
            _log_failure(label, prior, reason)
            continue
        quotes.append(
            {
                "ticker": key[0],
                "market": market,
                "symbol": symbol,
                "close": parsed["close"],
                "previousClose": parsed["previousClose"],
                "date": parsed["date"],
                "currency": parsed["currency"],
                "stale": False,
            }
        )
        print(f"{label}: {parsed['close']} {parsed['currency']} on {parsed['date']}")

    quotes.sort(key=lambda quote: (quote["ticker"], quote["market"]))
    return {
        "updatedAt": updated_at,
        "source": "yahoo-finance-chart",
        "quotes": quotes,
    }


def _failed_quote(ticker: str, market: str, symbol: str | None, prior: dict | None, reason: str) -> dict:
    quote = {
        "ticker": ticker,
        "market": market,
        "symbol": symbol,
        "close": None,
        "previousClose": None,
        "date": None,
        "currency": None,
        "stale": True,
        "error": reason,
    }
    if isinstance(prior, dict):
        for field in ("symbol", "close", "previousClose", "date", "currency"):
            if prior.get(field) is not None:
                quote[field] = prior[field]
    if symbol:
        quote["symbol"] = symbol
    quote["stale"] = True
    quote["error"] = reason
    return quote


def _log_failure(label: str, prior: dict | None, reason: str) -> None:
    if isinstance(prior, dict) and prior.get("close") is not None:
        print(f"{label}: kept previous close ({reason})", file=sys.stderr)
    else:
        print(f"{label}: no close available ({reason})", file=sys.stderr)


def _clean_reason(exc: BaseException) -> str:
    text = str(exc).strip() or exc.__class__.__name__
    return " ".join(text.split())[:180]


def write_prices(path: Path, payload: dict) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


class _PoliteFetcher:
    """Pause briefly between symbols so a long holdings list stays polite."""

    def __init__(self, pause: float = 0.25):
        self.pause = pause
        self.calls = 0

    def __call__(self, symbol: str) -> dict:
        if self.calls:
            time.sleep(self.pause)
        self.calls += 1
        return fetch_chart(symbol)


def main() -> int:
    holdings = load_holdings(HOLDINGS_PATH)
    previous = load_prices(PRICES_PATH)
    payload = build_prices(holdings, previous, _PoliteFetcher())
    write_prices(PRICES_PATH, payload)
    print(f"wrote {PRICES_PATH.name} at {payload['updatedAt']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
