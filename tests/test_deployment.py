"""Run with the pinned production dependencies: python -m unittest discover -s tests."""
import datetime as dt
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet, InvalidToken
from werkzeug.test import Client

from backend import audit, forward, manage, market, news, production, server, shortlist


class IsolatedData(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for module, name, value in [
            (market, "DATA", self.root),
            (market, "SNAPSHOT", self.root / "market.json"),
            (market, "CALENDAR", self.root / "holidays.json"),
            (manage, "BACKUPS", self.root / "backups"),
            (manage, "ACCOUNT", self.root / "account.json"),
            (manage, "KEY", self.root / "backup.key"),
            (server, "JOURNAL", self.root / "desk.json"),
        ]:
            self.enterContext(patch.object(module, name, value))
        audit.clear_cache()
        self.addCleanup(audit.clear_cache)


class AccessTests(IsolatedData):
    site = "https://desk.example.test"

    @classmethod
    def setUpClass(cls):
        cls.user = {"username": "tester", "password": "for-unit-tests-only"}
        cls.account = {"username": cls.user["username"], "hash": manage.HASHER.hash(cls.user["password"])}

    def setUp(self):
        super().setUp()
        self.app = production.Application("desk.example.test", self.account)
        self.client = Client(self.app)

    def post(self, path, body, origin=site):
        return self.client.post("/api/" + path, base_url=self.site, json=body, headers={"Origin": origin})

    def test_domain_required(self):
        for domain in ("", "*", "http://desk.example.test", "example.com:8080", "example.com/"):
            with self.assertRaises(ValueError):
                production.Application(domain, self.account)
        self.assertEqual(self.client.get("/api/session", base_url="https://wrong.example.test").status_code, 403)

    def test_only_configured_proxy_can_connect(self):
        client = Client(production.Application("desk.example.test", self.account, proxy_ip="192.0.2.1"))
        response = client.get("/api/session", base_url=self.site,
                              environ_overrides={"REMOTE_ADDR": "192.0.2.2"},
                              headers={"X-Forwarded-For": "192.0.2.1"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(client.get("/healthz", base_url=self.site,
                                    environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).status_code, 200)

    def test_no_anonymous_access(self):
        for name in ("desk", "research", "status", "strategies", "data-health", "portfolio", "watchlist",
                     "journal", "alerts", "market", "stocks", "stock", "run", "automated", "shortlist", "news", "news-history"):
            self.assertEqual(self.client.get("/api/"+name, base_url=self.site).status_code, 401)
        for name in ("watch", "settings", "scan", "fill", "remove", "backtest", "compare", "refresh", "automated", "shortlist", "news"):
            self.assertEqual(self.post(name, {}).status_code, 401)
        self.assertEqual(self.client.get("/data/desk.json", base_url=self.site).status_code, 404)

    def test_standalone_guide_is_public_html(self):
        (self.root/"index.html").write_text("<div id=root></div>")
        with patch.object(market, "DIST", self.root):
            for path in ("/guide", "/guide/"):
                response = self.client.get(path, base_url=self.site)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "text/html")
                self.assertIn(b"id=root", response.data)
                response.close()

    def test_session_and_logout(self):
        response = self.post("login", self.user)
        self.assertEqual(response.status_code, 200)
        for attr in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(attr, response.headers["Set-Cookie"])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.post("watch", {"symbol": "ITC", "rev": 0}).json["desk"]["watch"], ["ITC"])
        self.assertEqual(self.post("logout", {}).status_code, 200)
        self.assertFalse(self.app.sessions)
        self.assertEqual(self.client.get("/api/desk", base_url=self.site).status_code, 401)

    def test_reject_other_origins_and_bad_payloads(self):
        for origin in ("", "null", "http://desk.example.test", "https://other.example.test"):
            self.assertEqual(self.post("login", self.user, origin).status_code, 403)
        self.post("login", self.user)
        self.assertEqual(self.post("watch", {"symbol": "ITC", "rev": 0}, "https://elsewhere.test").status_code, 403)
        self.assertEqual(self.post("watch", []).status_code, 400)
        self.assertEqual(self.post("watch", {"text": "a"*70000}).status_code, 413)
        self.assertFalse(server.JOURNAL.exists())

    def test_expiry(self):
        self.post("login", self.user)
        with patch.object(time, "monotonic", return_value=time.monotonic()+production.SESSION_SECONDS+1):
            self.assertEqual(self.client.get("/api/desk", base_url=self.site).status_code, 401)

    def test_failure_throttle(self):
        with patch.object(manage.HASHER.__class__, "verify", return_value=False):
            for _ in range(8):
                self.assertEqual(self.post("login", self.user).status_code, 401)
        self.assertEqual(self.post("login", self.user).status_code, 429)
        self.assertFalse(self.app.sessions)
        folder = audit.report()
        self.assertEqual(len(folder["attempts"]), 9)
        self.assertEqual([a["event"] for a in folder["attempts"][:2]], ["blocked", "failed"])
        self.assertNotIn("for-unit-tests-only", (self.root/audit.FILE).read_text())

    def test_admin_audit_uses_trusted_proxy_client_details(self):
        app = production.Application("desk.example.test", self.account, proxy_ip="192.0.2.1")
        client = Client(app)
        agent = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                 "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36")
        response = client.post("/api/login", base_url=self.site, json=self.user,
                               headers={"Origin": self.site, "X-Real-IP": "203.0.113.45",
                                        "X-Forwarded-For": "198.51.100.9", "User-Agent": agent},
                               environ_overrides={"REMOTE_ADDR": "192.0.2.1"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["admin"])
        binding = response.json["binding"]
        report = client.get("/api/admin", base_url=self.site,
                            headers={"X-Swingdesk-Session": binding},
                            environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).json
        session = report["sessions"][0]
        self.assertEqual((session["kind"], session["role"], session["ip"]),
                         ("private", "admin", "203.0.113.45"))
        self.assertEqual((session["browser"], session["os"]), ("Chrome 134", "macOS"))
        self.assertEqual(session["agent"], agent)
        app.sessions.clear()


class WorkspaceTests(IsolatedData):
    site = AccessTests.site

    @classmethod
    def setUpClass(cls):
        cls.owner = dict(username="primary", password="first test secret")
        cls.member = dict(username="member", password="second test secret")
        cls.config = dict(username="primary", hash=manage.HASHER.hash(cls.owner["password"]),
                          members={"member": manage.HASHER.hash(cls.member["password"])}, demo=True)

    def setUp(self):
        super().setUp()
        self.directory = self.root/"members"/"member"
        self.directory.mkdir(parents=True)
        (self.directory/"desk.json").write_text(json.dumps(server.default_state()))
        server.JOURNAL.write_text(json.dumps(dict(server.default_state(), watch=["ITC"], capital=314159)))
        self.app = production.Application("desk.example.test", self.config)
        self.addCleanup(self.app.sessions.clear)
        self.enterContext(patch.object(server, "view", None))
        self.enterContext(patch.dict(server.status))

    def request(self, client, path, body=None, binding=None):
        headers = {"Origin": self.site, "X-Swingdesk-Session": binding or getattr(client, "binding", "")}
        return client.open("/api/"+path, base_url=self.site, headers=headers,
                           method="GET" if body is None else "POST", json=body)

    def login(self, credentials=None, client=None):
        client = client or Client(self.app)
        result = self.request(client, "login" if credentials else "demo", credentials or {})
        self.assertEqual(result.status_code, 200, result.json)
        client.binding = result.json["binding"]
        self.assertEqual(result.json["demo"], not credentials)
        return client

    def test_member_books_and_preferences_are_persistent_and_private(self):
        before = server.JOURNAL.read_bytes()
        user = self.login(self.member)
        self.assertEqual(self.request(user, "portfolio").json["desk"]["capital"], 0)
        self.request(user, "watch", dict(rev=0, symbol="INFY", username="primary"))
        self.request(user, "news", dict(disabled=["Companies"], cadence="Manual only"))
        for i in (1, 2):
            posted = self.request(user, "fill", dict(rev=i, symbol="ITC", day="2024-01-01", qty=i,
                                  price=400, side="Buy", fees=3, paper=i==2, stop=375, target=450))
            self.assertEqual(posted.status_code, 200)
        self.request(user, "logout", {})
        member = self.login(self.member)
        book = self.request(member, "portfolio").json
        self.assertEqual((book["real"][0]["qty"], book["paper"][0]["qty"]), (1, 2))
        self.assertEqual(book["desk"]["watch"], ["INFY"])
        self.assertEqual(self.request(member, "news").json["cadence"], "Manual only")
        primary = self.login(self.owner)
        self.assertEqual(self.request(primary, "news").json["cadence"], "All windows")
        self.assertFalse(self.request(primary, "portfolio").json["real"])
        self.assertEqual(before, server.JOURNAL.read_bytes())
        self.assertIsNone(market.workspace.get())

    def test_cookie_change_does_not_redirect_an_old_tabs_writes(self):
        user = self.login(self.member)
        old = user.binding
        self.login(self.owner, user)
        self.assertEqual(self.request(user, "portfolio", binding=old).status_code, 401)
        self.assertEqual(self.request(user, "watch", dict(rev=0, symbol="ITC"), old).status_code, 401)
        self.assertEqual(self.request(user, "demo", {}).status_code, 409)
        self.assertEqual(self.request(user, "portfolio").json["desk"]["watch"], ["ITC"])
        self.assertEqual(self.request(Client(self.app), "login", dict(self.member, username="primary")).status_code, 401)

    def test_demo_is_opt_in_and_separate_per_visit(self):
        off = production.Application("desk.example.test", dict(self.config, demo=False))
        self.assertEqual(self.request(Client(off), "demo", {}).status_code, 404)
        news.save(dict(items=[], health={"Stock:PRIVATE": {}}, read=["private"]))
        first, second = self.login(), self.login()
        start = self.request(first, "portfolio").json
        self.assertTrue(all(start[k] for k in ("real", "paper", "recorded", "simulated")))
        self.assertNotEqual(start["desk"]["capital"], 314159)
        self.assertFalse(self.request(first, "news").json["health"])
        self.request(first, "watch", dict(rev=0, symbol="ITC"))
        self.assertNotIn("ITC", self.request(first, "watchlist").json["watch"])
        self.assertIn("ITC", self.request(second, "watchlist").json["watch"])
        auto = self.request(first, "automated").json
        account = auto["accounts"][0]["id"]
        self.assertEqual(self.request(second, "automated?symbol="+account).status_code, 400)
        self.assertEqual(self.request(first, "automated", dict(action="pause", id=account,
                         rev=auto["rev"])).json["accounts"][0]["active"], False)
        self.assertTrue(self.request(second, "automated").json["accounts"][0]["active"])
        self.assertFalse(forward.read()["accounts"])
        self.assertEqual(server.state()["watch"], ["ITC"])
        self.request(first, "logout", {})
        self.assertEqual(self.request(first, "portfolio").status_code, 401)
        with patch.object(time, "monotonic", return_value=time.monotonic()+production.DEMO_SECONDS+1):
            self.assertEqual(self.request(second, "portfolio").status_code, 401)
        self.assertFalse(self.app.sessions)
        self.assertFalse(list(self.app.demo.root.glob("visit-*")))

    def test_only_primary_owner_can_read_complete_access_audit(self):
        anonymous = Client(self.app)
        self.assertEqual(self.request(anonymous, "admin").status_code, 401)
        member = self.login(self.member)
        self.assertFalse(self.request(member, "session").json["admin"])
        self.assertEqual(self.request(member, "admin").status_code, 403)
        bad = self.request(Client(self.app), "login", dict(username="primary", password="wrong"))
        self.assertEqual(bad.status_code, 401)
        primary = self.login(self.owner)
        self.assertTrue(self.request(primary, "session").json["admin"])
        demo = self.login()
        self.assertFalse(self.request(demo, "session").json["admin"])
        self.assertEqual(self.request(demo, "admin").status_code, 403)
        self.assertEqual(self.request(demo, "visit", {"page": "Screener"}).status_code, 200)
        self.assertEqual(self.request(demo, "visit", {"page": "Not a page"}).status_code, 400)
        auto = self.request(demo, "automated").json
        paused = self.request(demo, "automated", dict(action="pause", id=auto["accounts"][0]["id"],
                                                      rev=auto["rev"]))
        self.assertEqual(paused.status_code, 200)
        self.request(demo, "logout", {})
        self.request(member, "logout", {})
        report = self.request(primary, "admin").json
        self.assertEqual(report["stats"]["activePrivate"], 1)
        self.assertEqual(report["stats"]["activeDemo"], 0)
        private = {s["username"]: s for s in report["sessions"] if s["kind"] == "private"}
        self.assertEqual(private["member"]["endReason"], "signed_out")
        self.assertIsNone(private["primary"]["ended"])
        visits = [s for s in report["sessions"] if s["kind"] == "demo"]
        self.assertEqual(len(visits), 1)
        labels = [e["label"] for e in visits[0]["events"]]
        self.assertEqual(visits[0]["endReason"], "signed_out")
        self.assertIn("Opened Screener", labels)
        self.assertIn("Paused automated paper portfolio", labels)
        self.assertIn("Signed out", labels)
        attempt = report["attempts"][0]
        self.assertEqual((attempt["username"], attempt["role"], attempt["event"]),
                         ("primary", "admin", "failed"))
        self.assertEqual((attempt["browser"], attempt["os"]), ("Unknown", "Unknown"))
        text = (self.root/audit.FILE).read_text()
        self.assertNotIn("wrong", text)

    def test_audit_records_expiry_restart_and_backup(self):
        member = self.login(self.member)
        with patch.object(time, "monotonic", return_value=time.monotonic()+production.SESSION_SECONDS+1):
            self.assertEqual(self.request(member, "portfolio").status_code, 401)
        demo = self.login()
        restarted = production.Application("desk.example.test", self.config)
        self.addCleanup(restarted.sessions.clear)
        primary = self.login(self.owner, Client(restarted))
        report = self.request(primary, "admin").json
        private = {s["username"]: s for s in report["sessions"] if s["kind"] == "private"}
        self.assertEqual(private["member"]["endReason"], "expired")
        self.assertIsNone(private["primary"]["ended"])
        visit = next(s for s in report["sessions"] if s["kind"] == "demo")
        self.assertEqual(visit["endReason"], "restart")
        self.assertIn("Ended by a service restart", [e["label"] for e in visit["events"]])
        self.assertIsNotNone(demo)
        manage.KEY.write_bytes(Fernet.generate_key())
        blob = manage.backup().read_bytes()
        files = manage.decode(blob, manage.KEY.read_bytes())
        self.assertIn(audit.FILE, files)
        audit.record_attempt("member", "member", "failed", "Incorrect username or password.", "192.0.2.4", "")
        manage.restore(blob, manage.KEY.read_bytes())
        restored = audit.report()
        self.assertEqual(restored["attempts"], files[audit.FILE]["attempts"])
        bad = json.loads(json.dumps(files[audit.FILE]))
        bad["sessions"][0]["started"] = "not a time"
        with self.assertRaises(ValueError):
            audit.validate(bad)
        with self.assertRaises(ValueError):
            audit.validate({"sessions": [], "attempts": [], "extra": True})

    def test_public_sessions_cannot_evict_private_users_or_reuse_tickets(self):
        primary = self.login(self.owner)
        with patch.object(production, "MAX_VISITS", 2):
            self.login()
            self.login()
            self.assertEqual(self.request(Client(self.app), "demo", {}).status_code, 429)
        self.assertEqual(self.request(primary, "portfolio").status_code, 200)
        a, b = [s.workspace for s in self.app.sessions.values() if s.visitor]
        with market.using(a), patch.object(market, "snapshot", return_value={"quotes": {}}), \
                patch.object(market, "backtest", return_value={"ok": True}):
            worker = server.worker()
            self.assertEqual(worker.run("backtest", {}, False), {"ok": True})
            ticket = next(reversed(worker.jobs))
            self.assertEqual(market.market_file(True), self.app.demo.root/"market.json")
        with market.using(b), self.assertRaises(ValueError):
            server.worker().get(ticket)

    def test_member_uses_public_close_until_its_own_scan(self):
        market.SNAPSHOT.write_text('{"source": "public"}')
        market._read_snapshot.cache_clear()
        with market.using(self.app.members["member"]):
            shared = market.snapshot()
            self.assertEqual(shared, {"source": "public"})
            private = self.directory/"market.json"
            private.write_text('{"source": "member"}')
            stamp = market.SNAPSHOT.stat().st_mtime_ns+1_000_000_000
            os.utime(private, ns=(stamp, stamp))
            self.assertEqual(market.snapshot(), {"source": "member"})
        self.assertEqual(market.snapshot(), {"source": "public"})

    def test_jobs_keep_their_workspace_and_follow_closes_once(self):
        account = self.app.members["member"]
        paths = []
        finished = threading.Event()
        def job():
            paths.append(server.journal())
            news.configure(dict(disabled=[], cadence="Manual only"))
            finished.set()
        with market.using(account):
            market.spawn(job)
            self.assertEqual(market.market_file(True), self.directory/"market.json")
        self.assertTrue(finished.wait(3))
        self.assertEqual(paths, [self.directory/"desk.json"])
        self.assertFalse((self.root/news.FILE).exists())
        self.assertTrue((self.directory/news.FILE).exists())
        market.SNAPSHOT.write_text('{"date":"2099-01-01","quotes":{"ITC":[]}}')
        with patch.object(server.refresh, "research_slot", return_value=(None, None)), \
                patch.object(server, "publish_close", side_effect=lambda: paths.append(market.personal())):
            server.follow_close(account, market.now())
            server.follow_close(account, market.now())
        self.assertEqual(paths[1:], [self.directory])
        self.assertIsNone(market.workspace.get())


class BackupTests(IsolatedData):
    def setUp(self):
        super().setUp()
        manage.KEY.write_bytes(Fernet.generate_key())
        server.JOURNAL.write_text(json.dumps({**server.default_state(), "watch": ["ITC"]}))
        market.CALENDAR.write_text('["2026-12-25"]')

    def test_credentials_and_key_survive_reset(self):
        with self.assertRaises(ValueError):
            manage.account("operator", "short")
        key = manage.KEY.read_bytes()
        manage.account("operator", "a long test password")
        with self.assertRaises(ValueError):
            manage.account("operator", "a second test password")
        self.assertNotIn("test password", manage.ACCOUNT.read_text())
        manage.account("owner", "a replacement test password", reset=True)
        self.assertEqual(key, manage.KEY.read_bytes())

    def test_upgrade_reset_and_encrypted_member_recovery(self):
        manage.account("operator", "original test password")
        legacy = manage.backup().read_bytes()
        original = json.loads(manage.ACCOUNT.read_text())
        manage.account("member", "another test password", member=True)
        manage.enable_demo(True)
        with self.assertRaises(ValueError):
            manage.account("DEMO", "another test password", member=True)
        with self.assertRaises(ValueError):
            manage.account("operator", "another test password", member=True)
        with self.assertRaises(ValueError):
            manage.validate({"members/../desk.json": server.default_state()})
        directory = self.root/"members"/"member"
        with market.using(server.Workspace(directory)):
            server.save("watch", dict(rev=0, symbol="INFY"))
            news.configure(dict(disabled=[], cadence="Manual only"))
            config = dict(shortlist.DEFAULT, sectorLimit=4)
            shortlist.save(shortlist.read(), config, dict(eligible=False), market.now())
        manage.account("member", "changed test password", reset=True, member=True)
        updated = json.loads(manage.ACCOUNT.read_text())
        self.assertEqual(updated["hash"], original["hash"])
        manage.account("operator", "another test password", reset=True)
        self.assertEqual(json.loads(manage.ACCOUNT.read_text())["members"], updated["members"])
        with production.demo.Demo().visit().temp:
            blob = manage.backup().read_bytes()
        files = manage.decode(blob, manage.KEY.read_bytes())
        self.assertEqual(set(files), {"desk.json", "holidays.json", "members/member/desk.json",
                         "members/member/news.json", "members/member/shortlists.json"})
        manage.restore(legacy, manage.KEY.read_bytes())
        self.assertEqual(json.loads((directory/"desk.json").read_text())["watch"], ["INFY"])
        (directory/"desk.json").unlink()
        manage.restore(blob, manage.KEY.read_bytes())
        self.assertEqual(json.loads((directory/"desk.json").read_text())["watch"], ["INFY"])
        self.assertEqual(server.state()["watch"], ["ITC"])

    def test_restore_and_safety_copy(self):
        archive = manage.backup().read_bytes()
        self.assertNotIn(b"ITC", archive)
        server.JOURNAL.write_text(json.dumps(server.default_state()))
        manage.restore(archive, manage.KEY.read_bytes())
        self.assertEqual(server.state()["watch"], ["ITC"])
        self.assertTrue(next(manage.BACKUPS.glob("before-restore-*.sdb")).exists())
        self.assertEqual(set(manage.decode(archive, manage.KEY.read_bytes())), {"desk.json", "holidays.json"})

    def test_news_restore_including_legacy_backup(self):
        legacy = manage.backup().read_bytes()
        row = dict(id="a"*24, symbols=["ITC"], title="ITC profit falls", feed="NSE", source="NSE",
                   url="https://www.nseindia.com/test.pdf", published="2024-01-01T17:30:00+05:30",
                   seen="2024-01-01T18:00:00.123456+05:30", dateOnly=False)
        state = dict(items=[row], health={}, read=[row["id"]], cadence="Manual only")
        news.save(state)
        blob = manage.backup().read_bytes()
        self.assertNotIn(row["title"].encode(), blob)
        news.save(dict(items=[], health={}))
        manage.restore(blob, manage.KEY.read_bytes())
        news._read.cache_clear()
        self.assertEqual(news.read(), state)
        self.assertEqual(news.history("ITC", "2024-01-02T09:15:00+05:30")["score"]["value"], -40)
        manage.restore(legacy, manage.KEY.read_bytes())
        self.assertFalse(news.read()["items"])

    def test_wrong_key_and_corruption_leave_data_untouched(self):
        archive = manage.backup().read_bytes()
        before = server.JOURNAL.read_bytes()
        for blob, key in [(archive[:-12], manage.KEY.read_bytes()), (archive, Fernet.generate_key())]:
            with self.assertRaises(InvalidToken):
                manage.restore(blob, key)
        self.assertEqual(before, server.JOURNAL.read_bytes())

    def test_recover_on_another_server_with_damaged_data(self):
        old = manage.KEY.read_bytes()
        archive = manage.backup().read_bytes()
        replacement = Fernet.generate_key()
        manage.KEY.write_bytes(replacement)
        server.JOURNAL.write_bytes(b"{bad")
        manage.restore(archive, old)
        self.assertEqual(server.state()["watch"], ["ITC"])
        self.assertEqual(manage.KEY.read_bytes(), replacement)
        self.assertTrue(list(manage.BACKUPS.glob("damaged-*.bin")))

    def test_schedule_catchup_and_rotation(self):
        clock = dt.datetime(2026, 11, 2, 19, 59, tzinfo=market.IST)
        manual = manage.backup()
        manage.daily(clock)
        manage.daily(clock)
        self.assertEqual(len(list(manage.BACKUPS.glob("daily-*"))), 1)
        clock += dt.timedelta(minutes=1)
        manage.daily(clock)
        self.assertEqual(len(list(manage.BACKUPS.glob("daily-*"))), 2)
        for day in range(1, 35):
            manage.daily(clock+dt.timedelta(days=day))
        self.assertEqual(len(list(manage.BACKUPS.glob("daily-*"))), 30)
        self.assertTrue(manual.exists())
        server.JOURNAL.unlink()
        with self.assertRaisesRegex(RuntimeError, "Journal missing"):
            manage.daily(clock+dt.timedelta(days=35))
