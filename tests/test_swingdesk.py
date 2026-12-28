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

    def test_intraday_slots_and_restarts(self):
        clock = dt.datetime(2026, 12, 28, 9, 15, tzinfo=m.IST)
        with tempfile.TemporaryDirectory() as temp, patch.object(m, "CALENDAR", Path(temp)/"holidays.json"):
            data = dict(full="", focus="")
            def job(minutes, tracked=True):
                return server.intraday_due(data, clock+dt.timedelta(minutes=minutes), tracked)
            self.assertIsNone(job(-1))
            self.assertEqual(job(0), "full")
            data.update(full=clock.isoformat(), focus=clock.isoformat())
            self.assertIsNone(job(14))
            self.assertIsNone(job(15, False))
            self.assertEqual(job(15), "focus")
            data["focus"] = (clock+dt.timedelta(minutes=18)).isoformat()
            self.assertIsNone(job(29))
            self.assertEqual(job(45), "focus")
            self.assertEqual(job(60), "full")
            self.assertEqual(job(374), "full")
            self.assertIsNone(job(375))
            self.assertIsNone(job(5*1440))
            m.CALENDAR.write_text('["2026-12-28"]')
            self.assertIsNone(job(60))

    def test_focus_is_union_of_watch_and_both_open_books(self):
        desk = server.default_state()
        desk["watch"] = ["ITC"]
        for symbol, paper, side in [("ABB", True, "Buy"), ("ACC", False, "Buy"),
                                    ("INFY", False, "Buy"), ("INFY", False, "Sell")]:
            server.update(desk, "fill", dict(symbol=symbol, paper=paper, side=side, price=100, qty=1,
                                             day="2026-01-02", fees=0, stop=0, target=0))
        self.assertEqual(server.focus_symbols(desk), {"ITC", "ABB", "ACC"})

    def test_intraday_rejects_old_or_invalid_quotes(self):
        clock = dt.datetime(2026, 12, 28, 10, 17, tzinfo=m.IST)
        meta = dict(regularMarketPrice=105, regularMarketDayHigh=106, regularMarketDayLow=99,
                    chartPreviousClose=100, regularMarketTime=clock.timestamp())
        with patch.object(m, "now", return_value=clock), patch.object(m, "chart", return_value={"meta":meta}):
            self.assertEqual(m.intraday_quote("ITC", clock.date())["change"], 5)
            with self.assertRaises(ValueError):
                m.intraday_quote("ITC", clock.date()+dt.timedelta(days=1))
            meta["regularMarketDayHigh"] = 104
            with self.assertRaises(ValueError):
                m.intraday_quote("ITC", clock.date())

    def test_focus_preserves_full_and_daily_and_discards_yesterday(self):
        clock = dt.datetime(2026, 12, 28, 10, 15, tzinfo=m.IST)
        quote = dict(price=100, at=clock.isoformat())
        with tempfile.TemporaryDirectory() as temp, patch.multiple(
                m, DATA=Path(temp), CALENDAR=Path(temp)/"holidays.json", SNAPSHOT=Path(temp)/"market.json",
                UNIVERSE={"ITC": (), "ACC": ()}), patch.object(m, "collect") as collect:
            m.SNAPSHOT.write_text('{"date":"2026-12-24"}')
            collect.return_value = {"ITC":quote, "ACC":quote}
            m.scan_intraday(clock, {"ITC"}, True)
            self.assertEqual(collect.call_args.args[0], ["ITC", "ACC"])
            later = clock+dt.timedelta(minutes=15)
            collect.return_value = {"ITC":None}
            with self.assertRaises(RuntimeError):
                m.scan_intraday(later, {"ITC"}, False)
            self.assertEqual(collect.call_args.args[0], ["ITC"])
            data = m.intraday(later)
            self.assertEqual(data["failed"], ["ITC"])
            self.assertEqual(data["full"], clock.isoformat())
            self.assertEqual(data["quotes"], {"ITC":quote, "ACC":quote})
            self.assertEqual(m.intraday(clock+dt.timedelta(days=1))["quotes"], {})
            self.assertEqual(m.snapshot(), {"date":"2026-12-24"})

    def test_incomplete_feed_keeps_snapshot(self):
        bars = [[str(i), 100, 110, 90, 100, 1] for i in range(60)]
        updates = dict.fromkeys([*m.INDICES, *m.UNIVERSE])
        updates["NIFTY 50"] = bars
        with tempfile.TemporaryDirectory() as temp, patch.object(m, "SNAPSHOT", Path(temp)/"market.json"), \
                patch.object(m, "refresh_calendar"), patch.object(m, "collect", return_value=updates), \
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
        with patch.object(m, "chart", side_effect=ValueError) as chart:
            with self.assertRaises(ValueError):
                m.intraday_quote("BAGMANE", dt.date(2026,12,28))
            self.assertEqual(chart.call_args.args[0], "BAGMANE-RR")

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
