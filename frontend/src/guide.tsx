import {Children, Fragment, isValidElement, useState, type ReactNode} from 'react'
import {BookOpenText} from 'lucide-react'

type Topic = {id:string; group:string; title:string; summary:string; content:ReactNode}

function P({children}:{children:ReactNode}){return <p>{children}</p>}
function rows(items:ReactNode):ReactNode[]{
  const children=isValidElement(items)&&items.type===Fragment
    ? (items.props as {children?:ReactNode}).children : items
  return Children.toArray(children)
}
function Bullets({items}:{items:ReactNode}){
  return <ul className="guide-list">{rows(items).map((item,i)=><li key={i}>{item}</li>)}</ul>
}
function Steps({items}:{items:ReactNode}){
  return <ol className="guide-steps">{rows(items).map((item,i)=><li key={i}>{item}</li>)}</ol>
}
function Note({title, warn=false, children}:{title?:string; warn?:boolean; children:ReactNode}){
  return <div className={'guide-note'+(warn?' warn':'')}>{title&&<b>{title}</b>}{children}</div>
}
function Table({head, rows}:{head:string[]; rows:ReactNode[][]}){
  return <div className="scroll guide-table-wrap"><table className="guide-table">
    <thead><tr>{head.map(h=><th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}</tbody>
  </table></div>
}

const topics: Topic[] = [
  {
    id:'start', group:'Getting started', title:'Quick start',
    summary:'Set up your workspace and follow the daily research routine.',
    content:<>
      <P>Swingdesk is a research dashboard for NSE swing trades. It ranks Nifty 500 stocks from completed daily candles, saves next-session plans, tracks manual fills and runs paper simulations. It does not connect to a broker, place orders or watch intraday prices.</P>
      <Steps items={<>
        <><b>Confirm the closing data.</b> Open <b>Overview</b> and check the close date and watch for a missing-data warning. The first scan can take several minutes. <b>Run scan</b> is in the page header.</>
        <><b>Set your planning limits.</b> Open <b>Settings</b> from the sidebar, avatar or <b>Auto-scan</b> card. Enter starting capital (optional), risk per trade and maximum allocation. Keep <b>Automatic scans</b> on while the server is running.</>
        <><b>Read the market and find setups.</b> Review <b>Overview</b> for market condition, the index chart, breadth, top setups, sectors and the market briefing. Use <b>Screener</b> and <b>Watchlist</b> to filter stocks.</>
        <><b>Plan the next session.</b> Open <b>Shortlist</b> after a confirmed close, choose the strategy and filters, then select <b>Apply &amp; save</b>. Review the trigger, maximum entry, stop, target and evidence before using any level.</>
        <><b>Record and review fills.</b> Use <b>Portfolio</b> and <b>Trade journal</b> with <b>Actual</b> for broker fills or <b>Paper</b> for manual practice. Enter opening buys before sales. Use <b>Alerts</b> after the next close.</>
        <><b>Test before changing rules.</b> Use <b>Auto paper</b> for forward virtual portfolios and <b>Backtest</b> for historical comparisons. Check <b>News</b> and <b>Upcoming events</b> for company disclosures and dates.</>
      </>}/>
      <Note title="Research only">Scores, plans and alerts are calculations from daily data, not investment advice or guaranteed outcomes. Place, protect and settle orders through your broker.</Note>
    </>
  },
  {
    id:'accounts', group:'Getting started', title:'Accounts, demo and local use',
    summary:'How private accounts, the public demo and the local Mac app differ.',
    content:<>
      <div className="guide-grid">
        <div className="guide-fact"><b>Hosted private account</b><p>Sign in with your username and password. Settings, watchlist, journal, automated portfolios, saved shortlists, news preferences, read state and caches belong to your account only. Other private accounts cannot view them.</p></div>
        <div className="guide-fact"><b>Local Mac app</b><p>The local server at <code>127.0.0.1:8765</code> has no login. It is intended for one person on that Mac and listens only on loopback. Do not expose it to a network.</p></div>
        <div className="guide-fact"><b>Public demo</b><p>Select <b>Try demo</b> on the hosted sign-in page. Every visit receives a fresh temporary workspace with example trades, a sample automated portfolio, saved research and public market and news data.</p></div>
        <div className="guide-fact"><b>Privacy boundary</b><p>A demo session can never select or reach a private workspace. Demo edits do not change another visit or a private account, and demo files are excluded from encrypted backups.</p></div>
      </div>
      <Bullets items={<>
        <><b>Demo expiry:</b> changes disappear when you sign out or after one hour. The demo is limited for shared hosting, so very large scans or rapid repeated runs may ask you to wait.</>
        <><b>Sessions:</b> hosted private sessions expire after 12 hours and a restart signs everyone out. If a session ends, reload and sign in again. Sessions use secure, HTTP-only cookies.</>
        <><b>Separate books:</b> the actual book and manual paper book are independent, as are automated paper portfolios. Nothing in a simulation writes to either manual book.</>
        <><b>Password changes:</b> passwords are held as Argon2 hashes and are never shown in the app. A server operator resets a forgotten private password; the account’s records stay in place.</>
      </>}/>
    </>
  },
  {
    id:'navigation', group:'Getting started', title:'Navigation and header',
    summary:'Where every page and control lives, including mobile navigation.',
    content:<>
      <P>The sidebar is grouped into <b>Workspace</b> and <b>Tools</b>. On a narrow screen the sidebar moves behind the menu button at the top left. The header stays visible across pages.</P>
      <Table head={['Page','What it is for']} rows={[
        [<b>Overview</b>,'Market condition, index chart, breadth, top setups, sectors and the latest market briefing.'],
        [<b>Shortlist</b>,'Up to five ranked next-session plans for the actual book, with saved history and review.'],
        [<b>Screener</b>,'All scored Nifty 500 stocks with filters, sorting, scores, levels and news filters.'],
        [<b>Watchlist</b>,'Bookmarked stocks using the same screener controls. Bookmark from any stock row or detail.'],
        [<b>Portfolio</b>,'Open positions and current value for the Actual or Paper book.'],
        [<b>Trade journal</b>,'All recorded fills, realized results, notes and per-trade news history.'],
        [<b>News</b>,'Seven days of grouped headlines, official announcements, source health, filters and upcoming events.'],
        [<b>Auto paper</b>,'Create and inspect automated virtual portfolios with their own plans, lots and ledgers.'],
        [<b>Backtest</b>,'Compare two strategies or run the original per-trade setup test.'],
        [<b>Alerts</b>,'Tracked upcoming events and unread official disclosures, plus latest-close stop, target and setup alerts.'],
      ]}/>
      <Bullets items={<>
        <><b>Search stocks:</b> select the search box or press <b>⌘K</b> (Ctrl+K on Windows/Linux), type a symbol or company name, and press Enter for the first match. Search is in the Nifty 500 universe.</>
        <><b>User guide:</b> the book icon in the header opens this guide. The alerts bell opens Alerts. The avatar or <b>Settings</b> opens the settings dialog. The sign-out icon ends a hosted session.</>
        <><b>Auto-scan card:</b> the lower sidebar shows whether automatic scans are on and the expected next scan time. Select it to change settings.</>
        <><b>Dialogs:</b> stock details, forms and confirmations open over the page. Select outside a dialog or press Escape to close it.</>
      </>}/>
      <Note>The browser checks for changes in the background—every minute when idle and every few seconds during a scan or research refresh. Both backtests keep running if you visit another page and come back.</Note>
    </>
  },
  {
    id:'overview', group:'Research & news', title:'Overview',
    summary:'The end-of-day dashboard: market regime, chart, breadth and leading setups.',
    content:<>
      <Bullets items={<>
        <><b>Market condition:</b> a closing classification of <b>Bullish</b>, <b>Sideways</b>, <b>Bearish</b> or <b>Insufficient data</b>, with Nifty 50 trend, India VIX, advancing share and share above 50-day average. Expand <b>How it’s calculated</b> for the votes, thresholds and coverage. See <b>Market condition</b> below for the rules.</>
        <><b>Index chart:</b> compare Nifty 50, NIFTY BANK, NIFTY IT and INDIA VIX. Choose 1W, 1M, 3M, 6M or 1Y and hover for the close and session values. Stock detail charts also switch between line and candlesticks.</>
        <><b>Market breadth:</b> the latest advancing share of scored Nifty 500 stocks, counting unchanged stocks as half, with advancing, unchanged and declining counts.</>
        <><b>Top setups:</b> up to five qualified stocks ordered by Setup score. Columns include close, daily change, a 20-session trend sparkline, setup type, score, risk score and illustrative entry, stop and target. Select a row for complete details, or use <b>View screener</b>.</>
        <><b>Sector performance:</b> equal-weight average daily change for each industry among scanned stocks. Select <b>Explore sectors</b> to open the screener.</>
        <><b>Market briefing:</b> recent non-routine stories from the news feed. Selecting a headline opens its original source and marks it read. <b>Explore news</b> opens the News page.</>
      </>}/>
      <Note>The dashboard always shows the latest confirmed data. A missing or stale close is called out rather than hidden; provisional exchange reports never generate scores or alerts.</Note>
    </>
  },
  {
    id:'screener', group:'Research & news', title:'Screener, Watchlist and stock details',
    summary:'Filter stocks, understand every column and inspect the evidence behind a score.',
    content:<>
      <P><b>Screener</b> lists scored stocks; <b>Watchlist</b> shows your bookmarked stocks with the same controls. Neither changes scores or plans: filters only change which rows you see.</P>
      <Bullets items={<>
        <><b>Filters:</b> universe (Nifty 50, 100, 200 or 500), sector, setup type, sort order, news/event filter, text search and <b>Qualified only</b>. Use <b>Show more</b> to extend a long list.</>
        <><b>Sort:</b> Setup score, experimental Broad score, lowest/highest risk, daily gain/loss or symbol. Broad score shows its data coverage underneath and ranks ties by relative strength and symbol.</>
        <><b>News filters:</b> Any news, Unread news, Official only, High impact, Positive, Negative, Last 24 hours, Last 3 days, Upcoming results, Exclude results or Exclude events. Exclusion views need current calendar coverage.</>
        <><b>Columns:</b> Close and daily change, 20-session trend, setup label, Setup score, Broad score and coverage, Risk score, and — for qualified stocks — next-session entry, stop and target.</>
        <><b>News badge:</b> select the newspaper badge below a stock (or inside Portfolio, Trade journal, Auto paper, Shortlist and alerts) to open that company’s seven-day news, score evidence and upcoming events.</>
        <><b>Watchlist:</b> select the bookmark icon on any row or stock detail. Tracked stocks are included in alerts and news research. A bookmarked stock without a current close appears as awaiting daily history.</>
      </>}/>
      <h3 className="guide-sub">Inside stock details</h3>
      <Bullets items={<>
        <><b>Price chart:</b> closing prices or candlesticks over five periods, with hover values for open, high, low and close.</>
        <><b>Risk score:</b> 14-session average true range as a percentage of close, ranked across scored stocks; higher means more volatile. It is not a probability of loss.</>
        <><b>Next session:</b> for a qualified setup, the default trigger, stop, target (2R) and planned size for the Actual or Paper book when capital is set. Fixed 2R and seven sessions are shown here; a chosen exit policy changes Shortlist and Auto paper, not these model levels.</>
        <><b>Score breakdown:</b> Setup score checks and points, 20/50-day averages, RSI(14), volume multiple and the eight-factor Broad score with coverage and contributions.</>
        <><b>Fundamentals and news:</b> public ratios such as P/E, ROCE, ROE and dividend yield from the company page on Screener.in, plus seven-day company news and events. Ratios are display-only, cached by day and refreshed around results; they are not historical scoring inputs.</>
      </>}/>
      <Note>Bookmarking a stock updates your watchlist; opening details may request public company ratios and news for that symbol. Neither action changes trading rules or positions.</Note>
    </>
  },
  {
    id:'shortlist', group:'Research & news', title:'Daily shortlist',
    summary:'How next-session candidates are selected, sized, saved and reviewed later.',
    content:<>
      <P>Open <b>Shortlist</b> after a confirmed NSE close. It creates research plans for the <b>actual book</b> only; manual paper and automated portfolios keep their own cash. No orders are sent.</P>
      <Steps items={<>
        <><b>Set the plan.</b> Choose a strategy, universe, maximum per sector (1–5), block correlation threshold (0.60–0.90 or Off), an optional <b>Exit policy</b>, and whether to exclude <b>Results</b> or <b>All scheduled events</b> during the planned hold. Use <b>Sizing settings</b> for capital, risk and allocation.</>
        <><b>Apply and save.</b> <b>Apply &amp; save</b> stores the configuration and current eligible plan. Before the next 09:15 IST open, confirmed scans and startup recovery save dated versions automatically. After the open, that session’s saved list is frozen.</>
        <><b>Read the candidates.</b> Up to five plans show trigger, maximum entry, stop, final target, net reward/risk, whole-share quantity, planned loss, target upside, exit policy and <b>Plan &amp; evidence</b>. Use <b>Stock details</b> and company news before acting.</>
        <><b>Review later.</b> Use the <b>Review</b> link or dated list to reopen an archived list after later closes. It shows what the trigger did, matching independent automated or manual paper trades and the saved plan; saved plans never change.</>
      </>}/>
      <h3 className="guide-sub">Which stocks can appear</h3>
      <Bullets items={<>
        <><b>Market exposure:</b> Bullish conditions use full risk and allocation limits; Sideways halves both; Bearish or Insufficient data blocks new plans. The card shows the condition and scaling percentage.</>
        <><b>Base checks:</b> current index member, close above the 50-day average, valid price history, volatility rank, at least ₹5 crore median daily turnover over 20 sessions, and at least 1.25 net reward per rupee of risk at the modeled trigger fill using a 100-share charge reference.</>
        <><b>Ranking score:</b> half the Setup or Broad score (up to 50); 10 plus the 20-session percentage-point lead over Nifty 50, clipped to 0–20; 10 minus one tenth of the volatility rank; 5 × log₁₀ of median turnover in ₹ crore, capped at 10; and 5 × net reward/risk, capped at 10. Ties break by NSE symbol.</>
        <><b>Portfolio filters:</b> open actual holdings are excluded. Held stocks and higher-ranked plans count toward each sector limit. Each candidate is compared with those stocks by Pearson correlation of 20-session daily returns; the plan is rejected at or above the chosen threshold. Missing or constant held-stock returns pause selection while the filter is enabled.</>
        <><b>Cash and sizing:</b> actual purchases and fees reduce capital; proceeds and realized results add to it. Each proposed purchase reserves cash including estimated fees before sizing the next. With no capital set, levels and evidence remain available but quantities and rupee loss are not calculated.</>
      </>}/>
      <Bullets items={<>
        <><b>Trigger and cap:</b> trigger is 0.1% above the signal high. <b>Max entry</b> is the highest fill preserving 1.5:1 gross reward/risk, rounded down to paise. An entry above the cap is skipped even if price later falls. Trigger is valid only on the next session.</>
        <><b>Risk and targets:</b> risk per share is the larger of 1% of trigger or 1.25 × 14-session average true range (1R). Stop is trigger minus 1R; first checkpoint is trigger plus 1R; final target is trigger plus 2R. The default exit is fixed 2R or session seven; selected policies can change exits and the historical sample.</>
        <><b>Estimated costs:</b> sizing and net reward/risk include delivery fees and 5 basis points of adverse slippage on entry and exit, with ₹0 brokerage. Target upside is from the modeled trigger fill before fees and is not an expected return.</>
      </>}/>
      <Note title="Plan &amp; evidence">The comparable sample follows the same stock and chart setup over up to 252 benchmark sessions after warm-up, using one position at a time and completed trades only. It does not recreate daily portfolio ranks, cash limits, market filters or every strategy condition. Fewer than 20 closed trades are flagged as insufficient evidence; selection bias remains.</Note>
    </>
  },
  {
    id:'news', group:'Research & news', title:'News and market briefing',
    summary:'Sources, filters, read state, refresh behaviour and what cached headlines can tell you.',
    content:<>
      <P><b>News</b> shows the last seven days of headlines after deduplication. Swingdesk retains metadata and links for up to 365 days or 30,000 records, whichever comes first. It stores publication time and first-observation time separately in IST.</P>
      <Bullets items={<>
        <><b>Views:</b> Top stories, All news, My holdings, Watchlist, Shortlist, Announcements (official NSE, BSE, RBI and SEBI feeds), Sectors, Global and Upcoming events. Filter further by headline/company search, sector, publisher, 24 hours/3 days/7 days, sentiment, impact and unread. <b>Mark filtered read</b> updates the visible set.</>
        <><b>Read state:</b> selecting a headline opens its source in a new tab and marks it read. Historical news views never change current read status.</>
        <><b>Sources:</b> NSE, BSE, RBI, SEBI, Economic Times, Business Standard, Moneycontrol and Google News. Google News receives public company names for watched, held, shortlisted and individually viewed stocks—never quantities, costs, notes or real account data. Up to 30 rotating company searches run per refresh.</>
        <><b>Source status:</b> shows each source’s last success and status. <b>Empty</b> means no matching recent stories; <b>Stale</b> means the newest item is over seven days old; <b>Unavailable</b> means the request failed; disabled sources keep earlier observations. Failed refreshes keep the previous archive.</>
        <><b>Schedule:</b> with Auto-scan on, checks run on trading days at 07:30, 08:45, 09:10, 16:00, 17:30, 20:00 and 22:00 IST. <b>Morning &amp; evening</b> uses 09:10 and 17:30; <b>Manual only</b> stops scheduled updates and on-open company lookups. <b>Refresh news</b> runs a check immediately.</>
        <><b>Attribution:</b> links are inferred from exchange names and headline mentions, so a company match can be missing or mistaken. Category, impact and sentiment are wording-based estimates. Always open the original disclosure or article.</>
      </>}/>
      <Note>News checks are independent of price scans. Source availability and provider terms apply; an old or missing story does not mean an event never happened.</Note>
    </>
  },
  {
    id:'events', group:'Research & news', title:'Upcoming events and exclusions',
    summary:'Board meetings, results dates and ex-dates for the next 60 days.',
    content:<>
      <P><b>News → Upcoming events</b> lists NSE corporate board meetings, corporate action ex-dates and scheduled results discussions from the next 60 days. Filter by search, sector and event type. Events in the next seven trading sessions are highlighted as the holding-window view.</P>
      <Bullets items={<>
        <><b>What a result date means:</b> a planned board discussion, not the publication time of results. Dates can change or be cancelled; notices are grouped and superseded dates removed. Always verify the latest exchange filing.</>
        <><b>Coverage warnings:</b> if NSE calendar data is stale or unavailable, cached dates remain with a warning. Dates beyond coverage and unannounced changes are unknown.</>
        <><b>Alerts:</b> the Alerts page shows events for week’s tracked holdings, watchlist and latest shortlist in the next seven sessions, along with recent official unread notices.</>
        <><b>News filters:</b> Screener and Watchlist can show Upcoming results, Exclude results or Exclude events for the next seven sessions. An exclusion filter with incomplete calendar coverage returns no matches, not all matches.</>
        <><b>Shortlist exclusion:</b> choose <b>Results</b> or <b>All scheduled events</b> under <b>Exclude during hold</b>. It checks the next seven sessions plus any extension allowed by the exit policy. If required calendar data is stale or unavailable, the opt-in screen returns no plans. It is off by default.</>
      </>}/>
      <Note>Calendar events never change positions, automated plans, saved shortlists, stops or manual stops by themselves. Exclusions are a planning choice applied when a new shortlist is built.</Note>
    </>
  },
  {
    id:'newsscore', group:'Research & news', title:'News Score and historical news',
    summary:'The independent −100 to +100 headline score and point-in-time news evidence.',
    content:<>
      <P><b>News Score</b> uses headline wording only. It is separate from Setup, Broad and Risk scores and is never used by qualification, alerts, trading levels, automated plans or orders.</P>
      <Table head={['Input','Scaling']} rows={[
        ['Impact','High starts at 40 points; Medium 20; Low 5.'],
        ['Source reliability','Official feed ×1.00; direct publisher ×0.75; aggregated report ×0.50.'],
        ['Age','Up to 24 hours ×1.00; over 24 hours through 72 hours ×0.65; over 72 hours through seven days ×0.35.'],
        ['Direction and summing','Negative wording flips the points negative. Keep the strongest contribution per category and direction, sum those and cap at −100 to +100.'],
        ['No contribution','Neutral, mixed, uncertain wording, multiple-company ambiguity and routine notices contribute zero. Missing means no directional evidence; zero can mean conflicting stories cancel out.'],
      ]}/>
      <Bullets items={<>
        <><b>Where to inspect:</b> expand <b>News Score</b> in company news, stock details or the Shortlist news panel. It shows the score, contributing stories, source, timestamp and reason. Source labels describe provenance, not accuracy.</>
        <><b>Point-in-time views:</b> <b>Pre-open news</b> uses 09:15 IST on the recorded date because daily candles and manual fills have no execution minute. <b>News at save</b> uses the exact shortlist save time for plans. In both views, publication and first-observation timestamps must both be strictly earlier than the cutoff. Opening history leaves current read status unchanged.</>
        <><b>Coverage:</b> the archive begins when Swingdesk starts collecting. Historical windows display the previous seven days and report the earliest retained observation. A story imported later cannot prove what was known earlier; unobserved companies and missing reports remain unknown.</>
        <><b>Held-out news filter:</b> in <b>Backtest → Compare portfolios → Run comparison</b>, each strategy is replayed independently with the same signals, costs, sizing and exits, skipping a candidate when the pre-open News Score is −20 or lower. Unknown scores remain eligible. This is an experimental comparison; earlier comparisons, walk-forward selections and automated portfolios do not use it.</>
      </>}/>
      <Note>Short samples, repeated stories and incomplete archives cannot establish a trading edge. Treat the score as inspectable headline evidence, not a prediction.</Note>
    </>
  },
  {
    id:'portfolio', group:'Trading & testing', title:'Portfolio and Trade journal',
    summary:'Keep broker fills and manual paper trades in two separate FIFO books.',
    content:<>
      <P><b>Portfolio</b> shows open positions and current value; <b>Trade journal</b> shows every recorded fill. The <b>Actual / Paper</b> switch in the page header selects which book you are viewing or logging into. Both are separate from automated simulations.</P>
      <h3 className="guide-sub">Logging a fill</h3>
      <Steps items={<>
        <><b>Choose Actual or Paper</b> first. Select <b>Log trade</b> in the header or inside a stock detail.</>
        <><b>Enter the fill:</b> stock, Buy or Sell, whole shares, fill price, trade date (up to today), total charges in rupees and optional journal notes. Buys accept optional stop and target alert levels; suggested model levels are shown when the stock qualifies.</>
        <><b>Save.</b> No order is sent. For a sale, Swingdesk shows currently held shares and reduces the earliest buys first (FIFO). Enter opening holdings as buys before any sale.</>
      </>}/>
      <Bullets items={<>
        <><b>Lots and charges:</b> each buy is a separate lot. A sale consumes the oldest lots of that symbol and allocates each buy’s charges proportionally. Enter same-day fills in their intended order. Each sale counts as one result after recorded fees, including partial exits.</>
        <><b>Correcting records:</b> open Trade journal and remove the fill with the trash button. A dependent sale may need to be removed first if removing a buy would leave insufficient shares. Removing a fill recalculates the ledger and cannot be undone in the app.</>
        <><b>Alert levels:</b> use the pencil icon on an open position to edit stop or target. Checked after close on daily highs and lows starting the session after purchase, never intraday. A blank field disables that alert.</>
        <><b>Pre-open news:</b> each fill in Trade journal has a <b>Pre-open news</b> button for headlines published and observed before that day’s open. Plans use <b>News at save</b> at their save time.</>
        <><b>Actual vs Paper:</b> both use your capital, risk and allocation planning settings, but each has independent positions, cash and results. Neither feeds the other.</>
      </>}/>
      <Table head={['Metric','Meaning']} rows={[
        ['Invested','Open lot cost including allocated buy charges.'],
        ['Available cash','Starting capital plus net realized results minus invested cost. Shows a dash without capital.'],
        ['Open P&L','Latest close minus entry cost for open shares, before hypothetical selling charges. New fills are marked after the next close.'],
        ['Realized P&L','Net rupees from sales after recorded buy and sell fees.'],
        ['Win rate','Profitable sales divided by all sales, including partial exits.'],
        ['Average win / loss','Mean net rupee result of profitable and losing sales.'],
        ['Profit factor','Total gains divided by absolute losses from sales.'],
        ['Mean P&L per sale','Realized P&L divided by number of sales.'],
        ['Max realized drawdown','Largest drop from a peak in cumulative realized P&L.'],
      ]}/>
      <Note>Fill prices, charges and quantities are yours to verify. Swingdesk cannot reconcile with a broker automatically. Export a paper ledger before deleting a simulation, and keep any JSON export private.</Note>
    </>
  },
  {
    id:'alerts', group:'Trading & testing', title:'Alerts',
    summary:'Latest-close stop and target alerts, qualifying setups, and tracked news disclosures.',
    content:<>
      <Bullets items={<>
        <><b>Stop and target alerts:</b> after a completed close, each open Actual and Paper lot with levels is checked against that session’s low and high. The entry session is excluded. If both levels were touched, the alert says <b>Both levels</b>. The alert text shows the day’s range; check your broker for the actual fill.</>
        <><b>Setup alerts:</b> every stock meeting the setup rules at the latest close is listed with score, setup, trigger and a Watchlist tag when bookmarked.</>
        <><b>Daily replacement:</b> price alerts belong to the latest close. New sessions replace the old set; read state is separate. Use <b>Mark all read</b> to clear unread highlights.</>
        <><b>Upcoming events and unread disclosures:</b> the top panel shows next-seven-session events and recent unread official NSE/BSE/RBI/SEBI notices for holdings, watchlist and the latest shortlist. Select a story to open its source and mark it read.</>
        <><b>Levels are alerts only:</b> Swingdesk does not send push messages, emails, broker orders or intraday stop orders. Use your broker’s order protection separately.</>
      </>}/>
      <Note>Daily candles cannot prove whether a stop or target traded first. A gap through a level can fill far from it, and actual costs can exceed the planning amounts.</Note>
    </>
  },
  {
    id:'auto', group:'Trading & testing', title:'Auto paper',
    summary:'Run fixed-rule virtual portfolios forward from completed closes.',
    content:<>
      <P><b>Auto paper</b> starts off. Select <b>New portfolio</b>, choose a strategy, universe and virtual limits, then <b>Start simulation</b>. Each portfolio has its own cash, plans, lots, ledger and optional exit policy. It never writes to the actual or manual paper book.</P>
      <Table head={['Field','What it controls']} rows={[
        ['Strategy','One of the built-in setup rules in Backtest (Setup score is default). Post-earnings is available only when verified dated releases exist.'],
        ['Universe','Nifty 50, 100, 200 or 500 current members. Entries also need a close above the 50-day average and sufficient history coverage.'],
        ['Starting cash / Risk per trade / Max per stock','Virtual capital, percentage risked to the stop per position, and allocation ceiling per stock.'],
        ['Max holdings / Max sessions','Maximum simultaneous positions and holding limit, counting the entry session as day one.'],
        ['Slippage / Brokerage','Adverse basis points per side and flat rupees per order used in modeled fills and estimated charges.'],
        ['Exit policy','Fixed 2R is default; choose another policy when starting the portfolio. Settings and rule version are then fixed.'],
      ]}/>
      <Bullets items={<>
        <><b>Plans and fills:</b> a plan is saved only from a completed close before the next 09:15 IST open and expires after that next session. A high reaching the trigger fills at the higher of open or trigger plus slippage. An open at or above target, an unaffordable share or an untouched trigger expires the plan. Ambiguous bars with a possible stop-first sequence skip entry and are flagged.</>
        <><b>Open positions:</b> gaps through a stop or target exit at the open. Otherwise touched stops take priority over targets when order is unknown; otherwise time exits use the closing price. Multiple exits and partial-profit policies are recorded as separate fills with separate costs. Daily bars cannot establish actual execution order or liquidity.</>
        <><b>What updates portfolios:</b> leave the server running with Auto-scan on, or run a manual closing scan. Each eligible published close is final for that date; later restarts or revised scans do not repeat or rewrite its fills. Pausing and pausing during a session follows the rules in the plan and event log. Stopping freezes open lots at last recorded marks without a simulated sale.</>
        <><b>Missing data:</b> a missing entry bar expires the plan; a missing held mark retains the last mark and blocks new plans while stale. Missed sessions and suspicious price jumps are recorded, never fabricated. Pause/resume or gaps do not backfill missed sessions.</>
      </>}/>
      <h3 className="guide-sub">Reviewing a portfolio</h3>
      <Bullets items={<>
        <><b>Portfolio comparison:</b> select Daily or Monthly and a period. Columns show status now (Running, Paused, Stopped or Version locked), closing equity, period P&amp;L, period return and return since start. Select a portfolio name to inspect it.</>
        <><b>Detail:</b> shows fixed settings, exit policy, active plans with trigger/stop/target/reserved cash, open lots with age and marks, balances and the latest 50 activity events with timestamps in IST, reasons, fees, realized P&amp;L and level changes. <b>Ambiguous</b> tags flag uncertain bars.</>
        <><b>Actions:</b> <b>Export ledger</b> downloads the full JSON history, including plans and bars used; protect it as private data. <b>Pause/Resume</b> suspends or restores activity; <b>Stop</b> permanently ends the simulation and keeps results; <b>Delete</b> removes the portfolio and ledger after confirmation. A stopped portfolio is not a simulated sale.</>
        <><b>Version locked:</b> if strategy or rule versions change, an existing portfolio is left for inspection and no longer advances. Start a new portfolio to test the new version.</>
      </>}/>
    </>
  },
  {
    id:'backtest', group:'Trading & testing', title:'Backtest and portfolio comparison',
    summary:'Compare two long-only rules historically or test the original setup rules trade by trade.',
    content:<>
      <P>Both backtests run in memory on completed daily bars. They never read journal balances, place orders or alter scanner data or portfolios. Runs continue in the background and completed results are reused while inputs, versions and settings are unchanged.</P>
      <h3 className="guide-sub">Compare portfolios</h3>
      <Steps items={<>
        <><b>Choose A and B.</b> Pick two different strategies and a universe. Enter starting cash, risk per trade, maximum per stock, max holdings and expand <b>Dates, holding period &amp; costs</b> for first/last dates, max sessions, training share, slippage and brokerage.</>
        <><b>Configure exits.</b> Open <b>Compare six exit policies on held-out dates</b> to change parameters. The comparison also runs fixed 2R as its reference.</>
        <><b>Run comparison.</b> Training uses the earlier sessions; the held-out test starts with fresh cash. A third walk-forward account switches between A and B at three test windows using only results through the prior close. Nifty 50 is shown from the prior close on the same dates.</>
        <><b>Review the report.</b> Switch between <b>Training</b> and <b>Held-out test</b>. Read performance against Nifty 50, maximum drawdown, trade counts, win rate, profit factor, average win/loss and expectancy. Inspect equity curves, data coverage, market conditions at entry, score-study sections if Broad was chosen, walk-forward selections, and simulated fills with charges. <b>Export run</b> saves settings, data fingerprint, daily values and trades as JSON.</>
      </>}/>
      <Table head={['Strategy','Signal at the close']} rows={[
        ['Setup score','Qualified scanner setup: score at least 65 and close above the 50-day average.'],
        ['Broad score','Experimental eight-factor score of at least 65; runs extra ranking and score-band studies.'],
        ['Breakout','Close exceeds the previous 20-session high and volume is at least 1.2× average.'],
        ['Pullback','Close rose, is within 1.5% of the 20-day average, and the 20-day average is above the 50-day.'],
        ['Momentum','20-session gain at least 5% and RSI(14) from 50 to 75 inclusive.'],
        ['52-week high','Close exceeds all previous 252 session highs.'],
        ['Volatility contraction','Previous five-session range below 60% of the 20-session range, then a break above the five-session high.'],
        ['Relative strength','Positive 20-session return and at least 5 percentage points of Nifty 50 outperformance.'],
        ['Post-earnings','First full session after a verified dated release: gain at least 3% and volume at least 1.5× average. Requires private timestamps.'],
      ]}/>
      <Bullets items={<>
        <><b>Common rules:</b> all entries need a close above the 50-day average and sufficient warm-up; rank by relative strength unless Broad is chosen, then symbol. Markov/portfolio cash and slots are reserved before the next bar. Entries trigger next session only, whole shares only, no leverage or shorting, one lot per symbol. Stops take priority on ambiguous bars, gaps fill at open and period-end open positions are sold at the close when available.</>
        <><b>Costs:</b> estimated equity exchange and SEBI fees plus 18% GST and configured brokerage, delivery STT and buy stamp duty, with same-session rates where applicable, plus configured slippage per side. Dividends, DP charges, income tax, market impact and historical rate changes are excluded.</>
        <><b>Optional market filters:</b> <b>Market conditions at entry</b> groups trades by the prior close’s reading and runs two extra accounts: <b>Scale by condition</b> (full risk/allocation when Bullish, half when Sideways, none when Bearish) and <b>Bullish only</b>. Both skip new entries when conditions are unknown, keep existing exits, and use independent cash. The unfiltered walk-forward selections do not change.</>
      </>}/>
      <h3 className="guide-sub">Original backtest</h3>
      <P>The <b>Original backtest</b> tests the scanner setup on one universe or stock, minimum score (65–100), max sessions (1–30) and a flat round-trip cost percentage. It starts after 50 bars, enters next session at the higher of open or trigger, skips entries opening at or above target, uses stop-first on ambiguous bars and excludes trades still open at the end. Trades can overlap across stocks and there are no portfolio cash, dividend or tax rules. Win rate, mean return per trade and profit factor are per-trade statistics.</P>
      <Note title="Interpretation">Current constituents, already explored dates, missing corporate-action adjustments and short samples create bias. A higher backtest return is not evidence of future profit. Freeze rules before testing fresh data and inspect omitted trades, coverage and drawdown.</Note>
    </>
  },
  {
    id:'exits', group:'Trading & testing', title:'Exit policies',
    summary:'The default fixed 2R rule and six optional alternatives for Shortlist, Auto paper and comparisons.',
    content:<>
      <P>All policies start with the signal’s trigger, stop and final target. <b>1R</b> is the distance from trigger to stop; the final target is <b>2R</b>. Slippage, gaps and fees change what an actual fill earns. <b>Fixed 2R</b> is always the default and is the fixed reference in comparisons. A chosen policy is opt-in for a saved Shortlist or a new automated portfolio; it never changes existing portfolios, manual fills or broker stops.</P>
      <Table head={['Policy','Default parameter','How it exits']} rows={[
        ['Fixed 2R','7 sessions','Sell at the initial stop, the 2R target, or the last session’s close. Entry session counts as day one.'],
        ['Trailing stop','3%','After each close, raise the stop to 3% below that close if higher. Stops never fall.'],
        ['Partial profit','50% of shares at 1R','Sell half once at the 1R checkpoint, rounded down. Skip if shares round to zero or entry fills at/above checkpoint. Remainder keeps original stop, target and time limit.'],
        ['Breakeven','1R gain','After a close at least one fill-to-stop distance above the fill, raise stop to the buy price. Fees and gaps can still leave a loss.'],
        ['ATR trail','2 × ATR14','Use the 14-session mean true range at the signal close as a fixed distance; after each close raise stop to close minus distance × multiplier if higher.'],
        ['Extend winners','5 extra sessions','At the normal timeout, grant one extension if the close is at least 1R above the fill. Original stop and 2R target remain.'],
        ['Weak momentum','2 lower closes','Count consecutive closes lower than the fill price (starting from the fill); a flat or higher close resets. Once triggered, sell at the next observed open.'],
      ]}/>
      <Bullets items={<>
        <><b>Daily sequence:</b> stop changes based on a close apply from the following session. For existing lots the open happens first; a gap beyond a level exits the entire lot at open. A same-day partial and final sale can create separate fills; when order is unknown, stop takes precedence.</>
        <><b>Costs and partials:</b> each sale has its own adverse slippage and estimated charges; buy brokerage is charged once. Same-session shares use same-day taxes and the remainder delivery charges. A partial realizes its result immediately but the lot counts as closed only when the remaining shares finish.</>
      </>}/>
      <h3 className="guide-sub">Exit policy study</h3>
      <Bullets items={<>
        <><b>Where:</b> <b>Backtest → Compare portfolios → Compare six exit policies on held-out dates</b> changes the defaults. Under <b>Held-out test → Exit policies</b>, select a strategy and policy to compare net return versus fixed, drawdown, closed trades, net per trade, average win/loss, average sessions and average exposure, then expand fills and level changes.</>
        <><b>Comparison rules:</b> all variants receive the same unfiltered ranked signals, fresh cash at the chronological test split, identical sizing, brokerage and slippage. Independent slots and cash mean an earlier exit can allow a later entry. Unsold shares are marked at the final close. Net expectancy and holding time use fully closed lots; a partial is realized P&amp;L but not a completed trade.</>
        <><b>Time limit:</b> the reference account always uses seven sessions. If <b>Max sessions</b> changes, a second fixed account shows that timeout and every alternative uses the changed limit before extensions. Expectancy, exposure and return can differ from the main strategy comparison because of marking versus forced liquidation. Changing parameters after seeing results can overfit.</>
      </>}/>
      <Note>The Shortlist comparable history applies the selected policy to 100 shares and stores it with the plan. Shortlist levels assume a trigger fill with slippage; original ranking and sizing keep their own assumptions. Recheck any level after a gap.</Note>
    </>
  },
  {
    id:'condition', group:'Rules & settings', title:'Market condition',
    summary:'The prior-close regime used for guidance, shortlist scaling and historical filters.',
    content:<>
      <P>The condition card classifies the latest close from four binary indicators. Each contributes +1, −1 or 0; other readings count as 0. A total of <b>+2 or more is Bullish</b>, <b>−2 or less is Bearish</b>, and <b>−1 to +1 is Sideways</b>. Low coverage or missing current inputs produce <b>Insufficient data</b>.</P>
      <Table head={['Indicator','+1','−1']} rows={[
        ['Nifty 50 trend','Close > SMA20 and SMA20 > SMA50','Close < SMA20 and SMA20 < SMA50'],
        ['India VIX','15 or lower','20 or higher'],
        ['Advancing share','60% or more','40% or less'],
        ['Above own SMA50','60% or more of stocks','40% or less'],
      ]}/>
      <Bullets items={<>
        <><b>Inputs:</b> advancing share counts unchanged stocks as half. Breadth and participation use the same Nifty 500 stocks with 50 consecutive valid sessions, even when viewing a smaller index. At least 450 stocks must qualify. SMA20 and SMA50 include the signal close.</>
        <><b>Insufficient data:</b> shown rather than substituting old values for low coverage, missing Nifty history, missing same-day VIX, stale dashboard close or an invalid dated membership list. The expanded card reports the specific problems.</>
        <><b>How it is used:</b> Overview gives guidance only and never changes your settings or positions. Shortlist uses full risk/allocation in Bullish, half in Sideways and no new plans in Bearish or unknown conditions. Backtest market filters apply the prior session’s reading to next-session entries.</>
      </>}/>
      <Note>Current index membership can bias historical breadth. The detector is a transparent risk regime, not a forecast of direction or volatility.</Note>
    </>
  },
  {
    id:'scores', group:'Rules & settings', title:'Setup, Broad and Risk scores',
    summary:'Three different 0–100 measures: setup quality, experimental ranking and relative volatility.',
    content:<>
      <h3 className="guide-sub">Setup score</h3>
      <P>The default scanner score totals 100 points from eight closing checks. A setup is qualified when the score is at least 65, the close is above its 50-day average and the risk distance is smaller than entry. A higher score is not a win probability.</P>
      <Table head={['Check','Points']} rows={[
        ['Close above 20-day average',15],['20-day average above 50-day average',15],
        ['Outperformed Nifty 50 over 20 sessions',15],['RSI(14) between 50 and 75',10],
        ['Volume at least 1.2× prior 20-session average',15],['Close within 3% of prior 20-session high or above',15],
        ['Close above previous close',5],['Nifty 50 above its 20-day average',10],
      ]}/>
      <P>Setup labels are descriptive: Breakout above the prior 20-session high; Pullback within 1.5% of SMA20 with SMA20 above SMA50; Near breakout within 3% of the prior high; Momentum above SMA20; otherwise Weak trend.</P>
      <h3 className="guide-sub">Broad score · experimental</h3>
      <P>Broad score is an alternative eight-factor ranking from 0 to 100. Setup score remains the default for qualification, alerts, levels and sizing; Broad changes ordering and enables extra studies in Backtest. Missing inputs receive half that factor’s points and coverage reports the supported weight. Values outside a range clip to its endpoints.</P>
      <Table head={['Factor','Points','Input']} rows={[
        ['Price momentum','20','20-session close return, −10% to +10%, linearly.'],
        ['Relative strength','15','20-session return minus Nifty 50, −10 to +10 percentage points.'],
        ['Volume and accumulation','15','Today’s volume ÷ prior 20-session average (0–2×) and share of 20-session volume on rising closes (0–100%, flat at half).'],
        ['Fundamentals','15','Latest dated filing: TTM ROE 0–25% and latest quarter YoY sales growth −10% to +30%. Missing/undated public ratios get half points and no coverage.'],
        ['Sector strength','10','Equal-weight 20-session industry return (at least three usable names) minus Nifty 50, −10 to +10 pp.'],
        ['Breakout quality','10','Close versus prior 20-session high (−5% to +1%), and close position within today’s high–low range.'],
        ['Market conditions','10','Prior close: Bearish 0, Sideways 5, Bullish 10.'],
        ['Liquidity','5','Mean 20-session rupee turnover; ₹1 crore = 0, ₹10 crore = half, ₹100 crore or more = full points.'],
      ]}/>
      <P>Only operator-supplied, timestamped private filings can change fundamental inputs; public display ratios are not historical evidence. In Backtest the extra studies compare top-five rankings and score bands (below 50, 50–65, 65–80, 80–100) and weight sensitivity. Results can vary by period and regime; review fresh data before changing defaults.</P>
      <h3 className="guide-sub">Risk score</h3>
      <P>Risk score ranks 14-session average true range divided by closing price across all scored Nifty 500 stocks. Low is 0–33, Medium 34–66, High 67–100; ties share the midpoint rank. It needs at least two scored stocks. Index filters and watchlists do not change the rank. It measures relative volatility, not the probability or size of a loss.</P>
    </>
  },
  {
    id:'signals', group:'Rules & settings', title:'Entry, stop, target and sizing',
    summary:'How the scanner turns a closing candle into next-session planning levels.',
    content:<>
      <Bullets items={<>
        <><b>Trigger:</b> 0.1% above the signal session’s high. Only the next trading session is eligible; an untouched trigger expires.</>
        <><b>Risk unit (1R):</b> larger of 1% of trigger or 1.25 × 14-session average true range. Stop = trigger − 1R. First checkpoint = trigger + 1R. Final target = trigger + 2R. Levels are rounded to paise.</>
        <><b>Eligibility:</b> Setup score at least 65, close above SMA50, positive stop distance, and valid current Nifty 500 closing data. A stock needs 51 consecutive valid sessions for a scanner score.</>
        <><b>Carry-over sizing:</b> the lowest of capital × risk% ÷ per-share stop risk, capital × allocation% ÷ entry, and available cash ÷ entry, rounded down to whole shares. Actual and manual paper use separate available cash and holdings. Settings defaults are examples, not recommendations.</>
        <><b>Shortlist sizing differs:</b> it caps entry at 1.5:1 gross reward/risk, includes estimated delivery fees and applies market scaling, sector limits, correlation and actual cash reservations. <b>Auto paper</b> sizes each portfolio from its own virtual cash and slots.</>
        <><b>Gaps and costs:</b> entries fill at the higher of open and trigger when triggered, plus slippage. A gap through a level exits at the open. Ambiguous bars use conservative assumptions. Check tick sizes, spreads and actual charges with your broker; losses can exceed planned risk.</>
      </>}/>
      <Note>Stock detail shows the baseline 2R, seven-session levels. Choosing a different Exit policy affects Shortlist evidence and new Auto paper portfolios; it does not rewrite these model levels or manual stop/target fields.</Note>
    </>
  },
  {
    id:'settings', group:'Rules & settings', title:'Settings, data health and backups',
    summary:'Planning limits, automatic scans, diagnostic controls and what is saved.',
    content:<>
      <h3 className="guide-sub">Settings dialog</h3>
      <Bullets items={<>
        <><b>Starting trading capital:</b> optional rupees used for cash availability, sizing and value metrics. Leave blank to research scores and plans without quantities.</>
        <><b>Risk per trade:</b> percent of capital planned at the stop for one position. <b>Max per trade:</b> allocation ceiling as a percent of capital. Both are planning limits; gaps and costs can exceed them.</>
        <><b>Automatic scans:</b> on by default. Turning it off stops scheduled market, research, reference and news requests. Manual closing scans and manual refreshes still work; closures still advance active automated portfolios when triggered by a manual scan. The Auto-scan card in the sidebar shows the state.</>
        <><b>News sources &amp; schedule:</b> choose all daily windows, morning and evening, or manual only, and enable/disable individual feeds. See News for details. Save settings explicitly.</>
      </>}/>
      <h3 className="guide-sub">Data health</h3>
      <P>Data health in Settings shows status (<b>Current</b>, <b>Checking</b> or <b>Degraded</b>), confirmed close date, stocks scored, dated fundamentals, last scan time and duration, exchange bar coverage, next check, hosted daily backup status and recent news/ratio/reference results.</P>
      <Bullets items={<>
        <><b>Provisional notice:</b> a 3:45 PM exchange check lists available bars but never updates scores or alerts. Provisional data waits for confirmation.</>
        <><b>Manual buttons:</b> <b>Scan close</b> requests a closing check now; <b>Repair history</b> targets failed or incomplete downloads; <b>News</b>, <b>Fundamentals</b> and <b>Index lists</b> run research refreshes. Buttons are disabled while a refresh is in progress.</>
        <><b>Warnings:</b> missing or unverified symbols, failed history requests, stale/unavailable news or calendar, or index membership changes are listed. A failed scan preserves the previous valid snapshot.</>
      </>}/>
      <h3 className="guide-sub">Local and hosted storage</h3>
      <Bullets items={<>
        <><b>Local Mac:</b> files live under <code>.data/</code>: <code>desk.json</code> (settings, watchlist, journal), <code>automated.json</code> (paper portfolios), <code>shortlists.json</code>, <code>news.json</code>, <code>market.json</code> (prices and holidays are separate). Data is unencrypted. Stop the server and back up the folder privately; never expose port 8765.</>
        <><b>Hosted accounts:</b> each private account has its own isolated data. Automatic encrypted backups run daily at 8 PM IST, keep the 30 latest daily archives, verify each archive and catch up after downtime. Archive contents include private journals, automated portfolios, shortlists, news, market cache and holidays; demo visits, account passwords, recovery keys and certificates are excluded.</>
        <><b>Backup status:</b> a failure appears in logs and as a warning banner in the dashboard. Only a server operator can restore an archive or reset a password; there is no restore button in the app.</>
        <><b>Exports:</b> exported ledgers and backtest runs are plain JSON and can contain private data. Store them securely.</>
      </>}/>
    </>
  },
  {
    id:'data', group:'Rules & settings', title:'Market data, scheduling and reliability',
    summary:'Where prices come from, when scans run and what happens when data is missing.',
    content:<>
      <Bullets items={<>
        <><b>Sources:</b> NSE closing reports for indices and stocks, Yahoo Finance daily history for gaps or initial history, NSE trading holidays, Screener.in public company ratios, NSE corporate calendar and public news feeds. Logos are cached from public company sites; initials appear if a logo fails.</>
        <><b>Universe:</b> Nifty 500 constituents come from saved NSE index lists (snapshot 28 Dec 2026). Badges show the smallest maintained index (Nifty 50, 100, 200 or 500). Constituents are fixed for consistency; index-list checks stage changes for the operator and do not silently rewrite the universe.</>
        <><b>Closing schedule (IST):</b> while the server runs and Auto-scan is on, a 3:45 PM probe counts exchange bars; from 4 PM checks run every 15 minutes until a complete close is validated, or the 5 PM reconciliation runs. Manual <b>Run scan</b> advances the cutoff at 5 PM while preserving an earlier confirmed close. Missing data retries at 6 PM, 7 PM and 8 AM on trading days. Weekends reconcile history and check official lists from Saturday 10 AM.</>
        <><b>Publication rules:</b> a new close needs the current Nifty 50 benchmark, at least 90% of Nifty 500 stocks and a recent exchange-confirmed Nifty close. Stocks need 51 valid sessions for a setup score; market breadth needs 50 sessions and at least 450 stocks. Failures keep the previous snapshot and appear in Data health.</>
        <><b>History:</b> initial scans, gaps, possible splits and weekend reconciliation can request up to two years of daily history. Large moves (30% or more versus the prior close) reset consecutive history and are flagged as possible corporate actions. REITs may supplement missing bars from NSE reports for up to 63 sessions. Review actual splits and demergers separately.</>
        <><b>Research schedule:</b> with Auto-scan on, news checks run at 07:30, 08:45, 09:10, 16:00, 17:30, 20:00 and 22:00 IST. Public ratio refreshes run at 07:30, 09:10 and 17:30. Opening a stock can request its public ratios and recent headlines. Weekend reference checks inspect official index lists and available logos for operator review.</>
        <><b>Reliability limits:</b> providers can revise bars or be unavailable; daily candles cannot reveal intraday order, depth, partial fills or circuit-limit execution. Yahoo or exchange gaps can leave marks stale. Reverse splits, demergers, taxes, dividends and DP charges need separate review.</>
      </>}/>
      <Note>Only completed daily candles are used for signals, alerts, plans and simulations. There is no intraday feed or monitoring. Historical runs use current or operator-supplied dated inputs; survivorship bias remains unless verified point-in-time membership and earnings data are provided.</Note>
    </>
  },
  {
    id:'safety', group:'Rules & settings', title:'Limits, privacy and troubleshooting',
    summary:'What Swingdesk does not do, how to protect records and fixes for common states.',
    content:<>
      <Bullets items={<>
        <><b>No brokerage link:</b> Swingdesk never places, modifies or cancels orders. All fills are entered manually or simulated. Alerts and plans are research outputs, not broker instructions.</>
        <><b>No predictions:</b> scores rank conditions; a score of 80 does not mean an 80% chance of profit. Backtests use current constituents, short samples and modeled costs. Past results do not guarantee future outcomes.</>
        <><b>Costs and gaps:</b> models use estimated exchange fees, taxes and configurable slippage/brokerage, without dividends, DP charges, income tax or market impact. Gap opens and real spreads can make losses larger than the planned 1R or risk budget.</>
        <><b>Privacy:</b> private accounts are separated. Demo visits are temporary and excluded from backups. Never share passwords, recovery keys, exported JSON ledgers or private backups. Hosted pages use HTTPS; local mode is unencrypted and loopback-only.</>
      </>}/>
      <h3 className="guide-sub">Common questions</h3>
      <Table head={['Symptom','What to check']} rows={[
        ['Stocks show no score or “Awaiting daily history”','A current confirmed close and at least 51 valid sessions are needed. Check Data health, failed symbols and Run scan. Provisional or stale closes do not score.'],
        ['No shortlist candidates','Read the explanation on the page: Bearish/unknown condition, no qualified setups, sector or correlation limits, cash exhausted, excluded events or stale calendar/close.'],
        ['Shortlist cannot be changed after the open','That session uses the plan saved before 09:15 IST. Settings can be saved for the next eligible close; wait for the next confirmed close to create a new list.'],
        ['Auto paper did not buy','Plans expire after the next session; gaps, untriggered highs, unaffordable shares and ambiguous bars skip entries. Check Auto-scan, portfolio status, stale marks and the Activity log.'],
        ['Stop or target alert missing','Alerts are checked on completed daily candles starting the session after purchase, using the stop/target saved on the lot. Volatile days can touch both; use Edit levels to correct.'],
        ['“Version locked” on a portfolio','Strategy rules or the app changed. The old portfolio is retained for inspection and export; start a new portfolio to use the current rules.'],
        ['News or events look old','Open Source status and refresh. Empty, stale and unavailable are different states. Stale event data disables event exclusions until refreshed.'],
        ['Backup warning in the dashboard','Automatic hosted backup failed. The operator should check logs and storage; existing archives remain until the issue is fixed.'],
        ['Session ended or password forgotten','Reload and sign in. Password reset is done by the server operator and keeps the workspace and recovery key. Demo changes cannot be recovered after expiry.'],
      ]}/>
      <Note>Swingdesk is a single-process research application with no automated trade execution, no intraday monitoring and no web registration. Do not rely on it for order protection.</Note>
    </>
  },
  {
    id:'glossary', group:'Rules & settings', title:'Glossary',
    summary:'Short definitions for the abbreviations used across the app.',
    content:
      <Table head={['Term','Meaning']} rows={[
        ['ATR','Average True Range. Volatility of daily high–low movement; 14 sessions is used here.'],
        ['Basis point (bp)','One hundredth of a percentage point. 5 bps = 0.05%.'],
        ['R / 1R / 2R','R is the initial trigger-to-stop distance. 1R is the first checkpoint; 2R is the default final target.'],
        ['Trigger','0.1% above the signal day’s high; the next-session level that must be reached for a modeled entry.'],
        ['Max entry','Shortlist cap where modeled gross reward/risk falls to 1.5:1; a gap or slippage above it skips entry.'],
        ['SMA20 / SMA50','Simple moving average of the last 20 or 50 closing prices.'],
        ['RSI(14)','Relative Strength Index over 14 close-to-close changes.'],
        ['VIX','India VIX, the exchange volatility index; a same-day close is required for condition votes.'],
        ['Gap','An open beyond the prior close or a stop/target level. Modeled exits use the opening price.'],
        ['Ambiguous bar','Daily high and low touch levels in an order that cannot be determined; Swingdesk uses the conservative assumption and flags it.'],
        ['Slippage','Adverse price adjustment applied to modeled buys and sales, expressed in basis points per side.'],
        ['Drawdown','Worst percentage or rupee decline from a previous peak in equity or realized results.'],
        ['Expectancy','Mean net profit or loss per closed simulated trade in rupees.'],
        ['Profit factor','Total gains divided by absolute losses; undefined when there are no losses.'],
        ['Walk-forward','A test account that switches between strategies at scheduled windows using only prior returns.'],
        ['Held-out test','Later chronological period with fresh cash, used after training; not guaranteed unseen if rules were tuned on it.'],
        ['Survivorship bias','Historical results look better when today’s index members are assumed to have been members in the past.'],
        ['Stale mark','Missing current price carried forward from the last known close; no new plans while held marks are stale.'],
        ['Point-in-time','News evidence whose publication and first observation both precede the decision cutoff.'],
      ]}/>
  },
]

const groups = Array.from(new Set(topics.map(t=>t.group)))

function Guide(){
  const [active,setActive]=useState(topics[0].id)
  function jump(id:string){
    setActive(id)
    document.getElementById('guide-'+id)?.scrollIntoView({block:'start'})
  }
  return <div className="guide-layout">
    <div className="guide-index card">
      <div className="guide-index-head"><BookOpenText size={17}/><b>Contents</b></div>
      {groups.map(group=><div className="guide-group" key={group}>
        <span>{group}</span>
        {topics.filter(t=>t.group===group).map(t=><button key={t.id} className={'guide-link'+(active===t.id?' active':'')}
          aria-current={active===t.id?'location':undefined} onClick={()=>jump(t.id)}>{t.title}</button>)}
      </div>)}
    </div>
    <div className="guide-body">
      <div className="guide-intro card">
        <div className="guide-intro-icon"><BookOpenText size={25}/></div>
        <div>
          <h1>Swingdesk user guide</h1>
          <p>This guide covers every workspace page, the planning and scoring rules, news and events, automated paper portfolios, backtests and account safety. Start with <b>Quick start</b> for the daily routine, or jump directly to a topic.</p>
          <div className="guide-pills"><span>Daily NSE closes</span><span>Research only</span><span>No broker orders</span><span>Paper simulation</span></div>
        </div>
      </div>
      <label className="guide-jump">Jump to section
        <select value={active} onChange={e=>jump(e.target.value)}>
          {groups.map(group=><optgroup key={group} label={group}>
            {topics.filter(t=>t.group===group).map(t=><option key={t.id} value={t.id}>{t.title}</option>)}
          </optgroup>)}
        </select>
      </label>
      {topics.map(topic=><section key={topic.id} id={'guide-'+topic.id} className="card guide-section">
        <div className="guide-kicker">{topic.group}</div>
        <h2>{topic.title}</h2>
        <p className="guide-summary">{topic.summary}</p>
        <div className="guide-prose">{topic.content}</div>
      </section>)}
    </div>
  </div>
}

export function GuidePage(){
  return <div className="doc-page">
    <div className="doc-top">
      <a className="doc-brand" href="/"><img src="/mark.svg" width="30" height="30" alt=""/><b>Swingdesk</b><span>User guide</span></a>
      <a className="btn" href="/">Open app</a>
    </div>
    <main className="doc-main">
      <Guide/>
      <footer>Research only · No broker orders · Daily NSE closing data</footer>
    </main>
  </div>
}
