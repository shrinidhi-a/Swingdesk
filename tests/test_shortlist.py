"""Daily research plans on a synthetic exchange, with no access to the user's books."""
import datetime as dt
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend import conditions, forward, market as m, server, shortlist as sl


class ShortlistTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.path = root/sl.FILE
        self.day = "2026-12-24"
        self.due = "2026-12-28"
        self.clock = dt.datetime.fromisoformat(self.day+"T17:10:00+05:30")
        self.symbols = list("HGFEDCBA")
        universe = {s: ("Company "+s, "Banks" if s in "AB" else s) for s in self.symbols}
        for mod, key, value in [
                (m, "DATA", root), (m, "CALENDAR", root/"holidays.json"), (m, "SNAPSHOT", root/"market.json"),
                (m, "GROUPS", {"Nifty 500": self.symbols}), (m, "UNIVERSE", universe),
                (m, "SIZES", dict.fromkeys(self.symbols, 500)), (server, "JOURNAL", root/"desk.json"),
                (server, "view", None), (server, "activity", {}), (server, "status", dict(rev=0,running=False,error=""))]:
            self.enterContext(patch.object(mod, key, value))
        self.now = self.enterContext(patch.object(m, "now", return_value=self.clock))
        m.CALENDAR.write_text('["2026-12-25"]')
        self.desk = dict(server.default_state(), capital=100000, risk=.5, allocation=25)
        server.JOURNAL.write_text(json.dumps(self.desk))
        dates = m.recent_days(self.day, 105)[::-1]
        rows = [[day, i+51, i+52, i+50, i+51, 2000000] for i, day in enumerate(dates)]
        index = [[day, 100, 101, 99, 100, 1] for day in dates]
        quotes = {s: rows for s in self.symbols}
        quotes["NIFTY 50"] = index
        quotes["INDIA VIX"] = [[day, 13, 14, 12, 13, 1] for day in dates]
        m.SNAPSHOT.write_text(json.dumps(dict(date=self.day, scanned=self.day+"T17:05:00+05:30",
                                               failed=[], quotes=quotes)))
        self.view = server.market_view()
        self.config = dict(sl.DEFAULT, correlation=0)

    def build(self, **changes):
        return sl.build(self.view, self.config, {**self.desk, **changes}, [], self.now.return_value)

    def post(self, **changes):
        payload = dict(rev=sl.read()["rev"], deskRev=0, marketRev=self.view.id, config=self.config)
        return server.write_api("/api/shortlist", {**payload, **changes})

    def test_ties_sector_diversification_and_no_more_than_five(self):
        result = self.build()
        self.assertEqual(result["due"], self.due)
        self.assertEqual(result["condition"], "Bullish")
        self.assertEqual([x["symbol"] for x in result["plans"]], list("ACDEF"))
        self.symbols.reverse()
        self.assertEqual(self.build(), result)
        self.config["sectorLimit"] = 2
        self.assertEqual([x["symbol"] for x in self.build()["plans"]], list("ABCDE"))
        self.config["correlation"] = 80
        self.assertEqual([x["symbol"] for x in self.build()["plans"]], ["A"])

    def test_cash_allocation_risk_and_fees_at_maximum_entry(self):
        for condition, scale in [("Bullish", 1), ("Sideways", .5)]:
            self.view.market["condition"]["label"] = condition
            result = self.build()
            self.assertTrue(result["plans"])
            self.assertLessEqual(sum(x["cost"] for x in result["plans"]), 100000)
            for x in result["plans"]:
                self.assertTrue(x["stop"] < x["entry"] <= x["limit"] < x["first"] < x["target"])
                self.assertGreaterEqual((x["target"]-x["limit"])/(x["limit"]-x["stop"]), 1.5-1e-8)
                self.assertIs(type(x["qty"]), int)
                self.assertGreater(x["cost"], x["limit"]*x["qty"])
                self.assertLessEqual(x["cost"], 25000*scale)
                self.assertLessEqual(x["loss"], 500*scale)
                self.assertEqual(x["loss"], round(x["cost"]-sl.proceeds(x["stop"], x["qty"]), 2))
        limited = self.build(risk=10, allocation=1)["plans"]
        self.assertTrue(limited)
        self.assertLessEqual(max(x["cost"] for x in limited), 500)
        self.assertFalse(self.build(capital=100)["plans"])
        self.assertIn("insufficient", self.build(capital=100)["reason"])
        self.assertIsNone(self.build(capital=0)["plans"][0]["qty"])

    def test_calendar_exclusion_is_opt_in_and_requires_current_coverage(self):
        original = self.build()
        self.assertEqual(self.post(config=dict(self.config, avoidEvents=""))["result"], original)
        self.config.update(avoidEvents="Results")
        self.assertFalse(self.build()["plans"])
        events = [dict(symbol="A", day=self.due, kind="Results"), dict(symbol="B", day=self.due, kind="Ex-date")]
        with patch.object(sl.news, "upcoming", return_value=dict(events=events, end=self.due, problems=[])):
            self.assertEqual(self.build()["plans"][0]["symbol"], "B")
            self.config.update(avoidEvents="All")
            self.assertEqual(self.build()["plans"][0]["symbol"], "C")
        self.assertEqual(sl.read()["lists"][0]["id"], original["id"])

    def test_existing_holdings_and_paper_isolation(self):
        fill = dict(paper=False, side="Buy", symbol="A", qty=10, day=self.day, price=100, fees=10)
        desk = dict(self.desk, fills=[fill, dict(fill, paper=True, symbol="C")])
        server.JOURNAL.write_text(json.dumps(desk))
        result = self.post()["result"]
        self.assertEqual(result["cash"], 98990)
        self.assertEqual(result["plans"][0]["symbol"], "C")
        self.assertEqual(server.state(), desk)
        self.assertFalse((m.DATA/forward.FILE).exists())
        self.assertFalse(self.post(config=sl.DEFAULT)["result"]["plans"])
        self.assertIn("No available cash", self.build(fills=[dict(fill,qty=1000)])["reason"])
        self.view.info["failed"].append("A")
        self.assertIn("open holding", self.post(config=sl.DEFAULT)["result"]["reason"])

    def test_invalidation_and_gap_above_entry_cap(self):
        x = self.build()["plans"][0]
        bar = [self.due, x["limit"]+.01, x["target"], x["entry"], x["first"], 1]
        self.assertIsNone(sl.trigger(x, bar)[0])
        self.assertIn("above maximum", sl.trigger(x, bar)[1])
        bar[1] = x["entry"]
        self.assertEqual(sl.trigger(x, bar)[0], sl.buy(x["entry"]))
        bar[1], bar[3] = x["entry"]-.01, x["stop"]
        self.assertIn("preceded", sl.trigger(x, bar)[1])
        bar[2] = bar[1]
        self.assertIn("not reached", sl.trigger(x, bar)[1])

    def test_open_displays_only_committed_plans_even_if_capital_changes(self):
        original = self.post()["result"]
        self.post(config=sl.DEFAULT)
        self.post()  # reselect the first version before the open
        self.now.return_value = dt.datetime.fromisoformat(forward.opening(self.due))
        server.JOURNAL.write_text(json.dumps(dict(self.desk, capital=1, rev=1)))
        report = server.read_api("/api/shortlist")
        self.assertFalse(report["result"]["eligible"])
        self.assertEqual(report["frozen"]["id"], original["id"])
        self.assertEqual(report["frozen"]["plans"], original["plans"])
        self.assertFalse(report["review"])
        server.daily_list(publish=True)
        self.assertEqual(len(sl.read()["lists"]), 2)

    def test_stale_unconfirmed_bearish_and_expired_close(self):
        self.view.info["provisional"] = True
        self.assertFalse(self.build()["eligible"])
        self.view.info.pop("provisional")
        self.view.expected = self.due
        self.assertIn("stale", self.build()["reason"])
        self.view.expected = self.day
        for label in ("Bearish", conditions.UNKNOWN):
            self.view.market["condition"]["label"] = label
            self.assertFalse(self.build()["plans"])
            self.assertTrue(self.build()["reason"])
        self.now.return_value = dt.datetime.fromisoformat(forward.opening(self.due))
        self.assertFalse(self.post()["result"]["eligible"])
        self.assertEqual(sl.read()["lists"], [])

    def test_low_turnover_and_strategy_filters(self):
        self.config["strategy"] = "breakout"
        self.assertFalse(self.build()["plans"])
        self.config["strategy"] = "baseline"
        for stock in self.view.details.values():
            for row in stock["rows"]:
                row[5] = 100
        self.assertIn("liquidity", self.build()["reason"])
        self.assertFalse(self.build()["plans"])

    def test_comparable_sample_is_after_costs_and_excludes_unfinished_trades(self):
        x = self.build()["plans"][0]
        h = x["history"]
        self.assertEqual(h["end"], self.day)
        self.assertTrue(h["insufficient"])
        self.assertGreater(h["count"], 0)
        self.assertEqual(h["win"], 100)
        self.assertGreater(h["mean"], 0)
        self.assertLess(h["mean"], 5)
        self.assertIsNone(sl.evidence(self.view, "A", "Pullback")["mean"])

    def test_scan_replay_and_immutable_versions(self):
        journal = server.JOURNAL.read_bytes()
        self.assertEqual(server.read_api("/api/shortlist")["history"], [])
        self.assertFalse(self.path.exists())
        with patch.object(m, "scan", return_value=dict(provisional=True)):
            server.perform_scan()
        self.assertFalse(self.path.exists())
        with patch.object(m, "scan", return_value=self.view.info):
            server.perform_scan()
        self.assertFalse(server.status["error"])
        original = self.path.read_bytes()
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda _:server.daily_list(publish=True), range(3)))
        self.assertEqual(self.path.read_bytes(), original)
        first, = sl.read()["lists"]
        self.assertTrue(first["version"])
        self.assertLess(first["saved"], forward.opening(self.due))
        self.assertEqual(len(self.post()["history"]), 2)
        self.assertEqual(len(self.post()["history"]), 2)
        server.view = None
        old = server.read_api("/api/shortlist", first["id"])
        self.assertEqual(first, old["result"])
        self.assertEqual(journal, server.JOURNAL.read_bytes())
        with self.assertRaises(ValueError):
            server.read_api("/api/shortlist", "unknown")

    def test_revision_checks_and_bad_settings(self):
        for payload in [dict(rev=5), dict(deskRev=1), dict(marketRev="old"),
                        *[dict(config=dict(self.config, **bad)) for bad in
                          [dict(strategy="bogus"), dict(universe="All"), dict(sectorLimit=True),
                           dict(sectorLimit=0), dict(correlation=101), dict(capital=2000)]]]:
            with self.assertRaises(ValueError):
                self.post(**payload)
        self.assertFalse(self.path.exists())

    def test_policy_is_opt_in_and_saved_without_changing_signals(self):
        original = self.post()["result"]
        self.assertEqual(original, self.post(config=dict(self.config, exitRule={}))["result"])
        changed = self.post(config=dict(self.config, exitRule={"partial": 50}))["result"]
        self.assertNotEqual(original["id"], changed["id"])
        for old, new in zip(original["plans"], changed["plans"], strict=True):
            for key in ("symbol", "entry", "stop", "target", "qty", "loss"):
                self.assertEqual(old[key], new[key])
            self.assertEqual(new["partialQty"], new["qty"]//2)
            self.assertLess(new["ratio"], old["ratio"])
        self.assertEqual(sl.read()["lists"][0]["id"], original["id"])
        self.assertEqual(sl.read()["lists"][1]["config"]["exitRule"], {"partial": 50})
        with self.assertRaises(ValueError):
            self.post(config=dict(self.config, exitRule={"partial": 110}))

    def test_review_matches_signal_and_due_session_without_rewriting(self):
        result = self.post()["result"]
        original = self.path.read_bytes()
        s = result["plans"][0]["symbol"]
        self.view.info["date"] = self.due
        self.view.info["quotes"][s].append([self.due, 158, 160, 156, 159, 2000000])
        self.assertFalse(server.read_api("/api/shortlist", result["id"])["review"])
        self.view.info["scanned"] = self.due+"T17:00:00+05:30"
        self.now.return_value = dt.datetime.fromisoformat(self.view.info["scanned"])
        buy = dict(kind="Buy", symbol=s, signal=self.day, day=self.due, qty=3, price=158)
        events = [dict(buy, signal="2026-12-23"), buy, dict(kind="Sell", symbol=s, qty=1, pnl=3),
                  dict(kind="Sell", symbol=s, qty=2, pnl=2.75), dict(buy, signal=self.due),
                  dict(kind="Sell", symbol=s, qty=3, pnl=100)]
        account = dict(id="test", name="Setup score", events=events)
        with patch.object(forward, "read", return_value=dict(accounts=[account])):
            check = server.read_api("/api/shortlist", result["id"])["review"][s]
        self.assertIn("above maximum", check["status"])
        match, = check["matches"]
        self.assertEqual(match["remaining"], 0)
        self.assertEqual(match["pnl"], 5.75)
        self.assertEqual(self.path.read_bytes(), original)

    def test_encrypted_archive_roundtrip(self):
        try:
            from backend import manage
        except ModuleNotFoundError as exc:
            if exc.name not in ("argon2", "cryptography"):
                raise
            self.skipTest("Requires hosted backup dependencies")
        self.enterContext(patch.object(manage, "BACKUPS", m.DATA/"backups"))
        self.enterContext(patch.object(manage, "KEY", m.DATA/"backup.key"))
        key = manage.Fernet.generate_key()
        manage.KEY.write_bytes(key)
        old = manage.backup().read_bytes()
        self.post()
        before = sl.read()
        blob = manage.backup().read_bytes()
        self.assertNotIn(b"shortlists.json", blob)
        self.post(config=sl.DEFAULT)
        manage.restore(blob, key)
        self.assertEqual(sl.read(), before)
        before["lists"][0]["plans"][0]["qty"] += 1
        with self.assertRaises(ValueError):
            manage.validate({sl.FILE: before})
        manage.restore(old, key)
        self.assertFalse(self.path.exists())
