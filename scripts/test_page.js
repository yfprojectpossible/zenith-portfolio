"use strict";

const assert = require("node:assert/strict");
const {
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
} = require("../app.js");

const holdings = [
  {
    ticker: "CDNA",
    company: "CareDx",
    market: "US",
    currency: "USD",
    buyIn: 78.83,
  },
];

const quotes = [
  {
    ticker: "CDNA",
    market: "US",
    close: 87.01,
    previousClose: 79.05,
    date: "2026-12-02",
    currency: "USD",
    stale: false,
  },
];

const rows = buildRows(holdings, quotes);
assert.equal(rows.length, 1);
const row = rows[0];
assert.equal(formatAmount(row.buyIn, "USD"), "$78.83");
assert.equal(formatAmount(row.close, "USD"), "$87.01");
assert.equal(formatAmount(row.day, "USD", true), "+$7.96");
assert.equal(formatPercent(row.dayPct), "+10.07%");
assert.equal(formatAmount(row.gain, "USD", true), "+$8.18");
assert.equal(formatPercent(row.gainPct), "+10.38%");
assert.equal(row.total, null);
assert.equal(formatSessionDate(row.date), "2 Dec 2026");
assert.equal(tone(row.gain), "up");
assert.equal(tone(-1), "down");
assert.equal(tone(0), "flat");

const summary = summarize(rows);
assert.equal(formatPercent(summary.dayPct), "+10.07%");
assert.equal(formatPercent(summary.gainPct), "+10.38%");
assert.equal(summary.totals.size, 0);

const withShares = buildRows([{ ...holdings[0], shares: 10 }], quotes);
assert.equal(formatAmount(withShares[0].total, "USD", true), "+$81.80");
assert.equal(formatAmount(withShares[0].dayTotal, "USD", true), "+$79.60");
assert.equal(formatShares(10), "10 shares");
const shared = summarize(withShares);
assert.equal(shared.totals.get("USD").total, 81.8);
assert.equal(shared.totals.get("USD").day, 79.6);

const staleRows = buildRows(holdings, [{ ...quotes[0], stale: true, error: "network error" }]);
assert.equal(staleRows[0].stale, true);
assert.equal(staleRows[0].close, 87.01);
assert.equal(formatAmount(staleRows[0].gain, "USD", true), "+$8.18");

const missing = buildRows(holdings, []);
assert.equal(missing[0].close, null);
assert.equal(missing[0].gain, null);
assert.equal(missing[0].day, null);
assert.equal(missing[0].stale, false);

const mismatch = buildRows(holdings, [{ ...quotes[0], currency: "HKD" }]);
assert.equal(mismatch[0].mismatch, true);
assert.equal(mismatch[0].gain, null);
assert.equal(mismatch[0].close, 87.01);
assert.equal(formatAmount(mismatch[0].day, "HKD", true), "+HK$7.96");

assert.equal(formatAmount(-1.5, "MYR", true), "−RM1.50");
assert.equal(formatPercent(-2), "−2.00%");
assert.equal(formatAmount(4.63, "MYR"), "RM4.63");
assert.equal(formatAmount(341.8, "HKD"), "HK$341.80");

assert.equal(formatUpdated("2026-12-03T06:30:00+08:00"), "3 Dec 2026, 6:30 am MYT");
assert.equal(formatUpdated("2026-12-02T22:30:00Z"), "3 Dec 2026, 6:30 am MYT");

const loss = buildRows(
  [{ ticker: "0700", company: "Tencent", market: "HK", currency: "HKD", buyIn: 400, shares: 2 }],
  [{ ticker: "0700", market: "HK", close: 341.8, previousClose: 345, date: "2026-12-02", currency: "HKD", stale: false }]
);
assert.equal(tone(loss[0].gain), "down");
assert.equal(formatPercent(loss[0].gainPct), "−14.55%");
assert.equal(formatAmount(loss[0].total, "HKD", true), "−HK$116.40");

const morning = new Date("2026-12-03T08:00:00+08:00");
const beforeMidnight = new Date("2026-12-02T16:30:00Z");
const stillSecond = new Date("2026-12-02T15:00:00Z");
assert.equal(daysHeld("2026-12-01", morning), 2);
assert.equal(daysHeld("2026-12-01", beforeMidnight), 2);
assert.equal(daysHeld("2026-12-01", stillSecond), 1);
assert.equal(daysHeld("2026-12-03", morning), 0);
assert.equal(daysHeld("2026-12-04", morning), -1);
assert.equal(daysHeld("", morning), null);
assert.equal(daysHeld("not-a-date", morning), null);
assert.equal(daysHeld("2026-02-31", morning), null);
assert.equal(formatDaysHeld(0), "0 days");
assert.equal(formatDaysHeld(1), "1 day");
assert.equal(formatDaysHeld(2), "2 days");
assert.equal(formatDaysHeld(null), null);
assert.equal(formatDaysHeld(-1), null);
assert.equal(formatSessionDate("2026-12-01"), "1 Dec 2026");

const dated = buildRows(
  [{ ...holdings[0], buyInDate: "2026-12-01" }],
  quotes,
  morning
);
assert.equal(dated[0].buyInDate, "2026-12-01");
assert.equal(dated[0].daysHeld, 2);
const undated = buildRows(holdings, quotes, morning);
assert.equal(undated[0].buyInDate, null);
assert.equal(undated[0].daysHeld, null);

console.log("page calculations ok");
