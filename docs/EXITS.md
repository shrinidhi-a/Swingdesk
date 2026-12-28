# Exit policies · exits-1.0

**Backtest → Compare portfolios → Run comparison** tests six alternatives against the fixed 2R target and seven-session limit. Open **Compare six exit policies** before the run to change the parameters. Under **Held-out test**, choose either strategy and select an exit policy to inspect its open lots, fills and level changes. **Export run** includes the settings and event history.

**Shortlist** and **Auto paper → New portfolio** each have their own **Exit policy** selector. An existing portfolio keeps its original settings. Saving a shortlist does not change any portfolio or manual stop. There is no broker connection or intraday monitoring.

## Rules

All variants start with the same stop and target from the entry signal. The signal risk unit (1R) is the trigger minus the stop. The final target is the trigger plus 2R. Gaps and slippage change the reward available from the actual fill.

| Policy | Default | Behavior |
| --- | --- | --- |
| Fixed 2R | 7 sessions | Sell at the stop, target or last session’s close, counting the entry as day one. |
| Trailing stop | 3% | After each close, raise the stop to 3% below that close if higher. |
| Partial profit | 50% | Sell this fraction of the original shares at the signal’s 1R checkpoint, once. Round down to whole shares. Skip the partial if the quantity rounds to zero or entry fills at or above the checkpoint. The remainder retains the original stop, target and time limit. |
| Breakeven | 1R gain | After a close at least one fill-to-stop distance above the fill, raise the stop to the buy price. Slippage, fees and gaps can still produce a loss. |
| ATR trail | 2× ATR | Use the 14-session mean true range known at the signal close. Keep the distance fixed. Raise the stop to the closing price minus that distance times the multiplier if higher. |
| Extend winners | 5 extra sessions | At the normal timeout, grant one extension if the close is at least one fill-to-stop distance above the fill. The original stop and 2R target stay active. |
| Weak momentum | 2 declines | Count consecutive lower closes starting from the fill price. A flat or higher close resets the count. Once triggered, sell at the next observed open. |

Updates based on a close apply from the following session. Long stops never fall. For existing positions the open is known first: a gap beyond the stop or final target exits the entire lot at the open. An open between the partial and final levels can fill just the partial before the remaining shares encounter the stop. Otherwise the stop takes precedence over conflicting levels. When both profit levels trade without the stop, the partial and final sales are separate fills. Time limits use the close after level checks. Daily candles cannot establish the sequence of all touches or actual execution prices.

Each sale incurs its own adverse slippage and [estimated charges](BACKTEST.md). Buy brokerage applies once. The buy order's same-session quantity receives same-day taxes and the remainder receives delivery charges. Allocated entry fees plus the remaining lot’s cost basis reconcile to the original purchase. A partial realizes its own net result immediately; it does not count as a completed trade until the entire lot closes.

## Reading a comparison

- All policies start with fresh cash at the chronological test split. They receive the same ranked signals and price bars, with identical sizing rules, brokerage and slippage. They use independent cash and slots, so an earlier exit can allow a later entry. The study uses unfiltered entries. The standard strategy, market-condition and walk-forward comparisons remain separate.
- The fixed reference always uses seven sessions. If **Max sessions** changes, the study adds a second fixed account with that timeout and applies the chosen timeout to all six alternatives. Compare with the second account to isolate the effect of a rule.
- The exit study marks unsold shares at the final close. The main strategy comparison instead attempts to liquidate at period end. Returns can differ even for the fixed policy. Daily equity is cash plus marked holdings. Net return includes open P&L, maximum drawdown uses closing equity, and exposure is the average percentage of closing equity invested. A same-day round trip has zero closing exposure.
- Net expectancy, average winner, average loser and holding time use fully closed lots. Realized P&L includes partial sales. Unrealized P&L uses the remaining shares at their latest marks less their entry fees, before possible future selling costs. Missing marks carry forward. Historical event timestamps represent the daily bar close (15:30 IST); paper timestamps record processing time. Neither gives the actual minute a price traded.
- Shortlist levels assume a trigger fill with modeled slippage. Ranking and initial sizing still use the original signal. The comparable historical sample applies the selected exit to 100 shares. Target upside describes the move to the final level; a partial sale reduces the reward on the full position. Review actual fills before using any levels.

Changing parameters after reading a test period can overfit that sample. Current index membership also introduces survivorship bias. A result on one strategy and date range may reverse on another. Keep settings fixed when evaluating subsequent paper results.
