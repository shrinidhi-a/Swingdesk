# Swingdesk

Swingdesk is a single-user dashboard for tracking NSE swing trades. It monitors Nifty 500 prices during the session, scores completed daily bars against the Nifty 50 benchmark, and keeps actual and paper trades separate. You enter broker fills manually.

## Screenshots

![Market overview with a Nifty 50 chart, Nifty 500 breadth and the five highest-ranked qualifying setups](docs/screenshots/overview.png)

| Stock screener | Intraday scanner |
| --- | --- |
| [![Nifty 100 stocks with index badges, setup scores and volatility ranks](docs/screenshots/screener.png)](docs/screenshots/screener.png) | [![Timestamped session quotes filtered to stocks that reached their entry triggers](docs/screenshots/intraday.png)](docs/screenshots/intraday.png) |
| Compare setup strength and risk across index constituents. | See which stocks reached the previous close’s trigger during the session. |

Select a screenshot to enlarge it. Prices shown are historical examples.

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
2. **Overview / Screener**: check the date, scan status and market breadth. Expand **Market condition → How it’s calculated** for the latest closing trend, India VIX, advances, participation and exposure guidance. Filter stocks by Nifty 50, 100, 200 or 500. Click any stock to inspect the daily chart, score calculation, trigger, risk, size, public ratios and headlines. Bookmark stocks to save them. A high score means several technical conditions matched; it does not estimate a win probability. **Intraday** shows today’s timestamped quotes, day ranges and prior setup triggers, with a combined watchlist and open positions filter.
3. **Backtest → Compare portfolios**: choose two strategies, set cash and risk limits, then compare training and held-out returns with Nifty 50. Inspect the walk-forward choices, drawdowns and fills. **Market conditions at entry** compares each strategy with two simulated entry filters. **Export run** saves both periods as JSON. [Rules, costs and a reproducible example](docs/BACKTEST.md). **Original backtest** retains the earlier per-trade simulation. Paper mode is available in Log trade, Portfolio and Trade journal.
4. **Log trade**: manually enter a fill, total charges and optional alert levels. No connection to a broker. Enter opening holdings as buys before entering sales. Each buy is a lot. Sales reduce the oldest lots first and allocate buy charges proportionally. Enter same-day fills in order. To correct a fill, remove it from Trade journal and enter it again; dependent sales may need to be removed first.
5. **Alerts**: review the latest completed session’s high and low against open lots. The entry session is excluded. The list is replaced on the next session. These are in-app alerts only. Handle live stops and other order protection with your broker. Gaps and transaction costs can exceed model risk.

## Data, automation and limits

- **Automatic scans** require the server to be running. On regular NSE trading days, full intraday scans start hourly from 09:15 through 15:15 IST. At the other quarter hours before 15:30, only bookmarked stocks and open actual and paper positions refresh. A restart catches up the current slot. Intraday → Refresh quotes requests a full scan during the session. The separate `intraday.json` cache expires by IST date and is excluded from backups. Quotes can be delayed or unavailable. A high crossing a trigger is no guarantee of a fill.
- **Closing scan** at 17:00 Asia/Kolkata, with catch-up on startup or wake. Run scan uses the same cutoff. Yahoo Finance supplies up to two years of daily bars, excluding today before 17:00 IST. A stock needs 51 sessions for a score. A failed scan retains the previous snapshot. The scheduler uses the NSE trading holiday calendar when available; special weekend sessions and unusual hours are not scheduled. Always check dates and verify prices with the exchange or broker.
- For REITs, Yahoo intraday symbols include the NSE `-RR` series suffix. If Yahoo lacks daily history, Swingdesk fills recent REIT bars from NSE security-wise daily reports, starting with up to 63 consecutive sessions. Shorter histories limit the charts and historical simulations.
- `data/nifty500.csv` combines the NSE constituent lists for [Nifty 50](https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv), [100](https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv), [200](https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv) and [500](https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv), downloaded on 28 Dec 2026. The badge shows `IndexSize`, the smallest of these indices containing that symbol. Constituents are fixed to keep the journal consistent. Changing the list requires migrating any affected journal records. Company and group logos are cached locally from Groww, Dhan, Upstox and company websites. Initials appear if a logo cannot load.
- **Risk score** ranks the 14-session average true range divided by closing price across all scored Nifty 500 stocks at the latest completed close. The lowest volatility ranks 0 and the highest 100, with tied ranks averaged. Scores of 0–33 are low, 34–66 medium and 67–100 high relative to the group. At least two scored stocks are required. Index filters, watchlists and intraday prices do not change the rank. This measure does not estimate the probability of losing money or account for position size, liquidity or news. The setup score, trading levels and backtest rules are independent of this rank.
- **Screener → Sort → Broad score** compares an experimental eight-factor ranking with the original setup score. Open a stock to see its contributions and data coverage. Choose **Broad score** in a portfolio comparison for score bands, top-five results and weight sensitivity. [Method, data and evaluation](docs/SCORING.md). Setup score remains the default; volatility rank is independent.
- Sector changes are equal-weight averages within this list. Ratios from Screener.in and headlines from Google News load on demand. They are supplementary, may be incomplete and are excluded from scoring. Opening a stock sends public company queries to those sources. These third-party services can change or limit access. Corporate actions, earnings dates, taxes and account reconciliation require manual review.
- Signals use simple averages for RSI and true range. The trigger is 0.1% above the latest high, risk is the larger of 1% of entry or 1.25 times the 14-session average true range, and the target is twice the risk above entry. Levels are illustrative, rounded to paise. Check tick sizes. Eligibility requires a score of 65 or more and price above the 50-day moving average.
- **Original backtest** starts after 50 bars of warm-up and uses only prior or current closing data for each signal. Entries must trigger the next session; gap fills use the opening price. An open at or above target cancels entry. Same-bar ambiguity is treated as a stop. A flat round-trip cost is subtracted from each percentage return. Trades can overlap across stocks. No capital constraints, dividend cash flows or taxes are modeled in this mode. Today’s constituents introduce survivorship bias. Journal win rate counts profitable sales, including partial exits, divided by all sales.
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
