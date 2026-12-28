"""Opt-in paper accounts. Only committed plans can consume a later daily bar."""
import datetime as dt
import json
import os
import tempfile
import threading
import uuid

from . import conditions, exits, market as m, portfolio as p, scoring


VERSION = "paper-1.0"
FILE = "automated.json"
lock = threading.Lock()


def version(strategy, rule=None):
    parts = [VERSION, p.VERSION]
    if strategy == "broad":
        parts.extend([scoring.VERSION, conditions.VERSION])
    if rule:
        parts.append(exits.VERSION)
    return " / ".join(parts)


def current_version(config):
    return version(config["strategy"], config.get("exitRule"))


def read():
    path = m.personal() / FILE
    return json.loads(path.read_bytes()) if path.exists() else {"rev": 0, "accounts": []}


def validate(state):
    """Reconcile cash, closed trades and open inventory before publishing/restoring."""
    if type(state["rev"]) is not int or not isinstance(state["accounts"], list):
        raise ValueError("Invalid automated portfolio data.")
    ids = set()
    for a in state["accounts"]:
        c = p.limits(a["config"])
        rule = exits.settings(a["config"].get("exitRule", {}))
        cash = c["capital"]
        realized = 0
        lots = {}
        levels = {}
        signals = {}
        for event in a["events"]:
            if event["kind"] == "Plan":
                key = event["symbol"], event["day"]
                if key in signals or event["saved"] >= opening(event["due"]) or event["day"] >= event["due"]:
                    raise ValueError("Invalid automated plan.")
                signals[key] = event
            if event["kind"] == "Update":
                symbol = event["symbol"]
                if symbol not in lots or lots[symbol][0] != event["qty"]:
                    raise ValueError("Invalid automated level update.")
                active = levels[symbol]
                if "stop" in event:
                    if (not rule.keys() & {"trail", "atr", "breakeven"}
                            or event["previous"] != active["stop"] or event["stop"] <= active["stop"]):
                        raise ValueError("Invalid automated trailing stop.")
                    active["stop"] = event["stop"]
                elif "extend" in rule and event.get("timeout") == c["days"]+rule["extend"] and "timeout" not in active:
                    active["timeout"] = event["timeout"]
                elif "momentum" in rule and event.get("weak") is True:
                    active["weak"] = True
                else:
                    raise ValueError("Invalid automated exit change.")
            if event["kind"] not in ("Buy", "Sell"):
                continue
            symbol, qty = event["symbol"], event["qty"]
            if type(qty) is not int or qty < 1:
                raise ValueError("Invalid automated quantity.")
            value = round(event["price"] * qty, 2)
            if event["kind"] == "Buy":
                plan = signals.pop((symbol, event["signal"]), None)
                if (not plan or plan["due"] != event["day"] or symbol in lots or not 0 < qty <= plan["qty"]
                        or round(value + event["fee"], 2) > plan["budget"]):
                    raise ValueError("Invalid automated entry.")
                lots[symbol] = (qty, event["price"], event["fee"])
                levels[symbol] = dict(stop=plan["stop"], target=plan["target"],
                                      **exits.initial(plan, rule, qty, event["price"]))
                cash = round(cash - value - event["fee"], 2)
            else:
                n, price, fee = lots.pop(symbol, (0, 0, 0))
                allocated = event.get("buyFee", fee)
                pnl = round(value - qty*price - allocated - event["fee"], 2)
                if (qty > n or not 0 <= allocated <= fee or pnl != event["pnl"]
                        or event.get("remaining", n-qty) != n-qty):
                    raise ValueError("Invalid automated exit.")
                if n > qty:
                    active = levels[symbol]
                    if qty != active.pop("partialQty", None):
                        raise ValueError("Invalid partial sale.")
                    active.pop("partialAt")
                    active["sold"] = qty
                    lots[symbol] = (n-qty, price, round(fee-allocated, 2))
                elif allocated != fee:
                    raise ValueError("Unallocated entry fees.")
                cash = round(cash + value - event["fee"], 2)
                realized = round(realized + pnl, 2)
        book = a["book"]
        fields = {"stop", "target", "threshold", "partialAt", "partialQty", "atrDistance", "sold", "timeout", "weak"}
        equity = round(cash + sum(lot["qty"] * lot["mark"] for lot in book.values()), 2)
        pending = {plan["symbol"] for plan in a["plans"]}
        for plan in a["plans"]:
            saved = signals.get((plan["symbol"], plan["day"]))
            if plan["day"] != a["last"] or saved != dict(plan, kind="Plan", at=plan["saved"]):
                raise ValueError("Unrecorded automated plan.")
        if (a["id"] in ids or cash != a["cash"] or realized != a["realized"] or cash < 0
                or (a.get("stopped") and (a["active"] or pending))
                or len(pending) != len(a["plans"]) or pending.intersection(book)
                or round(sum(plan["budget"] for plan in a["plans"]), 2) > cash
                or (a["daily"] and (a["daily"][-1]["day"] != a["last"] or a["daily"][-1]["equity"] != equity))
                or equity != a["equity"] or round(equity-c["capital"]-realized, 2) != a["unrealized"]
                or lots != {s: (v["qty"], v["entry"], v["buyFee"]) for s, v in book.items()}
                or any(levels[s] != {k: v[k] for k in fields if k in v} for s, v in book.items())
                or len(book) + len(a["plans"]) > c["slots"]):
            raise ValueError("Automated portfolio does not reconcile.")
        ids.add(a["id"])


def save(state):
    validate(state)
    state["rev"] += 1
    with tempfile.NamedTemporaryFile(dir=m.personal(), delete=False) as f:
        try:
            f.write(json.dumps(state, allow_nan=False, separators=(",", ":")).encode())
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(f.name, m.personal() / FILE)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)


def next_day(day):
    day = dt.date.fromisoformat(day) + dt.timedelta(days=1)
    while not m.trading_day(day):
        day += dt.timedelta(days=1)
    return day.isoformat()


def opening(day):
    return day + "T09:15:00+05:30"


def event(a, stamp, kind, **details):
    a["events"].append(dict(at=stamp, kind=kind, **details))


def candidates(view, config):
    strategy = config["strategy"]
    rule = p.RULES[strategy]
    group = m.GROUPS[config["universe"]]
    quotes = view.info["quotes"]
    dates = [b[0] for b in quotes["NIFTY 50"][-rule.warmup:]]
    sessions = set(dates)
    earnings = p.sources()[1] if strategy == "earnings" else {}
    choices = []
    ready = 0
    for symbol in group:
        stock = view.details.get(symbol)
        # Providers sometimes include extra stock-only dates. Align the long
        # high lookback to exactly the benchmark sessions used by the replay.
        rows = quotes.get(symbol, [])
        if rule.warmup > 51:
            rows = [b for b in rows if b[0] in sessions]
        else:
            rows = rows[-rule.warmup:]
        if (not stock or len(rows) < rule.warmup or [b[0] for b in rows] != dates
                or not all(conditions.valid(b) for b in rows)
                or any(max(abs(b[j]/a[4]-1) for j in (1, 4)) >= .30 for a, b in zip(rows, rows[1:]))):
            continue
        broad = stock.get("broad")
        if strategy == "broad" and not broad:
            continue
        ready += 1
        if rows[-1][4] <= sum(b[4] for b in rows[-50:])/50:
            continue
        released = any(opening(dates[-2]) <= t < opening(dates[-1]) for t in earnings.get(symbol, []))
        plan = {k: stock[k] for k in ("day", "entry", "stop", "target", "relative", "score", "price")}
        if broad:
            plan.update(broad=broad["total"], coverage=broad["coverage"])
        if (0 < plan["stop"] < plan["entry"] < plan["target"]
                and rule.matches(rows, {**stock, **plan}, released)):
            choices.append((symbol, plan))
    if ready < len(group) * p.MIN_COVERAGE:
        raise ValueError(f"Insufficient history: {ready}/{len(group)} stocks ready.")
    if strategy == "broad":
        return scoring.rank(choices, "broad")
    return sorted(choices, key=lambda item: (-item[1]["relative"], item[0]))


def size(plan, price, config):
    """Largest whole lot within both reserved cash and estimated loss after fees."""
    stop = round(plan["stop"] * (1-config["slippage"]/10000), 2)
    lo, hi = 0, int(plan["budget"]/price)
    while lo < hi:
        n = (lo + hi + 1)//2
        out = round(n*price + p.costs(n*price, True, config["brokerage"]), 2)
        loss = round(out - n*stop + p.costs(n*stop, False, config["brokerage"]), 2)
        if out <= plan["budget"] and loss <= plan["risk"]:
            lo = n
        else:
            hi = n-1
    return lo


def reserve(a, view, stamp, due):
    c = a["config"]
    available = a["cash"]
    free = c["slots"] - len(a["book"])
    if not free or available <= 0:
        return
    try:
        ranked = candidates(view, c)
    except ValueError as exc:
        event(a, stamp, "No plan", reason=str(exc))
        return
    for symbol, signal in ranked:
        if not free or available <= 0:
            break
        if symbol in a["book"]:
            continue
        budget = min(available, round(a["equity"]*c["allocation"]/100, 2))
        plan = dict(signal, symbol=symbol, saved=stamp, due=due, budget=budget,
                    risk=round(a["equity"]*c["risk"]/100, 2))
        plan["qty"] = size(plan, round(signal["entry"]*(1+c["slippage"]/10000), 2), c)
        if not plan["qty"]:
            continue
        rule = c.get("exitRule", {})
        if "atr" in rule:
            plan["atr"] = p.signal_atr(view.details[symbol])
        plan.update(exits.initial(plan, rule, plan["qty"], round(signal["entry"]*(1+c["slippage"]/10000), 2)))
        a["plans"].append(plan)
        event(a, stamp, "Plan", **plan)
        available = round(available-budget, 2)
        free -= 1
    if not a["plans"]:
        event(a, stamp, "No plan", reason="No eligible candidate within limits.")


def observe(view, symbol, reference, prior):
    rows = view.info["quotes"].get(symbol, [])
    if (symbol in view.info["failed"] or not rows or rows[-1][0] != view.info["date"]
            or not conditions.valid(rows[-1])):
        return None
    # A rebase must never apply old price levels to split-adjusted bars.
    old = next((b for b in reversed(rows) if b[0] == prior), None)
    if not old or abs(old[4]/reference-1) >= .02 or max(abs(rows[-1][i]/reference-1) for i in (1, 4)) >= .30:
        return None
    return rows[-1]


def execute(a, view, stamp):
    c, day = a["config"], view.info["date"]
    account = p.Portfolio(c)
    account.cash, account.book = a["cash"], a["book"]
    bars, stale = {}, []
    for symbol, lot in account.book.items():
        bar = observe(view, symbol, lot["mark"], lot["marked"])
        if bar:
            bars[symbol] = bar
            lot["marked"] = day
        else:
            stale.append(symbol)
            event(a, stamp, "Stale mark", symbol=symbol, day=day, reason="Missing or changed price history.")
    for plan in a["plans"]:
        symbol = plan["symbol"]
        bar = observe(view, symbol, plan["price"], plan["day"])
        reason = ""
        ambiguous = False
        if plan["due"] != day or plan["saved"] >= opening(day) or next_day(plan["day"]) != day:
            reason = "Missed session"
        elif not bar:
            reason = "Missing or changed price history"
        elif bar[2] < plan["entry"]:
            reason = "Trigger not reached"
        elif bar[1] < plan["entry"] and bar[3] <= plan["stop"]:
            reason, ambiguous = "Low may precede entry", True
        else:
            price = round(max(plan["entry"], bar[1])*(1+account.slip), 2)
            qty = min(plan["qty"], size(plan, price, c))
            if price >= plan["target"]:
                reason = "Gap or slippage reached target"
            elif not qty:
                reason = "Gap exceeds budget"
        if reason:
            event(a, stamp, "Expired", symbol=symbol, day=day, reason=reason, ambiguous=ambiguous,
                  signal=plan["day"], bar=bar)
            continue
        fee = p.costs(price*qty, True, c["brokerage"])
        account.cash = round(account.cash-price*qty-fee, 2)
        account.book[symbol] = dict(symbol=symbol, start=day, marked=day, signal=plan["day"],
                                    entry=price, qty=qty, buyFee=fee, stop=plan["stop"],
                                    target=plan["target"], age=0, mark=price,
                                    **exits.initial(plan, account.rule, qty, price))
        bars[symbol] = bar
    a["plans"] = []
    account.settle(bars, exit_overdue=True)
    for row in account.events:
        event(a, stamp, bar=bars[row["symbol"]], **row)
    a["realized"] = round(a["realized"]+account.realized, 2)
    a.update(cash=account.cash, equity=account.equity[-1], stale=stale,
             unrealized=round(account.equity[-1]-c["capital"]-a["realized"], 2))


def advance(a, view, stamp):
    info = view.info
    day = info.get("date")
    if (not day or day <= a["last"] or day < view.expected or info.get("provisional")
            or not m.trading_day(dt.date.fromisoformat(day)) or not a["active"]
            or a["version"] != current_version(a["config"])):
        return False
    due = next_day(day)
    if not day+"T16:00:00+05:30" <= info["scanned"] <= stamp < opening(due):
        return False
    before = a["equity"]
    if a["last"] and next_day(a["last"]) != day:
        event(a, stamp, "Gap", day=day, reason="Skipped sessions were not replayed.")
        missed = sum(a["last"] < b[0] < day and a["enabled"] < opening(b[0])
                     for b in info["quotes"]["NIFTY 50"])
        for lot in a["book"].values():
            lot["age"] += missed
    if a["enabled"] < opening(day):
        execute(a, view, stamp)
    elif a["book"]:
        a["stale"] = list(a["book"])
        event(a, stamp, "Skipped", day=day, reason="Resumed after session opened.")
    a["last"] = day
    a["daily"].append(dict(day=day, observed=info["scanned"], equity=a["equity"], cash=a["cash"],
                           pnl=round(a["equity"]-before, 2), stale=a["stale"]))
    if not a["stale"]:
        reserve(a, view, stamp, due)
    return True


def process(view):
    with lock:
        state = read()
        stamp = m.now().isoformat()
        changed = False
        for a in state["accounts"]:
            changed |= advance(a, view, stamp)
        if changed:
            save(state)
        return changed


def report(state, selected=""):
    result = []
    for a in state["accounts"]:
        if selected:
            if selected == a["id"]:
                return a
            continue
        current = a["version"] == current_version(a["config"])
        result.append(dict(a, current=current, events=a["events"][-50:]))
    if selected:
        raise ValueError("Unknown automated portfolio.")
    return dict(rev=state["rev"], accounts=result)


def change(payload, view):
    with lock:
        state = read()
        if payload.get("rev") != state["rev"]:
            raise ValueError("Automated portfolios changed. Refresh and try again.")
        action = payload.get("action")
        stamp = m.now().isoformat()
        if action == "start":
            strategy, group = payload["strategy"], payload["universe"]
            if strategy not in p.RULES or group not in m.GROUPS:
                raise ValueError("Select a supported strategy and index.")
            if strategy == "earnings" and not p.sources()[1]:
                raise ValueError("Post-earnings requires dated releases.")
            config = dict(p.limits(payload), strategy=strategy, universe=group)
            rule = exits.settings(payload.get("exitRule", {}))
            if rule:
                config["exitRule"] = rule
            if any(not a.get("stopped") and a["config"] == config and a["version"] == current_version(config)
                   for a in state["accounts"]):
                raise ValueError("This portfolio already exists. Choose different settings or resume it.")
            capital = config["capital"]
            a = dict(id=uuid.uuid4().hex, config=config, name=p.RULES[strategy].name,
                     version=current_version(config), active=True, enabled=stamp, last="", book={}, plans=[],
                     cash=capital, equity=capital, realized=0, unrealized=0, daily=[], events=[], stale=[])
            state["accounts"].append(a)
            event(a, stamp, "Started")
        else:
            a = next((a for a in state["accounts"] if a["id"] == payload.get("id")), None)
            if not a:
                raise ValueError("Unknown automated portfolio.")
            if action in ("stop", "delete"):
                if payload.get("confirmed") is not True:
                    raise ValueError("Confirm this action first.")
                if action == "delete":
                    state["accounts"].remove(a)
                else:
                    if a.get("stopped"):
                        raise ValueError("This portfolio has already stopped.")
                    # Freeze at recorded marks. Stopping is never a simulated sale.
                    for plan in a["plans"]:
                        event(a, stamp, "Cancelled", symbol=plan["symbol"], signal=plan["day"],
                              day=plan["due"], reason="Portfolio stopped")
                    a.update(active=False, stopped=stamp, plans=[])
                    event(a, stamp, "Stopped", reason="Final balances frozen at last recorded marks.")
                save(state)
                return report(state)
            if a.get("stopped") or action != ("pause" if a["active"] else "resume"):
                raise ValueError("Invalid automated portfolio action.")
            if a["version"] != current_version(a["config"]):
                raise ValueError("Rule version changed. Start a new portfolio.")
            a["active"] = action == "resume"
            if a["active"]:
                a["enabled"] = stamp
                event(a, stamp, "Resumed")
                if a["plans"] and stamp >= opening(a["plans"][0]["due"]):
                    for plan in a["plans"]:
                        event(a, stamp, "Expired", symbol=plan["symbol"], signal=plan["day"],
                              day=plan["due"], reason="Paused at open")
                    a["plans"] = []
            else:
                # A pause during a trading session disarms even a pre-open plan.
                if a["plans"] and stamp >= opening(a["plans"][0]["due"]):
                    event(a, stamp, "Cancelled", reason="Paused after open.")
                    a["plans"] = []
                event(a, stamp, "Paused")
        advance(a, view, stamp)
        save(state)
        return report(state)
