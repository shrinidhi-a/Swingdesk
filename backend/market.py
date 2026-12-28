"""End-of-day data and deterministic long-only research rules."""
import csv
import datetime as dt
import html
import json
import math
import os
import re
import statistics
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
DATA = Path(os.environ.get("SWING_DATA_DIR", ROOT / ".data")).resolve()
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
with (ROOT / "data" / "nifty50.csv").open() as file:
    UNIVERSE = {r["Symbol"]: (r["Company Name"], r["Industry"]) for r in csv.DictReader(file)}
INDICES = {"NIFTY 50": "^NSEI", "NIFTY BANK": "^NSEBANK", "NIFTY IT": "^CNXIT", "INDIA VIX": "^INDIAVIX"}
SNAPSHOT = DATA / "market.json"
CALENDAR = DATA / "holidays.json"


def now():
    return dt.datetime.now(IST)


def session_limit(clock):
    # Leave a buffer after the normal 15:30 close for the daily candle to settle.
    day = clock.date()
    if clock.hour < 17:
        day -= dt.timedelta(days=1)
    while day.weekday() > 4:
        day -= dt.timedelta(days=1)
    return day.isoformat()


def refresh_calendar():
    if CALENDAR.exists() and now().timestamp() - CALENDAR.stat().st_mtime < 7 * 86400:
        return
    try:
        rows = json.loads(fetch("https://www.nseindia.com/api/holiday-master?type=trading"))["CM"]
        holidays = [dt.datetime.strptime(r["tradingDate"], "%d-%b-%Y").date().isoformat() for r in rows]
        temp = CALENDAR.with_suffix(".tmp")
        temp.write_text(json.dumps(holidays))
        temp.replace(CALENDAR)
    except Exception as exc:
        print("Calendar unavailable:", exc, flush=True)


def expected_close(clock):
    day = dt.date.fromisoformat(session_limit(clock))
    holidays = set(json.loads(CALENDAR.read_text())) if CALENDAR.exists() else set()
    while day.weekday() > 4 or day.isoformat() in holidays:
        day -= dt.timedelta(days=1)
    return day.isoformat()


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Safari/537.36"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return response.read(4_000_000)


def candles(symbol, limit):
    ticker = urllib.parse.quote(INDICES.get(symbol, symbol + ".NS"))
    body = fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=2y")
    result = json.loads(body)["chart"]["result"][0]
    if result["meta"]["symbol"] != urllib.parse.unquote(ticker) or result["meta"]["currency"] != "INR":
        raise ValueError("Unexpected security")
    q = result["indicators"]["quote"][0]
    rows = {}
    for i, t in enumerate(result["timestamp"]):
        day = dt.datetime.fromtimestamp(t, IST).date().isoformat()
        values = [q[key][i] for key in ("open", "high", "low", "close")]
        if day > limit or not all(v and math.isfinite(v) and v > 0 for v in values):
            continue
        o, h, low, c = (round(v, 2) for v in values)
        if low <= min(o, c) <= max(o, c) <= h:
            rows[day] = [day, o, h, low, c, q["volume"][i] or 0]
    if len(rows) < 60:
        raise ValueError("Short history")
    return [rows[d] for d in sorted(rows)]


def snapshot():
    return json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else {}


def scan():
    refresh_calendar()
    previous = snapshot().get("quotes", {})
    limit = session_limit(now())
    failed = []

    def load(s):
        try:
            return s, candles(s, limit)
        except Exception as exc:
            print(s, str(exc), flush=True)
            failed.append(s)
            return s, previous.get(s, [])

    with ThreadPoolExecutor(4) as pool:
        quotes = dict(pool.map(load, [*INDICES, *UNIVERSE]))
    if not quotes["NIFTY 50"] or len(failed) == len(quotes):
        raise RuntimeError("Market feed unavailable. Check your connection and retry.")
    date = quotes["NIFTY 50"][-1][0]
    if previous and date < previous["NIFTY 50"][-1][0]:
        raise RuntimeError("Feed returned older prices. Kept previous scan.")
    quotes = {s: [r for r in rows if r[0] <= date] for s, rows in quotes.items()}
    if sum(bool(q and q[-1][0] == date) for q in quotes.values()) < 30:
        raise RuntimeError("Incomplete feed. Kept previous scan.")
    info = dict(date=date, scanned=now().isoformat(timespec="seconds"), failed=failed, quotes=quotes)
    temp = SNAPSHOT.with_suffix(".tmp")
    temp.write_text(json.dumps(info, separators=(",", ":")))
    temp.replace(SNAPSHOT)
    return info


def pct(a, b):
    return 100 * (a / b - 1)


def signal(rows, benchmark):
    """Only use data available by the given close. Entry is a next-session trigger."""
    last = rows[-1]
    c = last[4]
    closes = [r[4] for r in rows[-50:]]
    sma20 = sum(closes[-20:]) / 20
    sma50 = sum(closes) / 50
    diffs = [b - a for a, b in zip(closes[-15:-1], closes[-14:])]
    total = sum(map(abs, diffs))
    rsi = 100 * sum(max(0, d) for d in diffs) / total if total else 50
    vol = last[5] / max(1, sum(r[5] for r in rows[-21:-1]) / 20)
    high = max(r[2] for r in rows[-21:-1])
    atr = sum(max(b[2], a[4]) - min(b[3], a[4]) for a, b in zip(rows[-15:-1], rows[-14:])) / 14
    relative = pct(c, closes[-21]) - pct(benchmark[-1][4], benchmark[-21][4])
    checks = [
        ("Close above 20-day average", 15, c > sma20),
        ("20-day average above 50-day", 15, sma20 > sma50),
        ("Outperformed Nifty over 20 sessions", 15, relative > 0),
        ("14-day RSI between 50 and 75", 10, 50 <= rsi <= 75),
        ("Volume ≥ 1.2× prior 20-day average", 15, vol >= 1.2),
        ("Within 3% of prior 20-day high or above", 15, c >= high * 0.97),
        ("Close above previous close", 5, c > closes[-2]),
        ("Nifty above 20-day average", 10, benchmark[-1][4] > sum(r[4] for r in benchmark[-20:]) / 20),
    ]
    score = sum(points for _, points, ok in checks if ok)
    setup = ("Breakout" if c > high else "Pullback" if sma20 > sma50 and abs(c/sma20 - 1) <= .015
             else "Near breakout" if c >= high * .97 else "Momentum" if c > sma20 else "Weak trend")
    entry = round(last[2] * 1.001, 2)
    risk = round(max(atr * 1.25, .01 * entry), 2)
    return dict(day=last[0], price=c, change=round(pct(c, closes[-2]), 2), score=score, setup=setup,
                checks=checks, sma20=round(sma20, 2), sma50=round(sma50, 2), vol=round(vol, 2),
                relative=round(relative, 2), rsi=round(rsi, 1), entry=entry, stop=round(entry-risk, 2),
                target=round(entry+2*risk, 2), eligible=score >= 65 and c > sma50 and risk < entry)


def overview(info):
    quotes, day = info["quotes"], info["date"]
    benchmark = quotes["NIFTY 50"]
    stocks, indices = [], {}
    for s, rows in quotes.items():
        if not rows or rows[-1][0] != day or len(rows) < 51:
            continue
        if s in INDICES:
            indices[s] = rows[-253:]
        else:
            name, sector = UNIVERSE[s]
            stocks.append(dict(symbol=s, name=name, sector=sector, rows=rows[-253:], **signal(rows, benchmark)))
    stocks.sort(key=lambda x: (x["eligible"], x["score"], x["relative"]), reverse=True)
    return dict(date=day, scanned=info["scanned"], failed=info["failed"], indices=indices, stocks=stocks)


def simulate(s, rows, benchmark, threshold, days, cost):
    """One simultaneous position per symbol. Stop first on ambiguous daily bars."""
    trades = []
    i = 50
    while i < len(rows) - 1:
        date = rows[i][0]
        if date not in benchmark:
            i += 1
            continue
        plan = signal(rows[i-50:i+1], benchmark[date])
        next_bar = rows[i+1]
        i += 1
        if not plan["eligible"] or plan["score"] < threshold or next_bar[2] < plan["entry"]:
            continue
        entry = max(plan["entry"], next_bar[1])
        if entry >= plan["target"]:
            continue
        for n, bar in enumerate(rows[i:i+days], 1):
            date, opening, high, low, close, _ = bar
            if n > 1 and opening <= plan["stop"]:
                price, reason = opening, "Gap down"
            elif n > 1 and opening >= plan["target"]:
                price, reason = opening, "Gap up"
            elif low <= plan["stop"]:
                price, reason = plan["stop"], "Stop"
            elif high >= plan["target"]:
                price, reason = plan["target"], "Target"
            elif n == days:
                price, reason = close, "Time exit"
            else:
                continue
            trades.append(dict(symbol=s, start=next_bar[0], end=date, entry=entry, exit=price,
                               reason=reason, net=round(pct(price, entry)-cost, 3)))
            i += n-1
            break
        else:
            break
    return trades


def backtest(info, symbol, threshold, days, cost):
    quotes = info["quotes"]
    index = quotes["NIFTY 50"]
    bench = {row[0]: index[i-20:i+1] for i, row in enumerate(index) if i >= 20}
    trades = []
    for s in UNIVERSE if symbol == "All" else [symbol]:
        trades.extend(simulate(s, quotes.get(s, []), bench, threshold, days, cost))
    trades.sort(key=lambda t: t["end"], reverse=True)
    values = [t["net"] for t in trades]
    wins = sum(v for v in values if v > 0)
    losses = -sum(v for v in values if v < 0)
    return dict(start=index[50][0], end=index[-1][0], trades=trades,
                winRate=100*sum(v > 0 for v in values)/len(values) if values else 0,
                mean=statistics.mean(values) if values else 0, factor=wins/losses if losses else None)


@lru_cache(maxsize=100)
def fundamentals(symbol, day):
    url = f"https://www.screener.in/company/{urllib.parse.quote(symbol)}/consolidated/"
    try:
        page = fetch(url).decode().split('id="top-ratios"')[1].split("</ul>")[0]
        text = " ".join(html.unescape(re.sub("<[^>]+>", " ", page)).split())
        items = {}
        for name in ("Stock P/E", "ROCE", "ROE", "Dividend Yield"):
            value = re.search(re.escape(name) + r"\s+(-?[\d,.]+)", text)
            if value:
                items[name] = value[1] + ("" if name == "Stock P/E" else "%")
        return items
    except Exception:
        return {}


@lru_cache(maxsize=100)
def news(symbol, hour):
    query = (UNIVERSE[symbol][0].removesuffix(" Ltd.") + " stock" if symbol else "Nifty NSE") + " when:7d"
    try:
        xml = ET.fromstring(fetch("https://news.google.com/rss/search?" + urllib.parse.urlencode(
            dict(q=query, hl="en-IN", gl="IN", ceid="IN:en"))))
        return [dict(title=i.findtext("title"), url=i.findtext("link"), date=i.findtext("pubDate"))
                for i in xml.findall("./channel/item") if (i.findtext("link") or "").startswith("https://")][:5]
    except Exception:
        return []


if __name__ == "__main__":
    data = overview(scan())
    print(data["date"], len(data["stocks"]), list(data["indices"]))
    print([(r["symbol"], r["score"], r["setup"]) for r in data["stocks"][:10]])
