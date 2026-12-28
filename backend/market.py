"""Completed daily bars and long-only research rules."""
import csv
import datetime as dt
import html
import http.client
import json
import math
import os
import re
import socket
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from bisect import bisect_left, bisect_right
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
DATA = Path(os.environ.get("SWING_DATA_DIR", ROOT / ".data")).resolve()
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
with (ROOT / "data" / "nifty500.csv").open(encoding="utf-8") as file:
    MEMBERS = {r["Symbol"]: r for r in csv.DictReader(file)}
UNIVERSE = {s: (r["Company Name"], r["Industry"]) for s, r in MEMBERS.items()}
SIZES = {s: int(r["IndexSize"]) for s, r in MEMBERS.items()}
GROUPS = {f"Nifty {n}": [s for s in UNIVERSE if SIZES[s] <= n] for n in (50, 100, 200, 500)}
INDICES = {"NIFTY 50": "^NSEI", "NIFTY BANK": "^NSEBANK", "NIFTY IT": "^CNXIT", "INDIA VIX": "^INDIAVIX"}
SNAPSHOT = DATA / "market.json"
CALENDAR = DATA / "holidays.json"

# Only the public exchange data is common. The local app and original hosted
# owner retain the existing paths. A request can never select a directory.
workspace = ContextVar("workspace", default=None)


@contextmanager
def using(account):
    token = workspace.set(account)
    try:
        yield
    finally:
        workspace.reset(token)


def personal():
    account = workspace.get()
    return account.directory if account else DATA


def spawn(fn, *args):
    """Carry the authenticated workspace into jobs after the request ends."""
    threading.Thread(target=copy_context().run, args=(fn, *args), daemon=True).start()


def market_file(writing=False):
    account = workspace.get()
    if account:
        # Manual scans never publish a close into another user's book.
        # All demo visits can reuse the same public prices.
        path = (account.demo or account.directory) / "market.json"
        if writing or (path.exists() and (not SNAPSHOT.exists() or
                                         path.stat().st_mtime_ns > SNAPSHOT.stat().st_mtime_ns)):
            return path
    return SNAPSHOT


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


def trading_day(day):
    return day.weekday() < 5 and (not CALENDAR.exists() or day.isoformat() not in json.loads(CALENDAR.read_text()))


def expected_close(clock):
    day = dt.date.fromisoformat(session_limit(clock))
    while not trading_day(day):
        day -= dt.timedelta(days=1)
    return day.isoformat()


class MarketHTTPS(urllib.request.HTTPSHandler):
    """Prefer IPv4 for bulk downloads on networks with unreachable IPv6 routes."""
    @staticmethod
    def connect(address, timeout, source_address):
        host, port = address
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        last_error = OSError("No address for market feed")
        for family, _, _, _, addr in sorted(addresses, key=lambda a: a[0] != socket.AF_INET):
            try:
                return socket.create_connection((addr[0], port), timeout, source_address)
            except OSError as exc:
                last_error = exc
        raise last_error

    def https_open(self, req):
        def connection(*args, **kwargs):
            conn = http.client.HTTPSConnection(*args, **kwargs)
            # Only change TCP address selection. Keep SNI and certificate checks on the original host.
            conn._create_connection = self.connect
            return conn
        return self.do_open(connection, req)


FEED = urllib.request.build_opener(MarketHTTPS())


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Safari/537.36"})
    with FEED.open(request, timeout=12) as response:
        return response.read(4_000_000)


def candles(symbol, limit, span="2y"):
    ticker = urllib.parse.quote(INDICES.get(symbol, symbol + ".NS"))
    body = fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range={span}")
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
        volume = q["volume"][i] or 0
        if (0 < low <= min(o, c) <= max(o, c) <= h and math.isfinite(volume)
                and volume >= (0 if symbol in INDICES else 1)):
            rows[day] = [day, o, h, low, c, volume]
    if not rows:
        raise ValueError("No daily history")
    return [rows[d] for d in sorted(rows)]


@lru_cache(maxsize=2)
def _read_snapshot(path, inode, modified, changed, size):
    return json.loads(path.read_bytes())


def snapshot():
    """Share immutable bars across dashboard requests until the atomic rename."""
    try:
        path = market_file()
        stat = path.stat()
    except FileNotFoundError:
        return {}
    return _read_snapshot(path, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)


def collect(symbols, load):
    """Limit concurrency and stop sending requests if the provider throttles us."""
    stop = threading.Event()
    deadline = time.monotonic() + 480

    def attempt(symbol):
        if not stop.is_set() and time.monotonic() < deadline:
            try:
                return symbol, load(symbol)
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403, 429):
                    stop.set()
            except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError, OverflowError):
                pass
        return symbol, None

    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(attempt, symbols))


def exchange_bars(day, indices=False):
    """Validate dates, series and prices before accepting a daily exchange report."""
    stamp = dt.date.fromisoformat(day).strftime("%d%m%Y")
    path = (f"content/indices/ind_close_all_{stamp}.csv" if indices else
            f"products/content/sec_bhavdata_full_{stamp}.csv")
    raw = fetch("https://nsearchives.nseindia.com/" + path)
    bars = {}
    for row in csv.DictReader(raw.decode("utf-8-sig").splitlines(), skipinitialspace=True):
        if indices:
            symbol = row["Index Name"].strip().upper()
            if symbol not in INDICES:
                continue
            date = dt.datetime.strptime(row["Index Date"], "%d-%m-%Y")
            fields = ("Open Index Value", "High Index Value", "Low Index Value", "Closing Index Value")
        else:
            symbol = row["SYMBOL"]
            if symbol not in UNIVERSE or row["SERIES"] != MEMBERS[symbol]["Series"]:
                continue
            date = dt.datetime.strptime(row["DATE1"], "%d-%b-%Y")
            fields = ("OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE")
        if date.date().isoformat() != day or symbol in bars:
            raise ValueError("Wrong report date")
        try:
            o, h, low, c = (round(float(row[k]), 2) for k in fields)
            volume = (0 if row["Volume"] == "-" else int(row["Volume"])) if indices else int(row["TTL_TRD_QNTY"])
        except (ValueError, TypeError):
            continue
        if (0 < low <= min(o, c) <= max(o, c) <= h and math.isfinite(h)
                and volume >= (0 if indices else 1)):
            bars[symbol] = [day, o, h, low, c, volume]
    return bars


def reit_bars(day):
    return {s: row for s, row in exchange_bars(day).items() if MEMBERS[s]["Series"] == "RR"}


def supplement_reits(updates, previous):
    benchmark = updates["NIFTY 50"]
    missing = [s for s in UNIVERSE if MEMBERS[s]["Series"] == "RR" and
               (not updates.get(s) or updates[s][-1][0] != benchmark[-1][0] or len(updates[s]) < 51)]
    if not missing:
        return
    cached = {s: {b[0]: b for b in previous.get(s, [])} for s in missing}
    days = [bar[0] for bar in benchmark[-63:]]
    reports = collect([day for day in reversed(days) if any(day not in cached[s] for s in missing)], reit_bars)
    for symbol in missing:
        rows = cached[symbol]
        for day, report in reports.items():
            if report and symbol in report:
                rows[day] = report[symbol]
        # Only publish consecutive recent bars. Missing dates would distort averages.
        history = []
        for bar in reversed(benchmark):
            if bar[0] not in rows:
                break
            history.append(rows[bar[0]])
        if history and (not updates.get(symbol) or len(history) > len(updates[symbol])):
            updates[symbol] = history[::-1]


def recent_days(limit, count):
    day = dt.date.fromisoformat(limit)
    days = []
    while len(days) < count:
        if trading_day(day):
            days.append(day.isoformat())
        day -= dt.timedelta(days=1)
    return days


def merge_bars(old, fresh, limit):
    # Never mutate a published snapshot: a replay may still be using it.
    cutoff = (dt.date.fromisoformat(limit) - dt.timedelta(days=730)).isoformat()
    by_date = {b[0]: b for rows in (old, fresh) for b in rows if cutoff <= b[0] <= limit}
    return [by_date[d] for d in sorted(by_date)]


def download_history(symbol, old, limit, full):
    if not full and len(old) >= 51 and (dt.date.fromisoformat(limit)-dt.date.fromisoformat(old[-1][0])).days < 20:
        recent = candles(symbol, limit, "1mo")
        overlap = {row[0]: row[4] for row in old[-30:]}
        # A split-adjusted window must never be spliced onto an unadjusted history.
        changes = [abs(b[4]/overlap[b[0]]-1) for b in recent if b[0] in overlap]
        if changes and max(changes) < .02:
            return recent
    return candles(symbol, limit)


def gaps(quotes, covered=None):
    """Symbols missing part of the current scoring window."""
    window = {b[0] for b in quotes.get("NIFTY 50", [])[-51:]}
    return {s for s in (*INDICES, *UNIVERSE)
            if window.difference(b[0] for b in quotes.get(s, [])[-55:]).difference(
                b[0] for b in (covered or {}).get(s, []))}


def reconcile_rows(old, fresh, official, limit, confirmed):
    # Yahoo may adjust earlier bars for a split. Use its rebased history as
    # one unit and never override those prices with pre-split exchange files.
    prior = {row[0]: row for row in old}
    changed = {b[0] for b in fresh if b[0] in prior and abs(b[4]/prior[b[0]][4]-1) >= .02}
    if changed:
        if len(fresh) < 51 or fresh[-1][0] < limit:
            return old, confirmed, False
        if len(changed) >= 2:
            old = []
        confirmed = confirmed - changed
    # After a rebase, an overlapping raw pre-split report may still arrive
    # again in a subsequent scan. Retain adjusted prices for older sessions.
    adjusted = {b[0]: b[4] for b in (*old, *fresh) if b[0] not in confirmed}
    official = [b for b in official if b[0] == limit or b[0] not in adjusted
                or abs(b[4]/adjusted[b[0]]-1) < .02]
    # Preserve exchange volume when overlapping fallback candles are downloaded.
    known = [prior[d] for d in confirmed if d in prior]
    rows = merge_bars(old, fresh + known + official, limit)
    confirmed = (confirmed | {b[0] for b in official}).intersection(b[0] for b in rows)
    return rows, confirmed, True


def scan(mode="close"):
    """Merge overlapping final reports. Early checks never publish partial data."""
    started = time.monotonic()
    clock = now()
    saved = snapshot()
    previous = saved.get("quotes", {})
    early = mode in ("probe", "early")
    limit = clock.date().isoformat() if early else expected_close(clock)
    if early and (not trading_day(clock.date()) or clock.hour*60+clock.minute < (945 if mode == "probe" else 960)):
        raise ValueError("Exchange close not due yet.")
    if saved.get("date", "") > limit:
        return saved  # An exchange-confirmed close already arrived before 17:00.
    symbols = [*INDICES, *UNIVERSE]
    full = mode == "reconcile"
    repair = mode == "repair" and saved.get("date") == limit
    retry_history = set(saved.get("historyFailed", [])) if repair else set()
    targets = set(symbols)
    if repair:
        targets &= set(saved.get("failed", [])) | gaps(previous) | retry_history
    targets.update(s for s in symbols if not previous.get(s))
    if not targets:
        return saved
    # Fill short absences with daily reports instead of 504 individual downloads.
    days = recent_days(limit, 5)
    if mode == "probe":
        days = days[:1]
    elif not full:
        span = days.index(saved["date"]) + 1 if saved.get("date") in days else 2
        days = days[:max(2, span)]
    requests = [(d, index) for d in days for index in (False, True)
                if any((s in INDICES) == index for s in targets)]
    reports = collect(requests, lambda pair: exchange_bars(*pair))
    official = {s: [] for s in symbols}
    for pair in reversed(requests):
        for symbol, bar in (reports.get(pair) or {}).items():
            if symbol in targets:
                official[symbol].append(bar)
    count = sum(bool(official[s] and official[s][-1][0] == limit) for s in targets)
    if early and (mode == "probe" or count != len(symbols)):
        return dict(provisional=True, available=count, date=limit)

    holes = gaps(previous, official)

    def needs_history(s):
        old = previous.get(s, [])
        if full or s in holes or s in retry_history or len(old) < 51 or old[-1][0] < days[-1]:
            return True
        if not official[s] or official[s][-1][0] != limit:
            return True
        history = {b[0]: b[4] for b in old[-8:]}
        history.update({b[0]: b[4] for b in official[s]})
        return (any(day not in history for day in days)
                or any(abs(history[a]/history[b]-1) >= .30 for a,b in zip(days,days[1:])))

    missing = [s for s in symbols if s in targets and needs_history(s)]
    if early and missing:
        return dict(provisional=True, available=count, date=limit)

    def history(s):
        old = previous.get(s, [])
        shock = bool(old and official[s] and abs(official[s][-1][4]/old[-1][4]-1) >= .30)
        return download_history(s, old, limit, full or s in holes or shock or s in retry_history)

    downloaded = collect(missing, history) if missing else {}
    quotes = {}
    confirmed = dict(saved.get("officialDays", {}))
    invalid = set()
    for s in symbols:
        old = previous.get(s, [])
        if s not in targets:
            quotes[s] = old
            continue
        fresh = downloaded.get(s) or []
        rows, known, valid = reconcile_rows(old, fresh, official[s], limit, set(confirmed.get(s, [])))
        recent = rows[-6:]
        shock = any(b[0] in days and abs(b[4]/a[4]-1) >= .30 for a,b in zip(recent,recent[1:]))
        if not valid or (s in UNIVERSE and shock):
            # Quarantine a possible unadjusted split until history agrees.
            invalid.add(s)
            rows = [b for b in old if b[0] < limit]
            known = set(confirmed.get(s, [])) - {limit}
        confirmed[s] = sorted(known)
        quotes[s] = rows
    index = quotes["NIFTY 50"]
    if not index or len(index) < 51 or index[-1][0] != limit:
        raise RuntimeError("Nifty 50 close unavailable. Kept previous scan.")
    if saved.get("date") and saved["date"] < limit:
        required = {d for d in days if d > saved["date"]}
        if required.difference(b[0] for b in index[-5:]):
            raise RuntimeError("Missing Nifty 50 session. Kept previous scan.")
    if any(MEMBERS[s]["Series"] == "RR" and len(quotes[s]) < 51 for s in targets if s in UNIVERSE):
        supplement_reits(quotes, quotes)
    invalid.update(gaps(quotes))
    failed = [s for s in symbols if s in invalid or not quotes[s] or quotes[s][-1][0] != limit or
              (s in targets and limit not in confirmed.get(s, [])
               and (not downloaded.get(s) or downloaded[s][-1][0] != limit))]
    if "NIFTY 50" in failed:
        raise RuntimeError("Nifty 50 close unavailable. Kept previous scan.")
    if sum(s not in failed for s in UNIVERSE) < len(UNIVERSE)*.9:
        raise RuntimeError("Incomplete feed. Kept previous scan.")
    if early and failed:
        return dict(provisional=True, available=count, date=limit)
    history_failed = [s for s in missing if not downloaded.get(s)]
    info = dict(date=limit, scanned=clock.isoformat(timespec="seconds"), failed=failed, quotes=quotes,
                historyFailed=history_failed,
                universe=len(UNIVERSE), duration=round(time.monotonic()-started, 2), officialDays=confirmed,
                refresh=dict(mode=mode, official=count, requested=len(targets), history=len(missing),
                             reports=len(requests), historyFailures=len(history_failed)))
    target = market_file(writing=True)
    temp = target.with_suffix(".tmp")
    with temp.open("w") as file:
        json.dump(info, file, separators=(",", ":"), allow_nan=False)
    _read_snapshot.cache_clear()
    temp.replace(target)
    _read_snapshot.cache_clear()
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
                atrPct=round(100 * atr / c, 6),
                checks=checks, sma20=round(sma20, 2), sma50=round(sma50, 2), vol=round(vol, 2),
                relative=round(relative, 2), rsi=round(rsi, 1), entry=entry, stop=round(entry-risk, 2),
                target=round(entry+2*risk, 2), eligible=score >= 65 and c > sma50 and risk < entry)


def overview(info):
    quotes, day = info["quotes"], info["date"]
    benchmark = quotes["NIFTY 50"]
    stocks, indices = [], {}
    for s, rows in quotes.items():
        if not rows or rows[-1][0] != day or len(rows) < 51 or s in info["failed"]:
            continue
        if s in INDICES:
            indices[s] = rows[-253:]
        elif s in UNIVERSE:
            name, sector = UNIVERSE[s]
            stocks.append(dict(symbol=s, name=name, sector=sector, size=SIZES[s], rows=rows[-20:], **signal(rows, benchmark)))
    # Rank volatility once across the entire close, before any watchlist or index filter.
    # Tied observations share the midpoint of their ranks. A lone stock has no peers.
    ranges = sorted(stock["atrPct"] for stock in stocks)
    for stock in stocks:
        value = stock["atrPct"]
        rank = (bisect_left(ranges, value) + bisect_right(ranges, value) - 1) / 2
        stock["riskScore"] = round(100 * rank / (len(ranges) - 1)) if len(ranges) > 1 else None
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


def backtest(info, symbol, threshold, days, cost, progress=None):
    quotes = info["quotes"]
    index = quotes["NIFTY 50"]
    bench = {row[0]: index[i-20:i+1] for i, row in enumerate(index) if i >= 20}
    trades = []
    group = UNIVERSE if symbol == "All" else GROUPS.get(symbol, [symbol])
    for i, s in enumerate(group):
        if progress:
            progress("Testing setup rules", 10 + 89*i//len(group))
        trades.extend(simulate(s, quotes.get(s, []), bench, threshold, days, cost))
    trades.sort(key=lambda t: t["end"], reverse=True)
    values = [t["net"] for t in trades]
    wins = sum(v for v in values if v > 0)
    losses = -sum(v for v in values if v < 0)
    return dict(start=index[50][0], end=index[-1][0], trades=trades,
                winRate=100*sum(v > 0 for v in values)/len(values) if values else 0,
                mean=statistics.mean(values) if values else 0, factor=wins/losses if losses else None)


@lru_cache(maxsize=600)
def fundamentals(symbol, day, release=""):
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


if __name__ == "__main__":
    data = overview(scan())
    print(data["date"], len(data["stocks"]), list(data["indices"]))
    print([(r["symbol"], r["score"], r["setup"]) for r in data["stocks"][:10]])
