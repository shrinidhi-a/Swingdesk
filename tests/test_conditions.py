"""Market evidence, calendar boundaries and entry-time portfolio policies."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import conditions as c, market as m, portfolio as p, server


def bar(date, close, volume=1000):
    return [date, close, close + .4, close - .4, close, volume]


class Conditions(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(m, "DATA", root))
        self.enterContext(patch.object(m, "CALENDAR", root/"holidays.json"))
        self.enterContext(patch.object(server, "JOURNAL", root/"desk.json"))
        self.symbols = list(m.UNIVERSE)[:10]
        self.enterContext(patch.dict(m.GROUPS, {"Nifty 500": self.symbols, "Nifty 50": self.symbols[:2]}))
        self.days = [(dt.date(2026, 12, 24)-dt.timedelta(days=i)).isoformat() for i in reversed(range(140))]
        self.day = self.days[-1]
        self.quotes = {s: [bar(d, 100+i) for i,d in enumerate(self.days)] for s in self.symbols}
        self.quotes["NIFTY 50"] = [bar(d, 200+i) for i,d in enumerate(self.days)]
        self.quotes["INDIA VIX"] = [bar(d, 15, 0) for d in self.days]
        self.info = dict(date=self.day, quotes=self.quotes, failed=[], scanned=self.day+"T17:02:00+05:30")
        self.config = dict(strategies=["baseline","breakout"], universe="Nifty 50", capital=100000,
                           slots=4, days=7, training=60, risk=.5, allocation=20, brokerage=0, slippage=5)

    def reading(self):
        return c.current(self.info, self.day, {})

    def test_direction_and_thresholds(self):
        r = self.reading()
        self.assertEqual((r["label"], r["score"], r["votes"]["vix"]), ("Bullish", 4, 1))
        for s in self.symbols + ["NIFTY 50"]:
            self.quotes[s] = [bar(d, 300-i) for i,d in enumerate(self.days)]
        self.quotes["INDIA VIX"][-1] = bar(self.day, 20, 0)
        r = self.reading()
        self.assertEqual((r["label"], r["score"], r["votes"]["vix"]), ("Bearish", -4, -1))
        for s in self.symbols + ["NIFTY 50"]:
            self.quotes[s] = [bar(d, 100) for d in self.days]
        self.quotes["INDIA VIX"][-1] = bar(self.day, 17, 0)
        r = self.reading()
        self.assertEqual((r["label"], r["breadth"], r["above"], r["votes"]["trend"]), ("Sideways", 50, 0, 0))
        for count, label, score in [(4, "Bearish", -2), (5, "Sideways", 0), (6, "Bullish", 2)]:
            for i, s in enumerate(self.symbols):
                self.quotes[s][-1] = bar(self.day, 101 if i < count else 99)
            r = self.reading()
            self.assertEqual((r["label"], r["score"]), (label,score))
            self.assertEqual((r["breadth"], r["participation"]), (count*10, count*10))

    def test_vix_must_match_close_and_cannot_look_ahead(self):
        self.quotes["INDIA VIX"][-1] = bar("2026-12-28", 18)
        r = self.reading()
        self.assertEqual((r["vixDate"], r["vix"], r["label"]), (self.days[-2], None, c.UNKNOWN))
        self.assertIsNone(r["score"])
        self.assertEqual(r["votes"], {})
        self.quotes.pop("INDIA VIX")
        self.assertIsNone(self.reading()["vixDate"])

    def test_partial_coverage_and_consecutive_history(self):
        self.quotes[self.symbols[0]].pop()
        r = self.reading()
        self.assertEqual((r["label"], r["count"]), ("Bullish", 9))
        self.quotes[self.symbols[1]][-9][5] = 0
        r = self.reading()
        self.assertEqual((r["label"], r["count"]), (c.UNKNOWN, 8))
        self.quotes[self.symbols[2]][-2] = bar(self.days[-2], 80)
        self.assertEqual(self.reading()["count"], 7)
        self.quotes["NIFTY 50"] = self.quotes["NIFTY 50"][-49:]
        self.assertIsNone(self.reading()["sma50"])

    def test_holiday_and_five_pm_cutoff_with_no_new_scan(self):
        m.CALENDAR.write_text(json.dumps(["2026-12-25"]))
        clock = dt.datetime(2026, 12, 28, 16, 59, tzinfo=m.IST)
        with patch.object(m, "snapshot", return_value=self.info), patch.object(m, "now", return_value=clock) as now:
            self.assertEqual(server.dashboard()["market"]["condition"]["label"], "Bullish")
            now.return_value = clock + dt.timedelta(minutes=1)
            self.assertEqual(server.read_api("/api/status")["expected"], "2026-12-28")
            stale = server.dashboard()["market"]["condition"]
            self.assertEqual(stale["label"], c.UNKNOWN)
            self.assertIn("2026-12-28", stale["problems"][0])
            self.assertFalse(server.JOURNAL.exists())

    def test_dated_membership_and_missing_initial_list(self):
        snapshots = {self.days[-2]: self.symbols[:-2] + ["FORMER1", "FORMER2"], self.day: self.symbols}
        for i, count in [(-3,0),(-2,8),(-1,10)]:
            reading = c.current(dict(self.info, date=self.days[i]), self.days[i], snapshots)
            self.assertEqual(reading["count"], count)
            self.assertEqual(reading["label"], "Bullish" if count == 10 else c.UNKNOWN)

    def test_duplicate_members_cannot_inflate_coverage_or_block_dashboard(self):
        members = {"Nifty 500": {self.day: self.symbols + self.symbols[:1]}}
        (m.DATA/"backtest-inputs.json").write_text(json.dumps({"members": members}))
        with self.assertRaises(ValueError):
            p.sources()
        with patch.object(m, "snapshot", return_value=self.info):
            self.assertIsNone(server.dashboard()["market"]["condition"])
        self.assertFalse(server.JOURNAL.exists())

    def test_replay_matches_dashboard_and_uses_previous_close(self):
        baseline = p.compare(self.info, self.config)
        part = baseline["heldout"]
        results = part["results"]["baseline"]
        self.assertGreater(len(results["trades"]), 0)
        self.assertEqual(results["policies"]["scaled"]["equity"], results["equity"])
        self.assertEqual(results["policies"]["bullish"]["equity"], results["equity"])
        self.assertEqual(results["byCondition"]["Bullish"]["trades"], len(results["trades"]))
        self.assertEqual([r["date"] for r in part["conditions"]], part["dates"][:-1])
        with patch.object(m, "now", return_value=dt.datetime(2026, 12, 23, 18, tzinfo=m.IST)), \
                patch.object(m, "snapshot", return_value=dict(self.info, date=self.days[-2])):
            live = server.dashboard()["market"]["condition"]
        self.assertEqual({k:live[k] for k in part["conditions"][-1]}, part["conditions"][-1])
        self.assertEqual(live["count"], 10)  # Broad market, even when trading two symbols.
        self.quotes["INDIA VIX"] = self.quotes["INDIA VIX"][:self.days.index(part["dates"][6])]
        after = p.compare(self.info, self.config)
        self.assertNotEqual(after["data"]["fingerprint"], baseline["data"]["fingerprint"])
        self.assertEqual(after["training"], baseline["training"])
        changed = after["heldout"]["results"]["baseline"]
        self.assertEqual(results["equity"], changed["equity"])
        self.assertEqual(results["equity"][:7], changed["policies"]["scaled"]["equity"][:7])
        self.assertLess(changed["policies"]["scaled"]["trades"], len(changed["trades"]))
        labels = {r["date"]:r["label"] for r in after["heldout"]["conditions"]}
        for t in changed["trades"]:
            self.assertEqual(t["condition"], labels[t["signal"]])
            self.assertLess(t["signal"], t["start"])
        self.assertAlmostEqual(sum(g["pnl"] for g in changed["byCondition"].values()),
                               sum(t["pnl"] for t in changed["trades"]))

    def test_scaling_positions_only_on_entry(self):
        accounts = p.Comparison(dict(self.config, slippage=0))
        plan = dict(day="01",entry=100,stop=95,target=110)
        accounts.step("baseline", [("A", plan)], {"A":bar("02",100)}, False, "Sideways")
        scaled = accounts.alternatives["scaled"]
        self.assertEqual(accounts.base.book["A"]["qty"], 100)
        self.assertEqual(scaled.book["A"]["qty"], 50)
        self.assertFalse(accounts.alternatives["bullish"].book)
        accounts.step("baseline", [("B", plan)], {"A":bar("03",90),"B":bar("03",100)}, False, "Bearish")
        self.assertFalse(scaled.book)
        self.assertIn("B", accounts.base.book)
        self.assertEqual((scaled.trades[0]["reason"],scaled.trades[0]["condition"]), ("Gap down","Sideways"))
