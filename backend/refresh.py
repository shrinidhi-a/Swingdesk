"""Auxiliary research, reference data and IST maintenance windows."""
import csv
import datetime as dt
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from . import market as m, news


def latest_slot(clock, times):
    minute = clock.hour * 60 + clock.minute
    return max((t for t in times if t <= minute), default=None)


def schedule(clock, info, due):
    """Only the latest applicable window runs after sleep or a restart."""
    date = clock.date()
    minute = clock.hour * 60 + clock.minute
    if due:
        mode = "repair" if info and info["date"] == m.expected_close(clock) and (
            info["scanned"] >= info["date"]+"T17:00" and info["failed"]) else "close"
        return mode, clock.strftime("%Y%m%d%H")
    if date.weekday() >= 5:
        if date.weekday() == 6 or minute >= 600:
            if info.get("refresh", {}).get("mode") == "reconcile" and info["scanned"][:10] >= (
                    date-dt.timedelta(days=date.weekday()-5)).isoformat():
                return None, None
            return "reconcile", clock.strftime("%G%V")
    elif m.trading_day(date) and 945 <= minute < 1020 and info.get("date") != date.isoformat():
        return ("probe" if minute < 960 else "early"), f"{date}:{minute//15}"
    return None, None


def next_scan(clock, info):
    """Return the next planned check, excluding manual requests."""
    for offset in range(15):
        day = clock.date()+dt.timedelta(days=offset)
        if day.weekday() == 5:
            slots = [(600, "Reconcile history")]
        elif m.trading_day(day):
            slots = [(945, "Check exchange reports"), (960, "Check closing data"),
                     (975, "Check closing data"), (990, "Check closing data"),
                     (1005, "Check closing data"), (1020, "Reconcile close")]
            if info.get("failed") or info.get("date", "") < m.expected_close(clock):
                slots = [(480, "Retry"), *slots, (1080, "Retry"), (1140, "Retry")]
        else:
            continue
        for minute, label in slots:
            if 945 <= minute < 1020 and info.get("date") == day.isoformat():
                continue
            stamp = dt.datetime.combine(day, dt.time(minute//60, minute%60), m.IST)
            if clock < stamp:
                return dict(at=stamp.isoformat(), label=label)


def research_slot(clock):
    if clock.weekday() >= 5:
        if clock.weekday() == 6 or clock.hour >= 10:
            return "reference", clock.strftime("%G%V")
    elif m.trading_day(clock.date()):
        slot = latest_slot(clock, news.SLOTS)
        if slot:
            return ("research" if slot in (450, 550, 1050) else "news"), f"{clock.date()}:{slot}"
    return None, None


def releases(clock):
    """Publication times invalidate display ratios only. No inferred historical inputs."""
    result = {}
    # One day at a time to avoid truncation during earnings season.
    for offset in range(2):
        date = (clock.date()-dt.timedelta(days=offset)).strftime("%d-%m-%Y")
        url = ("https://www.nseindia.com/api/corporate-announcements?index=equities"
               f"&from_date={date}&to_date={date}")
        rows = json.loads(m.fetch(url))
        if not isinstance(rows, list):
            raise ValueError("Unexpected announcements feed.")
        for row in rows:
            symbol = row.get("symbol")
            text = f"{row.get('desc')} {row.get('attchmntText')}"
            if symbol not in m.UNIVERSE or not re.search(r"financial results|quarterly results", text, re.I):
                continue
            try:
                stamp = dt.datetime.strptime(row["an_dt"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=m.IST)
            except (ValueError, TypeError, KeyError):
                continue
            if stamp <= clock:
                result[symbol] = max(result.get(symbol, ""), stamp.isoformat())
    return result


def reference():
    """Compare official lists. Stage changes for review; never strand journal symbols."""
    sizes = {}
    for n in (500, 200, 100, 50):
        raw = m.fetch(f"https://nsearchives.nseindia.com/content/indices/ind_nifty{n}list.csv")
        rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
        symbols = {row["Symbol"] for row in rows}
        if (len(rows) != n or len(symbols) != n or (sizes and not symbols <= sizes.keys())
                or not all(re.fullmatch(r"[A-Z0-9&.-]{1,25}", s) for s in symbols)):
            raise ValueError("Unexpected index list.")
        if n == 500:
            members = {r["Symbol"]: r for r in rows}
        sizes.update(dict.fromkeys(symbols, n))
    changed = sorted(s for s in sizes.keys() | m.SIZES.keys()
                     if sizes.get(s) != m.SIZES.get(s) or any(
                         members[s][k] != m.MEMBERS[s][k] for k in ("ISIN Code", "Industry", "Series", "Company Name")))
    path = m.personal()/"reference"
    path.mkdir(exist_ok=True)
    temp = path/"members.tmp"
    temp.write_text(json.dumps({s: dict(row, IndexSize=sizes[s]) for s, row in members.items()}))
    temp.replace(path/"members.json")
    logos = m.DIST/"logos"
    pending = [s for s in sizes if (members[s]["ISIN Code"] != m.MEMBERS.get(s, {}).get("ISIN Code")
               or not any((logos/f"{s}.{ext}").is_file() for ext in ("webp", "png")))
               and not (path/f"{s}.png").exists()]

    def logo(s):
        raw = m.fetch(f"https://assets-netstorage.groww.in/stock-assets/logos2/{s}.png")
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > 500000:
            return False
        (path/f"{s}.png").write_bytes(raw)
        return True

    staged = m.collect(pending, logo) if pending else {}
    return dict(changed=changed, logos=sum(bool(v) for v in staged.values()),
                missing=sum(not v for v in staged.values()))


demo_jobs = threading.BoundedSemaphore(2)


class Research:
    def __init__(self):
        self.lock = threading.Lock()
        self.busy = False
        self.revision = 0
        self.health = {}
        self.stamps = {}

    def read(self, symbol):
        clock = m.now()
        stamp = self.stamps.get(symbol, "")
        checked = news.read()["health"].get("Stock:"+symbol, {}).get("at", "")
        if (symbol and "Companies" not in news.read().get("disabled", []) and
                news.read().get("cadence") != "Manual only" and checked < (clock-dt.timedelta(hours=1)).isoformat()):
            self.start("company", [symbol])
        rows = news.recent(symbol)
        if not symbol:
            rows = [r for r in rows if r["feed"] not in news.EXCHANGE]
        return dict(items=m.fundamentals(symbol, clock.date(), stamp) if symbol else {},
                    published=stamp, news=[dict(r, date=r["published"]) for r in rows[:8]])

    def run(self, task, tracked, manual=False):
        clock = m.now()
        if task == "reference":
            return reference()
        result = {}
        names = sorted(set(tracked) & m.UNIVERSE.keys())
        # Capture pre-open observations before potentially slow ratio lookups.
        if task in ("research", "news", "company") and (manual or task == "company" or news.scheduled(clock)):
            result.update(news.refresh(names, single=task == "company"))
        if task in ("research", "fundamentals"):
            if manual and not (m.workspace.get() and m.workspace.get().demo):
                m.fundamentals.cache_clear()
            try:
                updates = releases(clock)
                self.stamps = {**self.stamps, **updates}
                result["filings"] = len(updates)
            except Exception:
                result["warning"] = "NSE announcements unavailable. Using daily ratio updates."
            result["ratios"] = len(names)
            with ThreadPoolExecutor(2) as pool:
                items = pool.map(lambda s: m.fundamentals(s, clock.date(), self.stamps.get(s, "")), names)
                result["ratiosReady"] = sum(bool(item) for item in items)
        return result

    def start(self, task, tracked, manual=False):
        demo = m.workspace.get() and m.workspace.get().demo
        with self.lock:
            if self.busy or (demo and not demo_jobs.acquire(blocking=False)):
                return False
            self.busy = True

        def work():
            try:
                try:
                    result = self.run(task, tracked, manual)
                except Exception:
                    result = dict(warning="Refresh unavailable. Retry later.")
                with self.lock:
                    entry = dict(at=m.now().isoformat(timespec="seconds"), **result)
                    if task == "research":
                        self.health["fundamentals"] = entry
                        if "news" in result:
                            self.health["news"] = entry
                    elif task != "news" or result:
                        self.health[task] = entry
                    self.revision += 1
                    self.busy = False
            finally:
                if demo:
                    demo_jobs.release()

        try:
            m.spawn(work)
        except BaseException:
            with self.lock:
                self.busy = False
            if demo:
                demo_jobs.release()
            raise
        return True


research = Research()
