import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import market as m
from backend import server


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.desk = server.default_state()

    def fill(self, qty, price, fees, side="Buy", paper=False, day="2026-01-05"):
        server.update(self.desk, "fill", dict(qty=qty, price=price, fees=fees, symbol="HINDALCO",
                                              side=side, paper=paper, stop=0, target=0, day=day))

    def test_fifo_multiple_lots_and_partial_sale(self):
        self.fill(10, 100, 10)
        self.fill(10, 120, 10)
        self.fill(15, 130, 5, "Sell")
        lots, journal = server.ledger(self.desk["fills"])
        self.assertEqual(len(lots), 1)
        self.assertEqual(lots[0]["remaining"], 5)
        self.assertEqual(journal[0]["pnl"], 15*130 - 10*101 - 5*121 - 5)

    def test_no_crossing_books(self):
        self.fill(5, 200, 1, paper=True)
        self.assertEqual(server.ledger(self.desk["fills"]), ([], []))
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            self.fill(1, 210, 1, "Sell")

    def test_invalid_earlier_sale(self):
        self.fill(5, 200, 1)
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            self.fill(1, 210, 1, "Sell", day="2026-01-02")

    def test_deleting_matched_buy_is_blocked(self):
        self.fill(5, 200, 1)
        self.fill(2, 220, 1, "Sell")
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            server.update(self.desk, "remove", {"id": self.desk["fills"][0]["id"]})

    def test_reject_invalid_numbers(self):
        for qty, price in [(0, 1), (1, 0), (1.5, 200), (1, float("nan"))]:
            with self.assertRaises(ValueError):
                self.fill(qty, price, 0)

    def test_atomic_save_and_version(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(server, "JOURNAL", Path(temp)/"journal.json"):
            server.save("watch", {"rev": 0, "symbol": "HINDALCO"})
            with self.assertRaisesRegex(ValueError, "another window"):
                server.save("watch", {"rev": 0, "symbol": "HINDALCO"})
            self.assertEqual(server.state()["watch"], ["HINDALCO"])


class ScanTests(unittest.TestCase):
    def test_catchup(self):
        clock = dt.datetime(2026, 12, 28, 16, 59, tzinfo=m.IST)
        info = {"date": "2026-12-24", "scanned": clock.isoformat(), "failed": []}
        self.assertFalse(server.scan_due(info, clock))
        self.assertTrue(server.scan_due(info, clock + dt.timedelta(minutes=1)))
        self.assertTrue(server.scan_due(info, clock + dt.timedelta(days=1)))
        self.assertEqual(m.session_limit(clock), "2026-12-25")
        self.assertEqual(m.session_limit(clock + dt.timedelta(minutes=1)), "2026-12-28")
        with tempfile.TemporaryDirectory() as temp, patch.object(m, "CALENDAR", Path(temp)/"holidays.json"):
            m.CALENDAR.write_text(json.dumps(["2026-12-25"]))
            self.assertEqual(m.expected_close(clock), "2026-12-24")

    def test_unfinished_session_excluded(self):
        stamps = [int(dt.datetime(2026, 1, 1, 9, 15, tzinfo=m.IST).timestamp()) + 86400*i for i in range(61)]
        data = dict(timestamp=stamps, meta=dict(symbol="ITC.NS", currency="INR"),
                    indicators={"quote": [{key: [123]*61 for key in ["open", "high", "low", "close", "volume"]}]})
        with patch.object(m, "fetch", return_value=json.dumps({"chart": {"result": [data]}})):
            self.assertEqual(len(m.candles("ITC", "2026-03-01")), 60)

    def test_setup_levels(self):
        bars = [[str(i), 100+i, 101+i, 99+i, 100+i, 10] for i in range(51)]
        plan = m.signal(bars, bars)
        self.assertEqual(plan["sma20"], 140.5)
        self.assertEqual(plan["sma50"], 125.5)
        self.assertAlmostEqual(plan["entry"]-plan["stop"], 2.5)
        self.assertAlmostEqual(plan["target"]-plan["entry"], 5)
        self.assertLessEqual(plan["score"], 100)

    def simulate(self, after):
        history = [[str(i), 95, 99, 93, 95, 1000] for i in range(51)]
        plan = dict(eligible=True, score=75, entry=100, stop=95, target=110)
        with patch.object(m, "signal", return_value=plan):
            return m.simulate("ITC", history+after, {"50": history}, 65, 5, .3)

    def test_stop_first_and_cost(self):
        trade = self.simulate([["51", 98, 115, 93, 106, 100]])[0]
        self.assertEqual(trade["net"], -5.3)

    def test_gap_through_stop(self):
        trade = self.simulate([["51", 102, 104, 96, 100, 100], ["52", 85, 90, 80, 90, 100]])[0]
        self.assertEqual((trade["entry"], trade["exit"]), (102, 85))

    def test_trigger_expires_and_open_trades_excluded(self):
        self.assertFalse(self.simulate([["51", 98, 99, 97, 99, 100], ["52", 100, 114, 96, 107, 100]]))
        self.assertFalse(self.simulate([["51", 101, 107, 96, 107, 100]]))
        self.assertFalse(self.simulate([["51", 111, 115, 96, 112, 100]]))
