"""Single-user loopback server, journal and NSE scan scheduler."""
import datetime as dt
import json
import math
import os
import threading
import time
import uuid
import webbrowser
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from contextlib import nullcontext
from urllib.parse import urlsplit, parse_qs

from . import market as m
from . import conditions, portfolio, scoring, refresh, replay, forward, shortlist, news

PORT = int(os.environ.get("SWING_PORT", "8765"))
URL = f"http://127.0.0.1:{PORT}"
JOURNAL = m.DATA / "desk.json"
lock = threading.RLock()
comparison_lock = replay.worker.busy
status = {"running": False, "error": "", "rev": 0}
activity = {}
scan_lock = threading.Lock()
demo_scan_lock = threading.Lock()
demo_worker = replay.Worker()


class Workspace:
    """Runtime state for a private member or a single demo visit."""
    def __init__(self, directory, demo=None, cache=None):
        self.directory = directory
        self.demo = demo
        self.status = dict(running=False, error="", rev=0)
        self.activity = {}
        self.research = refresh.Research()
        self.worker = demo_worker if demo else replay.Worker()
        self.view = None
        self.cache = cache
        self.observed = None
        self.slots = {}


def journal():
    return m.personal()/"desk.json" if m.workspace.get() else JOURNAL


def current_status():
    account = m.workspace.get()
    return account.status if account else status


def research():
    account = m.workspace.get()
    return account.research if account else refresh.research


def worker():
    account = m.workspace.get()
    return account.worker if account else replay.worker


def default_state():
    return dict(capital=0, risk=0.5, allocation=25, auto=True, watch=[], fills=[], read=[], rev=0)


def state():
    path = journal()
    return json.loads(path.read_text()) if path.exists() else default_state()


def check(condition, message="Invalid input"):
    if not condition:
        raise ValueError(message)


def number(value, lo, hi):
    check(type(value) in (float, int) and math.isfinite(value) and lo <= value <= hi, "Value outside allowed range")
    return round(value, 2)


def ledger(fills, paper=False):
    """Match long-only trades FIFO. Each buy lot has its own stop and target."""
    lots, journal = [], []
    for trade in sorted((f for f in fills if f["paper"] == paper), key=lambda x: x["day"]):
        qty = trade["qty"]
        if trade["side"] == "Buy":
            lots.append(dict(trade, remaining=qty))
            journal.append(dict(trade, pnl=None))
            continue
        pnl = trade["price"] * qty - trade["fees"]
        for lot in lots:
            if lot["symbol"] != trade["symbol"]:
                continue
            used = min(qty, lot["remaining"])
            pnl -= used * (lot["price"] + lot["fees"] / lot["qty"])
            lot["remaining"] -= used
            qty -= used
            if qty == 0:
                break
        check(qty == 0, f"Insufficient {trade['symbol']} shares for the sale on {trade['day']}. Check dates and quantities.")
        journal.append(dict(trade, pnl=round(pnl, 2)))
    return [lot for lot in lots if lot["remaining"]], journal[::-1]


def update(desk, action, p):
    if action == "settings":
        check(type(p["auto"]) is bool)
        desk.update(capital=number(p["capital"], 0, 1e11), risk=number(p["risk"], .01, 100),
                    allocation=number(p["allocation"], 1, 100), auto=p["auto"])
    elif action == "read":
        check(isinstance(p["keys"], list) and all(isinstance(k, str) and len(k) < 120 for k in p["keys"]))
        desk["read"] = list(dict.fromkeys(desk["read"] + p["keys"]))[-1000:]
    elif action == "remove":
        desk["fills"] = [f for f in desk["fills"] if f["id"] != p["id"]]
        for paper in [True, False]:
            ledger(desk["fills"], paper)
    elif action == "levels":
        lot = next((f for f in desk["fills"] if f["id"] == p["id"] and f["side"] == "Buy"), None)
        check(lot is not None)
        stop, target = levels(p)
        lot.update(stop=stop, target=target)
    elif action == "watch":
        symbol = p["symbol"]
        check(symbol in m.UNIVERSE)
        watch = desk["watch"]
        watch.remove(symbol) if symbol in watch else watch.append(symbol)
    elif action == "fill":
        check(p["symbol"] in m.UNIVERSE and p["side"] in ("Buy", "Sell") and type(p["paper"]) is bool)
        check(dt.date.fromisoformat(p["day"]).isoformat() == p["day"] and p["day"] <= m.now().date().isoformat(),
              "Use a valid fill date up to today.")
        check(type(p["qty"]) is int and 1 <= p["qty"] <= 1e7, "Quantity must be a positive whole number.")
        stop, target = levels(p) if p["side"] == "Buy" else (0, 0)
        desk["fills"].append(dict(id=uuid.uuid4().hex, symbol=p["symbol"], side=p["side"], paper=p["paper"],
                                  day=p["day"], qty=p["qty"], price=number(p["price"], .01, 1e7),
                                  fees=number(p["fees"], 0, 1e8), note=str(p.get("note", ""))[:500],
                                  stop=stop, target=target))
        ledger(desk["fills"], p["paper"])
    else:
        raise ValueError("Unknown action")


def levels(p):
    stop, target = number(p["stop"], 0, 1e7), number(p["target"], 0, 1e7)
    check(not target or target > stop, "Target must be above the stop.")
    return stop, target


def save(action, payload):
    with lock:
        desk = state()
        check(payload["rev"] == desk["rev"], "Data changed in another window. Refresh and try again.")
        update(desk, action, payload)
        desk["rev"] += 1
        path = journal()
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(desk))
        temp.replace(path)
        current_status()["rev"] += 1


def publish_close():
    if (m.personal() / forward.FILE).exists():
        forward.process(market_view())
    daily_list(publish=True)


def perform_scan(mode="close"):
    account = m.workspace.get()
    progress = account.activity if account else activity
    current = current_status()
    error = ""
    try:
        result = m.scan(mode)
        if result:
            if result.get("provisional"):
                progress["probe"] = result
            else:
                progress.pop("probe", None)
                publish_close()
    except Exception as exc:
        error = str(exc)
    finally:
        with lock:
            progress.pop("task", None)
            current.update(error=error, running=False, rev=current["rev"]+1)


def start_scan(mode="close"):
    account = m.workspace.get()
    gate = demo_scan_lock if account and account.demo else scan_lock
    current = current_status()
    progress = account.activity if account else activity

    def run():
        try:
            perform_scan(mode)
        finally:
            gate.release()

    with lock:
        if current["running"] or not gate.acquire(blocking=False):
            return False
        current["running"] = True
        progress["task"] = mode
        try:
            m.spawn(run)
        except BaseException:
            current["running"] = False
            progress.pop("task", None)
            gate.release()
            raise
        return True


def scan_due(info, clock):
    if not info or info.get("universe", len(m.UNIVERSE)) != len(m.UNIVERSE) or (
            "quotes" in info and not m.UNIVERSE.keys() <= info["quotes"].keys()):
        return True
    cutoff = m.expected_close(clock)
    # The date printed on a candle may be older than the last successful
    # scan on holidays. Compare scan time to the scheduled session instead.
    if info["scanned"] < cutoff + "T17:00":
        return True
    return bool((info["date"] < cutoff or info["failed"])
                and clock.hour in (8, 18, 19) and m.trading_day(clock.date()))


def tracked(desk):
    names = set(desk["watch"])
    for paper in (False, True):
        names.update(lot["symbol"] for lot in ledger(desk["fills"], paper)[0])
    names.update(latest_symbols())
    return names


def latest_symbols():
    archive = shortlist.read()
    return next(([p["symbol"] for p in item["plans"]] for item in reversed(archive["lists"])
                 if item["id"] == archive.get("latest")), [])


def follow_close(account, clock):
    """Apply the shared close inside each user's workspace, even after a restart."""
    with m.using(account):
        desk = state()
        version = replay.inputs()[3]
        if version != account.observed and (desk["auto"] or account.observed is None):
            snapshot = m.snapshot()
            if snapshot.get("quotes") and snapshot["date"] >= m.expected_close(clock):
                publish_close()
                account.status["rev"] += 1
            account.observed = version
        if desk["auto"]:
            task, slot = refresh.research_slot(clock)
            if task and account.slots.get(task) != slot and account.research.start(task, tracked(desk)):
                account.slots[task] = slot
        return desk["auto"]


def scheduler(accounts=(), visitors=None):
    last = {}
    calendar_hour = None
    recovered = False
    while True:
        try:
            clock = m.now()
            hour = clock.strftime("%Y%m%d%H")
            desk = state()
            if not recovered:
                # A restart can fall between the snapshot and account commits.
                recovered = True
                if (m.DATA / forward.FILE).exists():
                    forward.process(market_view())
                snapshot = m.snapshot()
                if snapshot.get("quotes") and snapshot["date"] >= m.expected_close(clock):
                    daily_list(publish=True)
            enabled = desk["auto"]
            for account in [*accounts, *(visitors() if visitors else ())]:
                try:
                    auto = follow_close(account, clock)
                    if not account.demo:
                        enabled |= auto
                except Exception as exc:
                    account.status["error"] = str(exc)
            if enabled:
                if calendar_hour != hour:
                    calendar_hour = hour
                    m.refresh_calendar()
                info = m.snapshot()
                if not status["running"]:
                    mode, slot = refresh.schedule(clock, info, scan_due(info, clock))
                    # A failed catch-up must not download the universe every
                    # hour overnight. Retry in the designated recovery windows.
                    if mode in ("close", "repair"):
                        retry = clock.hour in (8, 18, 19) and m.trading_day(clock.date())
                        key = f"retry-{clock.hour}" if retry else "closing"
                        slot = hour if retry else m.expected_close(clock)
                    else:
                        key = mode
                    if mode and last.get(key) != slot and start_scan(mode):
                        last[key] = slot
                        if mode in ("close", "repair"):
                            last["closing"] = m.expected_close(clock)
            if desk["auto"]:
                task, slot = refresh.research_slot(clock)
                if task and last.get(task) != slot and refresh.research.start(task, tracked(desk)):
                    last[task] = slot
        except Exception as exc:
            status["error"] = str(exc)
        time.sleep(20)


class MarketView:
    """One immutable set of calculated scores per snapshot, research inputs and cutoff."""
    def __init__(self, info, expected, version):
        self.info = info
        self.expected = expected
        self.version = version
        self.id = uuid.uuid4().hex
        market = self.market = m.overview(info) if info else None
        self.stocks = []
        self.details = {}
        if not market:
            self.summary = None
            return
        closing = conditions.closing_history(info, info["quotes"].keys() - m.INDICES.keys())
        market["ranking"] = dict(version=scoring.VERSION, weights=scoring.WEIGHTS)
        try:
            members, _ = portfolio.sources()
            broad = members.get("Nifty 500", {})
            market["condition"] = conditions.current(info, expected, broad, closing)
        except ValueError:
            market["condition"] = None
        try:
            index, history = closing
            if market["condition"] and len(index) >= 51:
                group = broad.get(market["condition"]["membership"], []) if broad else m.GROUPS["Nifty 500"]
                session = scoring.Session(index, history, group, market["condition"], scoring.filings())
                for stock in market["stocks"]:
                    symbol = stock["symbol"]
                    stock["broad"] = scoring.describe(session, symbol, history.get(symbol, []))
        except ValueError as exc:
            market["ranking"]["error"] = str(exc)
        self.summary = {k: v for k, v in market.items() if k != "stocks"}
        for stock in market["stocks"]:
            self.details[stock["symbol"]] = stock
            rows = stock["rows"]
            short = {k: v for k, v in stock.items() if k not in (
                "rows", "checks", "sma20", "sma50", "vol", "rsi", "broad", "day")}
            if stock.get("broad"):
                short["broad"] = {k: stock["broad"][k] for k in ("total", "coverage")}
            self.stocks.append(dict(short, trend=[b[4] for b in rows], high=rows[-1][2], low=rows[-1][3]))


view_lock = threading.Lock()
view = None


def market_view():
    global view
    account = m.workspace.get()
    # Demo visits share a read-only view of prices, never journals or research.
    owner = m.using(account.cache) if account and account.cache else nullcontext()
    account = account.cache if account and account.cache else account
    with owner, view_lock:
        version = replay.inputs()
        info = m.snapshot()
        expected = max(m.expected_close(m.now()), info.get("date", ""))
        cached = account.view if account else view
        if (cached is None or (cached.info is not info and (cached.info or info))
                or cached.version != version or cached.expected != expected):
            cached = MarketView(info, expected, version)
            if account:
                account.view = cached
            else:
                view = cached
        return cached


def books(desk):
    real, recorded = ledger(desk["fills"])
    paper, simulated = ledger(desk["fills"], True)
    return dict(real=real, paper=paper, recorded=recorded, simulated=simulated)


def personal(desk, action=""):
    result = dict(desk={k: v for k, v in desk.items() if k != "fills"})
    if action not in ("watch", "read", "settings"):
        result.update(books(desk))
    return result


def dashboard():
    """Compatibility endpoint for existing clients."""
    current = market_view()
    with lock:
        desk = state()
        return dict(desk=desk, **books(desk), market=current.market, status=current_status().copy(),
                    symbols=sorted(m.UNIVERSE), today=m.now().date().isoformat(),
                    expected=current.expected,
                    companies={s: dict(symbol=s, name=name, sector=sector, size=m.SIZES[s])
                               for s, (name, sector) in m.UNIVERSE.items()})


def data_health():
    current = market_view()
    info = current.info
    clock = m.now()
    stocks = current.details.values()
    dated = sum(bool(s.get("broad") and "fundamentals" not in s["broad"]["missing"]) for s in stocks)
    account = m.workspace.get()
    with research().lock:
        checks = research().health.copy()
    return dict(date=info.get("date"), expected=current.expected, scanned=info.get("scanned"),
                duration=info.get("duration"), refresh=info.get("refresh"), failed=info.get("failed", []),
                total=len(m.UNIVERSE), scored=len(stocks), dated=dated, research=checks,
                next=refresh.next_scan(clock, info) if state()["auto"] else None,
                **(account.activity if account else activity), **current_status())


def daily_list(selected="", payload=None, publish=False):
    with lock:
        archive = shortlist.read()
        desk = state()
        current = market_view()
        config = archive["config"]
        if payload is not None:
            check(payload.get("rev") == archive["rev"] and payload.get("deskRev") == desk["rev"]
                  and payload.get("marketRev") == current.id, "Data changed. Refresh the shortlist and try again.")
            config = shortlist.settings(payload.get("config"))
            if config["strategy"] == "earnings":
                check(portfolio.sources()[1], "Post-earnings requires dated releases.")
        if selected:
            result = next((item for item in archive["lists"] if item["id"] == selected), None)
            check(result, "Unknown saved shortlist.")
        else:
            result = shortlist.build(current, config, desk, ledger(desk["fills"])[0], m.now())
        if publish or payload is not None:
            clock = m.now()
            if result["eligible"] and clock.isoformat() >= forward.opening(result["due"]):
                result = shortlist.build(current, config, desk, ledger(desk["fills"])[0], clock)
            shortlist.save(archive, config, result, clock)
            if publish:
                return
            current_status()["rev"] += 1
        history = [dict(id=item["id"], day=item["day"], saved=item["saved"],
                        strategy=item["config"]["strategy"], count=len(item["plans"]))
                   for item in reversed(archive["lists"])]
        # After the open, only display a list actually committed before the session.
        frozen = None
        if not result["eligible"] and result.get("due") == m.now().date().isoformat():
            frozen = next((item for item in reversed(archive["lists"])
                           if item["id"] == archive.get("latest") and item["due"] == result["due"]), None)
    return dict(rev=archive["rev"], config=config, result=result, history=history,
                frozen=frozen, review=shortlist.review(result, current, desk) if selected else {})


def read_api(path, symbol="", at=""):
    if path == "/api/news-history":
        check(symbol in m.UNIVERSE)
        return news.history(symbol, at)
    if path == "/api/news":
        check(not symbol or symbol in m.UNIVERSE)
        archive = news.read()
        clock = m.now()
        start = clock.date().isoformat()
        if (clock.hour, clock.minute) >= (9, 15):
            start = forward.next_day(start)
        items = [news.assess(row, clock) for row in news.recent(symbol)]
        grouped = {}
        for row in items:
            for ticker in row["symbols"]:
                grouped.setdefault(ticker, []).append(row)
        return dict(items=items, scores={s: news.score(group) for s, group in grouped.items()},
                    health=archive["health"], updated=archive.get("updated"),
                    shortlist=latest_symbols(), now=clock.isoformat(), sources=news.SOURCES,
                    calendar=news.upcoming(clock, start),
                    read=archive.get("read", []), disabled=archive.get("disabled", []),
                    cadence=archive.get("cadence", "All windows"))
    if path == "/api/shortlist":
        return daily_list(symbol)
    if path == "/api/automated":
        return forward.report(forward.read(), symbol)
    if path == "/api/strategies":
        return portfolio.options()
    if path == "/api/desk":
        return dashboard()
    if path == "/api/status":
        clock = m.now()
        current = market_view()
        return dict(current_status(), today=clock.date().isoformat(), expected=current.expected,
                    afterOpen=(clock.hour, clock.minute) >= (9, 15),
                    marketRev=current.id, deskRev=state()["rev"], researchRev=research().revision,
                    researching=research().busy)
    if path == "/api/data-health":
        return data_health()
    if path == "/api/portfolio":
        return personal(state())
    if path == "/api/journal":
        desk = state()
        entries = books(desk)
        return dict(rev=desk["rev"], recorded=entries["recorded"], simulated=entries["simulated"])
    if path == "/api/watchlist":
        desk = state()
        return dict(rev=desk["rev"], watch=desk["watch"])
    if path == "/api/alerts":
        desk = state()
        return dict(rev=desk["rev"], read=desk["read"])
    if path == "/api/market":
        current = market_view()
        return dict(marketRev=current.id, market=current.summary)
    if path == "/api/stocks":
        current = market_view()
        pending = [dict(symbol=s, name=name, sector=sector, size=m.SIZES[s])
                   for s, (name, sector) in m.UNIVERSE.items() if s not in current.details]
        return dict(marketRev=current.id, stocks=current.stocks, pending=pending)
    if path == "/api/stock":
        current = market_view()
        check(symbol in current.details, "Closing data changed. Refresh this stock.")
        return dict(marketRev=current.id, stock=current.details[symbol],
                    history=current.info["quotes"][symbol][-253:])
    if path == "/api/run":
        return worker().get(symbol)
    if path == "/api/history":
        check(symbol in m.UNIVERSE)
        return m.snapshot().get("quotes", {}).get(symbol, [])[-253:]
    if path == "/api/research":
        check(not symbol or symbol in m.UNIVERSE)
        return research().read(symbol)
    raise LookupError("Unknown route")


def write_api(path, p):
    check(isinstance(p, dict))
    if path == "/api/news":
        return news.configure(p)
    if path == "/api/shortlist":
        return daily_list(payload=p)
    if path == "/api/automated":
        result = forward.change(p, market_view())
        with lock:
            current_status()["rev"] += 1
        return result
    if path == "/api/compare":
        return worker().run("compare", portfolio.settings(p), p.get("background") is True)
    if path == "/api/scan":
        check(not p or p in ({"job": "close"}, {"job": "repair"}), "Only closing scans are supported.")
        started = start_scan(p.get("job", "close"))
        check(started or current_status()["running"], "Another scan is running. Try again shortly.")
        return current_status().copy()
    if path == "/api/refresh":
        check(p.get("task") in ("fundamentals", "news", "reference"))
        check(research().start(p["task"], tracked(state()), True), "Research refresh in progress.")
        return dict(researching=True)
    if path == "/api/backtest":
        check(p["symbol"] in m.UNIVERSE or p["symbol"] in m.GROUPS or p["symbol"] == "All")
        check(type(p["days"]) is int and 1 <= p["days"] <= 30)
        params = dict(symbol=p["symbol"], threshold=number(p["threshold"], 65, 100),
                      days=p["days"], cost=number(p["cost"], 0, 10))
        return worker().run("backtest", params, p.get("background") is True)
    check(path in {"/api/settings", "/api/read", "/api/remove", "/api/levels", "/api/watch", "/api/fill"})
    action = path.removeprefix("/api/")
    with lock:
        save(action, p)
        if p.get("partial") is True:
            return personal(state(), action)
    return dashboard()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(m.DIST))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        super().end_headers()

    def valid_host(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def translate_path(self, path):
        if urlsplit(path).path in ("/guide", "/guide/"):
            path = "/index.html"
        return super().translate_path(path)

    def reply(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json;charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.valid_host():
            return self.send_error(403)
        path = urlsplit(self.path)
        if not path.path.startswith("/api/"):
            return super().do_GET()
        if path.path == "/api/session":
            return self.reply({"mode": "local"})
        try:
            query = parse_qs(path.query)
            self.reply(read_api(path.path, query.get("symbol", [""])[0], query.get("at", [""])[0]))
        except ValueError as exc:
            self.reply({"error": str(exc)}, 400)
        except LookupError:
            self.send_error(404)

    def do_POST(self):
        if (not self.valid_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            check(0 < size <= 65536)
            p = json.loads(self.rfile.read(size))
            self.reply(write_api(self.path, p))
        except (TypeError, KeyError, ValueError, OverflowError) as exc:
            self.reply({"error": str(exc) or "Invalid values"}, 400)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    os.umask(0o077)
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as server:
        threading.Thread(target=scheduler, daemon=True).start()
        print(f"Swingdesk running at {URL}", flush=True)
        if "--open" in sys.argv:
            webbrowser.open(URL)
        server.serve_forever()
