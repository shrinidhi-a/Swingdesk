"""Experimental, closing-session ranking. Never read live company ratios here."""
import datetime as dt
import json
import math
from bisect import bisect_left
from collections import defaultdict

from . import market as m


VERSION = "broad-1.0"
WEIGHTS = dict(momentum=20, relative=15, volume=15, fundamentals=15, sector=10,
               breakout=10, market=10, liquidity=5)
PROFILES = {
    "broad": WEIGHTS,
    "momentumTilt": dict(WEIGHTS, momentum=25, sector=5),
    "sectorTilt": dict(WEIGHTS, momentum=15, sector=15),
}
BANDS = ("Below 50", "50 to <65", "65 to <80", "80 to 100")
TOP = 5


def validate(weights):
    if (not isinstance(weights, dict) or weights.keys() != WEIGHTS.keys()
            or any(type(v) is not int or v < 0 for v in weights.values())
            or sum(weights.values()) != 100):
        raise ValueError("Score weights must cover all eight factors and total 100 whole points.")


for profile in PROFILES.values():
    validate(profile)


def filings():
    """Optional point-in-time snapshots, sorted by the instant of public release."""
    path = m.personal() / "fundamentals.json"
    try:
        if not path.exists():
            return {}
        result = {}
        for symbol, records in json.loads(path.read_text()).items():
            if not symbol or not isinstance(records, list) or not records:
                raise ValueError
            rows = {}
            for record in records:
                raw = record["published"]
                stamp = dt.datetime.fromisoformat(raw)
                if stamp.tzinfo is None or "T" not in raw:
                    raise ValueError
                key = stamp.astimezone(m.IST).isoformat(timespec="microseconds")
                values = (record["roe"], record["salesGrowth"])
                if key in rows or any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
                    raise ValueError
                rows[key] = values
            result[symbol] = sorted(rows.items())
        return result
    except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError) as exc:
        raise ValueError("Check timestamps and numeric ratios in fundamentals.json.") from exc


def published(rows, date):
    if not rows:
        return None
    i = bisect_left(rows, (date + "T15:30:00.000000+05:30",))
    if not i:
        return None
    stamp, values = rows[i-1]
    if (dt.date.fromisoformat(date) - dt.date.fromisoformat(stamp[:10])).days > 180:
        return None
    return stamp, values


def clip(x):
    return min(1, max(0, x))


def sector_returns(history, members, benchmark):
    groups = defaultdict(list)
    for symbol in sorted(members):
        rows = history.get(symbol)
        if rows and len(rows) >= 51 and symbol in m.UNIVERSE:
            groups[m.UNIVERSE[symbol][1]].append(m.pct(rows[-1][4], rows[-21][4]))
    return {sector: sum(values) / len(values) - benchmark
            for sector, values in groups.items() if len(values) >= 3}


class Session:
    def __init__(self, index, history, members, reading, releases):
        self.date = index[-1][0]
        self.benchmark = m.pct(index[-1][4], index[-21][4])
        self.sectors = sector_returns(history, members, self.benchmark)
        self.market = {"Bullish": 1, "Sideways": .5, "Bearish": 0}.get(reading["label"])
        self.releases = releases

    def factors(self, symbol, rows, evidence=None):
        """None means no evidence, distinct from zero."""
        _, _, high, low, close, volume = rows[-1]
        momentum = m.pct(close, rows[-21][4])
        relative = momentum - self.benchmark
        sector = self.sectors.get(m.UNIVERSE[symbol][1]) if symbol in m.UNIVERSE else None
        prior = rows[-21:-1]
        distance = m.pct(close, max(b[2] for b in prior))
        location = (close - low) / (high - low) if high > low else .5
        multiple = 20 * volume / sum(b[5] for b in prior)
        turnover = up = total = 0
        prev = prior[0][4]
        for bar in rows[-20:]:
            price, size = bar[4], bar[5]
            turnover += price * size
            total += size
            up += size if price > prev else size / 2 if price == prev else 0
            prev = price
        crore = turnover / 200_000_000
        release = published(self.releases.get(symbol), self.date)
        quality = None
        if release:
            stamp, (roe, growth) = release
            quality = (clip(roe / 25) + clip((growth + 10) / 40)) / 2
        if evidence is not None:
            evidence.update(momentum=f"20 sessions: {momentum:+.2f}%",
                            relative=f"vs Nifty 50: {relative:+.2f} pp",
                            volume=f"{multiple:.2f}× volume · {up/total:.1%} on advances",
                            fundamentals=(f"ROE {roe:g}% · sales growth {growth:g}% · {stamp[:16]} IST"
                                          if release else "No recent dated filing"),
                            sector=f"vs Nifty 50: {sector:+.2f} pp" if sector is not None else "Too few sector members",
                            breakout=f"{distance:+.2f}% vs prior high · {location:.0%} of day’s range",
                            market={1: "Bullish", .5: "Sideways", 0: "Bearish"}.get(self.market, "Insufficient data"),
                            liquidity=f"₹{crore:,.2f} crore per session")
        return dict(momentum=clip(.5 + momentum / 20), relative=clip(.5 + relative / 20),
                    volume=(clip(multiple / 2) + up / total) / 2, fundamentals=quality,
                    sector=clip(.5 + sector / 20) if sector is not None else None,
                    breakout=(clip((distance + 5) / 6) + location) / 2, market=self.market,
                    liquidity=clip(math.log10(crore) / 2))


def points(value, weight):
    # Round each contribution to tenths once, before summing or ranking.
    return round((.5 if value is None else value) * weight * 10)


def contributions(values, weights):
    return {k: points(values[k], w) for k, w in weights.items()}


def scores(values):
    return {name: sum(contributions(values, weights).values()) / 10 for name, weights in PROFILES.items()}


def coverage(values):
    return sum(w for k, w in WEIGHTS.items() if values[k] is not None)


def describe(session, symbol, rows):
    if len(rows) < 51:
        return None
    evidence = {}
    values = session.factors(symbol, rows, evidence)
    parts = contributions(values, WEIGHTS)
    return dict(total=sum(parts.values()) / 10, coverage=coverage(values), evidence=evidence,
                missing=[k for k, v in values.items() if v is None],
                points={k: v / 10 for k, v in parts.items()})


def rank(candidates, key):
    """Same pool for both models. Score desc, relative strength desc, then symbol."""
    return sorted(candidates, key=lambda item: (-item[1][key], -item[1]["relative"], item[0]))


def selections(candidates):
    samples = {}
    for key in ("score", *PROFILES):
        ordered = rank(candidates, key)
        samples[key] = ordered[:TOP]
        if key in ("score", "broad"):
            for band, low, high in zip(BANDS, (0, 50, 65, 80), (50, 65, 80, 101)):
                samples[key + ":" + band] = [item for item in ordered if low <= item[1][key] < high][:TOP]
    return samples
