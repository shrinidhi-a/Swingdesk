# Broad score · broad-1.0

**Setup score remains the default.** Broad score is an experimental ranking from 0 to 100. A score of 80 does not imply an 80% chance of a profit. The separate risk score measures relative volatility. Broad score has no effect on qualification, alerts, trading levels, sizing or orders.

In **Screener**, choose **Broad score** in the sort menu. The smaller percentage underneath shows data coverage. Open a stock for the evidence and contributions. Choose **Setup score** to restore the original ordering. Index, watchlist and sector filters change which rows are visible; the numbers are calculated before filtering.

## How points are assigned

The scanner uses completed daily stock and Nifty 50 bars. It requires 51 consecutive valid sessions, applying the [portfolio history checks](BACKTEST.md#coverage-and-optional-data). A failed history check leaves the broad score blank. A range below maps linearly from zero to full points, with values outside clipped to the nearest endpoint. Two-part factors average their two normalized inputs. Each contribution rounds to the nearest tenth of a point before summing.

| Factor | Points | Input and normalization |
| --- | ---: | --- |
| Price momentum | 20 | Close-to-close return over 20 sessions, −10% to +10%. |
| Relative strength | 15 | Stock return less Nifty 50 return over 20 sessions, −10 to +10 percentage points (pp). |
| Volume and accumulation | 15 | Today's volume divided by the prior 20-session average, 0× to 2×; and the share of the last 20 sessions’ volume on rising closes, 0% to 100%, counting flat closes at half volume. |
| Fundamentals | 15 | Most recent eligible filing: trailing 12-month return on equity, 0% to 25%; and latest quarter’s year-over-year sales growth, −10% to +30%. |
| Sector strength | 10 | Equal-weight 20-session return of at least three usable Nifty 500 names in the same industry, including the stock if eligible, less Nifty 50 return, −10 to +10 pp. Uses the industry column in `data/nifty500.csv` and the same dated membership policy as breadth. |
| Breakout quality | 10 | Close relative to the highest high of the previous 20 sessions, −5% to +1%; and the close’s position between today's low and high, 0% to 100% (50% if equal). |
| Market conditions | 10 | [Prior-close classifier](BACKTEST.md#market-conditions--conditions-10) on the signal day: bearish 0, sideways 5, bullish 10. Same points across stocks; changes threshold eligibility and band membership. |
| Liquidity | 5 | Mean of close × volume over the last 20 sessions. Use half the base-10 logarithm of turnover in ₹ crore, clipped to 0–1. ₹1 crore gives zero, ₹10 crore half and ₹100 crore full points. |

Missing sector evidence, insufficient market data or missing eligible filings receive half that factor's points. Coverage sums the weights supported by actual observations. For example, missing fundamentals contribute 7.5 points and limit coverage to 85%. A known zero earns zero where the formula specifies it. Neutral values can affect rankings when coverage varies.

### Optional private fundamentals

The on-demand company ratios have no reliable historical publication timestamps. They are excluded from both the screener score and replay. For verified exchange filings, maintain an optional `fundamentals.json` in the private data directory, keyed by symbol. Example format with illustrative values:

```json
{"ITC":[{"published":"2025-05-22T16:10:00+05:30","roe":18.2,"salesGrowth":7.4}]}
```

Use finite percentages and a timezone-aware public release time. A record must have been public **strictly before 15:30 IST** on the signal date, and expires after 180 calendar days. Enter revisions as new releases at their actual publication time. Keep the original history. Duplicate instants and malformed records disable the broad score until corrected. The user supplies and verifies this file; there is no automated filing history feed.

## Reproduce the comparison

Use [the portfolio baseline settings](BACKTEST.md#reproduce-a-baseline) with **Setup score** and **Broad score**. Keep the exact market snapshot, constituent data, application version and any optional inputs, including `fundamentals.json`, to repeat the run. **Export run** includes the profiles, data fingerprint, both scores and coverage on main portfolio fills, and study statistics. All selections are made before the next session’s prices are examined.

- **Performance** compares the actual strategy rules. Setup score keeps its original 65-point cutoff and relative-strength ordering. Broad score requires 65 points and orders by broad score. Score ties use descending 20-session relative strength (rounded to two decimals), then alphabetical symbol.
- **Score comparison · top 5** isolates ranking. Each model orders the same eligible pool above SMA50 with a valid stop and sufficient history, without a score cutoff. Each close supplies up to five candidates per portfolio, before excluding held names or checking triggers. The two sensitivity runs move five points between momentum and sector strength. All other weights stay fixed.
- **Compare score bands** independently takes up to five names per close within each range: below 50, 50 to below 65, 65 to below 80, and 80 to 100 inclusive. The condition selector admits new entries only following the chosen condition. Exits continue every session. Each row has its own cash, holdings, costs and drawdown. Rows cannot be added together. Mean P&L is net of simulated charges and slippage per closed trade.

## Evaluation and decision

Snapshot: 24 December 2026, Nifty 500, ₹1,00,000, 0.5% risk, 20% allocation, five slots, seven sessions, five basis points of slippage per side, zero brokerage. The earlier 60% covers 11 March 2025 to 8 April 2026. The later period covers 9 April to 24 December 2026. The table compares the **same top-five selection process** across all market conditions.

| Ranking | Training return | Later return | Later closed trades | Later mean P&L | Later max drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Setup score | −21.63% | +4.48% | 171 | ₹26.21 | −6.34% |
| Broad score | −11.92% | +0.62% | 186 | ₹3.31 | −9.23% |
| Momentum 25, sector 5 | −8.67% | +3.21% | 195 | ₹16.44 | −9.35% |
| Momentum 15, sector 15 | −16.96% | +7.74% | 180 | ₹43.00 | −6.92% |

The separate main strategy comparison returned −5.60% for the existing setup strategy and +0.62% for broad score in the later period. Nifty 50 returned +5.35%. Ranking by setup points instead of the existing order materially affected results. In the top-five test, bullish-only entries returned −1.57% for setup versus +4.27% for broad, while sideways entries returned +6.35% versus −9.75%.

**Keep the original default.** The broad ranking underperformed the setup ranking in the later top-five comparison and results varied substantially with weights and market conditions. None of the 45,828 eligible later candidate observations had verified dated fundamentals. Current industry classifications and constituent lists can bias historical results. These dates have already been explored. Review performance on fresh data and check the effect of dated fundamentals before considering a default change.
