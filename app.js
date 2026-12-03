"use strict";

const SYMBOLS = {
  USD: "$",
  MYR: "RM",
  SGD: "S$",
  HKD: "HK$",
  EUR: "€",
  GBP: "£",
  JPY: "¥",
  AUD: "A$",
};

function numberOrNull(value) {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function moneyDelta(close, base) {
  if (close == null || base == null) return null;
  return Math.round((close - base) * 10000) / 10000;
}

function percentChange(delta, base) {
  if (delta == null || base == null || base === 0) return null;
  return (delta / base) * 100;
}

function scale(amount, shares) {
  if (amount == null || shares == null) return null;
  return Math.round(amount * shares * 10000) / 10000;
}

function currencySymbol(currency) {
  if (!currency) return "";
  return Object.prototype.hasOwnProperty.call(SYMBOLS, currency) ? SYMBOLS[currency] : `${currency} `;
}

function formatAmount(amount, currency, signed = false) {
  if (amount == null || !Number.isFinite(amount)) return "—";
  const body = Math.abs(amount).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
  const core = `${currencySymbol(currency)}${body}`;
  if (amount < 0) return `−${core}`;
  if (signed && amount > 0) return `+${core}`;
  return core;
}

function formatPercent(value) {
  if (value == null || !Number.isFinite(value)) return "—";
  const body = Math.abs(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (value < 0) return `−${body}%`;
  if (value > 0) return `+${body}%`;
  return `${body}%`;
}

function tone(value) {
  if (value == null || !Number.isFinite(value) || value === 0) return "flat";
  return value > 0 ? "up" : "down";
}

function formatSessionDate(iso) {
  if (isoDateUtc(iso) == null) return "—";
  const [year, month, day] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

function isoDateUtc(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return null;
  const [year, month, day] = iso.split("-").map(Number);
  const utc = Date.UTC(year, month - 1, day);
  const check = new Date(utc);
  if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) {
    return null;
  }
  return utc;
}

function malaysiaDateIso(now = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kuala_Lumpur",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

function daysHeld(iso, now = new Date()) {
  const bought = isoDateUtc(typeof iso === "string" ? iso.trim() : "");
  const today = isoDateUtc(malaysiaDateIso(now));
  if (bought == null || today == null) return null;
  return Math.round((today - bought) / 86400000);
}

function formatDaysHeld(days) {
  if (days == null || !Number.isFinite(days) || days < 0) return null;
  if (days === 1) return "1 day";
  return `${days} days`;
}

function formatUpdated(iso) {
  if (!iso) return "Unknown";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Unknown";
  const day = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kuala_Lumpur",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
  const time = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kuala_Lumpur",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  })
    .format(date)
    .replace(/\u202f|\u00a0/g, " ")
    .toLowerCase();
  return `${day}, ${time} MYT`;
}

function formatShares(shares) {
  if (shares == null || !Number.isFinite(shares) || shares < 0) return null;
  const body = shares.toLocaleString("en-US", { maximumFractionDigits: 4 });
  return `${body} ${shares === 1 ? "share" : "shares"}`;
}

function quoteIndex(quotes) {
  const index = new Map();
  for (const quote of quotes || []) {
    if (!quote || quote.ticker == null || quote.market == null) continue;
    const key = `${String(quote.ticker).trim().toUpperCase()}|${String(quote.market).trim().toUpperCase()}`;
    index.set(key, quote);
  }
  return index;
}

function buildRows(holdings, quotes, now = new Date()) {
  const index = quoteIndex(quotes);
  return holdings.map((holding) => {
    const ticker = String(holding.ticker || "").trim().toUpperCase();
    const market = String(holding.market || "").trim().toUpperCase();
    const company = String(holding.company || "").trim();
    const currency = String(holding.currency || "").trim().toUpperCase();
    const buyIn = numberOrNull(holding.buyIn);
    const rawDate = String(holding.buyInDate || "").trim();
    const buyInDate = isoDateUtc(rawDate) != null ? rawDate : null;
    const held = daysHeld(buyInDate, now);
    let shares = numberOrNull(holding.shares);
    if (shares != null && shares < 0) shares = null;
    const quote = index.get(`${ticker}|${market}`);
    const close = quote && typeof quote.close === "number" ? quote.close : null;
    const previous = quote && typeof quote.previousClose === "number" ? quote.previousClose : null;
    const quoteCurrency = quote && quote.currency ? String(quote.currency).trim().toUpperCase() : "";
    const priceCurrency = quoteCurrency || currency;
    const mismatch = Boolean(currency && quoteCurrency && currency !== quoteCurrency);
    const usableBuy = buyIn != null && buyIn > 0 ? buyIn : null;
    const day = moneyDelta(close, previous);
    const dayPct = percentChange(day, previous);
    const gain = !mismatch ? moneyDelta(close, usableBuy) : null;
    const gainPct = !mismatch ? percentChange(gain, usableBuy) : null;
    return {
      ticker: ticker || "—",
      market,
      company,
      currency,
      quoteCurrency,
      priceCurrency,
      buyIn,
      buyInDate,
      daysHeld: held != null && held >= 0 ? held : null,
      shares,
      close,
      previous,
      date: quote && typeof quote.date === "string" ? quote.date : null,
      stale: Boolean(quote && quote.stale),
      error: quote && typeof quote.error === "string" ? quote.error : "",
      mismatch,
      day,
      dayPct,
      gain,
      gainPct,
      dayTotal: scale(day, shares),
      total: scale(gain, shares),
    };
  });
}

function summarize(rows) {
  const dayValues = rows.map((row) => row.dayPct).filter((value) => value != null);
  const gainValues = rows.map((row) => row.gainPct).filter((value) => value != null);
  const average = (values) =>
    values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
  const totals = new Map();
  for (const row of rows) {
    if (row.total == null && row.dayTotal == null) continue;
    const currency = row.priceCurrency || row.currency;
    const bucket = totals.get(currency) || { total: 0, day: 0, hasTotal: false, hasDay: false };
    if (row.total != null) {
      bucket.total = Math.round((bucket.total + row.total) * 10000) / 10000;
      bucket.hasTotal = true;
    }
    if (row.dayTotal != null) {
      bucket.day = Math.round((bucket.day + row.dayTotal) * 10000) / 10000;
      bucket.hasDay = true;
    }
    totals.set(currency, bucket);
  }
  const dates = [...new Set(rows.map((row) => row.date).filter(Boolean))];
  return {
    dayPct: average(dayValues),
    gainPct: average(gainValues),
    totals,
    dates,
  };
}

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  if (props) {
    for (const [key, value] of Object.entries(props)) {
      if (value == null || value === false) continue;
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else node.setAttribute(key, String(value));
    }
  }
  for (const child of children) {
    if (child == null || child === false) continue;
    node.append(child);
  }
  return node;
}

function lines(className, ...parts) {
  return h("div", { class: className || "stack" }, ...parts);
}

function amountSpan(amount, currency, signed = false) {
  const className = signed ? `num ${tone(amount)}` : "num";
  return h("span", { class: className, text: formatAmount(amount, currency, signed) });
}

function percentSpan(value) {
  return h("span", { class: `pct ${tone(value)}`, text: formatPercent(value) });
}

function metric(amount, currency, pct) {
  if (amount == null && pct == null) return h("span", { class: "num", text: "—" });
  return lines("stack", amountSpan(amount, currency, true), percentSpan(pct));
}

function badge(row) {
  const title = row.error
    ? `Last fetch failed (${row.error}). Showing the last saved close.`
    : "Last fetch failed. Showing the last saved close.";
  return h("span", { class: "badge", text: "Stale", title });
}

function holdingCell(row) {
  return h(
    "div",
    { class: "who" },
    h(
      "div",
      { class: "who-line" },
      h("span", { class: "ticker", text: row.ticker }),
      row.market ? h("span", { class: "market", text: row.market }) : null
    ),
    row.company ? h("div", { class: "company", text: row.company }) : null
  );
}

function buyInDateCell(row) {
  if (!row.buyInDate) return h("span", { class: "num", text: "—" });
  const held = formatDaysHeld(row.daysHeld);
  return lines(
    "stack",
    h("span", { class: "num", text: formatSessionDate(row.buyInDate) }),
    held ? h("span", { class: "meta", text: held }) : null
  );
}

function closeCell(row) {
  if (row.close == null) {
    return lines(
      "stack",
      h("span", { class: "num", text: row.stale ? "Unavailable" : "No close yet" }),
      row.stale ? badge(row) : null
    );
  }
  return lines(
    "stack",
    amountSpan(row.close, row.priceCurrency),
    h("span", { class: "meta", text: formatSessionDate(row.date) }),
    row.stale ? badge(row) : null
  );
}

function dayCell(row) {
  const node = metric(row.day, row.priceCurrency, row.dayPct);
  if (row.previous != null) {
    node.title = `Previous close ${formatAmount(row.previous, row.priceCurrency)}`;
  }
  return node;
}

function gainCell(row) {
  if (row.mismatch) {
    return h("span", {
      class: "warn",
      text: "Different currency",
      title: `Buy-in is in ${row.currency} and the close is in ${row.quoteCurrency}, so gain is not calculated.`,
    });
  }
  return metric(row.gain, row.priceCurrency, row.gainPct);
}

function totalCell(row) {
  if (row.shares == null || row.total == null) return h("span", { class: "num", text: "—" });
  return lines(
    "stack",
    amountSpan(row.total, row.priceCurrency, true),
    h("span", { class: "meta", text: formatShares(row.shares) })
  );
}

function td(label, className, child) {
  return h("td", { class: className, "data-label": label }, child);
}

function holdingsNote(rows) {
  const stale = rows.filter((row) => row.stale).length;
  const waiting = rows.filter((row) => row.close == null && !row.stale).length;
  if (stale && waiting) return `${stale} stale, ${waiting} waiting`;
  if (stale === 1) return "1 stale";
  if (stale > 1) return `${stale} stale`;
  if (waiting === 1) return "1 waiting";
  if (waiting > 1) return `${waiting} waiting`;
  return rows.length === 1 ? "1 priced" : "All priced";
}

function gainNote(summary) {
  const totals = [...summary.totals.entries()].filter(([, bucket]) => bucket.hasTotal);
  if (totals.length === 1) return formatAmount(totals[0][1].total, totals[0][0], true);
  if (totals.length > 1) return "Mixed currencies";
  return "Per share";
}

function dayNote(summary) {
  if (summary.dates.length === 1) return formatSessionDate(summary.dates[0]);
  if (summary.dates.length > 1) return "Mixed dates";
  return "\u00a0";
}

function stat(kicker, value, toneName, note) {
  return h(
    "div",
    { class: `stat ${toneName}` },
    h("p", { class: "kicker", text: kicker }),
    h("p", { class: "value", text: value }),
    h("p", { class: "note", text: note || "\u00a0" })
  );
}

function renderStats(rows, summary) {
  return h(
    "section",
    { class: "stats", "aria-label": "Portfolio summary" },
    stat("Holdings", String(rows.length), "flat", holdingsNote(rows)),
    stat("Since buy-in", formatPercent(summary.gainPct), tone(summary.gainPct), gainNote(summary)),
    stat("Day change", formatPercent(summary.dayPct), tone(summary.dayPct), dayNote(summary))
  );
}

function renderBanner(rows) {
  const stale = rows.filter((row) => row.stale);
  if (!stale.length) return null;
  const names = stale.map((row) => row.ticker).join(", ");
  return h("p", {
    class: "banner",
    text: `Could not refresh ${names}. The last saved close is shown and marked stale.`,
  });
}

function chartList(rows) {
  const max = Math.max(...rows.map((row) => Math.abs(row.gainPct)), 0.01);
  const list = h("ul", { class: "chart" });
  for (const row of rows) {
    const width = Math.min(50, (Math.abs(row.gainPct) / max) * 50);
    const fill = h("span", { class: `fill ${tone(row.gainPct)}` });
    if (row.gainPct > 0) {
      fill.style.left = "50%";
      fill.style.width = `${width}%`;
    } else if (row.gainPct < 0) {
      fill.style.right = "50%";
      fill.style.width = `${width}%`;
    }
    const caption = row.stale ? [row.company, "stale"].filter(Boolean).join(" · ") : row.company;
    list.append(
      h(
        "li",
        null,
        h(
          "span",
          { class: "name" },
          h("strong", { text: row.ticker }),
          caption ? h("span", { text: caption }) : null
        ),
        h(
          "span",
          { class: "track", "aria-hidden": "true" },
          h("span", { class: "zero" }),
          row.gainPct === 0 ? null : fill
        ),
        h("span", { class: `pct ${tone(row.gainPct)}`, text: formatPercent(row.gainPct) })
      )
    );
  }
  const scale = h(
    "div",
    { class: "scale", "aria-hidden": "true" },
    h("span"),
    h(
      "span",
      { class: "scale-track" },
      h("span", { text: formatPercent(-max) }),
      h("span", { text: "0" }),
      h("span", { text: formatPercent(max) })
    ),
    h("span")
  );
  return h("div", { class: "chart-block" }, list, scale);
}

function renderChart(rows) {
  const chartable = rows.filter((row) => row.gainPct != null);
  const body = chartable.length
    ? chartList(chartable)
    : h("p", { class: "empty-copy", text: "No closes yet, so there is no chart." });
  return h(
    "section",
    { class: "panel", "aria-label": "Gain or loss since buy-in" },
    h("h2", { text: "Since buy-in" }),
    h("p", {
      class: "hint",
      text: "Percent from your buy-in to the latest close. Green is a gain, red is a loss.",
    }),
    body
  );
}

function summaryMetric(pct, moneyLines) {
  const node = lines("stack", percentSpan(pct));
  for (const line of moneyLines || []) node.append(line);
  return node;
}

function summaryTotals(totals) {
  const entries = [...totals.entries()].filter(([, bucket]) => bucket.hasTotal);
  if (!entries.length) return h("span", { class: "num", text: "—" });
  return lines(
    "stack",
    ...entries.map(([currency, bucket]) => amountSpan(bucket.total, currency, true))
  );
}

function dayMoney(summary) {
  return [...summary.totals.entries()]
    .filter(([, bucket]) => bucket.hasDay)
    .map(([currency, bucket]) => amountSpan(bucket.day, currency, true));
}

function closeLabel(summary) {
  if (summary.dates.length === 1) return formatSessionDate(summary.dates[0]);
  if (summary.dates.length > 1) return "Mixed dates";
  return "—";
}

function renderTable(rows, summary) {
  const head = h(
    "thead",
    null,
    h(
      "tr",
      null,
      h("th", { scope: "col", text: "Holding" }),
      h("th", { scope: "col", class: "num", text: "Buy-in" }),
      h("th", { scope: "col", class: "num", text: "Buy-in date" }),
      h("th", { scope: "col", class: "num", text: "Close" }),
      h("th", { scope: "col", class: "num", text: "Day" }),
      h("th", { scope: "col", class: "num", text: "Since buy-in" }),
      h("th", { scope: "col", class: "num", text: "Total" })
    )
  );
  const body = h(
    "tbody",
    null,
    ...rows.map((row) =>
      h(
        "tr",
        null,
        h("th", { scope: "row" }, holdingCell(row)),
        td("Buy-in", "num", amountSpan(row.buyIn, row.currency)),
        td("Buy-in date", "num", buyInDateCell(row)),
        td("Close", "num", closeCell(row)),
        td("Day", "num", dayCell(row)),
        td("Since buy-in", "num", gainCell(row)),
        td("Total", "num", totalCell(row))
      )
    )
  );
  const foot = h(
    "tfoot",
    null,
    h(
      "tr",
      null,
      h(
        "th",
        { scope: "row" },
        lines(
          "stack",
          h("span", { class: "ticker", text: "Summary" }),
          h("span", { class: "meta", text: "Equal-weighted average" })
        )
      ),
      td("Buy-in", "num", h("span", { class: "num", text: "—" })),
      td("Buy-in date", "num", h("span", { class: "num", text: "—" })),
      td("Close", "num", h("span", { class: "meta", text: closeLabel(summary) })),
      td("Day", "num", summaryMetric(summary.dayPct, dayMoney(summary))),
      td("Since buy-in", "num", summaryMetric(summary.gainPct)),
      td("Total", "num", summaryTotals(summary.totals))
    )
  );
  return h(
    "section",
    { class: "panel" },
    h("h2", { text: "Holdings" }),
    h("p", {
      class: "hint",
      text: "Days held run from the buy-in date to today in Malaysia. Total stays blank when shares are not set.",
    }),
    h(
      "table",
      null,
      h("caption", {
        class: "sr",
        text: "Holdings, with buy-in, buy-in date, latest close, day change, and gain since buy-in.",
      }),
      head,
      body,
      foot
    )
  );
}

function renderEmpty() {
  return h(
    "section",
    { class: "panel" },
    h("h2", { text: "No holdings yet" }),
    h("p", {
      class: "hint",
      text: "Add one to holdings.json. The README explains how to do that in the GitHub editor.",
    })
  );
}

function renderError(app, message) {
  app.replaceChildren(
    h(
      "section",
      { class: "panel" },
      h("h2", { text: "Could not load the portfolio" }),
      h("p", { class: "hint", text: message })
    )
  );
}

function render(app, holdings, prices) {
  if (!holdings.length) {
    app.replaceChildren(renderEmpty());
    return;
  }
  const rows = buildRows(holdings, (prices && prices.quotes) || []);
  const summary = summarize(rows);
  app.replaceChildren(
    ...[renderBanner(rows), renderStats(rows, summary), renderChart(rows), renderTable(rows, summary)].filter(Boolean)
  );
}

function parseJson(text, name) {
  try {
    return JSON.parse(text);
  } catch (error) {
    throw new Error(`${name} is not valid JSON. Check for a missing comma, or a comma after the last item.`);
  }
}

async function load(updated, app) {
  try {
    const bust = Date.now();
    const [holdingsRes, pricesRes] = await Promise.all([
      fetch(`holdings.json?t=${bust}`, { cache: "no-store" }),
      fetch(`prices.json?t=${bust}`, { cache: "no-store" }),
    ]);
    if (!holdingsRes.ok) throw new Error("holdings.json could not be loaded.");
    if (!pricesRes.ok) throw new Error("prices.json could not be loaded.");
    const holdings = parseJson(await holdingsRes.text(), "holdings.json");
    const prices = parseJson(await pricesRes.text(), "prices.json");
    if (!Array.isArray(holdings)) throw new Error("holdings.json must be a list of holdings.");
    if (updated) updated.textContent = formatUpdated(prices && prices.updatedAt);
    render(app, holdings, prices);
  } catch (error) {
    if (updated) updated.textContent = "Unavailable";
    renderError(app, error.message || "Something went wrong loading the portfolio.");
  }
}

function init() {
  load(document.querySelector("#updated"), document.querySelector("#app"));
}

if (typeof document !== "undefined") {
  init();
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    buildRows,
    summarize,
    formatAmount,
    formatPercent,
    formatSessionDate,
    formatUpdated,
    formatShares,
    daysHeld,
    formatDaysHeld,
    tone,
  };
}
