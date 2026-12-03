"""The updater keeps real closes and never fills in a guess."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import update_prices

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 3, 6, 30, tzinfo=ZoneInfo("Asia/Kuala_Lumpur"))

CDNA_CHART = {
    "chart": {
        "result": [
            {
                "meta": {
                    "currency": "USD",
                    "symbol": "CDNA",
                    "priceHint": 2,
                    "exchangeTimezoneName": "America/New_York",
                },
                "timestamp": [1796135400, 1796221800],
                "indicators": {
                    "quote": [
                        {
                            "close": [79.05000305175781, 87.01000213623047],
                        }
                    ]
                },
            }
        ],
        "error": None,
    }
}


def _session_chart(tz_name, currency, hint, bars, start, end):
    return {
        "chart": {
            "result": [
                {
                    "meta": {
                        "currency": currency,
                        "priceHint": hint,
                        "exchangeTimezoneName": tz_name,
                        "currentTradingPeriod": {
                            "regular": {
                                "start": int(start.timestamp()),
                                "end": int(end.timestamp()),
                            }
                        },
                    },
                    "timestamp": [int(stamp.timestamp()) for stamp, _close in bars],
                    "indicators": {"quote": [{"close": [price for _stamp, price in bars]}]},
                }
            ]
        }
    }


class SymbolTests(unittest.TestCase):
    def test_us_symbol_is_unchanged(self):
        self.assertEqual(update_prices.yahoo_symbol("cdna", "US"), "CDNA")
        self.assertEqual(update_prices.yahoo_symbol("BRK.B", "us"), "BRK.B")

    def test_bursa_and_singapore_suffixes(self):
        self.assertEqual(update_prices.yahoo_symbol("5398", "MY"), "5398.KL")
        self.assertEqual(update_prices.yahoo_symbol("5398.kl", "MY"), "5398.KL")
        self.assertEqual(update_prices.yahoo_symbol("d05", "SG"), "D05.SI")
        self.assertEqual(update_prices.yahoo_symbol("D05.SI", "SG"), "D05.SI")

    def test_hong_kong_codes_are_padded(self):
        self.assertEqual(update_prices.yahoo_symbol("700", "HK"), "0700.HK")
        self.assertEqual(update_prices.yahoo_symbol("0700.HK", "HK"), "0700.HK")
        self.assertEqual(update_prices.yahoo_symbol("5", "HK"), "0005.HK")


class ParseTests(unittest.TestCase):
    def test_cdna_official_close(self):
        parsed = update_prices.parse_chart(CDNA_CHART, now=NOW)
        self.assertEqual(parsed["close"], 87.01)
        self.assertEqual(parsed["previousClose"], 79.05)
        self.assertEqual(parsed["date"], "2026-12-02")
        self.assertEqual(parsed["currency"], "USD")

    def test_session_date_uses_the_exchange_not_malaysia(self):
        # 21:00 UTC is 16:00 in New York on 2 Dec, and 05:00 in Malaysia on 3 Dec.
        # The close belongs to the New York session.
        stamp = int(datetime(2026, 12, 2, 21, 0, tzinfo=timezone.utc).timestamp())
        earlier = stamp - 86400
        payload = {
            "chart": {
                "result": [
                    {
                        "meta": {
                            "currency": "USD",
                            "priceHint": 2,
                            "exchangeTimezoneName": "America/New_York",
                        },
                        "timestamp": [earlier, stamp],
                        "indicators": {"quote": [{"close": [10.0, 11.0]}]},
                    }
                ]
            }
        }
        parsed = update_prices.parse_chart(payload, now=NOW)
        self.assertEqual(parsed["date"], "2026-12-02")
        self.assertEqual(parsed["close"], 11.0)

    def test_open_session_is_not_stored_as_the_close(self):
        payload = {
            "chart": {
                "result": [
                    {
                        "meta": {
                            "currency": "USD",
                            "priceHint": 2,
                            "exchangeTimezoneName": "America/New_York",
                            "currentTradingPeriod": {
                                "regular": {"start": 1_000_000, "end": 1_010_000}
                            },
                        },
                        "timestamp": [800_000, 900_000, 1_000_100],
                        "indicators": {"quote": [{"close": [8.0, 9.0, 10.5]}]},
                    }
                ]
            }
        }
        during = datetime.fromtimestamp(1_005_000, timezone.utc)
        parsed = update_prices.parse_chart(payload, now=during)
        self.assertEqual(parsed["close"], 9.0)
        self.assertEqual(parsed["previousClose"], 8.0)

        after = datetime.fromtimestamp(1_020_000, timezone.utc)
        closed = update_prices.parse_chart(payload, now=after)
        self.assertEqual(closed["close"], 10.5)
        self.assertEqual(closed["previousClose"], 9.0)

    def test_malaysia_afternoon_keeps_bursa_and_skips_open_us_session(self):
        # 17:30 in Malaysia, after Bursa's 17:00 close and before the US open.
        now = datetime(2026, 12, 3, 17, 30, tzinfo=ZoneInfo("Asia/Kuala_Lumpur"))
        myt = ZoneInfo("Asia/Kuala_Lumpur")
        et = ZoneInfo("America/New_York")

        bursa = _session_chart(
            "Asia/Kuala_Lumpur",
            "MYR",
            4,
            [
                (datetime(2026, 12, 2, 9, 0, tzinfo=myt), 1.71),
                (datetime(2026, 12, 3, 9, 0, tzinfo=myt), 1.82),
            ],
            datetime(2026, 12, 3, 9, 0, tzinfo=myt),
            datetime(2026, 12, 3, 17, 0, tzinfo=myt),
        )
        parsed = update_prices.parse_chart(bursa, now=now)
        self.assertEqual(parsed["date"], "2026-12-03")
        self.assertEqual(parsed["close"], 1.82)
        self.assertEqual(parsed["previousClose"], 1.71)

        # A premarket US print, stamped before the 09:30 open, is not a close.
        us = _session_chart(
            "America/New_York",
            "USD",
            2,
            [
                (datetime(2026, 12, 1, 9, 30, tzinfo=et), 136.0),
                (datetime(2026, 12, 2, 9, 30, tzinfo=et), 137.5),
                (datetime(2026, 12, 3, 4, 0, tzinfo=et), 140.0),
            ],
            datetime(2026, 12, 3, 9, 30, tzinfo=et),
            datetime(2026, 12, 3, 16, 0, tzinfo=et),
        )
        us_parsed = update_prices.parse_chart(us, now=now)
        self.assertEqual(us_parsed["date"], "2026-12-02")
        self.assertEqual(us_parsed["close"], 137.5)
        self.assertEqual(us_parsed["previousClose"], 136.0)

        evening = datetime(2026, 12, 3, 22, 30, tzinfo=timezone.utc)
        us_closed = _session_chart(
            "America/New_York",
            "USD",
            2,
            [
                (datetime(2026, 12, 2, 9, 30, tzinfo=et), 137.5),
                (datetime(2026, 12, 3, 9, 30, tzinfo=et), 139.87),
            ],
            datetime(2026, 12, 3, 9, 30, tzinfo=et),
            datetime(2026, 12, 3, 16, 0, tzinfo=et),
        )
        closed = update_prices.parse_chart(us_closed, now=evening)
        self.assertEqual(closed["date"], "2026-12-03")
        self.assertEqual(closed["close"], 139.87)
        self.assertEqual(closed["previousClose"], 137.5)

    def test_null_candles_are_skipped(self):
        payload = {
            "chart": {
                "result": [
                    {
                        "meta": {
                            "currency": "MYR",
                            "priceHint": 4,
                            "exchangeTimezoneName": "Asia/Kuala_Lumpur",
                            "previousClose": 4.5,
                        },
                        "timestamp": [1_700_000_000, 1_700_086_400],
                        "indicators": {"quote": [{"close": [4.630000114440918, None]}]},
                    }
                ]
            }
        }
        parsed = update_prices.parse_chart(payload, now=NOW)
        self.assertEqual(parsed["close"], 4.63)
        self.assertEqual(parsed["previousClose"], 4.5)
        self.assertEqual(parsed["currency"], "MYR")

    def test_empty_chart_raises(self):
        with self.assertRaises(ValueError):
            update_prices.parse_chart(
                {"chart": {"result": None, "error": {"description": "No data found"}}}
            )


class MergeTests(unittest.TestCase):
    def test_success_writes_the_close_and_malaysia_time(self):
        holdings = [
            {
                "ticker": "CDNA",
                "company": "CareDx",
                "market": "US",
                "currency": "USD",
                "buyIn": 78.83,
            }
        ]

        def fetch(symbol):
            self.assertEqual(symbol, "CDNA")
            return CDNA_CHART

        payload = update_prices.build_prices(holdings, {"quotes": []}, fetch, now=NOW)
        self.assertEqual(payload["updatedAt"], "2026-12-03T06:30:00+08:00")
        self.assertEqual(payload["source"], "yahoo-finance-chart")
        self.assertEqual(len(payload["quotes"]), 1)
        quote = payload["quotes"][0]
        self.assertEqual(quote["close"], 87.01)
        self.assertEqual(quote["previousClose"], 79.05)
        self.assertEqual(quote["date"], "2026-12-02")
        self.assertFalse(quote["stale"])
        self.assertNotIn("error", quote)
        self.assertNotIn("78.83", json.dumps(quote))

    def test_failed_fetch_keeps_the_last_close_and_marks_it_stale(self):
        previous = {
            "quotes": [
                {
                    "ticker": "CDNA",
                    "market": "US",
                    "symbol": "CDNA",
                    "close": 87.01,
                    "previousClose": 79.05,
                    "date": "2026-12-02",
                    "currency": "USD",
                    "stale": False,
                }
            ]
        }
        holdings = [{"ticker": "CDNA", "market": "US", "currency": "USD", "buyIn": 78.83}]

        def fetch(symbol):
            raise update_prices.FetchError("network error")

        payload = update_prices.build_prices(holdings, previous, fetch, now=NOW)
        quote = payload["quotes"][0]
        self.assertEqual(quote["close"], 87.01)
        self.assertEqual(quote["previousClose"], 79.05)
        self.assertEqual(quote["date"], "2026-12-02")
        self.assertEqual(quote["currency"], "USD")
        self.assertTrue(quote["stale"])
        self.assertEqual(quote["error"], "network error")
        self.assertNotIn("78.83", json.dumps(quote))

    def test_failed_fetch_with_no_history_does_not_invent_a_price(self):
        holdings = [
            {
                "ticker": "5398",
                "company": "Gamuda",
                "market": "MY",
                "currency": "MYR",
                "buyIn": 4.2,
                "shares": 1000,
            }
        ]

        def fetch(symbol):
            self.assertEqual(symbol, "5398.KL")
            raise update_prices.FetchError("symbol not found")

        payload = update_prices.build_prices(holdings, {"quotes": []}, fetch, now=NOW)
        quote = payload["quotes"][0]
        self.assertIsNone(quote["close"])
        self.assertIsNone(quote["previousClose"])
        self.assertIsNone(quote["date"])
        self.assertTrue(quote["stale"])
        self.assertNotIn("4.2", json.dumps(quote))
        self.assertNotIn("1000", json.dumps(quote))

    def test_display_ticker_can_differ_from_yahoo_symbol(self):
        holdings = [
            {
                "ticker": "0270.MY",
                "symbol": "0270.KL",
                "company": "NATGATE",
                "market": "MY",
                "currency": "MYR",
                "buyIn": 2,
            }
        ]
        calls = []

        def fetch(symbol):
            calls.append(symbol)
            return {
                "chart": {
                    "result": [
                        {
                            "meta": {
                                "currency": "MYR",
                                "priceHint": 4,
                                "exchangeTimezoneName": "Asia/Kuala_Lumpur",
                            },
                            "timestamp": [1_700_000_000, 1_700_086_400],
                            "indicators": {"quote": [{"close": [1.71, 1.82]}]},
                        }
                    ]
                }
            }

        payload = update_prices.build_prices(holdings, {"quotes": []}, fetch, now=NOW)
        self.assertEqual(calls, ["0270.KL"])
        quote = payload["quotes"][0]
        self.assertEqual(quote["ticker"], "0270.MY")
        self.assertEqual(quote["symbol"], "0270.KL")
        self.assertEqual(quote["close"], 1.82)
        self.assertEqual(quote["previousClose"], 1.71)
        self.assertFalse(quote["stale"])
        self.assertNotIn("0270.MY.KL", json.dumps(quote))

    def test_duplicate_holdings_share_one_quote(self):
        holdings = [
            {"ticker": "CDNA", "market": "US", "buyIn": 78.83},
            {"ticker": "CDNA", "market": "US", "buyIn": 40, "shares": 2},
        ]
        calls = []

        def fetch(symbol):
            calls.append(symbol)
            return CDNA_CHART

        payload = update_prices.build_prices(holdings, {"quotes": []}, fetch, now=NOW)
        self.assertEqual(calls, ["CDNA"])
        self.assertEqual(len(payload["quotes"]), 1)

    def test_write_is_utf8_json(self):
        payload = {"updatedAt": "2026-12-03T06:30:00+08:00", "source": "yahoo-finance-chart", "quotes": []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prices.json"
            update_prices.write_prices(path, payload)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), payload)
            self.assertFalse(path.with_suffix(".json.tmp").exists())


class RepoTests(unittest.TestCase):
    def test_seed_holding(self):
        holdings = json.loads((ROOT / "holdings.json").read_text(encoding="utf-8"))
        self.assertEqual(
            holdings,
            [
                {
                    "ticker": "CDNA",
                    "company": "CareDx",
                    "market": "US",
                    "currency": "USD",
                    "buyIn": 78.83,
                    "buyInDate": "2026-12-01",
                },
                {
                    "ticker": "SPCX",
                    "company": "SpaceX",
                    "market": "US",
                    "currency": "USD",
                    "buyIn": 131.19,
                    "buyInDate": "2026-11-30",
                },
                {
                    "ticker": "0270.MY",
                    "symbol": "0270.KL",
                    "company": "NATGATE",
                    "market": "MY",
                    "currency": "MYR",
                    "buyIn": 2.00,
                    "buyInDate": "2026-11-05",
                }
            ],
        )

    def test_schedule_and_pages_files(self):
        workflow = (ROOT / ".github/workflows/update-prices.yml").read_text(encoding="utf-8")
        self.assertIn("30 17 * * MON-FRI", workflow)
        self.assertIn("30 6 * * TUE-SAT", workflow)
        self.assertIn("timezone: Asia/Kuala_Lumpur", workflow)
        self.assertIn("workflow_dispatch", workflow)
        self.assertIn("contents: write", workflow)
        self.assertTrue((ROOT / ".nojekyll").is_file())
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="app.js?', html)
        self.assertIn('href="styles.css?', html)
        script = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("holdings.json", script)
        self.assertIn("prices.json", script)
        self.assertIn("Asia/Kuala_Lumpur", script)


if __name__ == "__main__":
    unittest.main()
