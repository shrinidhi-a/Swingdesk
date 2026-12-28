# Automated paper portfolios

**Auto paper** runs a forward simulation on completed NSE daily candles. It starts off. Selecting **Start simulation** creates a separate virtual account. It has no broker connection, places no orders and never adds fills to the actual or manual paper journal.

## Start a comparison

Choose an [exit policy](EXITS.md) when creating each portfolio. The default remains Fixed 2R. Open lots show the current stop, target and any partial sale, extended deadline or pending momentum exit. The ledger records level changes and separate costs for each fill.

1. Choose **Setup score**, Nifty 500 and your own limits. The form starts with ₹1,00,000, 0.5% risk per trade, 20% per stock, five holdings, seven sessions, 5 basis points of slippage per side and zero brokerage. These are examples.
2. Choose **New portfolio** and select **Broad score** with the same limits to compare the two on future sessions. Each gets its own cash. Settings and rule versions are fixed. A changed rule version locks the old account for inspection. Start a new one to use the new rules.
3. Leave the server running with **Auto-scan** on, or run a manual closing scan. The browser can be closed. The first eligible published close for a date is final for this simulation. A later repair, restart or second scan cannot repeat or change that date’s fills.
4. Select **Daily** or **Monthly** and a period. Select a portfolio name for its latest balances, plans, lots and last 50 events. **Export ledger** downloads that account’s full JSON history, including plan timestamps, price bars used for fills, session dates, observation times, fees and settings. Protect this file as private data.

## Plans and execution (IST)

- A plan is saved from a completed close before the next scheduled 09:15 open. A start at 11:00 cannot use that morning’s high or low for entry. The earliest new signal then comes from that evening’s close. Weekends and known NSE trading holidays are skipped. Special sessions and unexpected closures can cause a missed plan.
- The [portfolio strategies](BACKTEST.md) use current index members, a close above the 50-day average and at least 80% usable history in the selected group. Broad score ranks by points first. All strategies rank by 20-session performance relative to Nifty 50, then symbol. Post-earnings needs private, timestamped releases. Public display ratios are excluded.
- Each plan reserves a slot and cash in rank order. It stores the trigger (signal high plus 0.1%), stop, target, maximum quantity, cash and risk limits. The distance to the stop is the larger of 1% of entry or 1.25 times 14-session average true range. The target is twice that distance above entry. Quantity is capped by cash, allocation and estimated loss at the stop, including slippage and estimated delivery charges. No borrowing or same-session recycling of exits.
- On the next session only, a high reaching the trigger models a buy at the higher of open or trigger plus slippage. Quantity can shrink after a gap. A price at or above target, an unaffordable share, or an untouched trigger expires the plan. If the open is below the trigger and the low reaches the stop, the low could have come first. The event is flagged **Ambiguous** and no entry is booked.
- Existing positions that gap through a stop or target exit at the open. Otherwise a touched stop has priority over a target. If both are reached with unknown order, the stop is used and flagged **Ambiguous**. A known opening fill can exit on the same day. The holding limit includes the entry session. Time exits use the closing price; an overdue exit uses the first available valid open. Sales include adverse slippage.
- Costs use the [portfolio estimates](BACKTEST.md) for brokerage, exchange and SEBI charges, GST, STT and stamp duty, with same-day fees for same-session exits. They exclude dividends, DP charges, income tax and market impact. Daily candles cannot establish actual execution times, available liquidity or fill prices. Losses can exceed the risk budget.

For example, with a ₹100 trigger, ₹95 stop and ₹110 target, a ₹102 open and ₹94–₹111 range imply an opening buy and an ambiguous stop-first sale. With a ₹98 open and the same range, the sequence of entry and low is unknown, so the simulation skips the entry.

## Missing data and pauses

Provisional data, older dates and snapshots arriving at or after the following open cannot create retroactive fills. A missing entry bar expires the plan. A missing held price, suspect split or materially revised reference price retains the last mark and blocks new plans while stale. Missed sessions are recorded as gaps. The engine never fabricates fills for missed dates. Check corporate actions independently; incompatible prices can leave a lot stale indefinitely.

**Pause** freezes positions and suspends plans. Resume before their scheduled open to retain them. Pausing during the session cancels pending entries. A resumed portfolio skips any session already in progress for existing positions. Suspended periods are excluded from the holding clock. A disabled auto-scan stops scheduled downloads; a manual scan can still advance active accounts.

**Stop** permanently ends the selected simulation and cancels its remaining plans. Open lots keep their last recorded prices without a simulated sale. The final results remain available for comparison and export. You can start a fresh portfolio with the same settings.

**Delete** removes the selected portfolio and its entire ledger from the app after confirmation, including any open lots. Export the ledger first if you want a copy. Other simulations and manual journals are unaffected. Existing encrypted backups retain their original contents.

Equity equals cash plus open quantities at their marks. Realized P&L includes both sides’ costs. Unrealized P&L deducts entry charges and uses the last mark without hypothetical selling costs. Daily P&L is the difference from the previous recorded equity; monthly returns use the equity immediately before the first recorded close of the month. Periods can be partial or span gaps. A dash means there was no observation.

The server commits `.data/automated.json` separately from `desk.json`. It reconciles cash, inventory and realized results against the ledger before saving and during [encrypted backup verification and restore](DEPLOYMENT.md). Local and hosted installations are independent.
