# Market news

Swingdesk retains headline metadata and links for up to 365 days or 30,000 records, whichever comes first. The last seven days are shown in the feed. Publication and first observation are distinct IST timestamps. Repeated and near-identical stories are grouped for display. Company links use exchange names or headline mentions, so coverage can be incomplete or mistaken. Check the original disclosure.

Automatic scans enable news checks on trading days at 07:30, 08:45, 09:10, 16:00, 17:30, 20:00 and 22:00 IST. Late starts catch up to the latest slot. Price scans are independent. The exchange and regulator feeds are requested in bulk. Google News receives public company names for tracked, shortlisted and individually viewed stocks; it receives no quantities, costs or journal entries. Up to 30 company searches rotate per scheduled refresh. Settings also allows a manual update.

Sources include NSE, BSE, SEBI, RBI, Economic Times, Business Standard, Moneycontrol and Google News. An empty response, a stale feed and a failed request are different states. A failed update preserves earlier observations. The encrypted backup includes the archive. Check source terms before redistributing material.

Use **News → Upcoming events** to inspect NSE board meetings and corporate action ex-dates. A result date indicates a planned discussion, not publication. Each successful 60-day query replaces the corresponding calendar, with duplicate notices grouped and superseded dates removed. Outages preserve the previous calendar with a warning. Dates beyond current coverage and unannounced changes remain unknown. The highlighted seven-session window starts at the next eligible open.

Select the news count beside a company to see current links, including from Portfolio, Trade journal and Auto paper. Alerts lists upcoming dates and unread disclosures for tracked stocks. Screener and Watchlist filters affect display only. Shortlist can optionally exclude results or all scheduled events during the planned hold (including a configured extension). If the required calendar is stale or unavailable the opt-in screen returns no plans. Exclusions are off by default. No event changes positions, automated orders, stops or saved plans.

## News Score

`news-1.0` uses headline wording only. Categories and possible impact are separate from direction: a merger, for example, may be high impact with no clear direction. Source labels distinguish official disclosures, direct publisher feeds and aggregated reports. They describe provenance, not a guarantee of accuracy. Company attribution and negation can be mistaken. Verify the original document.

High, medium and low impact start at 40, 20 and 5 points. Multiply by 1 for official feeds, 0.75 for direct publishers and 0.5 for aggregators; then by 1 up to 24 hours, 0.65 through 72 hours and 0.35 through seven days. Round to whole points, negative for adverse news. Sum the strongest contribution per category and direction and cap at ±100. Opposing cues, uncertain wording, multiple companies and neutral notices contribute nothing. A missing score means no directional evidence; zero can mean conflicting stories cancel out. No trading rule uses this score.

## Point-in-time research

**Pre-open news** uses the 09:15 IST open for the recorded session because daily candles and manual journal dates have no execution minute. **News at save** uses the recorded save timestamp for plans. Both timestamps on each story must be strictly earlier than the cutoff. Revisions and duplicates are grouped only after that check. Historical scores apply the indicated version of the rules to the retained evidence; opening the historical view leaves read status unchanged.

**Backtest → Run comparison → Held-out news filter** replays each strategy in an independent account with the same starting cash, costs, exit assumptions, sizing and ranked signals. The experimental account skips a candidate if its pre-open score is −20 or below. Unknowns remain eligible. Exclusion counts are candidate sessions, not fills. The export includes the evidence fingerprint, rule version and excluded symbols, dates, scores and story IDs. Earlier comparisons, selection of the walk-forward strategy and the automated portfolios do not use the filter.

The archive begins when collection starts. A feed imported today cannot establish what the app knew yesterday. Coverage reflects tracked companies and provider availability. Expired history, unobserved companies and missing reports are unknown. Small or biased samples and repeated events cannot establish a trading advantage. The calendar is a current snapshot and is excluded from historical comparisons.
