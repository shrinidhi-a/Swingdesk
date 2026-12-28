# Portfolio comparisons · portfolio-1.0

Use **Backtest → Compare portfolios** to compare two long-only rules. All accounts are simulated in memory using completed daily bars. The comparison never reads journal balances, places orders, changes the scanner or writes to either book.

## Reproduce a baseline

1. Complete a closing scan. Privately retain that `.data/market.json` and any `.data/backtest-inputs.json` alongside the application version. The price cache rolls forward and providers can revise old bars.
2. Select **Setup score** and **Breakout**, **Nifty 500**, ₹1,00,000, 0.5% risk, 20% allocation and 5 holdings. Under **Dates, holding period & costs**, leave dates blank, use 7 sessions, 60% training, 5 bps slippage per side and ₹0 brokerage per order.
3. Run the comparison. Review coverage in **Training** and **Held-out test**. Check the number of trades, the benchmark, drawdown and simulated exits even when the net return looks good.
4. **Export run** saves the settings, rule version, input fingerprint, evaluation dates, portfolio curves, trades, open marks and walk-forward selections. The raw quotes are separate. To replay, use the same version and a private copy of the saved input files in an isolated directory with `SWING_DATA_DIR=/path/to/copy SWING_PORT=8766 python3 -m backend.server`. Disable automatic scans in that copy before startup by putting `{"auto":false,"capital":0,"risk":0.5,"allocation":25,"watch":[],"fills":[],"read":[],"rev":0}` in its **new** `desk.json`. Open `http://127.0.0.1:8766` and repeat the settings. Never overwrite the active journal.

Example from the 24 December 2026 snapshot, current constituent list, held-out entries from 9 April through 24 December 2026:

| Portfolio | Net return | Maximum drawdown | Closed trades |
| --- | ---: | ---: | ---: |
| Setup score | −5.60% | −13.32% | 167 |
| Breakout | −3.17% | −11.44% | 181 |
| Walk-forward | −5.60% | −13.32% | 167 |
| Nifty 50 price index | +5.35% | −10.26% | — |

Both strategies lost money. The training period had 51 sessions with insufficient coverage for new entries. Earlier research also used some of these dates. A chronological split cannot make previously examined history genuinely unseen. Freeze the rules before evaluating fresh data.

## Signal rules

Both strategies use the longer required warm-up: 51 consecutive valid bars, or 253 if comparing 52-week highs. All require a close above the 50-session simple moving average and a positive stop below entry. Relative strength is the 20-session share return minus the corresponding Nifty 50 return, in percentage points. Volume multiples use the preceding 20 sessions. The scanner's indicator rounding applies.

| Rule | Additional conditions at the signal close |
| --- | --- |
| Setup score | Existing scanner eligibility, including a score of at least 65. |
| Breakout | Close exceeds the highest of the previous 20 highs and volume is at least 1.2× average. |
| Pullback | Close increased, is within 1.5% of SMA20, and SMA20 exceeds SMA50. |
| Momentum | Gain of at least 5% in 20 sessions and simple RSI14 from 50 to 75 inclusive. |
| 52-week high | Close exceeds all previous 252 highs. |
| Volatility contraction | The previous five sessions' high–low range is below 60% of the previous 20 sessions' range. Close exceeds those five highs. |
| Relative strength | Positive 20-session return and outperformance of at least 5 percentage points. |
| Post-earnings | First full session opening after a timestamped release: gain of at least 3% from the preceding close and volume at least 1.5× average. This tests price reaction only. |

## Simulation and validation

- The benchmark supplies the session calendar. Date limits apply to trading sessions with earlier prices available for warm-up. At least 30 evaluation sessions must remain. The earlier training period uses the requested integer percentage, rounded down to whole sessions. The later test starts with fresh cash, using the preceding close for its first signals. Open positions exit at the period-end close if that day's bar is available.
- Each fixed portfolio uses the same dates. Walk-forward divides the test into three consecutive windows. At each boundary it chooses the higher compounded return through the preceding close, combining training results and each fixed portfolio’s test equity so far. Ties go to strategy A. Existing holdings keep their original exits. Only new entries switch strategies. This comparison always selects one rule, even when both have lost money.
- Rank candidates by descending relative strength, breaking ties alphabetically. Reserve a slot and up to the allocation cap from prior-close equity and available cash **before** checking the next bar. Untriggered reservations expire after one session. Proceeds and freed slots are reusable next session. No leverage, shorting, fractional shares or multiple lots per symbol.
- The trigger is the signal high plus 0.1%. Stop distance is the greater of 1% of trigger and 1.25× mean true range over 14 sessions. The target is twice this distance above trigger. A touched order fills at the higher of open or trigger plus adverse slippage. Cancel at or above target. At that fill, whole shares are limited by cash including delivery buy fees, allocation and the risk budget divided by the distance to the slipped stop. This assumes sizing at execution. Fees and gaps can push losses beyond the risk budget.
- For existing holdings, gaps through a level exit at the open. Otherwise, check stop before target, including the entry bar, then time exit at close with the entry day counted as day one. Daily bars cannot establish intraday sequence, market depth, partial fills or circuit-limit execution.
- Slippage reduces each sale and increases each purchase. One basis point is 0.01%. Estimated charges per side use 0.00307% exchange and 0.0001% SEBI fees, plus 18% GST on those fees and the configured flat brokerage. Delivery STT is 0.1% each side with 0.015% buy stamp duty. Same-session exits instead use 0.025% sell STT and 0.003% buy stamp duty, with the delivery reservation reconciled. Each side's total is rounded to paise. These are configurable brokerage and fixed illustrative equity rates, without historical rate changes, instrument-specific exemptions, statutory rounding, DP fees, dividends or personal taxes. The original flat cost is never added here.
- Daily equity equals cash plus holdings marked at close. Net return is the percentage change from initial cash. Drawdown is the worst percentage decline from a running peak including initial cash. Nifty 50 uses the same dates, scaled from the close preceding the first trading session, without costs or dividends. Closed trades supply win rate, mean positive/negative P&L, expectancy (mean net rupees per trade) and profit factor (total gains divided by absolute losses). Undefined ratios show a dash.

## Coverage and optional data

Missing, zero-volume and invalid bars break a stock’s consecutive history. A move of 30% or more from previous close to open or close flags a possible corporate action and restarts warm-up from that bar. Existing holdings still use observed prices; review every flag for unadjusted splits, demergers and extreme moves. These checks cannot reconstruct corporate actions. Missing holding prices carry forward the last mark, count toward holding time and never create a fill. Missing period-end bars leave those holdings open in the export. New entries pause when fewer than 80% of members have warmed up.

By default the scanner has today's constituents only, so survivorship bias applies. It has no dated earnings feed. An operator can supply a private `backtest-inputs.json` in the data directory. It is an optional research input; maintain a separate private copy. Example with publication times:

```json
{"earnings":{"ITC":["2025-05-22T16:10:00+05:30","2026-05-21T08:30:00+05:30"]}}
```

These are illustrative timestamps. Supply verified, timezone-aware ISO timestamps with `T`, keyed by scanner symbol. The first benchmark session opening strictly after publication uses the event (09:15 IST, regular sessions). Events need a previous benchmark session. Without timestamps the rule is disabled; both periods need at least one usable member event. Incomplete archives can bias results.

An optional `members` object maps index names such as `Nifty 50` to objects keyed by `YYYY-MM-DD`. Each value must be the **full** list of unique symbols for that index, effective and known by that close. The latest snapshot on or before each signal date applies, and the first must cover the initial signal date. Former constituents require matching historical bars in the price snapshot; missing names reduce coverage. The scheduled scanner only downloads today's list. Dated lists alone cannot remove all survivorship bias. No market-condition breakdown is available until the regime classifier in issue #2.
