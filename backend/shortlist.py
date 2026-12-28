"""Next-session research plans. No fills, orders or writes to either trading book."""
import datetime as dt
import hashlib
import json
import math
import statistics
import tempfile
from collections import Counter
from pathlib import Path

from . import conditions, exits, forward, market as m, news, portfolio as p, scoring


VERSION = "shortlist-1.0"
FILE = "shortlists.json"
DEFAULT = dict(strategy="baseline", universe="Nifty 500", sectorLimit=1, correlation=80)
COST = dict(slippage=5, brokerage=0)
DAYS = 7
MIN_TURNOVER = 5  # crore rupees


def settings(raw):
    if (not isinstance(raw, dict) or raw.keys()-{"exitRule", "avoidEvents"} != DEFAULT.keys()
            or raw.get("avoidEvents", "") not in ("", "Results", "All")
            or not isinstance(raw["strategy"], str) or raw["strategy"] not in p.RULES
            or not isinstance(raw["universe"], str) or raw["universe"] not in m.GROUPS
            or type(raw["sectorLimit"]) is not int or not 1 <= raw["sectorLimit"] <= 5
            or type(raw["correlation"]) is not int or raw["correlation"] not in (0, 60, 70, 80, 90)):
        raise ValueError("Choose a valid strategy, universe and exposure limits.")
    rule = exits.settings(raw.get("exitRule", {}))
    config = {k: raw[k] for k in DEFAULT}
    if rule:
        config["exitRule"] = rule
    if raw.get("avoidEvents"):
        config["avoidEvents"] = raw["avoidEvents"]
    return config


def levels(signal):
    """Highest execution price before fees preserving 1.5:1 gross reward/risk."""
    stop, target = signal["stop"], signal["target"]
    limit = (2*round(target*100) + 3*round(stop*100)) // 5 / 100
    return dict(entry=signal["entry"], limit=limit, stop=stop, target=target,
                first=round(2*signal["entry"]-stop, 2))


def buy(price):
    return round(price*(1+COST["slippage"]/10000), 2)


def proceeds(price, qty):
    value = qty*round(price*(1-COST["slippage"]/10000), 2)
    return round(value-p.costs(value, False, 0), 2)


def expense(price, qty):
    return round(qty*price+p.costs(qty*price, True, 0), 2)


def trigger(plan, bar):
    if bar[2] < plan["entry"]:
        return None, "Trigger not reached"
    price = buy(max(bar[1], plan["entry"]))
    if price > plan["limit"]:
        return None, "Skipped: gap or slippage above maximum entry"
    if bar[1] < plan["entry"] and bar[3] <= plan["stop"]:
        return None, "Skipped: stop may have preceded trigger"
    return price, "Trigger reached within limit"


def turnover(rows):
    return statistics.median(b[4]*b[5] for b in rows[-20:])/1e7


def evidence(view, symbol, setup, rule=None):
    """Same stock and chart setup, not a replay of today's cross-sectional rank."""
    quotes = view.info["quotes"]
    index = quotes["NIFTY 50"][-(252+50):]
    bars = {b[0]: b for b in quotes[symbol] if conditions.valid(b)}
    rows = []
    returns = []
    plan = account = None
    rule = rule or {}
    for i, session in enumerate(index):
        bar = bars.get(session[0])
        if not bar or (rows and max(abs(bar[j]/rows[-1][4]-1) for j in (1, 4)) >= .30):
            rows = []
            plan = account = None
        if not bar:
            continue
        rows.append(bar)
        if plan:
            price, _ = trigger(plan, bar)
            if price:
                # One reference lot; use the same fee allocation and exit engine as paper accounts.
                account = p.Portfolio(dict(COST, capital=100*price, days=DAYS, exitRule=rule))
                fee = p.costs(100*price, True, 0)
                account.cash = -fee
                account.book[symbol] = dict(symbol=symbol, signal=rows[-2][0], entry=price,
                                            start=bar[0], age=0, qty=100, buyFee=fee, mark=price,
                                            stop=plan["stop"], target=plan["target"],
                                            **exits.initial(plan, rule, 100, price))
            plan = None
        if account:
            account.settle({symbol: bar})
            if account.book:
                continue
            paid = account.config["capital"]+account.events[0]["fee"]
            returns.append(100*account.realized/paid)
            account = None
        if len(rows) >= 51 and i < len(index)-1 and turnover(rows) >= MIN_TURNOVER:
            s = m.signal(rows[-51:], index[i-50:i+1])
            if s["setup"] == setup and s["price"] > s["sma50"] and s["stop"] > 0:
                plan = levels(s)
                if "atr" in rule:
                    plan["atr"] = p.signal_atr(s)
    n = len(returns)
    return dict(start=index[50][0], end=index[-1][0], count=n, insufficient=n < 20,
                win=round(100*sum(r > 0 for r in returns)/n, 1) if n else None,
                mean=round(statistics.mean(returns), 2) if n else None)


def returns(view, symbol):
    rows = view.info["quotes"].get(symbol, [])[-21:]
    dates = view.info["quotes"]["NIFTY 50"][-21:]
    if (symbol in view.info["failed"] or [b[0] for b in rows] != [b[0] for b in dates]
            or not all(conditions.valid(b) for b in rows)):
        return None
    values = [b[4]/a[4]-1 for a, b in zip(rows, rows[1:])]
    return values if len(set(values)) > 1 and max(map(abs, values)) < .30 else None


def rank(view, config):
    choices = []
    for symbol, signal in forward.candidates(view, config):
        stock = view.details[symbol]
        liquidity = turnover(stock["rows"])
        volatility = stock["riskScore"]
        plan = levels(signal)
        price = buy(plan["entry"])
        if liquidity < MIN_TURNOVER or volatility is None or price > plan["limit"]:
            continue
        paid = expense(price, 100)
        ratio = (proceeds(plan["target"], 100)-paid)/(paid-proceeds(plan["stop"], 100))
        if ratio < 1.25:
            continue
        score = signal["broad"] if config["strategy"] == "broad" else signal["score"]
        points = (score*.5 + min(20, max(0, 10+signal["relative"]))
                  + (100-volatility)*.1 + min(10, 5*math.log10(liquidity)) + min(10, 5*ratio))
        choices.append(dict(plan, symbol=symbol, sector=stock["sector"], price=stock["price"],
                            score=score, points=round(points, 3), relative=signal["relative"],
                            setup=stock["setup"], volatility=volatility, turnover=round(liquidity, 2),
                            upside=round(m.pct(plan["target"], price), 2)))
    return sorted(choices, key=lambda x: (-x["points"], x["symbol"]))


def select(view, config, desk, lots, cash, scale, excluded=()):
    held = {lot["symbol"] for lot in lots}
    sectors = Counter(m.UNIVERSE[s][1] for s in held if s in m.UNIVERSE)
    cap = config["correlation"]
    peers = [returns(view, s) for s in sorted(held)] if cap else []
    if cap and None in peers:
        return [], "Missing return history for an open holding. Cannot check correlation."
    plans = []
    rejected = Counter()
    risk = round(desk["capital"]*desk["risk"]*scale/100, 2)
    allocation = round(desk["capital"]*desk["allocation"]*scale/100, 2)
    for plan in rank(view, config):
        s, sector = plan["symbol"], plan["sector"]
        if s in excluded:
            rejected["scheduled events"] += 1
            continue
        if s in held or sectors[sector] >= config["sectorLimit"]:
            rejected["already held or sector limit"] += 1
            continue
        if cap:
            series = returns(view, s)
            if not series or any(statistics.correlation(series, other) >= cap/100 for other in peers):
                rejected["correlated or missing returns"] += 1
                continue
        qty = None
        if desk["capital"]:
            qty = forward.size(dict(plan, budget=min(cash, allocation), risk=risk), plan["limit"], COST)
            if qty < 1:
                rejected["insufficient cash, allocation or risk allowance"] += 1
                continue
        units = qty or 100
        cost = expense(plan["limit"], units)
        loss = round(cost-proceeds(plan["stop"], units), 2)
        reward = round(proceeds(plan["target"], units)-cost, 2)
        if qty:
            cash = round(cash-cost, 2)
        rule = config.get("exitRule", {})
        if "atr" in rule:
            plan["atr"] = p.signal_atr(view.details[s])
        levels_at_trigger = exits.initial(plan, rule, units, buy(plan["entry"]))
        if "partialQty" in levels_at_trigger:
            count = levels_at_trigger["partialQty"]
            reward = round(proceeds(plan["first"], count)+proceeds(plan["target"], units-count)-cost, 2)
            if qty is None:
                levels_at_trigger.pop("partialQty")
        plan.update(levels_at_trigger)
        plan.update(qty=qty, cost=cost if qty else None, loss=loss if qty else None,
                    ratio=round(reward/loss, 2), history=evidence(view, s, plan["setup"], rule))
        plans.append(plan)
        held.add(s)
        sectors[sector] += 1
        if cap:
            peers.append(series)
        if len(plans) == 5:
            break
    reason = "; ".join(f"{n} {key}" for key, n in rejected.items())
    return plans, reason or ("" if plans else "No setup passed the strategy, liquidity and reward/risk checks.")


def build(view, config, desk, lots, clock):
    info = view.info
    day = info.get("date")
    stamp = clock.isoformat()
    if (not day or info.get("provisional") or day != view.expected
            or not m.trading_day(dt.date.fromisoformat(day))
            or not day+"T16:00:00+05:30" <= info["scanned"] <= stamp):
        return dict(plans=[], reason="A confirmed close is missing or stale. Run a closing scan.", eligible=False)
    due = forward.next_day(day)
    if stamp >= forward.opening(due):
        return dict(plans=[], reason="The next session has opened. Review saved plans or wait for a new close.",
                    eligible=False, due=due)
    cash = round(desk["capital"] + sum((1 if t["side"] == "Sell" else -1)*t["price"]*t["qty"]-t["fees"]
                                      for t in desk["fills"] if not t["paper"]), 2)
    condition = view.market["condition"] or {}
    label = condition.get("label", conditions.UNKNOWN)
    scale = conditions.POLICIES["scaled"][label]
    plans = []
    if label == conditions.UNKNOWN:
        reason = "Market conditions unavailable. " + " ".join(condition.get("problems", []))
    elif not scale:
        reason = "Bearish market. The scaled exposure rule blocks new long plans."
    elif desk["capital"] and cash <= 0:
        reason = "No available cash in the actual book."
    else:
        try:
            excluded = set()
            avoid = config.get("avoidEvents")
            if avoid:
                window = DAYS+config.get("exitRule", {}).get("extend", 0)
                calendar = news.upcoming(clock, due, window)
                if any(avoid == "All" or k == "NSE meetings" for k in calendar["problems"]):
                    raise ValueError("Event calendar unavailable or stale. Refresh News before screening.")
                excluded = {x["symbol"] for x in calendar["events"] if due <= x["day"] <= calendar["end"]
                            and (avoid == "All" or x["kind"] == avoid)}
            plans, reason = select(view, config, desk, lots, cash, scale, excluded)
        except ValueError as exc:
            reason = str(exc)
    result = dict(eligible=True, day=day, due=due, condition=label, scale=scale, config=config,
                  rule=p.RULES[config["strategy"]].rule,
                  version=" / ".join((VERSION, p.VERSION, conditions.VERSION, scoring.VERSION)),
                  plans=plans, reason=reason, cash=cash if desk["capital"] else None,
                  limits={k: desk[k] for k in ("capital", "risk", "allocation")})
    if config.get("exitRule"):
        result["version"] += " / "+exits.VERSION
    return dict(result, id=fingerprint(result))


def fingerprint(result):
    contents = {k: v for k, v in result.items() if k not in ("id", "saved")}
    return hashlib.sha256(json.dumps(contents, sort_keys=True, allow_nan=False).encode()).hexdigest()


def read():
    path = m.personal()/FILE
    return json.loads(path.read_bytes()) if path.exists() else dict(rev=0, config=DEFAULT, lists=[])


def validate(state):
    settings(state["config"])
    if type(state["rev"]) is not int or not isinstance(state["lists"], list):
        raise ValueError("Invalid shortlist archive.")
    ids = set()
    for item in state["lists"]:
        settings(item["config"])
        plans = item["plans"]
        if (p.day(item["day"]) >= p.day(item["due"]) or item["saved"] >= forward.opening(item["due"])
                or item["id"] in ids or item["id"] != fingerprint(item) or not item["version"] or len(plans) > 5
                or len({x["symbol"] for x in plans}) != len(plans)
                or any(not 0 < x["stop"] < x["entry"] <= x["limit"] < x["target"] for x in plans)):
            raise ValueError("Invalid saved shortlist.")
        ids.add(item["id"])


def save(state, config, result, clock):
    """Called under the server write lock. Identical results keep their original timestamps."""
    changed = state["config"] != config
    if (result["eligible"] and clock.isoformat() < forward.opening(result["due"])
            and state.get("latest") != result["id"]):
        if not any(item["id"] == result["id"] for item in state["lists"]):
            state["lists"].append(dict(result, saved=clock.isoformat()))
        state["latest"] = result["id"]
        changed = True
    if changed:
        state.update(config=config, rev=state["rev"]+1)
        validate(state)
        with tempfile.NamedTemporaryFile(dir=m.personal(), delete=False) as file:
            temp = Path(file.name)
            try:
                file.write(json.dumps(state, allow_nan=False, separators=(",", ":")).encode())
                file.close()
                temp.replace(m.personal()/FILE)
            finally:
                temp.unlink(missing_ok=True)


def review(item, view, desk):
    """Join by the original signal and eligible session. Never mutate a saved list."""
    due = item["due"]
    if (view.info.get("date", "") < due or view.info.get("provisional")
            or view.info["scanned"] < due+"T16:00:00+05:30" or view.info["scanned"] > m.now().isoformat()):
        return {}
    accounts = forward.read()["accounts"]
    checks = {}
    for plan in item["plans"]:
        s = plan["symbol"]
        rows = view.info["quotes"].get(s, [])
        prior = next((b for b in reversed(rows) if b[0] == item["day"]), None)
        bar = next((b for b in reversed(rows) if b[0] == due), None)
        status = "Missing or revised session data"
        if (bar and prior and prior[4] > 0 and conditions.valid(bar) and abs(prior[4]/plan["price"]-1) < .02
                and max(abs(bar[j]/prior[4]-1) for j in (1, 4)) < .30
                and not (view.info["date"] == due and s in view.info["failed"])):
            _, status = trigger(plan, bar)
        matches = []
        for a in accounts:
            events = [e for e in a["events"] if e.get("symbol") == s]
            for i, e in enumerate(events):
                if e["kind"] == "Buy" and e["signal"] == item["day"] and e["day"] == due:
                    sales = []
                    for t in events[i+1:]:
                        if t["kind"] == "Buy":
                            break
                        if t["kind"] == "Sell":
                            sales.append(t)
                    matches.append(dict(name=a["name"]+" · "+a["id"][:8], price=e["price"], qty=e["qty"],
                                        exitRule=a.get("config", {}).get("exitRule", {}),
                                        days=a.get("config", {}).get("days", DAYS),
                                        remaining=e["qty"]-sum(t.get("qty", e["qty"]) for t in sales),
                                        pnl=round(sum(t["pnl"] for t in sales), 2) if sales else None))
        for t in desk["fills"]:
            if t["paper"] and t["side"] == "Buy" and t["day"] == due and t["symbol"] == s:
                matches.append(dict(name="Manual paper · same date", price=t["price"], qty=t["qty"], pnl=None))
        checks[s] = dict(status=status, matches=matches)
    return checks
