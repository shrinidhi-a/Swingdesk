# Daily shortlist

Open **Shortlist** after a confirmed NSE close. Choose a strategy, index, sector limit and correlation threshold, then **Apply & save**. The initial defaults are Setup score, Nifty 500, one stock per sector and a 0.80 correlation ceiling. Use **Sizing settings** for capital, risk and allocation. Bookmark a candidate to add it to the regular watchlist. Only you can place orders through your broker.

## Which stocks appear?

The [market condition](BACKTEST.md) sets the exposure scale: full limits in bullish conditions, half the risk and allocation limits in sideways conditions and no new long plans in bearish or unknown conditions. Missing, provisional and stale closes cannot generate current plans. Empty results include an explanation.

1. Apply the chosen [portfolio strategy](AUTOMATED.md) to current index members. Require a close above the 50-day average, valid price history, a relative volatility rank, at least ₹5 crore median daily turnover over 20 sessions (close × volume), and at least 1.25 net reward per rupee of risk at the modeled trigger fill. The reward/risk filter uses a 100-share reference lot to round charges consistently.
2. Rank out of 100: half the setup score (or half the broad score for Broad score); 10 plus the 20-session percentage-point lead over Nifty 50, capped between 0 and 20; 10 minus one tenth of the volatility rank; five times the base-10 logarithm of median turnover in crores, capped at 10; and five times net reward/risk, capped at 10. Round to three decimals and break ties alphabetically by NSE symbol. The rank is a research heuristic, not a win probability.
3. Exclude open actual holdings. Count distinct held stocks and higher-ranked selections toward sector limits. Compare each candidate with those same stocks using Pearson correlation of 20 aligned daily close-to-close returns. Reject a correlation at or above the configured threshold. If the filter is enabled and held-stock returns are missing or constant, selection pauses. Negative correlations pass.
4. Subtract actual purchases and fees from starting capital and add sale proceeds. Reserve each proposed purchase including charges before sizing the next one. Skip unaffordable candidates. Stop at five. Manual paper and automated portfolios have independent cash and exposure. With capital unset, prices and evidence remain available without quantities or rupee losses.

## Reading a plan

The trigger is 0.1% above the signal high. The distance to the stop is the greater of 1% of the trigger or 1.25 times the 14-session average true range. The first checkpoint is one such distance above the trigger. The final target is two distances above it. Only the **Partial profit** policy models a sale at the first checkpoint.

The maximum entry is the highest fill price preserving 1.5:1 gross reward/risk, rounded down to paise. The next session must touch the trigger. Apply 5 basis points of adverse slippage to the higher of the open and trigger. Skip an entry above the cap, even if the price later falls. If the session opens below the trigger and the low hits the stop, order is uncertain and the model skips entry.

Shares are rounded down to satisfy available cash, allocation and risk at the maximum entry. Planned loss and net reward/risk include estimated delivery charges and 5 basis points of sale slippage. Upside is the percentage to the final target from the modeled trigger fill before fees. It does not predict the return. Actual spreads, gaps, tick sizes and charges may differ, and losses can exceed the plan.

## Evidence and follow-up

**Plan & evidence** compares the same stock and chart setup over up to 252 benchmark sessions after 50 warm-up sessions. Signals require the trend and turnover checks above. The comparison does not recreate portfolio constraints, daily ranks, market filters or every strategy condition. It uses the next-session entry cap and one position at a time. Stop takes precedence on ambiguous exits. Existing positions that gap beyond a level exit at the open. The default exit uses a seven-session limit. Choosing another [exit policy](EXITS.md) updates the historical sample and stores the policy with the plan. Missing or discontinuous histories reset the model. Only completed trades count.

Results show the arithmetic mean net return and win rate using a 100-share reference lot, ₹0 brokerage, 5 basis points of slippage each way and [estimated NSE charges](BACKTEST.md) including applicable same-day fees. Fewer than 20 closed trades are flagged as insufficient evidence. These historical samples are descriptive and subject to selection bias.

Confirmed scans and startup recovery automatically save dated versions before the next trading day’s 09:15 IST open. Identical results reuse their first timestamp. Changes to sizing settings or actual fills update the preview; **Apply & save** keeps that version. After the open only previously saved plans are shown for that session. No intraday quotes are fetched.

After a later close is available, use the **Review** link below the candidates to step through earlier plans. The trigger check uses the eligible session’s completed candle from the current cache. Missing or rebased prices can prevent verification. Matching automated buys use the symbol, signal date and entry session, with realized results from their subsequent sale. Manual paper buys match by symbol and entry date only. Different rules, sizing and entry prices are possible. Changing a paper journal can change these comparisons; saved plans remain unchanged.

Shortlists live in the private `.data/shortlists.json` archive and are included in [hosted encrypted backups](DEPLOYMENT.md).
