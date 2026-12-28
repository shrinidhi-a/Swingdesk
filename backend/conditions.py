"""Market conditions at a completed NSE close. Shared by Overview and portfolio replay."""
from bisect import bisect_right

from . import market as m


VERSION = "conditions-1.0"
UNKNOWN = "Insufficient data"
LABELS = ("Bullish", "Sideways", "Bearish", UNKNOWN)
LIMITS = dict(window=50, coverage=90, weak=40, strong=60, lowVix=15, highVix=20, votes=2)
POLICIES = {
    "scaled": {"Bullish": 1, "Sideways": .5, "Bearish": 0, UNKNOWN: 0},
    "bullish": {"Bullish": 1, "Sideways": 0, "Bearish": 0, UNKNOWN: 0},
}


def valid(row):
    return row[5] > 0 and 0 < row[3] <= min(row[1], row[4]) <= max(row[1], row[4]) <= row[2]


def advance(history, bars):
    """A missing price breaks continuity. Restart on potential corporate actions."""
    current, shocks = {}, []
    for symbol, row in bars.items():
        rows = history.get(symbol, [])
        if rows and max(abs(row[j] / rows[-1][4] - 1) for j in (1, 4)) >= .30:
            shocks.append([symbol, row[0]])
            rows = []
        rows.append(row)
        current[symbol] = rows
    return current, shocks


def as_of(sorted_dates, date):
    i = bisect_right(sorted_dates, date)
    return sorted_dates[i-1] if i else None


def vote(value, low, high):
    return 1 if value >= high else -1 if value <= low else 0


class Detector:
    def __init__(self, quotes, snapshots):
        self.snapshots = snapshots
        self.member_dates = sorted(snapshots)
        self.vix = {b[0]: b[4] for b in quotes.get("INDIA VIX", []) if b[4] > 0}
        self.vix_dates = sorted(self.vix)

    def measure(self, index, history, expected):
        """Index ends at the signal close; history contains only consecutive bars to that date."""
        date = index[-1][0] if index else None
        vix_date = as_of(self.vix_dates, date) if date else None
        vix = self.vix.get(vix_date) if date and vix_date == date else None
        membership = as_of(self.member_dates, date) if date else None
        members = self.snapshots.get(membership, []) if self.snapshots else m.GROUPS["Nifty 500"]
        total = len(m.GROUPS["Nifty 500"])
        up = down = above = count = 0
        window = LIMITS["window"]
        for symbol in members:
            rows = history.get(symbol)
            if not rows or len(rows) < window or rows[-1][0] != date:
                continue
            close, prior = rows[-1][4], rows[-2][4]
            count += 1
            up += close > prior
            down += close < prior
            above += round(close * window, 2) > round(sum(b[4] for b in rows[-window:]), 2)
        flat = count - up - down
        breadth = 100 * (up + flat / 2) / count if count else None
        participation = 100 * above / count if count else None
        close = index[-1][4] if index else None
        fast = slow = None
        problems = []
        if date != expected:
            problems.append(f"Expected the Nifty close for {expected}.")
        if len(index) < window or any(b[4] <= 0 for b in index[-window:]):
            problems.append(f"Need {window} Nifty 50 sessions.")
        else:
            fast = round(sum(b[4] for b in index[-20:]) / 20, 6)
            slow = round(sum(b[4] for b in index[-window:]) / window, 6)
        if vix is None:
            problems.append("India VIX is missing for this close.")
        if self.snapshots and not membership:
            problems.append("No dated Nifty 500 list for this close.")
        if count * 100 < total * LIMITS["coverage"]:
            problems.append(f"Need {LIMITS['coverage']}% Nifty 500 coverage.")
        label, score, votes = UNKNOWN, None, {}
        if not problems:
            votes = dict(trend=1 if close > fast > slow else -1 if close < fast < slow else 0,
                         vix=-vote(vix, LIMITS["lowVix"], LIMITS["highVix"]),
                         breadth=vote(breadth, LIMITS["weak"], LIMITS["strong"]),
                         participation=vote(participation, LIMITS["weak"], LIMITS["strong"]))
            score = sum(votes.values())
            label = "Bullish" if score >= LIMITS["votes"] else "Bearish" if score <= -LIMITS["votes"] else "Sideways"
        return dict(label=label, score=score, votes=votes, problems=problems, date=date,
                    prior=index[-2][0] if len(index) > 1 else None, vixDate=vix_date,
                    membership=membership, close=close, sma20=fast, sma50=slow, vix=vix,
                    up=up, down=down, flat=flat, above=above, count=count, total=total,
                    breadth=breadth, participation=participation)


def closing_history(info, symbols):
    quotes = info["quotes"]
    index = [b for b in quotes.get("NIFTY 50", []) if b[0] <= info["date"]][-51:]
    sessions = {b[0]: {} for b in index}
    for symbol in symbols:
        for row in reversed(quotes.get(symbol, [])):
            if not index or row[0] < index[0][0]:
                break
            if row[0] in sessions and valid(row):
                sessions[row[0]][symbol] = row
    history = {}
    for bars in sessions.values():
        history, _ = advance(history, bars)
    return index, history


def current(info, expected, snapshots, closing=None):
    detector = Detector(info["quotes"], snapshots)
    index, history = closing or closing_history(info, info["quotes"].keys() - m.INDICES.keys())
    reading = detector.measure(index, history, expected)
    return dict(**reading, version=VERSION, limits=LIMITS, expected=expected)
