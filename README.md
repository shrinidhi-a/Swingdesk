# Swingdesk

Swingdesk is a dashboard for researching NSE swing trades. It ranks Nifty 500 stocks using completed daily bars and the Nifty 50 benchmark. You can check company news and upcoming events, backtest a strategy and track broker fills, manual paper trades and automated simulations in separate books. Broker fills are entered manually. The Mac app is single-user; the hosted server supports separate private accounts and a disposable public demo.

[Try the live demo](https://swingdesk.shrinidhi.co.in/) · [User guide](https://swingdesk.shrinidhi.co.in/guide) · [Get started](#from-a-fresh-clone) · [Mobile view](#mobile-view) · [Market news and events](#market-news-and-events) · [Daily workflow](#daily-workflow) · [Server setup](docs/DEPLOYMENT.md)

## Try the live demo

Open [swingdesk.shrinidhi.co.in](https://swingdesk.shrinidhi.co.in/) and select **Try demo**. No password or registration is required.

- Every visit starts a fresh, isolated workspace with example trades in the actual and manual paper books, a sample automated paper portfolio, a saved shortlist and current public market and news data. Explore **Overview, Shortlist, Screener, Watchlist, Portfolio, Trade journal, News, Auto paper, Backtest, Alerts** and **Settings**. You can log, edit and remove trades, change sizing and news settings, start automated portfolios, run scans, build shortlists, read company news and run both backtests.
- Demo trades are fictional examples, not recommendations. Changes disappear when you sign out or after one hour. Each visitor gets a separate workspace, so nothing you do affects another visitor or a private account. Demo data is not included in backups.
- Use **Sign out** to leave the demo. The sign-in form is for private accounts only.

Select the **book icon in the header** to open the complete user guide in a new tab without the dashboard around it, or open [swingdesk.shrinidhi.co.in/guide](https://swingdesk.shrinidhi.co.in/guide) directly. It covers every page, account and demo behavior, shortlist and automated rules, exit policies, scores, news scoring, backtesting, backups and troubleshooting.

## Screenshots

Select any screenshot to enlarge it. Prices, headlines and event dates are historical examples.

### Desktop view

| Market overview | Stock screener |
| --- | --- |
| [![Market condition, Nifty 50 chart, breadth and five qualifying setups](docs/screenshots/overview.png)](docs/screenshots/overview.png) | [![Nifty 100 stocks filtered by news, with unread counts, ex-dates and trading scores](docs/screenshots/screener.png)](docs/screenshots/screener.png) |
| **Official announcements** | **Upcoming events** |
| [![NSE and BSE disclosures filtered by impact, with source, time and company](docs/screenshots/news.png)](docs/screenshots/news.png) | [![Board meetings and ex-dates with events in the next seven trading sessions highlighted](docs/screenshots/calendar.png)](docs/screenshots/calendar.png) |

### Mobile view

On a phone, open the menu at the top left and choose **Screener**. Tap the news count below a stock symbol, then expand **News Score** to see which headlines contributed.

| Overview | Screener | Company news |
| --- | --- | --- |
| [![Mobile market condition and three-month Nifty 50 chart](docs/screenshots/mobile-overview.png)](docs/screenshots/mobile-overview.png) | [![Mobile screener showing the news filter and unread counts under stock symbols](docs/screenshots/mobile-screener.png)](docs/screenshots/mobile-screener.png) | [![Mobile company news with BEL’s score expanded to show the source and its contribution](docs/screenshots/mobile-news-score.png)](docs/screenshots/mobile-news-score.png) |

## Market news and events

- **Catch up before the open.** Start with **Overview → Market briefing** or open **News** for seven days of headlines. Filter by company, sector, publisher, sentiment or impact. **Announcements** collects official notices from NSE, BSE, RBI and SEBI. Open a headline to read the source.
- **Check the holding window.** **News → Upcoming events** shows 60 days of scheduled results discussions, board meetings and corporate action ex-dates. It highlights the next seven trading sessions. In **Shortlist**, you can optionally exclude results or all scheduled events during the planned hold. Exclusions require current calendar data.
- **Inspect a company’s News Score.** Select the news count beside a stock in **Screener**, then expand **News Score**. The score ranges from −100 to +100 and weights headline wording, source and age. It leaves trading scores and execution rules unchanged. **Insufficient evidence** means no headline supplied a clear direction.

<details>
<summary>Example: how a contract announcement contributed +7 to BEL’s News Score</summary>

The high-impact order started at 40 points. The aggregated source carried half weight, and the story was more than three days old: **40 × 0.5 × 0.35 = 7**. Only the strongest positive order story counted.

[![Expanded BEL News Score showing the contributing order, source, timestamp and recent headlines](docs/screenshots/news-score.png)](docs/screenshots/news-score.png)

</details>

**Review what was known at the time.** In **Trade journal**, select **Pre-open news** to see stories published and first observed before 09:15 IST on the trade date. Saved plans use their save time. **Backtest → Run comparison → Held-out news filter** compares each strategy with and without a rule that skips scores of −20 or lower. Missing scores stay eligible. Historical coverage begins when Swingdesk starts collecting news.

[News sources, refresh settings and scoring rules](docs/NEWS.md)

## From a fresh clone

For phone access, use the [server deployment](docs/DEPLOYMENT.md). It includes password protection, HTTPS, persistent storage, automatic restarts and encrypted backups. The local Mac version below is accessible only on that Mac.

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

**[Exit policies](docs/EXITS.md)**: compare six alternatives against the fixed 2R, seven-session baseline in **Backtest → Compare portfolios**. Choose a policy independently for a shortlist or a new automated paper portfolio.

1. **Settings**: optional starting capital, risk budget and maximum allocation. Both books use these settings independently. Capital is initially blank. The 0.5% risk and 25% allocation defaults are editable examples.
2. **Overview / Screener**: check the date, scan status and market breadth. Expand **Market condition → How it’s calculated** for the latest closing trend, India VIX, advances, participation and exposure guidance. Filter stocks by Nifty 50, 100, 200 or 500. Click any stock to inspect the daily chart, score calculation, trigger, risk, size, public ratios and headlines. Bookmark stocks to save them. A high score means several technical conditions matched; it does not estimate a win probability.
3. **Backtest → Compare portfolios**: choose two strategies, set cash and risk limits, then compare training and held-out returns with Nifty 50. Inspect the walk-forward choices, drawdowns and fills. **Market conditions at entry** compares each strategy with two simulated entry filters. **Export run** saves both periods as JSON. [Rules, costs and a reproducible example](docs/BACKTEST.md). **Original backtest** retains the earlier per-trade simulation. Paper mode is available in Log trade, Portfolio and Trade journal.
4. **Log trade**: manually enter a fill, total charges and optional alert levels. No connection to a broker. Enter opening holdings as buys before entering sales. Each buy is a lot. Sales reduce the oldest lots first and allocate buy charges proportionally. Enter same-day fills in order. To correct a fill, remove it from Trade journal and enter it again; dependent sales may need to be removed first.
5. **Alerts**: review the latest completed session’s high and low against open lots. The entry session is excluded. The list is replaced on the next session. These are in-app alerts only. Handle live stops and other order protection with your broker. Gaps and transaction costs can exceed model risk.
6. **Auto paper**: choose a strategy, universe and virtual cash limits, then select **Start simulation**. Each portfolio has its own plans, lots and ledger. Automation is off by default. Compare daily and monthly results, pause or resume, stop and retain results, export the ledger or delete a simulation. [Execution rules and examples](docs/AUTOMATED.md).
7. **Shortlist**: review up to five ranked candidates for the next session, adjust strategy and exposure limits, and bookmark stocks. Check **Plan & evidence** for entry limits, downside and comparable trades. Reopen a dated list to see later closing data and matching paper activity. [Selection and sizing rules](docs/SHORTLIST.md).
8. **[News](#market-news-and-events)**: check **Source status** for stale or unavailable feeds. Under **News sources & schedule**, choose individual feeds and switch between all seven checks, morning and evening, or manual updates.

## Data, automation and limits

- **Closing checks (IST)**: while the server is running, a 3:45 PM check counts available NSE daily bars. From 4 PM, checks run every 15 minutes until all 500 stocks and four indices have validated closing data or the 5 PM reconciliation begins. Provisional readings never generate scores or alerts. Automatic scans catch up on startup or wake. The scheduler uses the NSE trading holiday calendar when available; special weekend sessions and unusual hours are not scheduled.
- **5 PM reconciliation and Run scan**: the manual cutoff advances at 5 PM, preserving any earlier confirmed close. Swingdesk merges overlapping NSE security and index reports, preferring exchange prices and volume. Yahoo Finance supplies missing daily bars, normally using a one-month overlap. Initial setup, gaps, possible splits and weekend reconciliation can request up to two years of history. Price and volume revisions can change scores and simulations. Check corporate actions with the exchange or your broker.
- Publication requires a current Nifty 50 benchmark and at least 90% stock coverage. Stocks need 51 sessions for a score. A failed scan retains the last snapshot. Missing data is retried at 6 PM, 7 PM and 8 AM on trading days. **Settings → Data health** shows coverage, time, source counts, the next check, hosted daily backup status and manual refresh controls. **Repair history** targets failed downloads and gaps in the scoring window.
- On trading days, news refreshes at **07:30, 08:45, 09:10, 16:00, 17:30, 20:00 and 22:00 IST** by default. Ratio checks run at 07:30, 09:10 and 17:30. Research sends public company queries to third parties for watched, held, shortlisted and individually viewed stocks. Disable automatic scans to stop scheduled market, research and reference requests. Hosted backups have a separate schedule.
- On weekends, starting Saturday at 10 AM, Swingdesk reconciles history and checks all four official index lists. Updated membership data and available new or replacement logos are staged privately under `.data/reference/` for review. Review changes and migrate affected records before updating the active universe.
- The browser checks for changes every minute when idle, every three seconds during refreshes and immediately on return to a visible tab. Stock details load on demand. Both backtests run in the background; navigate within the app and return to see progress. The server reuses up to four runs and one set of portfolio signals in memory. Changes to the price snapshot, private inputs or strategy versions invalidate cached runs.
- If Yahoo lacks daily history for REITs, Swingdesk fills recent bars from NSE security-wise daily reports, starting with up to 63 consecutive sessions. Shorter histories limit the charts and historical simulations.
- `data/nifty500.csv` combines the NSE constituent lists for [Nifty 50](https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv), [100](https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv), [200](https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv) and [500](https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv), downloaded on 28 Dec 2026. The badge shows `IndexSize`, the smallest of these indices containing that symbol. Constituents are fixed to keep the journal consistent. Changing the list requires migrating any affected journal records. Company and group logos are cached locally from Groww, Dhan, Upstox and company websites. Initials appear if a logo cannot load.
- **Risk score** ranks the 14-session average true range divided by closing price across all scored Nifty 500 stocks at the latest completed close. The lowest volatility ranks 0 and the highest 100, with tied ranks averaged. Scores of 0–33 are low, 34–66 medium and 67–100 high relative to the group. At least two scored stocks are required. Index filters and watchlists do not change the rank. This measure does not estimate the probability of losing money or account for position size, liquidity or news. The setup score, trading levels and backtest rules are independent of this rank.
- **Screener → Sort → Broad score** compares an experimental eight-factor ranking with the original setup score. Open a stock to see its contributions and data coverage. Choose **Broad score** in a portfolio comparison for score bands, top-five results and weight sensitivity. [Method, data and evaluation](docs/SCORING.md). Setup score remains the default; volatility rank is independent.
- Sector changes are equal-weight averages within this list. Screener.in ratios are cached by day and refreshed after detected NSE results announcements. Opening a stock may request ratios and recent headlines. Neither changes Setup, Risk or Broad scores. Only separately supplied, verified dated filings can contribute to the broad score. Corporate actions, earnings dates, taxes and account reconciliation require manual review.
- Signals use simple averages for RSI and true range. The trigger is 0.1% above the latest high, risk is the larger of 1% of entry or 1.25 times the 14-session average true range, and the target is twice the risk above entry. Levels are illustrative, rounded to paise. Check tick sizes. Eligibility requires a score of 65 or more and price above the 50-day moving average.
- **Original backtest** starts after 50 bars of warm-up and uses only prior or current closing data for each signal. Entries must trigger the next session; gap fills use the opening price. An open at or above target cancels entry. Same-bar ambiguity is treated as a stop. A flat round-trip cost is subtracted from each percentage return. Trades can overlap across stocks. No capital constraints, dividend cash flows or taxes are modeled in this mode. Today’s constituents introduce survivorship bias. Journal win rate counts profitable sales, including partial exits, divided by all sales.
- Local data lives in `.data/desk.json` (settings, watchlist, journal), `.data/automated.json` (opt-in paper portfolios), `.data/shortlists.json` (saved research plans), `.data/news.json` (news, preferences and event calendar) and `.data/market.json` (price cache). Back up the hidden `.data` folder privately with the server stopped. Data is unencrypted. This is a single-user loopback app; do not expose port 8765 to a network.

## Development

| Directory | Contents |
| --- | --- |
| `backend/` | Python servers, market scans, journal and backups |
| `frontend/` | React application, static assets and npm dependencies |
| `data/` | Public stock universe. Private records stay in `.data/` at the repository root. |
| `tests/` | Application and deployment tests |
| `scripts/` | Deployment and release packaging |
| `deployment/` | Caddy reverse proxy configuration |
| `docs/` | Feature guides, screenshots, server setup and recovery instructions |

From the repository root, rebuild the frontend with `npm --prefix frontend run build` and start the local server with `python3 -m backend.server`. Restart the server after Python changes. For hosted authentication and backup tests, follow the [development checks](docs/DEPLOYMENT.md#maintenance). Run `python3 scripts/package_release.py` to create the deployment archive and checksum under `release/`.

Never commit `.data/`, `.env`, personal exports, passwords, recovery keys, backups or private server details. Review `git diff --cached --stat` before committing. The tracked CSV is the public stock list; third-party logos and market data remain subject to their own terms.
