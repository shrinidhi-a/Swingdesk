# Portfolio comparisons · portfolio-1.2

Use **Backtest → Compare portfolios** to compare two long-only rules. All accounts are simulated in memory using completed daily bars. The comparison never reads journal balances, places orders, changes the scanner or writes to either book.

The [held-out exit comparison](EXITS.md) reuses both strategies’ ranked signals to compare six configurable exits. It keeps open positions marked at the boundary, while the main comparison below attempts a final sale.

## Reproduce a baseline

1. Complete a closing scan. Privately retain that `.data/market.json` and any `.data/backtest-inputs.json` alongside the application version. For the [held-out news filter](NEWS.md#point-in-time-research), retain `.data/news.json` as well. The price cache rolls forward and providers can revise old bars.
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

## Market conditions · conditions-1.0

**Overview → Market condition → How it’s calculated** shows the closing date, scan time in IST, coverage, score and inputs. The expected session rolls forward on a complete exchange-confirmed close from 16:00 IST or at 17:00 IST on trading days using the scanner’s holiday calendar. The rules below are research assumptions; the guidance leaves trading settings and positions unchanged.

| Closing indicator | +1 | −1 |
| --- | --- | --- |
| Nifty 50 trend | Close > SMA20 > SMA50 | Close < SMA20 < SMA50 |
| India VIX | ≤15 | ≥20 |
| Advancing share, counting unchanged stocks as half | ≥60% | ≤40% |
| Share closing strictly above its own SMA50 | ≥60% | ≤40% |

SMA20 and SMA50 average the last 20 and 50 session closes respectively, including the signal close. Other readings contribute zero. A total of +2 or higher is **Bullish**, −2 or lower is **Bearish**, and −1 through +1 is **Sideways**.

Both breadth measures use the same Nifty 500 stocks with 50 consecutive valid sessions, even when trading a smaller index. At least 450 must qualify. The detector reports **Insufficient data** for low coverage, missing Nifty history, a stale dashboard close, a missing same-day VIX, or a dated Nifty 500 list that begins too late. It never substitutes a prior VIX. Current constituents introduce survivorship bias unless dated lists and matching histories are supplied.

**Backtest → Market conditions at entry** groups unfiltered closed trades by the preceding session’s reading. Session counts include days with no trades. The two additional simulations use the same signals, rankings, costs and exit rules, each with separate cash and holdings:

- **Scale by condition** uses normal risk and allocation limits for bullish entries, halves both limits for sideways entries and skips bearish entries.
- **Bullish only** takes new entries only after a bullish close. Both filters skip new entries on insufficient data. Neither changes existing exits. Walk-forward uses the same selections as the unfiltered account.

The export includes thresholds, daily evidence, condition labels on unfiltered trades, and performance and equity curves for the filters. Each period’s `conditions[i]` uses `dates[i]` to govern entries on `dates[i+1]`. The input fingerprint now includes broad membership, prices and VIX.

On the example above, 60 of 177 test sessions followed bullish closes, 97 sideways and 20 bearish. Breakout returned +4.11% with scaling and +7.35% with bullish-only entries, with maximum drawdowns of −4.09% and −2.50%. The same filters lost 6.80% and 5.24% respectively in training. These results come from a single, previously explored sample.

## Signal rules

Both strategies use the longer required warm-up: 51 consecutive valid bars, or 253 if comparing 52-week highs. All require a close above the 50-session simple moving average and a positive stop below entry. Relative strength is the 20-session share return minus the corresponding Nifty 50 return, in percentage points. Volume multiples use the preceding 20 sessions. The scanner's indicator rounding applies.

| Rule | Additional conditions at the signal close |
| --- | --- |
| Setup score | Existing scanner eligibility, including a score of at least 65. |
| Broad score | [Experimental eight-factor score](SCORING.md) of at least 65, ranked highest first. Also runs a separate top-five and score-band comparison. |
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
- Broad score orders by descending points first. All strategies use descending relative strength and then alphabetical symbol to decide remaining ties. Reserve a slot and up to the allocation cap from prior-close equity and available cash **before** checking the next bar. Untriggered reservations expire after one session. Proceeds and freed slots are reusable next session. No leverage, shorting, fractional shares or multiple lots per symbol.
- The trigger is the signal high plus 0.1%. Stop distance is the greater of 1% of trigger and 1.25× mean true range over 14 sessions. The target is twice this distance above trigger. A touched order fills at the higher of open or trigger plus adverse slippage. Cancel at or above target. At that fill, whole shares are limited by cash including delivery buy fees, allocation and the risk budget divided by the distance to the slipped stop. This assumes sizing at execution. Fees and gaps can push losses beyond the risk budget.
- For existing holdings, gaps through a level exit at the open. Otherwise, check stop before target, including the entry bar, then time exit at close with the entry day counted as day one. Daily bars cannot establish which level was reached first, market depth, partial fills or circuit-limit execution.
- Slippage reduces each sale and increases each purchase. One basis point is 0.01%. Estimated charges per side use 0.00307% exchange and 0.0001% SEBI fees, plus 18% GST on those fees and the configured flat brokerage. Delivery STT is 0.1% each side with 0.015% buy stamp duty. Same-session exits instead use 0.025% sell STT and 0.003% buy stamp duty, with the delivery reservation reconciled. Each side's total is rounded to paise. These are configurable brokerage and fixed illustrative equity rates, without historical rate changes, instrument-specific exemptions, statutory rounding, DP fees, dividends or personal taxes. The original flat cost is never added here.
- Daily equity equals cash plus holdings marked at close. Net return is the percentage change from initial cash. Drawdown is the worst percentage decline from a running peak including initial cash. Nifty 50 uses the same dates, scaled from the close preceding the first trading session, without costs or dividends. Closed trades supply win rate, mean positive/negative P&L, expectancy (mean net rupees per trade) and profit factor (total gains divided by absolute losses). Undefined ratios show a dash.

## Coverage and optional data

Missing, zero-volume and invalid bars break a stock’s consecutive history. A move of 30% or more from previous close to open or close flags a possible corporate action and restarts warm-up from that bar. Existing holdings still use observed prices; review every flag for unadjusted splits, demergers and extreme moves. These checks cannot reconstruct corporate actions. Missing holding prices carry forward the last mark, count toward holding time and never create a fill. Missing period-end bars leave those holdings open in the export. New entries pause when fewer than 80% of members have warmed up.

By default the scanner has today's constituents only, so survivorship bias applies. It has no dated earnings feed. An operator can supply a private `backtest-inputs.json` in the data directory. It is an optional research input; maintain a separate private copy. Example with publication times:

```json
{"earnings":{"ITC":["2025-05-22T16:10:00+05:30","2026-05-21T08:30:00+05:30"]}}
```

These are illustrative timestamps. Supply verified, timezone-aware ISO timestamps with `T`, keyed by scanner symbol. The first benchmark session opening strictly after publication uses the event (09:15 IST, regular sessions). Events need a previous benchmark session. Without timestamps the rule is disabled; both periods need at least one usable member event. Incomplete archives can bias results.

An optional `members` object maps index names such as `Nifty 50` to objects keyed by `YYYY-MM-DD`. Each value must be the **full** list of unique symbols for that index, effective and known by that close. The latest snapshot on or before each signal date applies, and the first must cover the initial signal date for the selected trading universe. Former constituents require matching historical bars in the price snapshot; missing names reduce coverage. The scheduled scanner only downloads today's list. Dated lists alone cannot remove all survivorship bias.
