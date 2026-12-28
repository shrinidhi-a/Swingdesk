"""Exit decisions from completed daily bars. Changes at the close apply next session."""

VERSION = "exits-1.0"
# Default, minimum, maximum, integer only. Each experiment changes one rule.
PARAMS = {
    "trail": (3, .1, 20, False),
    "partial": (50, 1, 99, True),
    "breakeven": (1, .1, 1.9, False),
    "atr": (2, .1, 10, False),
    "extend": (5, 1, 30, True),
    "momentum": (2, 1, 10, True),
}


def settings(raw, *, study=False):
    if (not isinstance(raw, dict) or raw.keys() - PARAMS.keys()
            or (not study and len(raw) > 1)):
        raise ValueError("Choose a supported exit policy.")
    result = {}
    for key, (default, low, high, integer) in PARAMS.items():
        if study or key in raw:
            value = raw.get(key, default)
            if (type(value) not in (int, float) or not low <= value <= high
                    or (integer and type(value) is not int) or round(value, 2) != value):
                raise ValueError(f"Invalid {key} exit setting: expected {low} to {high}.")
            result[key] = value
    return result


def initial(plan, rule, qty, price):
    """Extra state for a saved plan or a filled lot. Recalculate after entry gaps."""
    if "partial" in rule:
        level = round(2*plan["entry"]-plan["stop"], 2)
        count = qty*rule["partial"]//100 if qty else 0
        if count and price < level < plan["target"]:
            return dict(partialAt=level, partialQty=count)
    if "atr" in rule:
        return dict(atrDistance=round(plan["atr"]*rule["atr"], 4))
    if "breakeven" in rule or "extend" in rule:
        return dict(threshold=round(price + rule.get("breakeven", 1)*(price-plan["stop"]), 2))
    return {}


def decide(pos, bar, days, rule, last=False, overdue=False):
    """Return ordered sales and a possible next-session change. Age includes this bar."""
    day, opening, high, low, close, _ = bar
    remaining = pos["qty"]
    stop, target = pos["stop"], pos["target"]
    timeout = pos.get("timeout", days)
    sales = []

    def sell(price, reason, qty=None, ambiguous=False):
        nonlocal remaining
        qty = remaining if qty is None else qty
        remaining -= qty
        sales.append(dict(raw=price, reason=reason, qty=qty, ambiguous=ambiguous))
        return sales, None

    pending = pos.get("partialQty", 0)
    if day != pos["start"]:
        if pos.get("weak"):
            return sell(opening, "Weak momentum")
        if overdue and pos["age"] > timeout:
            return sell(opening, "Overdue time exit")
        if opening <= stop:
            return sell(opening, "Gap down")
        if opening >= target:
            return sell(opening, "Gap up")
        if pending and opening >= pos["partialAt"]:
            sell(opening, "Partial at open", pending)
            pending = 0
    touched = pending and high >= pos["partialAt"]
    if low <= stop:
        return sell(stop, "Stop", ambiguous=bool(touched or high >= target))
    if touched:
        sell(pos["partialAt"], "Partial at 1R", pending)
    if high >= target:
        return sell(target, "Target")
    change = None
    if pos["age"] >= timeout:
        if ("extend" in rule and pos["age"] == days and close >= pos["threshold"]):
            change = dict(reason="Strong close", timeout=days+rule["extend"], previous=days)
        else:
            return sell(close, "Extended time" if timeout > days else "Time")
    if last:
        return sell(close, "Period end")

    # Never use this bar's close to decide whether this bar hit an adjusted stop.
    new_stop = stop
    if "trail" in rule:
        new_stop = round(close*(1-rule["trail"]/100), 2)
    elif "atr" in rule:
        new_stop = round(close-pos["atrDistance"], 2)
    elif "breakeven" in rule and close >= pos["threshold"]:
        new_stop = pos["entry"]
    elif "momentum" in rule:
        pos["declines"] = pos.get("declines", 0)+1 if close < pos["mark"] else 0
        if pos["declines"] >= rule["momentum"]:
            change = dict(reason="Weak momentum · sell next open", weak=True)
    if new_stop > stop:
        reason = "Breakeven" if "breakeven" in rule else "ATR trail" if "atr" in rule else "Trailing stop"
        change = dict(reason=reason, previous=stop, stop=new_stop)
    if change:
        for key in ("timeout", "weak", "stop"):
            if key in change:
                pos[key] = change[key]
    return sales, change
