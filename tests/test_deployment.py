"""Run with the pinned production dependencies: python -m unittest discover -s tests."""
import datetime as dt
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet, InvalidToken
from werkzeug.test import Client

from backend import manage, market, news, production, server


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
