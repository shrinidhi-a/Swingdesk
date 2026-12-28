"""Dated public headlines. No article bodies, positions or trading instructions."""
import datetime as dt
import hashlib
import html
import json
import re
import tempfile
import threading
import urllib.parse as url
import xml.etree.ElementTree as ET
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from functools import lru_cache

from . import market as m

FILE = "news.json"
LOCK = threading.Lock()
FEEDS = {
    "NSE": "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml",
    "BSE": "https://www.bseindia.com/data/xml/announcements.xml",
    "RBI": "https://www.rbi.org.in/pressreleases_rss.xml",
    "SEBI": "https://www.sebi.gov.in/sebirss.xml",
    "Economic Times": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "Business Standard": "https://www.business-standard.com/rss/markets-106.rss",
    "Moneycontrol": "https://www.moneycontrol.com/rss/marketreports.xml",
}
OFFICIAL = {"NSE", "BSE", "RBI", "SEBI"}
EXCHANGE = {"NSE", "BSE"}
SLOTS = (450, 525, 550, 960, 1050, 1200, 1320)
CALENDAR = {"NSE meetings": "corporate-board-meetings", "NSE actions": "corporates-corporateActions"}
SOURCES = [*FEEDS, "Markets", "Global", "Companies", *CALENDAR]


def clean(value):
    return " ".join(re.sub(r"<[^>]*>", " ", html.unescape(value or "")).split())


def name_key(text):
    return re.sub(r"\W+", "", re.sub(r"\b(ltd|limited)\.?$", "", text.lower()))


NAMES = {name_key(name): s for s, (name, _) in m.UNIVERSE.items()}
# Full names and selected unambiguous aliases. Avoid guessing from a search query alone.
ALIASES = {name.removesuffix(" Ltd.").lower(): s for s, (name, _) in m.UNIVERSE.items()}
ALIASES.update({"tcs": "TCS", "sbi": "SBIN", "l&t": "LT", "hcltech": "HCLTECH",
                "bharti airtel": "BHARTIARTL", "infosys": "INFY", "ril": "RELIANCE"})
MATCH = re.compile(r"(?<!\w)(?:"+"|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True)))+r")(?!\w)", re.I)


def timestamp(value):
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d %b, %Y %z"):
        try:
            return dt.datetime.strptime(value, fmt).replace(tzinfo=m.IST)
        except ValueError:
            pass
    stamp = parsedate_to_datetime(value)
    return stamp.astimezone(m.IST) if stamp.tzinfo else stamp.replace(tzinfo=m.IST)


def valid_link(link, feed):
    parsed = url.urlsplit(link)
    domain = ({"NSE": ("nseindia.com", "nseindia.in"), "BSE": ("bseindia.com",),
               "RBI": ("rbi.org.in",), "SEBI": ("sebi.gov.in",),
               "Moneycontrol": ("moneycontrol.com",), "Economic Times": ("indiatimes.com",),
               "Business Standard": ("business-standard.com",)}).get(feed, ("news.google.com",))
    return (parsed.scheme == "https" and not parsed.username and 0 < len(link) <= 2048
            and any(parsed.hostname == d or (parsed.hostname or "").endswith("."+d) for d in domain))


def parse(feed, raw, clock):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("Unexpected XML.")
    channel = ET.fromstring(raw).find("channel")
    if channel is None:
        raise ValueError("Missing channel.")
    rows = []
    latest = None
    for item in channel.findall("item"):
        try:
            date = item.findtext("pubDate") or ""
            stamp = timestamp(date)
            if stamp > clock:
                continue
            latest = max(stamp, latest or stamp)
            if clock-stamp > dt.timedelta(days=7):
                continue
            title = clean(item.findtext("title"))
            link = (item.findtext("link") or "").strip()
            if not valid_link(link, feed) or not title:
                continue
            source = feed
            if feed in EXCHANGE:
                symbol = NAMES.get(name_key(re.sub(r"\s*\(\d+\)$", "", title)))
                if not symbol or link.endswith("/"):
                    continue
                body = clean(item.findtext("description"))
                if not body:
                    continue
                symbols = [symbol]
                title = body if name_key(title) in name_key(body) else f"{symbol} · {body}"
            else:
                if feed not in FEEDS:
                    source = clean(item.findtext("source"))[:80] or "Google News"
                    title = title.removesuffix(" - "+source)
                symbols = sorted({ALIASES[v.lower()] for v in MATCH.findall(title)})
            published = stamp.isoformat(timespec="seconds")
            title = title[:340]
            identity = "|".join([feed, link, published, title])
            rows.append(dict(id=hashlib.sha256(identity.encode()).hexdigest()[:24], title=title,
                             url=link, feed=feed, source=source, symbols=symbols, published=published,
                             dateOnly=":" not in date))
        except (ValueError, TypeError, OverflowError, KeyError):
            continue
    if latest is None and channel.find("item") is not None:
        raise ValueError("Missing publication dates.")
    return rows, latest


def fetch_feed(name):
    if name in FEEDS:
        return m.fetch(FEEDS[name])
    query = {"Markets": "Nifty Sensex NSE", "Global": "global markets Wall Street OR Brent OR Fed"}.get(name)
    if not query:
        query = '"'+m.UNIVERSE[name.removeprefix("Stock:")][0].removesuffix(" Ltd.")+'" stock'
    return m.fetch("https://news.google.com/rss/search?"+url.urlencode(
        dict(q=query+" when:7d", hl="en-IN", gl="IN", ceid="IN:en")))


@lru_cache(maxsize=1)
def _read(path, version):
    return json.loads(path.read_bytes())


def read():
    path = m.DATA/FILE
    try:
        stat = path.stat()
        return _read(path, (stat.st_ino, stat.st_mtime_ns))
    except FileNotFoundError:
        return dict(items=[], health={})


def validate(state):
    if not isinstance(state["health"], dict) or not isinstance(state["items"], list):
        raise ValueError("Invalid news archive.")
    for row in state["items"]:
        if (not valid_link(row["url"], row["feed"]) or row["published"] > row["seen"]
                or not re.fullmatch("[0-9a-f]{24}", row["id"])):
            raise ValueError("Invalid news record.")
    for rows in state.get("calendar", {}).values():
        for row in rows:
            dt.date.fromisoformat(row["day"])
            if not valid_link(row["url"], "NSE"):
                raise ValueError("Invalid calendar link.")


def save(state):
    with tempfile.NamedTemporaryFile(dir=m.DATA, delete=False) as file:
        try:
            file.write(json.dumps(state, separators=(",", ":"), allow_nan=False).encode())
            file.close()
            Path(file.name).replace(m.DATA/FILE)
        finally:
            Path(file.name).unlink(missing_ok=True)


def event_day(text):
    return dt.datetime.strptime(text, "%d-%b-%Y").date().isoformat()


def calendar(name, clock):
    """A successful range response supersedes that source's prior snapshot."""
    end = clock.date()+dt.timedelta(days=60)
    query = url.urlencode(dict(index="equities", from_date=clock.strftime("%d-%m-%Y"), to_date=end.strftime("%d-%m-%Y")))
    raw = json.loads(m.fetch(f"https://www.nseindia.com/api/{CALENDAR[name]}?{query}"))
    if not isinstance(raw, list):
        raise ValueError("Invalid calendar.")
    meetings = name == "NSE meetings"
    fallback = "https://www.nseindia.com/companies-listing/corporate-filings-"+("board-meetings" if meetings else "actions")
    records = {}
    removed = set()
    for item in raw:
        symbol = item["bm_symbol" if meetings else "symbol"]
        if symbol not in m.UNIVERSE:
            continue
        if meetings:
            day = event_day(item.get("proposedMeetingDate") or item["bm_date"])
            old = item.get("oriiginalMeetingDate") or item.get("originalMeetingDate")
            if old and old != "-" and event_day(old) != day:
                removed.add((symbol, event_day(old), "meeting"))
            title = clean(item.get("bm_purpose"))+" · "+clean(item.get("bm_desc"))
            kind = "Results" if re.search(r"\b(?:financial|quarterly|annual|audited|unaudited) results?\b", title, re.I) else "Board meeting"
            key = symbol, day, "meeting"
            if re.search(r"\b(cancelled|canceled|cancellation|postponed indefinitely)\b", title, re.I):
                removed.add(key)
                continue
            link = item.get("attachment") or ""
            if key in records and records[key]["kind"] == "Results" and kind != "Results":
                continue
        else:
            day = event_day(item["exDate"])
            title = clean(item["subject"])
            kind, link = "Ex-date", ""
            key = symbol, day, title
        if day < clock.date().isoformat() or day > end.isoformat():
            continue
        records[key] = dict(symbol=symbol, day=day, kind=kind, title=title[:280],
                            url=link if valid_link(link, "NSE") else fallback)
    return [v for k, v in records.items() if k not in removed]


def horizon(start, sessions=7):
    day = dt.date.fromisoformat(start)
    while True:
        if m.trading_day(day):
            sessions -= 1
            if sessions <= 0:
                return day.isoformat()
        day += dt.timedelta(days=1)


def upcoming(clock, start=None, sessions=7):
    state = read()
    today = clock.date().isoformat()
    start = start or today
    last = horizon(start, sessions)
    problems = []
    events = []
    for name in CALENDAR:
        check = state["health"].get(name, {})
        if (name in state.get("disabled", []) or check.get("status") not in ("Empty", "Ready")
                or (check.get("success") or "") < (clock-dt.timedelta(hours=24)).isoformat()):
            problems.append(name)
        events.extend(x for x in state.get("calendar", {}).get(name, []) if x["day"] >= today)
    return dict(events=sorted(events, key=lambda x: (x["day"], x["symbol"])),
                problems=problems, start=start, end=last)


def collect(name):
    try:
        if name in CALENDAR:
            rows = calendar(name, m.now())
            return name, rows, "Ready" if rows else "Empty"
        raw = fetch_feed(name)
        clock = m.now()
        company = name.startswith("Stock:")
        rows, latest = parse("Companies" if company else name, raw, clock)
        if company:
            rows = [r for r in rows if name[6:] in r["symbols"]]
        stale = latest and clock-latest > dt.timedelta(days=7)
        return name, rows, "Stale" if stale else "Ready" if rows else "Empty"
    except Exception:
        return name, [], "Unavailable"


def refresh(names, single=False):
    previous = read()
    disabled = previous.get("disabled", [])
    feeds = [] if single else [s for s in SOURCES if s != "Companies" and s not in disabled]
    # Rotate large watchlists, bounded even if the entire index is bookmarked.
    companies = sorted(set(names) & m.UNIVERSE.keys(),
                       key=lambda s: (previous["health"].get("Stock:"+s, {}).get("at", ""), s))
    if "Companies" not in disabled:
        feeds.extend("Stock:"+s for s in companies[:30])
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(collect, feeds))
    with LOCK:
        state = read()
        clock = m.now()
        at = clock.isoformat(timespec="seconds")
        cutoff = (clock-dt.timedelta(days=365)).isoformat()
        items = {x["id"]: x for x in state["items"] if x["published"] >= cutoff}
        health = state["health"].copy()
        events = state.get("calendar", {}).copy()
        ready = 0
        for name, rows, status in results:
            ok = status in ("Ready", "Empty")
            ready += ok
            health[name] = dict(status=status, count=len(rows), at=at,
                                success=at if ok else health.get(name, {}).get("success"))
            if name in CALENDAR:
                if ok:
                    events[name] = rows
                continue
            for row in rows:
                items.setdefault(row["id"], dict(row, seen=at))
        ordered = sorted(items.values(), key=lambda x: x["published"], reverse=True)
        save(dict(state, items=ordered[:30000], health=health, calendar=events,
                  updated=at if not single else state.get("updated")))
    return dict(newsReady=ready, news=len(feeds))


def configure(payload):
    with LOCK:
        state = read()
        if "read" in payload:
            ids = payload["read"]
            if not isinstance(ids, list) or len(ids) > 1500 or any(not isinstance(x, str) for x in ids):
                raise ValueError("Invalid story IDs.")
            keep = set(ids) | set(state.get("read", []))
            state = dict(state, read=[x["id"] for x in state["items"] if x["id"] in keep])
        else:
            disabled, cadence = payload["disabled"], payload["cadence"]
            if (not isinstance(disabled, list) or any(k not in SOURCES for k in disabled)
                    or cadence not in ("All windows", "Morning & evening", "Manual only")):
                raise ValueError("Invalid news preferences.")
            state = dict(state, disabled=sorted(set(disabled)), cadence=cadence)
        save(state)
        return dict(read=state.get("read", []))


def scheduled(clock):
    cadence = read().get("cadence")
    minute = clock.hour*60+clock.minute
    return cadence != "Manual only" and (cadence != "Morning & evening" or
            max((s for s in SLOTS if s <= minute), default=None) in (550, 1050))


def unique(items):
    """Group syndication without discarding raw, point-in-time evidence."""
    links = set()
    groups = {}
    for row in items:
        link = row["url"]
        tokens = frozenset(re.findall(r"[\w.]+", row["title"].lower()))
        key = (tuple(row["symbols"]), row["feed"] in EXCHANGE, row["published"][:10])
        bucket = groups.setdefault(key, [])
        if link in links or any(tokens == old or (len(tokens) >= 7 and
                len(tokens & old) >= .88*len(tokens | old) and
                {t for t in tokens ^ old if re.search(r"\d", t)} == set()) for old in bucket):
            continue
        bucket.append(tokens)
        links.add(link)
        yield row


def recent(symbol=""):
    clock = m.now()
    cutoff = (clock-dt.timedelta(days=7)).isoformat()
    return list(unique(r for r in read()["items"] if r["published"] >= cutoff and
                       r["seen"] <= clock.isoformat() and (not symbol or symbol in r["symbols"])))
