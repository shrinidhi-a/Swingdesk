"""Production entry point. One process owns the journal, sessions and jobs."""
import json
import logging
import os
import re
import secrets
import threading
import time
from collections import deque

from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
from waitress import serve
from werkzeug.exceptions import HTTPException
from werkzeug.utils import send_from_directory
from werkzeug.wrappers import Request, Response

from . import manage, market, server

COOKIE = "__Host-swingdesk"
SESSION_SECONDS = 12 * 3600
MAX_BODY = 65536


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
        self.sessions = {}
        self.failures = deque()
        self.mutex = threading.Lock()
        self.verifying = threading.Lock()

    def login(self, body):
        username = body.get("username")
        password = body.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
            return error("Invalid login.", 400)
        # One owner account. Bound concurrent password work and failed attempts
        # globally; never rely on client-provided forwarding headers for limits.
        if not self.verifying.acquire(blocking=False):
            return error("A sign-in is in progress. Try again shortly.", 429)
        try:
            clock = time.monotonic()
            while self.failures and self.failures[0] <= clock-300:
                self.failures.popleft()
            if len(self.failures) >= 8:
                response = error("Too many attempts. Try again in five minutes.", 429)
                response.headers["Retry-After"] = "300"
                return response
            try:
                verified = manage.HASHER.verify(self.password_hash, password)
            except VerifyMismatchError:
                verified = False
            if not verified or not secrets.compare_digest(self.username.encode(), username.encode()):
                self.failures.append(clock)
                return error("Incorrect username or password.", 401)
            self.failures.clear()
            token = secrets.token_urlsafe(32)
            with self.mutex:
                if len(self.sessions) >= 16:
                    self.sessions.pop(next(iter(self.sessions)))
                self.sessions[token] = clock + SESSION_SECONDS
            response = reply({"mode": "hosted", "username": self.username})
            response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, secure=True, httponly=True,
                                samesite="Strict", path="/")
            return response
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
            if path not in ("/", "/mark.svg") and not path.startswith(("/assets/", "/logos/")):
                return error("Not found.", 404)
            return send_from_directory(market.DIST, path.lstrip("/") or "index.html",
                                       req.environ, conditional=False)
        if req.method == "POST":
            if req.headers.get("Origin") != self.origin or req.mimetype != "application/json":
                return error("Invalid request origin or content type.", 403)
            req.max_content_length = MAX_BODY
            body = req.get_json()
            if not isinstance(body, dict):
                return error("Expected a JSON object.", 400)
            if path == "/api/login":
                return self.login(body)
        token = req.cookies.get(COOKIE)
        with self.mutex:
            valid = self.sessions.get(token, 0) > time.monotonic()
            if not valid or (req.method == "POST" and path == "/api/logout"):
                self.sessions.pop(token, None)
        if req.method == "POST" and path == "/api/logout":
            response = reply({"mode": "hosted"})
            response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="Strict", path="/")
            return response
        if req.method == "GET" and path == "/api/session":
            return reply({"mode": "hosted", "username": self.username if valid else None})
        if not valid:
            return error("Sign in to continue.", 401)
        try:
            if req.method == "POST":
                return reply(server.write_api(path, body))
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
    for job in (server.scheduler, manage.backup_loop):
        threading.Thread(target=job, daemon=True).start()
    serve(app, host=os.environ.get("SWING_BIND", "0.0.0.0"), port=8765, threads=6, channel_timeout=45,
          max_request_body_size=MAX_BODY, max_request_header_size=16384, ident="Swingdesk")


if __name__ == "__main__":
    main()
