# Zenith Portfolio

A personal stock tracker. The page shows each holding’s buy-in against the latest official close. You edit `holdings.json`. A GitHub Action fills in `prices.json`.

Once Pages is on, the site is <https://yfprojectpossible.github.io/zenith-portfolio/>.

## Add a holding

You can do this in the browser. You do not need to clone the repo.

1. Open [`holdings.json`](https://github.com/yfprojectpossible/zenith-portfolio/blob/main/holdings.json).
2. Click the pencil icon (**Edit this file**).
3. Add an object to the list. Put a comma after the previous object. Do not put a comma after the last one.
4. Click **Commit changes**. Leave **Commit directly to the `main` branch** selected, then confirm.

The file starts like this:

```json
[
  {
    "ticker": "CDNA",
    "company": "CareDx",
    "market": "US",
    "currency": "USD",
    "buyIn": 78.83,
    "buyInDate": "2026-12-01"
  }
]
```

To also track 1,000 shares of Gamuda, bought at RM4.20, it becomes:

```json
[
  {
    "ticker": "CDNA",
    "company": "CareDx",
    "market": "US",
    "currency": "USD",
    "buyIn": 78.83,
    "buyInDate": "2026-12-01"
  },
  {
    "ticker": "5398",
    "company": "Gamuda",
    "market": "MY",
    "currency": "MYR",
    "buyIn": 4.2,
    "buyInDate": "2026-11-18",
    "shares": 1000
  }
]
```

To remove a holding, delete its object, fix the commas, and commit the same way.

### Fields

- `ticker` — the label on the page. US: `CDNA`. Bursa: `5398`. Singapore: `D05`. Hong Kong: `700` or `0700`. A Malaysia-style code such as `0270.MY` is fine too.
- `symbol` — optional. The Yahoo symbol, when it is not the one the updater would build from `ticker` and `market`. NationGate is labeled `0270.MY` and fetched as `0270.KL`. Leave this out for a normal code; the updater adds `.KL`, `.SI`, or `.HK` itself.
- `company` — the name on the page.
- `market` — `US`, `MY`, `SG`, or `HK`.
- `currency` — the currency of `buyIn`: `USD`, `MYR`, `SGD`, or `HKD`.
- `buyIn` — the price you paid per share.
- `buyInDate` — optional. The day you bought, written `YYYY-MM-DD`, such as `2026-11-18`. The page shows that date and how many days you have held it, counted in Malaysia time. Leave it out and the column shows a dash.
- `shares` — optional. Leave it out and the page shows the gain per share only. Set it and the page also shows the total gain or loss.

`prices.json` is written by the Action. Do not edit it by hand. A new holding stays blank until the next successful update. Nothing is filled in with a guess.

## Prices

[`.github/workflows/update-prices.yml`](.github/workflows/update-prices.yml) runs twice, on Malaysia time:

- **17:30 Monday to Friday**, after Bursa closes at 17:00. US stocks keep the previous completed close, because New York has not finished that session.
- **06:30 Tuesday to Saturday**, after the US close.

You can also run it yourself: **Actions → Update prices → Run workflow**.

The person who last changes those cron lines must be a GitHub user with write access to this repo. If a bot commits that change, the schedule stays switched on but does not run.

The job reads `holdings.json` and requests the latest completed daily close from Yahoo Finance’s chart endpoint. No API key. It writes `prices.json` and commits it.

A run never treats an open session as a close, including the Malaysia afternoon run while the US market is still ahead. A manual run while a market is open keeps the previous completed close, not a live price.

If a quote fails, that holding keeps its last close and is marked **stale**. **Last updated** on the page is Malaysia time (UTC+8).

GitHub sometimes starts a scheduled run a few minutes late. The afternoon run is still after Bursa, Singapore, and Hong Kong. The morning run is after the US close (21:00 UTC in winter, 20:00 UTC in summer).

## One-time setup

These steps need you. There is no secret to add.

1. Merge the pull request into `main`.
2. Open **Settings → Pages → Build and deployment**. Set source to **Deploy from a branch**, branch **main**, folder **/ (root)**, and save. The site shows up at the URL above after the first deploy, often within a couple of minutes.
3. Open **Settings → Actions → General → Workflow permissions**. Choose **Read and write permissions** and save. Without this, the price job cannot commit `prices.json`.

Then open **Actions → Update prices → Run workflow** once if you do not want to wait until the next morning.

## Local preview

From the repo root:

```bash
python3 -m http.server 8000
```

Open <http://localhost:8000>.
