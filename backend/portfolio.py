"""Long-only daily portfolio comparisons. All decisions use the previous close."""
import datetime as dt
import hashlib
import json
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from typing import Callable

from . import conditions, market as m, scoring


VERSION = "portfolio-1.2"
MIN_COVERAGE = .8
SERVICE_RATE = .0000307 + .000001  # Exchange and SEBI
GST_MULTIPLIER = 1.18
DELIVERY_STT = .001
DELIVERY_STAMP = .00015


@dataclass(frozen=True)
class Strategy:
    name: str
    rule: str
    matches: Callable
    warmup: int = 51


def contraction(rows, close):
    def width(window):
        return max(b[2] for b in window) - min(b[3] for b in window)
    base = rows[-21:-1]
    return (width(base[-5:]) < .6 * width(base)
            and close > max(b[2] for b in base[-5:]))


RULES = {
    "baseline": Strategy("Setup score", "Original setup score ≥65.",
                         lambda r, p, event: p["eligible"]),
    "broad": Strategy("Broad score", "Experimental score ≥65, highest first. Includes score bands and weight tests.",
                      lambda r, p, event: p["broad"] >= 65),
    "breakout": Strategy("Breakout", "Close above the prior 20 highs on ≥1.2× average volume.",
                         lambda r, p, event: p["setup"] == "Breakout" and p["vol"] >= 1.2),
    "pullback": Strategy("Pullback", "Rising close within 1.5% of SMA20, with SMA20 above SMA50.",
                         lambda r, p, event: p["sma20"] > p["sma50"] and r[-1][4] > r[-2][4]
                         and abs(r[-1][4] / p["sma20"] - 1) <= .015),
    "momentum": Strategy("Momentum", "20-session gain ≥5% with RSI14 between 50 and 75.",
                         lambda r, p, event: r[-1][4] >= 1.05 * r[-21][4] and 50 <= p["rsi"] <= 75),
    "high": Strategy("52-week high", "Close above the prior 252 session highs.",
                     lambda r, p, event: r[-1][4] > max(b[2] for b in r[-253:-1]), 253),
    "contraction": Strategy("Volatility contraction", "Prior 5-session range <60% of the 20-session range, then a close above those 5 highs.",
                            lambda r, p, event: contraction(r, r[-1][4])),
    "relative": Strategy("Relative strength", "Beat Nifty 50 by ≥5 percentage points over 20 sessions with a positive return.",
                         lambda r, p, event: p["relative"] >= 5 and r[-1][4] > r[-21][4]),
    "earnings": Strategy("Post-earnings", "First full session after release: gain ≥3% on ≥1.5× average volume.",
                         lambda r, p, event: event and r[-1][4] >= 1.03 * r[-2][4] and p["vol"] >= 1.5),
}


def day(value):
    if not isinstance(value, str) or dt.date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD dates.")
    return value


def sources():
    """Optional, operator-provided point-in-time inputs. Never use current fundamentals."""
    path = m.DATA / "backtest-inputs.json"
    if not path.exists():
        return {}, {}
    try:
        raw = json.loads(path.read_text())
        members = {}
        for group, snapshots in raw.get("members", {}).items():
            if group not in m.GROUPS or not snapshots:
                raise ValueError
            members[group] = {}
            for date, symbols in snapshots.items():
                if (not isinstance(symbols, list) or len(symbols) != len(m.GROUPS[group])
                        or len(set(symbols)) != len(symbols)
                        or not all(isinstance(s, str) and s and s not in m.INDICES for s in symbols)):
                    raise ValueError
                members[group][day(date)] = sorted(symbols)
        earnings = {}
        for symbol, times in raw.get("earnings", {}).items():
            if symbol not in m.UNIVERSE or not isinstance(times, list) or not times:
                raise ValueError
            for stamp in times:
                published = dt.datetime.fromisoformat(stamp)
                if published.tzinfo is None or "T" not in stamp:
                    raise ValueError
                earnings.setdefault(symbol, []).append(published.astimezone(m.IST).isoformat())
        return members, earnings
    except (AttributeError, TypeError, ValueError, OverflowError, OSError) as exc:
        raise ValueError("Check index lists and publication timestamps in backtest-inputs.json.") from exc


def options():
    members, earnings = sources()
    return dict(version=VERSION, historical=list(members), strategies=[
        dict(id=k, name=v.name, rule=v.rule, warmup=v.warmup,
             available=k != "earnings" or bool(earnings)) for k, v in RULES.items()])


def settings(raw):
    if "weights" in raw:
        raise ValueError("This version tests only the published score weights and sensitivity profiles.")
    group = raw.get("universe")
    pair = raw.get("strategies")
    if not isinstance(group, str) or group not in m.GROUPS:
        raise ValueError("Select a supported index.")
    if (not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
            or any(not isinstance(k, str) or k not in RULES for k in pair)):
        raise ValueError("Choose two different strategies.")
    result = dict(universe=group, strategies=pair, start=day(raw["start"]) if raw.get("start") else "",
                  end=day(raw["end"]) if raw.get("end") else "")
    return dict(result, **limits(raw, training=True))


def limits(raw, training=False):
    result = {}
    for key, lo, hi in (("capital", 1000, 1e9), ("risk", .01, 10), ("allocation", 1, 100),
                        ("slots", 1, 25), ("days", 1, 30), ("training", 40, 80),
                        ("slippage", 0, 200), ("brokerage", 0, 500)):
        if key == "training" and not training:
            continue
        n = raw.get(key)
        if (type(n) not in (int, float) or not lo <= n <= hi or n != round(n, 2)
                or (key in ("slots", "days", "training") and type(n) is not int)):
            raise ValueError(f"Invalid {key}: expected {lo} to {hi}.")
        result[key] = n
    return result


def costs(turnover, buy, brokerage, same_day=False):
    """Estimated NSE equity fees per side, rupees. Slippage is in fill prices."""
    service = brokerage + turnover * SERVICE_RATE
    stt = (0 if buy else .00025) if same_day else DELIVERY_STT
    stamp = (.00003 if same_day else DELIVERY_STAMP) if buy else 0
    return round(service * GST_MULTIPLIER + turnover * (stt + stamp), 2)


def exit_price(position, bar, days, last):
    date, opening, high, low, close, _ = bar
    stop, target = position["stop"], position["target"]
    if date != position["start"]:
        if opening <= stop:
            return opening, "Gap down"
        if opening >= target:
            return opening, "Gap up"
    if low <= stop:
        return stop, "Stop"
    if high >= target:
        return target, "Target"
    if position["age"] >= days:
        return close, "Time"
    if last:
        return close, "Period end"
    return None


class Portfolio:
    def __init__(self, config):
        self.config = config
        self.cash = config["capital"]
        self.slip = config["slippage"] / 10000
        self.book = {}
        self.trades = []
        self.equity = [self.cash]
        self.skipped = self.stale = 0

    def enter(self, strategy, ranked, bars, condition, scale):
        # Reserve slots and cash in signal order BEFORE consulting next-session bars.
        c = self.config
        free = c["slots"] - len(self.book)
        available = self.cash
        equity = self.equity[-1]
        for symbol, plan in ranked:
            if symbol in self.book:
                continue
            budget = min(available, equity * c["allocation"] * scale / 100)
            if free <= 0 or budget < plan["entry"]:
                self.skipped += 1
                continue
            free -= 1
            available -= budget
            bar = bars.get(symbol)
            if not bar or bar[2] < plan["entry"]:
                continue
            price = round(max(bar[1], plan["entry"]) * (1 + self.slip), 2)
            if price >= plan["target"]:
                continue
            loss = price - plan["stop"] * (1 - self.slip)
            # Include delivery charges in the cash reservation even for day exits.
            rate = DELIVERY_STT + DELIVERY_STAMP + SERVICE_RATE * GST_MULTIPLIER
            max_qty = (budget - c["brokerage"] * GST_MULTIPLIER) / (price * (1 + rate))
            qty = int(min(max_qty, equity * c["risk"] * scale / 100 / loss))
            if qty < 1:
                self.skipped += 1
                continue
            fee = costs(price * qty, True, c["brokerage"])
            self.cash = round(self.cash - price * qty - fee, 2)
            self.book[symbol] = dict(symbol=symbol, strategy=strategy, signal=plan["day"], condition=condition,
                                     start=bar[0], qty=qty, entry=price, stop=plan["stop"],
                                     target=plan["target"], buyFee=fee, mark=price, age=0)
            if "broad" in plan:
                self.book[symbol].update(setupScore=plan["score"], broadScore=plan["broad"],
                                         scoreCoverage=plan["coverage"])

    def step(self, strategy, ranked, bars, last, condition=conditions.UNKNOWN, scale=1):
        if scale:
            self.enter(strategy, ranked, bars, condition, scale)
        self.settle(bars, last)

    def settle(self, bars, last=False, *, exit_overdue=False):
        broker = self.config["brokerage"]
        for symbol, pos in list(self.book.items()):
            pos["age"] += 1
            bar = bars.get(symbol)
            if not bar:
                self.stale += 1
                continue
            pos["mark"] = bar[4]
            # Forward accounts can miss the scheduled closing exit during a
            # data outage. Use the first observed open once it is overdue.
            fill = ((bar[1], "Overdue time exit") if exit_overdue and pos["age"] > self.config["days"]
                    else exit_price(pos, bar, self.config["days"], last))
            if not fill:
                continue
            raw, reason = fill
            price = round(raw * (1 - self.slip), 2)
            same = bar[0] == pos["start"]
            buy, sell = pos["qty"] * pos["entry"], pos["qty"] * price
            fees = round(costs(buy, True, broker, same) + costs(sell, False, broker, same), 2)
            pnl = round(sell - buy - fees, 2)
            self.cash = round(self.cash + sell + pos["buyFee"] - fees, 2)
            self.trades.append(dict(**pos, end=bar[0], exit=price, reason=reason, fees=fees, pnl=pnl))
            del self.book[symbol]
        self.equity.append(round(self.cash + sum(p["qty"] * p["mark"] for p in self.book.values()), 2))

    def report(self):
        values = [t["pnl"] for t in self.trades]
        wins, losses = [v for v in values if v > 0], [v for v in values if v < 0]

        def mean(items):
            return round(sum(items) / len(items), 2) if items else None

        groups = {}
        for label in conditions.LABELS:
            pnl = [t["pnl"] for t in self.trades if t.get("condition", conditions.UNKNOWN) == label]
            groups[label] = dict(trades=len(pnl), pnl=round(sum(pnl), 2), expectancy=mean(pnl),
                                 winRate=round(100 * sum(v > 0 for v in pnl) / len(pnl), 2) if pnl else None)
        return dict(**performance(self.equity), trades=self.trades, open=list(self.book.values()), byCondition=groups,
                    cash=self.cash, skipped=self.skipped, stale=self.stale,
                    factor=round(sum(wins) / -sum(losses), 3) if losses else None,
                    winRate=round(100 * len(wins) / len(values), 2) if values else None,
                    avgWin=mean(wins), avgLoss=mean(losses), expectancy=mean(values))


def performance(curve):
    peak, drawdown = curve[0], 0
    for value in curve:
        peak = max(peak, value)
        drawdown = min(drawdown, m.pct(value, peak))
    return dict(equity=curve, net=round(m.pct(curve[-1], curve[0]), 3), drawdown=round(drawdown, 3))


class Comparison:
    """Run the same ranked signals and exits under independent entry budgets."""
    def __init__(self, config):
        self.base = Portfolio(config)
        self.alternatives = {k: Portfolio(config) for k in conditions.POLICIES}

    def step(self, strategy, ranked, bars, last, label):
        self.base.step(strategy, ranked, bars, last, label)
        for name, account in self.alternatives.items():
            account.step(strategy, ranked, bars, last, label, conditions.POLICIES[name][label])

    def report(self):
        alternatives = {name: dict(**performance(account.equity), trades=len(account.trades),
                                   stale=account.stale, open=len(account.book))
                        for name, account in self.alternatives.items()}
        return dict(**self.base.report(), policies=alternatives)


def build_signals(info, config, members, earnings, index, first, last, progress=None):
    group, pair = config["universe"], config["strategies"]
    snapshots = members.get(group, {index[0][0]: m.GROUPS[group]})
    dates = sorted(snapshots)
    if dates[0] > index[first - 1][0]:
        raise ValueError("Membership history starts too late. Choose a later start date.")
    selected = set().union(*snapshots.values())
    broad = members.get("Nifty 500", {})
    detector = conditions.Detector(info["quotes"], broad)
    breadth_symbols = set().union(*broad.values()) if broad else set(m.GROUPS["Nifty 500"])
    symbols = sorted(selected | breadth_symbols)
    timeline = {b[0]: i for i, b in enumerate(index)}
    bars = [{} for _ in index]
    events = set()
    openings = [b[0] + "T09:15:00+05:30" for b in index]
    digest = hashlib.sha256()

    def record(value):
        digest.update(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())

    record([index, snapshots, earnings, broad or sorted(breadth_symbols), detector.vix])
    evaluate = "broad" in pair
    if evaluate:
        filings = scoring.filings()
        record([filings, {s: m.UNIVERSE[s][1] for s in symbols if s in m.UNIVERSE}])
    for symbol in symbols:
        rows = info["quotes"].get(symbol, [])
        record([symbol, rows])
        for row in rows:
            i = timeline.get(row[0])
            if i is not None and conditions.valid(row):
                bars[i][symbol] = row
        for stamp in earnings.get(symbol, []):
            i = bisect_right(openings, stamp)
            if 0 < i < len(index):
                events.add((symbol, i))
    needed = max(RULES[k].warmup for k in pair)
    history = {}
    signals = []
    shocks = []
    for i in range(last + 1):
        if progress and i % 10 == 0:
            progress("Calculating historical signals", 10 + 65*i//(last+1))
        # Missing sessions and possible splits reset the lookback going forward only.
        history, resets = conditions.advance(history, bars[i])
        shocks.extend(item for item in resets if item[0] in selected)
        if i < first - 1 or i == last:
            continue
        eligible = snapshots[dates[bisect_right(dates, index[i][0]) - 1]]
        ranked = {k: [] for k in pair}
        ready = 0
        releases = 0
        bench = index[i-20:i+1]
        reading = detector.measure(index[i+1-conditions.LIMITS["window"]:i+1], history, index[i][0])
        if evaluate:
            constituents = broad.get(reading["membership"], []) if broad else m.GROUPS["Nifty 500"]
            session = scoring.Session(bench, history, constituents, reading, filings)
            candidates = []
            dated = 0
        for symbol in eligible:
            rows = history.get(symbol, [])
            if len(rows) < needed:
                continue
            ready += 1
            event = (symbol, i) in events
            releases += event
            if rows[-1][4] <= sum(b[4] for b in rows[-50:]) / 50:
                continue
            plan = m.signal(rows, bench)
            if not 0 < plan["stop"] < plan["entry"]:
                continue
            order = {k: plan[k] for k in ("day", "entry", "stop", "target", "relative", "score")}
            if evaluate:
                values = session.factors(symbol, rows)
                order.update(scoring.scores(values), coverage=scoring.coverage(values))
                plan["broad"] = order["broad"]
                dated += values["fundamentals"] is not None
                candidates.append((symbol, order))
            for key in pair:
                if RULES[key].matches(rows, plan, event):
                    ranked[key].append((symbol, order))
        for key, choices in ranked.items():
            if ready < len(eligible) * MIN_COVERAGE:
                choices.clear()
            elif key == "broad":
                ranked[key] = scoring.rank(choices, key)
            else:
                choices.sort(key=lambda item: (-item[1]["relative"], item[0]))
        if evaluate:
            active = ready >= len(eligible) * MIN_COVERAGE
            ranked["samples"] = scoring.selections(candidates if active else [])
            ranked["dated"] = dated if active else 0
            ranked["candidates"] = len(candidates) if active else 0
        signals.append((ranked, bars[i+1], ready, releases if ready >= len(eligible) * MIN_COVERAGE else 0, reading))
    return signals, dict(fingerprint=digest.hexdigest(), shocks=shocks, historical=group in members,
                         universeSize=len(m.GROUPS[group]), warmup=needed, events=sum(s[3] for s in signals))


def score_study(config, signals):
    """Replay equal-size shortlists in independent accounts, with and without condition gates."""
    accounts = {gate: {key: Portfolio(config) for key in signals[0][0]["samples"]}
                for gate in ("All", *conditions.LABELS)}
    for i, (ranked, bars, _, _, reading) in enumerate(signals):
        label = reading["label"]
        for gate, group in accounts.items():
            for key, account in group.items():
                entries = ranked["samples"][key] if gate in ("All", label) else ()
                account.step(key, entries, bars, i == len(signals)-1, label)

    def stats(account):
        n = len(account.trades)
        perf = performance(account.equity)
        return dict(trades=n, net=perf["net"], drawdown=perf["drawdown"], open=len(account.book),
                    stale=account.stale, expectancy=round(sum(t["pnl"] for t in account.trades)/n, 2) if n else None)

    return dict(candidates=sum(s[0]["candidates"] for s in signals), dated=sum(s[0]["dated"] for s in signals),
                results={gate: {key: stats(a) for key, a in group.items()} for gate, group in accounts.items()})


def compare(info, raw, *, prepared=None, progress=None):
    config = settings(raw)
    members, earnings = sources()
    pair = config["strategies"]
    index = info.get("quotes", {}).get("NIFTY 50", [])
    dates = [b[0] for b in index]
    warmup = max(RULES[k].warmup for k in pair)
    first = max(warmup, bisect_left(dates, config["start"]))
    last = bisect_right(dates, config["end"] or "9999-12-31") - 1
    count = last - first + 1
    if count < 30:
        raise ValueError(f"Need 30 evaluation sessions after {warmup} warm-up sessions. Widen the dates or change strategies.")
    # Entry signals are independent of capital, risk, exits, costs and training split.
    key = (config["universe"], tuple(pair), first, last)
    if prepared is not None and prepared.get("key") == key:
        signals, coverage = prepared["value"]
    else:
        if prepared is not None:
            prepared.clear()
        signals, coverage = build_signals(info, config, members, earnings, index, first, last, progress)
        if prepared is not None:
            prepared.update(key=key, value=(signals, coverage))
    split = count * config["training"] // 100
    if "earnings" in pair and not (any(s[3] for s in signals[:split]) and any(s[3] for s in signals[split:])):
        raise ValueError("Need usable timestamped earnings in both training and held-out periods.")

    def period(start, end, prior=None):
        portfolios = {key: Comparison(config) for key in pair}
        forward = Comparison(config)
        folds = []
        boundaries = [start + (end - start) * j // 3 for j in range(4)]
        for j in range(start, end):
            ranked, bars, _, _, reading = signals[j]
            if prior:
                if j in boundaries:
                    # Expanding training window: no current-fold prices enter selection.
                    scores = {k: prior[k]["equity"][-1] * portfolios[k].base.equity[-1]
                              / config["capital"] ** 2 for k in pair}
                    leader = max(pair, key=scores.get)
                    stop = boundaries[len(folds) + 1]
                    folds.append(dict(through=dates[first+j-1], start=dates[first+j],
                                      end=dates[first+stop-1], leader=leader,
                                      returns={k: round((v-1)*100, 3) for k, v in scores.items()}))
                forward.step(leader, ranked[leader], bars, j == end - 1, reading["label"])
            for key, portfolio in portfolios.items():
                portfolio.step(key, ranked[key], bars, j == end - 1, reading["label"])
        window = index[first+start-1:first+end]
        benchmark = performance([round(config["capital"] * b[4] / window[0][4], 2) for b in window])
        if prior:
            portfolios["walk"] = forward
            for fold, a, b in zip(folds, boundaries, boundaries[1:]):
                base = forward.base.equity[a-start]
                fold["net"] = round(m.pct(forward.base.equity[b-start], base), 3) if base > 0 else None
        ready = [s[2] for s in signals[start:end]]
        study = score_study(config, signals[start:end]) if "broad" in pair else None
        return dict(dates=[b[0] for b in window], folds=folds, benchmark=benchmark, coverage=ready, study=study,
                    conditions=[s[4] for s in signals[start:end]],
                    paused=sum(n < coverage["universeSize"] * MIN_COVERAGE for n in ready),
                    results={k: v.report() for k, v in portfolios.items()})

    if progress:
        progress("Simulating training period", 76)
    training = period(0, split)
    if progress:
        progress("Testing later dates", 88)
    heldout = period(split, count, training["results"])
    return dict(version=VERSION, config=config, data=coverage, training=training, heldout=heldout,
                ranking=(dict(version=scoring.VERSION, profiles=scoring.PROFILES, top=scoring.TOP,
                              bands=scoring.BANDS) if "broad" in pair else None),
                conditions=dict(version=conditions.VERSION, limits=conditions.LIMITS,
                                historical="Nifty 500" in members, policies=conditions.POLICIES),
                assumptions=dict(benchmark="Nifty 50 price index", minCoverage=MIN_COVERAGE,
                                 order="Broad score first for Broad only; then 20-session relative strength descending, symbol ascending",
                                 entry="Next session, higher of trigger or open, cancel at target",
                                 exit="Gap at open, stop before target, time or period end at close",
                                 costs="NSE equity estimates v1, adverse slippage per side in bps"),
                rules={key: RULES[key].rule for key in pair}, snapshot=info["date"])
