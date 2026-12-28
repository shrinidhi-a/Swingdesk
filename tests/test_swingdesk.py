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
    def test_universe_and_membership(self):
        sizes = [len(m.GROUPS[f"Nifty {n}"]) for n in (50, 100, 200, 500)]
        self.assertEqual(sizes, [50, 100, 200, 500])
        self.assertEqual(len(m.UNIVERSE), 500)
        self.assertIn("ITC", m.GROUPS["Nifty 50"])
        self.assertIn("ABB", m.GROUPS["Nifty 100"])
        self.assertNotIn("ABB", m.GROUPS["Nifty 50"])
        desk = server.default_state()
        server.update(desk, "watch", {"symbol": "ABB"})
        self.assertEqual(desk["watch"], ["ABB"])

    def test_close_upgrade_scheduled(self):
        clock = dt.datetime(2026, 12, 28, 12, tzinfo=m.IST)
        info = dict(date="2026-12-24", scanned=clock.isoformat(), failed=[], quotes={"ITC": []})
        self.assertTrue(server.scan_due(info, clock))

    def test_scheduler_waits_for_close_and_runs_once(self):
        start = dt.datetime(2026, 12, 29, 9, tzinfo=m.IST)
        times = [start + dt.timedelta(minutes=i) for i in range(0, 511, 15)]
        info = dict(date="2026-12-28", scanned="2026-12-28T17:03:00+05:30", failed=[])
        calls = []
        with tempfile.TemporaryDirectory() as temp, patch.object(m, "CALENDAR", Path(temp)/"holidays.json"), \
                patch.object(m, "DATA", Path(temp)), \
                patch.object(server, "state", return_value=dict(server.default_state(), watch=["ITC"])), \
                patch.object(m, "snapshot", return_value=info), patch.object(m, "refresh_calendar"), \
                patch.object(m, "now", side_effect=times) as now, \
                patch.object(server.refresh.research, "start", return_value=True), \
                patch.object(server, "start_scan", side_effect=lambda mode: calls.append((mode,times[now.call_count-1])) or True), \
                patch.object(server.time, "sleep", side_effect=[None]*(len(times)-1)+[StopIteration]):
            with self.assertRaises(StopIteration):
                server.scheduler()
        self.assertEqual(calls, [("probe", start.replace(hour=15,minute=45)),
                                 *(("early", start.replace(hour=16,minute=i)) for i in range(0,60,15)),
                                 ("close", start.replace(hour=17))])

    def test_manual_scan_only_accepts_close(self):
        with patch.object(server, "start_scan") as start:
            for job in ("full", "focus", "unknown"):
                with self.assertRaisesRegex(ValueError, "closing"):
                    server.write_api("/api/scan", {"job": job})
            start.assert_not_called()
            server.write_api("/api/scan", {})
            start.assert_called_once_with("close")

    def test_scan_failure_and_recovery(self):
        with patch.dict(server.status, running=True, rev=0), \
                patch.object(m, "scan", side_effect=[RuntimeError("Feed unavailable"), None]):
            self.assertFalse(server.start_scan())
            server.perform_scan()
            self.assertEqual(server.status, dict(running=False, error="Feed unavailable", rev=1))
            server.perform_scan()
            self.assertEqual(server.status, dict(running=False, error="", rev=2))

    def test_closing_dashboard_and_status(self):
        with patch.object(server, "state", return_value=server.default_state()), \
                patch.object(m, "snapshot", return_value={}):
            data = server.read_api("/api/desk")
            self.assertEqual(set(data), {"desk", "market", "status", "symbols", "companies", "today",
                                         "expected", "real", "paper", "recorded", "simulated"})
            self.assertEqual(set(server.read_api("/api/status")), {"running", "error", "rev", "today", "expected",
                     "marketRev", "deskRev", "researchRev", "researching", "afterOpen"})

    def test_incomplete_feed_keeps_snapshot(self):
        clock = dt.datetime(2026,12,29,17,tzinfo=m.IST)
        bars = [[(clock.date()-dt.timedelta(days=i)).isoformat(), 100, 110, 90, 100, 1] for i in reversed(range(60))]
        updates = dict.fromkeys([*m.INDICES, *m.UNIVERSE])
        updates["NIFTY 50"] = bars
        with tempfile.TemporaryDirectory() as temp, patch.object(m, "SNAPSHOT", Path(temp)/"market.json"), \
                patch.object(m, "CALENDAR", Path(temp)/"holidays.json"), patch.object(m, "now", return_value=clock), \
                patch.object(m, "collect", side_effect=[{}, updates]), \
                patch.object(m, "supplement_reits"):
            m.SNAPSHOT.write_text('{"quotes":{}}')
            with self.assertRaisesRegex(RuntimeError, "Incomplete feed"):
                m.scan()
            self.assertEqual(m.SNAPSHOT.read_text(), '{"quotes":{}}')

    def test_reit_series_and_nse_backfill(self):
        report = (b"SYMBOL, SERIES, DATE1, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, CLOSE_PRICE, TTL_TRD_QNTY\n"
                  b"BAGMANE, RR, 24-Dec-2026, 108.00, 108.68, 107.00, 107.86, 700351\n")
        with patch.object(m, "fetch", return_value=report) as fetch:
            updates = dict.fromkeys(m.UNIVERSE)
            updates["NIFTY 50"] = [["2026-12-24"]]
            m.supplement_reits(updates, {})
            self.assertEqual(updates["BAGMANE"], [["2026-12-24",108,108.68,107,107.86,700351]])
            self.assertIn("24122026.csv",fetch.call_args.args[0])
            with self.assertRaises(ValueError):
                m.reit_bars("2026-12-23")

    def test_backtest_group_and_history(self):
        bars = [[str(i), 100, 110, 90, 100, 1] for i in range(300)]
        info = dict(quotes={"NIFTY 50":bars, "ABB":bars})
        with patch.object(m, "simulate", return_value=[]) as simulate, patch.object(m, "snapshot", return_value=info):
            server.write_api("/api/backtest", dict(symbol="Nifty 200", threshold=65, days=7, cost=.3))
            self.assertEqual(simulate.call_count, 200)
            self.assertEqual(server.read_api("/api/history", "ABB"), bars[-253:])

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
        with patch.object(m, "fetch", return_value=json.dumps({"chart": {"result": [data]}})) as fetch:
            self.assertEqual(len(m.candles("ITC", "2026-03-01")), 60)
            self.assertIn("?interval=1d&range=2y", fetch.call_args.args[0])

    def test_setup_levels(self):
        bars = [[str(i), 100+i, 101+i, 99+i, 100+i, 10] for i in range(51)]
        plan = m.signal(bars, bars)
        self.assertEqual(plan["sma20"], 140.5)
        self.assertEqual(plan["sma50"], 125.5)
        self.assertAlmostEqual(plan["entry"]-plan["stop"], 2.5)
        self.assertAlmostEqual(plan["target"]-plan["entry"], 5)
        self.assertLessEqual(plan["score"], 100)

    def test_risk_ranks_normalized_ranges_across_indices_without_changing_setup(self):
        def bars(price, spread):
            return [[str(i), price, price+spread, price-spread, price, 1000] for i in range(51)]
        quotes = {"NIFTY 50": bars(100, 1), "ITC": bars(100, 1), "ABB": bars(200, 4),
                  "AETHER": bars(100, 2), "ACC": bars(100, 3), "INFY": bars(100, 10)[:-1]}
        info = dict(date="50", scanned="now", quotes=quotes, failed=[])
        stocks = {s["symbol"]: s for s in m.overview(info)["stocks"]}
        self.assertEqual({k: s["riskScore"] for k, s in stocks.items()},
                         {"ITC": 0, "ABB": 50, "AETHER": 50, "ACC": 100})
        self.assertEqual(stocks["ABB"]["atrPct"], 4)
        for key, stock in stocks.items():
            self.assertEqual(stock["score"], m.signal(quotes[key], quotes["NIFTY 50"])["score"])
        info["quotes"] = {k: quotes[k] for k in ("NIFTY 50", "ABB")}
        self.assertIsNone(m.overview(info)["stocks"][0]["riskScore"])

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
