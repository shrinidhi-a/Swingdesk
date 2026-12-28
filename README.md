# Swingdesk

Swingdesk is a single-user dashboard for tracking NSE swing trades. It scans the Nifty 50 after the close, backtests setup rules, and keeps actual and paper trades separate. You enter broker fills manually.

**Hosting on a server:** see the [deployment guide](docs/DEPLOYMENT.md). The Docker deployment adds a password-protected account, HTTPS, persistent storage, automatic restarts and encrypted backups. The instructions below describe the local Mac version.

## From a fresh clone

Install Python 3.11+ with time zone data, Node.js 22.12+ and npm. In the repository root:

```bash
cd frontend
npm ci
npm run build
npm test
npm start
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). The first scan needs an internet connection. The local server listens on loopback and has no login. Keep the server running for automatic scans.

### Mac shortcut

Double-click **Swingdesk.command** in this folder, then open [Swingdesk](http://127.0.0.1:8765/). Leave the Terminal window running for automatic scans. You can close the browser. Control-C in Terminal stops the server. No login service is installed.

## Daily workflow

1. **Settings**: optional starting capital, risk budget and maximum allocation. Both books use these settings independently. Capital is initially blank. The 0.5% risk and 25% allocation defaults are editable examples.
2. **Overview / Screener**: check the date, scan status and market breadth. Click any stock to inspect the daily chart, score calculation, trigger, risk, size, public ratios and headlines. Bookmark stocks to save them. A high score means several technical conditions matched; it does not estimate a win probability.
3. **Backtest**: test the rules and costs before relying on them. The initial historical test with the defaults had a **negative** mean return per trade. Treat this as a research tool. Paper mode is available in Log trade, Portfolio and Trade journal.
4. **Log trade**: manually enter a fill, total charges and optional alert levels. No connection to a broker. Enter opening holdings as buys before entering sales. Each buy is a lot. Sales reduce the oldest lots first and allocate buy charges proportionally. Enter same-day fills in order. To correct a fill, remove it from Trade journal and enter it again; dependent sales may need to be removed first.
5. **Alerts**: review the latest completed session’s high and low against open lots. The entry session is excluded. The list is replaced on the next session. These are in-app alerts only. Handle live stops and other order protection with your broker. Gaps and transaction costs can exceed model risk.

## Data, automation and limits

- The local server attempts a weekday scan at 17:00 Asia/Kolkata. It checks on startup and after waking for a missed scan. It downloads up to two years of daily bars from Yahoo Finance and excludes the current day before 17:00 IST. A manual scan uses the same cutoff. NSE’s trading holiday calendar helps identify stale closes. Special weekend sessions and unusual hours are not scheduled. A failed refresh retains the previous snapshot. Always check dates and verify prices with the exchange or broker.
- Coverage is the 50 symbols in `data/nifty50.csv`, downloaded from [Nifty Indices](https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv) on 28 Dec 2026. All trade entries and research use this list. Constituents are fixed to keep the journal consistent. Changing the list requires migrating any affected journal records. Stock logos are cached locally from Groww and Dhan.
- Sector changes are equal-weight averages within this list. Ratios from Screener.in and headlines from Google News load on demand. They are supplementary, may be incomplete and are excluded from scoring. Opening a stock sends public company queries to those sources. These third-party services can change or limit access. Corporate actions, earnings dates, taxes and account reconciliation require manual review.
- Signals use simple averages for RSI and true range. The trigger is 0.1% above the latest high, risk is the larger of 1% of entry or 1.25 times the 14-session average true range, and the target is twice the risk above entry. Levels are illustrative, rounded to paise. Check tick sizes. Eligibility requires a score of 65 or more and price above the 50-day moving average.
- The backtest starts after 50 bars of warm-up and uses only prior or current closing data for each signal. Entries must trigger the next session; gap fills use the opening price. An open at or above target cancels entry. Same-bar ambiguity is treated as a stop. A flat round-trip cost is subtracted from each percentage return. Trades can overlap across stocks. No capital constraints, dividend cash flows or taxes are modeled. Today’s constituents introduce survivorship bias. Journal win rate counts profitable sales, including partial exits, divided by all sales.
- Local data lives in `.data/desk.json` (settings, watchlist, journal) and `.data/market.json` (price cache). Back up the hidden `.data` folder privately with the server stopped. Data is unencrypted. This is a single-user loopback app; do not expose port 8765 to a network.

## Development

| Directory | Contents |
| --- | --- |
| `backend/` | Python servers, market scans, journal and backups |
| `frontend/` | React application, static assets and npm dependencies |
| `data/` | Public stock universe. Private records stay in `.data/` at the repository root. |
| `tests/` | Application and deployment tests |
| `scripts/` | Deployment and release packaging |
| `deployment/` | Caddy reverse proxy configuration |
| `docs/` | Server setup and recovery instructions |

From the repository root, rebuild the frontend with `npm --prefix frontend run build` and start the local server with `python3 -m backend.server`. Restart the server after Python changes. For hosted authentication and backup tests, follow the [development checks](docs/DEPLOYMENT.md#maintenance). Run `python3 scripts/package_release.py` to create the deployment archive and checksum under `release/`.

Keep `.data/`, `.env`, personal exports, recovery keys and backups private. Review `git diff --cached --stat` before committing. The tracked CSV is the public stock list. Keep the repository private unless you have permission to redistribute the third-party logos and market data.
