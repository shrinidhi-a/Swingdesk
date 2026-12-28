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
from urllib.parse import urlsplit, parse_qs

from . import market as m
from . import conditions, portfolio, scoring

PORT = int(os.environ.get("SWING_PORT", "8765"))
URL = f"http://127.0.0.1:{PORT}"
JOURNAL = m.DATA / "desk.json"
lock = threading.RLock()
comparison_lock = threading.Lock()
status = {"running": False, "error": "", "intradayError": "", "job": "", "rev": 0}


def default_state():
    return dict(capital=0, risk=0.5, allocation=25, auto=True, watch=[], fills=[], read=[], rev=0)


def state():
    return json.loads(JOURNAL.read_text()) if JOURNAL.exists() else default_state()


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
        temp = JOURNAL.with_suffix(".tmp")
        temp.write_text(json.dumps(desk))
        temp.replace(JOURNAL)
        status["rev"] += 1


def focus_symbols(desk):
    symbols = set(desk["watch"])
    for paper in (False, True):
        lots, _ = ledger(desk["fills"], paper)
        symbols.update(lot["symbol"] for lot in lots)
    return symbols


def perform_scan(job, clock, focus):
    error = ""
    try:
        if job == "close":
            m.scan()
        else:
            m.scan_intraday(clock, focus, job == "full")
    except Exception as exc:
        error = str(exc)
    finally:
        with lock:
            status["error" if job == "close" else "intradayError"] = error
            status.update(running=False, job="", rev=status["rev"]+1)


def start_scan(job="close"):
    with lock:
        if status["running"]:
            return False
        clock = m.now()
        focus = set()
        if job != "close":
            check(m.market_open(clock), "Intraday scans run from 09:15 to 15:30 IST on NSE trading days.")
            focus = focus_symbols(state())
            if job == "focus" and not focus:
                return False
        status.update(running=True, job=job)
        threading.Thread(target=perform_scan, args=(job, clock, focus), daemon=True).start()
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
                and clock.hour in (18, 19) and m.trading_day(clock.date()))


def intraday_due(data, clock, focus):
    """Catch up once per slot, including after sleep or restart. A full pass covers focus too."""
    if not m.market_open(clock):
        return None
    quarter = clock.replace(minute=clock.minute // 15 * 15, second=0, microsecond=0)
    hourly = quarter.replace(minute=15)
    if hourly > quarter:
        hourly -= dt.timedelta(hours=1)
    if data["full"] < hourly.isoformat(timespec="seconds"):
        return "full"
    if focus and data["focus"] < quarter.isoformat(timespec="seconds"):
        return "focus"
    return None


def scheduler():
    last_close = last_intraday = calendar_hour = None
    while True:
        try:
            clock = m.now()
            hour = clock.strftime("%Y%m%d%H")
            slot = (hour, clock.minute // 15)
            desk = state()
            if desk["auto"] and not status["running"]:
                if calendar_hour != hour:
                    calendar_hour = hour
                    m.refresh_calendar()
                if last_close != hour and scan_due(m.snapshot(), clock):
                    if start_scan():
                        last_close = hour
                elif last_intraday != slot and m.market_open(clock):
                    job = intraday_due(m.intraday(clock), clock, focus_symbols(desk))
                    if job and start_scan(job):
                        last_intraday = slot
        except Exception as exc:
            status["error"] = str(exc)
        time.sleep(20)


def dashboard():
    with lock:
        desk = state()
        info = m.snapshot()
        real, recorded = ledger(desk["fills"])
        paper, simulated = ledger(desk["fills"], True)
        clock = m.now()
        expected = m.expected_close(clock)
        market = m.overview(info) if info else None
        if market:
            closing = conditions.closing_history(info, info["quotes"].keys() - m.INDICES.keys())
            market["ranking"] = dict(version=scoring.VERSION, weights=scoring.WEIGHTS)
            try:
                members, _ = portfolio.sources()
                broad = members.get("Nifty 500", {})
                market["condition"] = conditions.current(info, expected, broad, closing)
            except ValueError:
                # A malformed optional research input must not block access to the journal.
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
        return dict(desk=desk, real=real, recorded=recorded, paper=paper, simulated=simulated,
                    market=market, status=status.copy(),
                    symbols=sorted(m.UNIVERSE), today=clock.date().isoformat(),
                    intraday=m.intraday(clock), expected=expected,
                    companies={s: dict(symbol=s, name=name, sector=sector, size=m.SIZES[s])
                               for s, (name, sector) in m.UNIVERSE.items()})


def read_api(path, symbol=""):
    if path == "/api/strategies":
        return portfolio.options()
    if path == "/api/desk":
        return dashboard()
    if path == "/api/status":
        clock = m.now()
        return dict(status, today=clock.date().isoformat(), marketOpen=m.market_open(clock),
                    expected=m.expected_close(clock))
    if path == "/api/history":
        check(symbol in m.UNIVERSE)
        return m.snapshot().get("quotes", {}).get(symbol, [])[-253:]
    if path == "/api/research":
        check(not symbol or symbol in m.UNIVERSE)
        return dict(items=m.fundamentals(symbol, m.now().date()) if symbol else {},
                    news=m.news(symbol, m.now().strftime("%Y%m%d%H")))
    raise LookupError("Unknown route")


def write_api(path, p):
    check(isinstance(p, dict))
    if path == "/api/compare":
        check(comparison_lock.acquire(blocking=False), "A comparison is running. Try again shortly.")
        try:
            return portfolio.compare(m.snapshot(), p)
        finally:
            comparison_lock.release()
    if path == "/api/scan":
        job = p.get("job", "close")
        check(job in ("close", "full"))
        start_scan(job)
        return status.copy()
    if path == "/api/backtest":
        check(p["symbol"] in m.UNIVERSE or p["symbol"] in m.GROUPS or p["symbol"] == "All")
        check(type(p["days"]) is int and 1 <= p["days"] <= 30)
        return m.backtest(m.snapshot(), p["symbol"], number(p["threshold"], 65, 100),
                          p["days"], number(p["cost"], 0, 10))
    check(path in {"/api/settings", "/api/read", "/api/remove", "/api/levels", "/api/watch", "/api/fill"})
    save(path.removeprefix("/api/"), p)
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
            self.reply(read_api(path.path, parse_qs(path.query).get("symbol", [""])[0]))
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
