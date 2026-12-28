"""Production entry point. One process owns the journal, sessions and jobs."""
import ipaddress
import json
import logging
import os
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
from waitress import serve
from werkzeug.exceptions import HTTPException
from werkzeug.utils import send_from_directory
from werkzeug.wrappers import Request, Response

from . import audit, demo, manage, market, server

COOKIE = "__Host-swingdesk"
SESSION_SECONDS = 12 * 3600
DEMO_SECONDS = 3600
MAX_VISITS = 24
MAX_BODY = 65536
DEMO_PAGES = {"Overview", "Shortlist", "Screener", "Watchlist", "Portfolio", "Trade journal",
              "News", "Auto paper", "Backtest", "Alerts"}


@dataclass
class Session:
    username: str
    workspace: server.Workspace | None
    expires: float
    # A non-secret tab binding. A replaced cookie must not silently redirect
    # the old tab's saves or polling requests into another workspace.
    binding: str = field(default_factory=lambda: secrets.token_hex(16))
    writes: deque = field(default_factory=deque)
    audit_id: str = ""
    expires_at: str = ""
    audit_saved: float = 0.0

    @property
    def visitor(self):
        return bool(self.workspace and self.workspace.demo)


def action_label(path, body):
    """Describe accepted demo actions; private account activity is not recorded."""
    if path == "/api/scan":
        return "Started history repair" if body.get("job") == "repair" else "Started closing scan"
    if path == "/api/refresh":
        return {"news": "Refreshed news", "fundamentals": "Refreshed fundamentals",
                "reference": "Refreshed index lists"}.get(body.get("task"), "Refreshed research")
    if path == "/api/backtest":
        return "Ran original backtest"
    if path == "/api/compare":
        return "Ran portfolio comparison"
    if path == "/api/shortlist":
        return "Saved shortlist configuration"
    if path == "/api/automated":
        verb = {"start": "Started", "pause": "Paused", "resume": "Resumed", "stop": "Stopped",
                "delete": "Deleted"}.get(body.get("action"), "Updated")
        return f"{verb} automated paper portfolio"
    if path == "/api/fill":
        side = str(body.get("side", "")).lower()
        side = side if side in ("buy", "sell") else "trade"
        return f"Logged {'paper ' if body.get('paper') else 'actual '}{side}"
    return {
        "/api/settings": "Changed trading settings",
        "/api/watch": "Changed watchlist",
        "/api/read": "Marked alerts read",
        "/api/remove": "Removed a journal fill",
        "/api/levels": "Updated stop/target alerts",
        "/api/news": "Updated news read state" if "read" in body else "Updated news preferences",
    }.get(path)


def limited(history, count, seconds):
    now = time.monotonic()
    while history and history[0] <= now-seconds:
        history.popleft()
    if len(history) >= count:
        return True
    history.append(now)
    return False


def reply(body, code=200):
    return Response(json.dumps(body, allow_nan=False), status=code, mimetype="application/json")


def error(message, code):
    return reply({"error": message}, code)


def validate_domain(domain):
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(domain) > 253 or not re.fullmatch(rf"(?:{label}\.)+[a-z]{{2,63}}", domain):
        raise ValueError("Set SWING_DOMAIN to a lowercase DNS hostname without a scheme, port or path.")


class Application:
    def __init__(self, domain, account, proxy_ip=None):
        validate_domain(domain)
        self.domain = domain
        self.proxy_ip = proxy_ip
        self.origin = "https://" + domain
        self.username = account["username"]
        self.password_hash = account["hash"]
        if not self.username or not self.password_hash.startswith("$argon2id$"):
            raise ValueError("Invalid Swingdesk account.")
        self.hashes = {self.username: self.password_hash}
        self.members = {}
        for name, digest in account.get("members", {}).items():
            manage.check_name(name)
            directory = market.DATA/"members"/name
            if (name.lower() in {u.lower() for u in self.hashes} or not digest.startswith("$argon2id$")
                    or directory.is_symlink() or not (directory/"desk.json").is_file()):
                raise ValueError("Invalid member account or missing journal.")
            self.hashes[name] = digest
            self.members[name] = server.Workspace(directory)
        self.demo = demo.Demo() if account.get("demo") is True else None
        self.sessions = {}
        self.failures = deque()
        self.mutex = threading.Lock()
        self.verifying = threading.Lock()
        self.starts = deque()
        self.jobs = {}
        audit.boot()

    def is_admin(self, session):
        return bool(session and not session.visitor and session.username == self.username)

    def describe(self, session=None):
        data = dict(mode="hosted", username=session.username if session else None,
                    demoAvailable=bool(self.demo), admin=self.is_admin(session))
        if session:
            data.update(binding=session.binding, demo=session.visitor)
        return reply(data)

    def client(self, req):
        ip = req.remote_addr or ""
        if self.proxy_ip and req.remote_addr == self.proxy_ip:
            forwarded = (req.headers.get("X-Real-IP") or "").strip()
            try:
                ip = str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
        agent = (req.headers.get("User-Agent") or "").replace("\r", " ").replace("\n", " ").strip()[:400]
        return ip, agent

    def role(self, username):
        if username == self.username:
            return "admin"
        return "member" if username in self.members else "unknown"

    def touch(self, session):
        if not session or not session.audit_id:
            return
        now = time.monotonic()
        persist = now-session.audit_saved >= 15
        audit.touch(session.audit_id, persist=persist)
        if persist:
            session.audit_saved = now

    def prune(self):
        now = time.monotonic()
        for token, session in list(self.sessions.items()):
            if session.expires <= now:
                del self.sessions[token]
                if session.audit_id:
                    audit.end_session(session.audit_id, "expired", at=session.expires_at)

    def visitors(self):
        if self.demo:
            self.demo.refresh()
        with self.mutex:
            self.prune()
            return [s.workspace for s in self.sessions.values() if s.visitor]

    def issue(self, username, workspace, previous, client):
        token = secrets.token_urlsafe(32)
        ip, agent = client
        with self.mutex:
            self.prune()
            visitor = bool(workspace and workspace.demo)
            ttl = DEMO_SECONDS if visitor else SESSION_SECONDS
            if visitor and previous in self.sessions:
                return error("Sign out before starting a demo.", 409)
            old = self.sessions.pop(previous, None)
            if old and old.audit_id:
                audit.end_session(old.audit_id, "replaced")
            active = [k for k, s in self.sessions.items() if s.username == username]
            if visitor and len(active) >= MAX_VISITS:
                return error("All demo spaces are in use. Please try again later.", 429)
            if not visitor and len(active) >= 16:
                old = self.sessions.pop(active[0])
                if old and old.audit_id:
                    audit.end_session(old.audit_id, "session_limit")
            sid, _, expires_at = audit.start_session(
                "demo" if visitor else "private", username,
                "guest" if visitor else ("admin" if username == self.username else "member"),
                ip, agent, ttl)
            now = time.monotonic()
            session = Session(username, workspace, now+ttl, audit_id=sid, expires_at=expires_at,
                              audit_saved=now)
            self.sessions[token] = session
        response = self.describe(session)
        response.set_cookie(COOKIE, token, max_age=ttl, secure=True, httponly=True,
                            samesite="Strict", path="/")
        return response

    def try_demo(self, previous, client):
        if not self.demo:
            return error("Demo unavailable.", 404)
        with self.mutex:
            self.prune()
            if previous in self.sessions:
                return error("Sign out before starting a demo.", 409)
            if (sum(s.visitor for s in self.sessions.values()) >= MAX_VISITS
                    or limited(self.starts, 12, 60)):
                return error("The demo is busy. Please try again later.", 429)
        workspace = self.demo.visit()
        response = self.issue("Demo", workspace, previous, client)
        if response.status_code != 200:
            workspace.temp.cleanup()
        return response

    def login(self, body, previous=None, client=("", "")):
        username = body.get("username")
        password = body.get("password")
        ip, agent = client
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
            name = username if isinstance(username, str) else ""
            audit.record_attempt(name, self.role(name), "invalid", "Invalid sign-in request.", ip, agent)
            return error("Invalid login.", 400)
        role = self.role(username)
        # Bound concurrent password work and failed attempts
        # globally; never rely on client-provided forwarding headers for limits.
        if not self.verifying.acquire(blocking=False):
            return error("A sign-in is in progress. Try again shortly.", 429)
        try:
            clock = time.monotonic()
            while self.failures and self.failures[0] <= clock-300:
                self.failures.popleft()
            if len(self.failures) >= 8:
                audit.record_attempt(username, role, "blocked", "Too many failed attempts.", ip, agent)
                response = error("Too many attempts. Try again in five minutes.", 429)
                response.headers["Retry-After"] = "300"
                return response
            try:
                verified = manage.HASHER.verify(self.hashes.get(username, self.password_hash), password)
            except VerifyMismatchError:
                verified = False
            if not verified or username not in self.hashes:
                self.failures.append(clock)
                audit.record_attempt(username, role, "failed", "Incorrect username or password.", ip, agent)
                return error("Incorrect username or password.", 401)
            self.failures.clear()
            return self.issue(username, self.members.get(username), previous, client)
        finally:
            self.verifying.release()

    def dispatch(self, req):
        # Check the direct connection, never a client-supplied forwarding header.
        if self.proxy_ip and req.remote_addr != self.proxy_ip:
            return error("Unrecognized proxy.", 403)
        if req.environ.get("HTTP_HOST") != self.domain:
            return error("Unrecognized host.", 403)
        path = req.path
        if req.method == "GET" and path == "/healthz":
            return reply({"ok": True})
        if req.method not in ("GET", "HEAD", "POST"):
            return error("Unsupported method.", 405)
        if req.method in ("GET", "HEAD") and not path.startswith("/api/"):
            if path not in ("/", "/guide", "/guide/", "/mark.svg") and not path.startswith(("/assets/", "/logos/")):
                return error("Not found.", 404)
            filename = "index.html" if path in ("/", "/guide", "/guide/") else path.lstrip("/")
            return send_from_directory(market.DIST, filename, req.environ, conditional=False)
        token = req.cookies.get(COOKIE)
        client = self.client(req)
        if req.method == "POST":
            if req.headers.get("Origin") != self.origin or req.mimetype != "application/json":
                return error("Invalid request origin or content type.", 403)
            req.max_content_length = MAX_BODY
            body = req.get_json()
            if not isinstance(body, dict):
                return error("Expected a JSON object.", 400)
            if path == "/api/login":
                return self.login(body, token, client)
            if path == "/api/demo":
                return self.try_demo(token, client)
        with self.mutex:
            self.prune()
            session = self.sessions.get(token)
            if req.method == "GET" and path == "/api/session":
                if session:
                    self.touch(session)
                return self.describe(session)
            binding = req.headers.get("X-Swingdesk-Session")
            if session and (binding or self.demo or self.members) and binding != session.binding:
                return error("Session changed. Reload to continue.", 401)
            if req.method == "POST" and path == "/api/logout":
                removed = self.sessions.pop(token, None)
                if removed and removed.audit_id:
                    audit.end_session(removed.audit_id, "signed_out")
                response = self.describe()
                response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="Strict", path="/")
                return response
            if session and session.visitor:
                if req.method == "POST" and limited(session.writes, 60, 60):
                    return error("Too many demo edits. Try again in a minute.", 429)
                limits = {"/api/scan": 2, "/api/refresh": 8, "/api/research": 60,
                          "/api/backtest": 12, "/api/compare": 12}
                if path in limits and limited(self.jobs.setdefault(path, deque()), limits[path], 60):
                    return error("Demo limit reached. Try again in a minute.", 429)
        if not session:
            return error("Sign in to continue.", 401)
        self.touch(session)
        if req.method == "POST" and path == "/api/visit":
            if not session.visitor:
                return error("Demo access required.", 403)
            page = body.get("page")
            if page not in DEMO_PAGES:
                return error("Invalid page.", 400)
            audit.add_event(session.audit_id, "page", f"Opened {page}")
            return reply({"ok": True})
        if req.method == "GET" and path == "/api/admin":
            if not self.is_admin(session):
                return error("Administrator access required.", 403)
            return reply(audit.report())
        try:
            with market.using(session.workspace):
                if req.method == "POST":
                    response = reply(server.write_api(path, body))
                    if session.visitor and response.status_code < 400:
                        label = action_label(path, body)
                        if label:
                            audit.add_event(session.audit_id, "action", label)
                    return response
                return reply(server.read_api(path, req.args.get("symbol", ""), req.args.get("at", "")))
        except (TypeError, KeyError, ValueError, OverflowError) as exc:
            return error(str(exc) if type(exc) is ValueError else "Invalid request.", 400)
        except LookupError:
            return error("Not found.", 404)

    def __call__(self, environ, start_response):
        try:
            response = self.dispatch(Request(environ))
        except HTTPException as exc:
            response = error(exc.name, exc.code)
        except Exception:
            logging.exception("Request failed")
            response = error("Request failed.", 500)
        response.headers.update({
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        })
        return response(environ, start_response)


def main():
    os.umask(0o077)
    if not manage.ACCOUNT.exists() or not manage.KEY.exists():
        raise SystemExit("Missing account or backup key. Initialize with python -m backend.manage init before first use.")
    Fernet(manage.KEY.read_bytes())
    app = Application(os.environ.get("SWING_DOMAIN", ""), json.loads(manage.ACCOUNT.read_bytes()),
                      proxy_ip=os.environ.get("SWING_PROXY_IP"))
    market.spawn(server.scheduler, tuple(app.members.values()), app.visitors)
    market.spawn(manage.backup_loop)
    serve(app, host=os.environ.get("SWING_BIND", "0.0.0.0"), port=8765, threads=6, channel_timeout=45,
          max_request_body_size=MAX_BODY, max_request_header_size=16384, ident="Swingdesk")


if __name__ == "__main__":
    main()
