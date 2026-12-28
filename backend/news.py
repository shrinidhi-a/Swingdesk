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
            stamp = dt.datetime.strptime(value, fmt)
            return stamp.astimezone(m.IST) if stamp.tzinfo else stamp.replace(tzinfo=m.IST)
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


@lru_cache(maxsize=3)
def _read(path, version):
    return json.loads(path.read_bytes())


def read():
    path = m.personal()/FILE
    try:
        stat = path.stat()
        return _read(path, (stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
    except FileNotFoundError:
        return dict(items=[], health={})


def validate(state):
    if not isinstance(state["health"], dict) or not isinstance(state["items"], list):
        raise ValueError("Invalid news archive.")
    for row in state["items"]:
        published, seen = (dt.datetime.fromisoformat(row[k]) for k in ("published", "seen"))
        if (not valid_link(row["url"], row["feed"])
                or not all(stamp.utcoffset() == dt.timedelta(hours=5, minutes=30) for stamp in (published, seen))
                or published > seen
                or not isinstance(row["symbols"], list) or any(not isinstance(s, str) for s in row["symbols"])
                or not isinstance(row["title"], str) or not isinstance(row["source"], str)
                or not re.fullmatch("[0-9a-f]{24}", row["id"])):
            raise ValueError("Invalid news record.")
    for rows in state.get("calendar", {}).values():
        for row in rows:
            dt.date.fromisoformat(row["day"])
            if not valid_link(row["url"], "NSE"):
                raise ValueError("Invalid calendar link.")


def save(state):
    target = m.personal()/FILE
    with tempfile.NamedTemporaryFile(dir=m.personal(), delete=False) as file:
        try:
            file.write(json.dumps(state, separators=(",", ":"), allow_nan=False).encode())
            file.close()
            # Coarse filesystem timestamps and reused inodes can repeat a stat
            # key between rapid saves. Never retain an older parsed version.
            _read.cache_clear()
            Path(file.name).replace(target)
            _read.cache_clear()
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
                items.setdefault(row["id"], dict(row, seen=clock.isoformat()))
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
                not any(re.search(r"\d", t) or t in {"no", "not", "never", "denies", "without"}
                        for t in tokens ^ old)) for old in bucket):
            continue
        bucket.append(tokens)
        links.add(link)
        yield row


def recent(symbol=""):
    clock = m.now()
    cutoff = (clock-dt.timedelta(days=7)).isoformat()
    return list(unique(r for r in read()["items"] if r["published"] >= cutoff and
                       r["seen"] <= clock.isoformat() and (not symbol or symbol in r["symbols"])))


VERSION = "news-1.0"
# Category, potential impact, trigger. Direction is evaluated separately.
RULES = [
    ("Audit", "High", r"qualified opinion|auditor.{0,24}(resign|concern)|audit qualification|fraud|misstatement"),
    ("Regulatory", "High", r"penalt|fines?\b|sanction|show.cause|investigation|regulatory (action|approval)|sebi order|ban\b|warning letter"),
    ("Credit rating", "High", r"(?:credit|debt) rating|downgrad|upgrad"),
    ("Debt", "High", r"default\b|insolvency|bankruptcy|debt|deleverag|borrowing"),
    ("Earnings", "High", r"profits?\b|loss(?:es)?\b|earnings|revenue|quarterly results|financial results|ebitda"),
    ("Orders", "High", r"contracts?\b|order (?:win|inflow|book|worth)|receipt of order|(?:bags?|wins?|secures?|receives?|loses?|awarded).{0,40}orders?\b"),
    ("Capital raising", "High", r"dilution|rights issue|preferential allotment|qip\b|fund rais|equity issuance"),
    ("Merger or acquisition", "High", r"merger|amalgamation|acquisition|takeover|demerger"),
    ("Promoters", "Medium", r"promoters?|pledge|insider (?:buy|sale|sell)"),
    ("Expansion", "Medium", r"expansion|capacity|commissioning|new plant|capex"),
    ("Shareholder action", "Medium", r"dividend|split\b|bonus|buy.back|buyback"),
    ("Policy", "Medium", r"interest rates?|repo rate|monetary policy|tariffs?|inflation"),
]
GAIN = (r"(?:(?:wins?|bags?|secures?|awarded|receives?).{0,35}(?:contract|purchase order|work order|new order|order worth)"
        r"|order win|(?:profit|revenue|earnings|ebitda)s? (?:rise|grow|jump|surge|up\b|increase|soar|climb|double)"
        r"|(?:upgrade[sd]?|raises?) (?:the )?(?:credit )?rating|rating upgraded|(?:reduces?|cuts?|repays?) debt"
        r"|debt.free|turns profitable|loss(?:es)? narrow|receives regulatory approval|commissioned new plant"
        r"|(?:receipt|award) of (?:a |new )?(?:purchase order|work order|contract)|commencement of commercial production)")
LOSS = (r"(?:fraud|insolvency|bankruptcy|defaults? on|qualified opinion|auditor.{0,20}resign"
        r"|downgrad|(?:profit|revenue|earnings|ebitda)s? (?:decline|drop|fall|down\b|decrease|slump|plunge|dip|slide)"
        r"|(?:reports?|posts?) (?:a )?(?:net )?loss|loss(?:es)? widen|loses?.{0,24}contract"
        r"|penalty imposed|imposes? (?:a )?penalty|fined\b|warning letter|promoters? (?:sell|pledge)|dilution)")
UNCERTAIN = r"\b(?:might|may|could|rumou?rs?|denies|denied|no|not|never|unlikely|expects?|forecast|preview|alleged|clarification|withdrawn|reversed|cancell?ed|cancellation|refutes?|false|quashed)\b|\?"


@lru_cache(maxsize=12000)
def classify(title, feed, multiple):
    text = title.lower()
    routine = re.search(r"trading window|loss of share certificate|newspaper (?:publication|advertisement)", text)
    category, impact = ("Routine", "Low") if routine else next(
        ((k, v) for k, v, pattern in RULES if re.search(r"\b(?:"+pattern+")", text)), ("Other", "Low"))
    up = re.search(r"\b"+GAIN, text)
    down = re.search(r"\b"+LOSS, text)
    uncertain = multiple or bool(re.search(UNCERTAIN, text))
    if routine or not (up or down):
        sentiment, reason = "Neutral", "No directional evidence"
    elif uncertain:
        sentiment, reason = "Uncertain", "Multiple companies" if multiple else "Unconfirmed or qualified wording"
    elif up and down:
        sentiment, reason = "Mixed", "Opposing cues"
    else:
        sentiment, reason = ("Positive" if up else "Negative"), (up or down).group()[:75]
    reliability = "Official" if feed in OFFICIAL else "Publisher" if feed in FEEDS else "Aggregated"
    return dict(category=category, impact=impact, sentiment=sentiment, reliability=reliability, reason=reason)


def assess(row, clock):
    label = classify(row["title"], row["feed"], len(row["symbols"]) > 1)
    if row["symbols"] and row["feed"] not in EXCHANGE and label["sentiment"] in ("Positive", "Negative"):
        # The buyer mentioned after "wins a contract from …" is not the winner.
        subject = row["title"].lower().split(label["reason"], 1)[0]
        if not any(ALIASES[name.lower()] in row["symbols"] for name in MATCH.findall(subject)):
            label = dict(label, sentiment="Uncertain", reason="Company role unclear")
    age = (clock-dt.datetime.fromisoformat(row["published"])).total_seconds()/86400
    weight = {"High": 40, "Medium": 20, "Low": 5}[label["impact"]]
    trust = {"Official": 1, "Publisher": .75, "Aggregated": .5}[label["reliability"]]
    freshness = 1 if age <= 1 else .65 if age <= 3 else .35
    direction = {"Positive": 1, "Negative": -1}.get(label["sentiment"], 0)
    return dict(row, **label, points=round(direction * weight * trust * freshness))


def score(items):
    """One strongest item per category and direction, including across feeds."""
    evidence = {}
    for row in items:
        key = row["category"], row["sentiment"]
        if abs(row["points"]) > abs(evidence.get(key, {}).get("points", 0)):
            evidence[key] = row
    points = [x["points"] for x in evidence.values()]
    return dict(value=max(-100, min(100, sum(points))) if points else None,
                conflict=(any(x > 0 for x in points) and any(x < 0 for x in points))
                or any(x["sentiment"] == "Mixed" for x in items),
                evidence=[x["id"] for x in evidence.values()])


def fingerprint(rows):
    # Article IDs include the original title, feed, URL and publication time.
    digest = hashlib.sha256(VERSION.encode())
    for row in rows:
        digest.update(json.dumps([row["id"], row["seen"], row["symbols"]]).encode())
    return digest.hexdigest()


class History:
    """Evaluate only observations available strictly before a given decision."""
    def __init__(self, rows):
        self.companies = {}
        self.first = None
        for row in rows:
            published, seen = (dt.datetime.fromisoformat(row[k]) for k in ("published", "seen"))
            if self.first is None or seen < self.first:
                self.first = seen
            for symbol in row["symbols"]:
                self.companies.setdefault(symbol, []).append((published, seen, row))

    def before(self, symbol, clock):
        lower = clock-dt.timedelta(days=7)
        # Filter *before* grouping: a later revision must never hide the original.
        available = (row for published, seen, row in self.companies.get(symbol, ())
                     if lower <= published < clock and seen < clock)
        return [assess(row, clock) for row in unique(available)]


def history(symbol, at):
    clock = dt.datetime.fromisoformat(at)
    if clock.tzinfo is None or clock > m.now() or clock.year < 1990:
        raise ValueError("Choose a past time with a timezone.")
    clock = clock.astimezone(m.IST)
    archive = History(read()["items"])
    items = archive.before(symbol, clock)
    return dict(at=clock.isoformat(), items=items, score=score(items), version=VERSION,
                first=archive.first.isoformat() if archive.first and archive.first < clock else None)
