"""Deterministic fixtures; no live data, broker or journal is needed."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import market as m, news, portfolio as p, replay, server


def config(**changes):
    defaults = dict(strategies=["baseline", "breakout"], universe="Nifty 50",
                    capital=100000, allocation=20, slots=5, days=7, risk=.5,
                    slippage=0, brokerage=0, training=60)
    return {**defaults, **changes}


def bar(day, price=100, high=102, low=99):
    return [day, price, high, low, price, 1000]


def plan():
    return dict(day="01", entry=100, stop=95, target=110)


class Execution(unittest.TestCase):
    def test_overlapping_candidates_and_no_next_bar_reranking(self):
        account = p.Portfolio(config(slots=1))
        both = [("A", plan()), ("B", plan())]
        account.step("baseline", both, {"A": bar("02", 97, 99, 96), "B": bar("02")}, False)
        self.assertFalse(account.book)  # B never had a reserved slot
        account.step("baseline", both, {"A": bar("03"), "B": bar("03")}, False)
        self.assertEqual(list(account.book), ["A"])
        self.assertEqual(account.book["A"]["qty"], 100)
        account.step("baseline", both, {"A": bar("04", low=92), "B": bar("04")}, False)
        self.assertFalse(account.book)  # do not reuse same-day proceeds
        self.assertEqual(len(account.trades), 1)

    def test_budget_includes_fees_and_whole_shares(self):
        account = p.Portfolio(config(capital=1000, risk=10, allocation=10))
        account.step("baseline", [("A", plan())], {"A": bar("02")}, False)
        self.assertFalse(account.book)
        self.assertEqual(account.cash, 1000)
        account = p.Portfolio(config(capital=1000, allocation=50, risk=10, brokerage=10))
        account.step("baseline", [(s, plan()) for s in "ABC"], {s: bar("02") for s in "ABC"}, False)
        self.assertEqual([t["qty"] for t in account.book.values()], [4, 4])
        self.assertGreater(account.cash, 0)
        self.assertEqual(account.skipped, 1)

    def test_gap_entry_cancellation_and_risk_resizing(self):
        account = p.Portfolio(config())
        account.step("baseline", [("A", plan()), ("B", plan())],
                     {"A": bar("02", 110, 111), "B": bar("02", 105, 106)}, False)
        self.assertEqual(list(account.book), ["B"])
        self.assertEqual(account.book["B"]["qty"], 50)
        self.assertEqual(account.book["B"]["entry"], 105)
        account.step("baseline", [], {"B": bar("03", 85, 113, 80)}, False)
        self.assertEqual(account.trades[0]["reason"], "Gap down")
        self.assertEqual(account.trades[0]["exit"], 85)
        self.assertEqual(account.cash, 100000 + account.trades[0]["pnl"])

    def test_same_bar_stop_first_and_same_day_fees_once(self):
        account = p.Portfolio(config(slippage=10, brokerage=20))
        account.step("breakout", [("A", plan())], {"A": bar("02", 100, 120, 90)}, False)
        t = account.trades[0]
        self.assertEqual((t["entry"], t["exit"], t["reason"]), (100.1, 94.91, "Stop"))
        expected = (p.costs(t["qty"] * t["entry"], True, 20, True)
                    + p.costs(t["qty"] * t["exit"], False, 20, True))
        self.assertAlmostEqual(t["fees"], expected)
        self.assertAlmostEqual(account.cash, 100000 + (t["exit"]-t["entry"]) * t["qty"] - expected)
        self.assertEqual(p.costs(10000, True, 0), 11.87)
        self.assertEqual(p.costs(10000, False, 0), 10.37)
        self.assertEqual(p.costs(10000, True, 0, True), .67)
        self.assertEqual(p.costs(10000, False, 0, True), 2.87)

    def test_missing_bar_never_fabricates_a_fill(self):
        account = p.Portfolio(config(days=2))
        account.step("baseline", [("A", plan())], {"A": bar("02")}, False)
        account.step("baseline", [], {}, True)
        r = account.report()
        self.assertEqual((r["stale"], len(r["open"]), len(r["trades"])), (1, 1, 0))
        self.assertEqual(r["equity"][-1], r["equity"][-2])
        self.assertIsNone(r["expectancy"])
        self.assertIsNone(r["factor"])

    def test_drawdown_and_trade_metrics(self):
        account = p.Portfolio(config())
        account.trades = [dict(pnl=n) for n in (200, -50, 0)]
        account.equity = [100000, 120000, 90000, 100150]
        r = account.report()
        self.assertEqual((r["avgWin"], r["avgLoss"], r["winRate"]), (200, -50, 33.33))
        self.assertEqual((r["factor"], r["expectancy"], r["net"], r["drawdown"]), (4, 50, .15, -25))


class Comparison(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(m, "DATA", Path(folder)))
        self.enterContext(patch.dict(m.GROUPS, {"Nifty 50": ["ITC", "ABB"]}))
        self.inputs = Path(folder) / "backtest-inputs.json"
        self.days = [(dt.date(2024, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(351)]
        self.rows = [[d, 100+i, 100.5+i, 99.5+i, 100+i, 1000] for i,d in enumerate(self.days)]
        self.info = dict(date=self.days[-1], quotes={"NIFTY 50": [bar(d) for d in self.days],
                                                   "ITC": self.rows, "ABB": self.rows})

    def test_news_experiment_respects_open_and_keeps_original_curves(self):
        worker = replay.Worker()
        params = config(slots=1, slippage=5, brokerage=12)
        first = self.days[231]
        row = dict(id="1"*24, symbols=["ABB"], title="ABB profit falls", source="BSE", feed="BSE",
                   published=self.days[230]+"T17:00:00+05:30", seen=first+"T09:15:00+05:30",
                   url="https://www.bseindia.com/notice.pdf")
        with patch.object(m, "snapshot", return_value=self.info):
            base = worker.run("compare", params, False)
            news.save(dict(items=[row], health={}))
            late = worker.run("compare", params, False)
            news.save(dict(items=[dict(row, seen=first+"T09:14:59+05:30")], health={}))
            early = worker.run("compare", params, False)
        for result in (early, late):
            self.assertEqual(base["training"], result["training"])
            for key in ("results", "folds", "exits"):
                self.assertEqual(base["heldout"][key], result["heldout"][key])
        def experiment(report):
            return report["heldout"]["news"]["results"]["baseline"]
        original = base["heldout"]["results"]["baseline"]
        self.assertEqual(experiment(base)["net"], original["net"])
        self.assertEqual(experiment(base)["trades"], len(original["trades"]))
        self.assertEqual(experiment(base)["covered"], 0)
        self.assertEqual(experiment(late)["exclusions"][0]["day"], self.days[232])
        self.assertEqual(experiment(early)["exclusions"][0]["day"], first)
        self.assertEqual(experiment(early)["excluded"], experiment(late)["excluded"]+1)
        self.assertLess(experiment(early)["covered"], experiment(early)["candidates"])

    def test_replay_same_fills_dates_benchmark_and_tie_break(self):
        with patch.object(m, "snapshot", return_value=self.info):
            run = server.write_api("/api/compare", config(slots=1))
        self.assertEqual(run, p.compare(self.info, config(slots=1)))
        self.assertEqual(run["training"]["dates"][1], self.days[51])
        self.assertEqual(run["training"]["dates"][-1], run["heldout"]["dates"][0])
        self.assertEqual(run["heldout"]["dates"][1], self.days[231])
        for part in (run["training"], run["heldout"]):
            r = part["results"]["baseline"]
            self.assertEqual({t["symbol"] for t in r["trades"]}, {"ABB"})
            self.assertEqual(len(r["equity"]), len(part["dates"]))
            self.assertEqual(r["equity"][0], 100000)
            self.assertEqual(part["benchmark"]["net"], 0)
            self.assertAlmostEqual(r["cash"], 100000 + sum(t["pnl"] for t in r["trades"]))
            self.assertTrue(all(t["signal"] < t["start"] <= t["end"] for t in r["trades"]))
        self.assertEqual(len(run["heldout"]["folds"]), 3)
        self.assertEqual(run["heldout"]["results"]["walk"], run["heldout"]["results"]["baseline"])

    def test_future_prices_and_membership_do_not_change_prior_decisions(self):
        before = p.compare(self.info, config())
        self.rows[280:] = [bar(d) for d in self.days[280:]]
        self.inputs.write_text(json.dumps({"members":{"Nifty 50":{
            self.days[0]:["ABB","ITC"], self.days[280]:["ABB","OLD"]}}}))
        after = p.compare(self.info, config())
        self.assertEqual(before["training"], after["training"])
        self.assertEqual(before["heldout"]["folds"][0], after["heldout"]["folds"][0])
        self.assertEqual(before["heldout"]["folds"][1]["leader"], after["heldout"]["folds"][1]["leader"])
        for key in ("baseline", "breakout", "walk"):
            a,b = (x["heldout"]["results"][key]["equity"] for x in (before, after))
            self.assertEqual(a[:50], b[:50])
        self.assertNotEqual(before["heldout"], after["heldout"])
        self.assertTrue(after["data"]["historical"])
        self.assertGreater(after["heldout"]["paused"], 0)

    def test_warmup_dates_zero_volume_and_corporate_actions(self):
        run = p.compare(self.info, config(strategies=["baseline","high"]))
        self.assertEqual(run["training"]["dates"][1], self.days[253])
        self.assertTrue(run["training"]["results"]["high"]["trades"])
        self.rows[100][5] = 0
        self.rows[200] = bar(self.days[200])
        run = p.compare(self.info, config())
        self.assertEqual(run["training"]["coverage"][49:52], [2, 0, 0])
        self.assertEqual(run["training"]["coverage"][101], 2)
        self.assertIn(["ABB", self.days[200]], run["data"]["shocks"])
        with self.assertRaisesRegex(ValueError, "30 evaluation"):
            p.compare(self.info, config(start=self.days[-20]))

    def test_earnings_publication_must_precede_session_open(self):
        self.assertFalse(next(s for s in server.read_api("/api/strategies")["strategies"]
                              if s["id"] == "earnings")["available"])
        pair = ["earnings", "baseline"]
        with self.assertRaisesRegex(ValueError, "timestamped"):
            p.compare(self.info, config(strategies=pair))
        self.inputs.write_text(json.dumps({"earnings":{"ABB":["2024-03-01T08:00:00"]}}))
        with self.assertRaisesRegex(ValueError, "timestamps"):
            p.sources()
        for i in (80, 250):
            self.rows[i] = [self.days[i], 105+i, 119+i, 104+i, 118+i, 4000]
            self.rows[i+1] = bar(self.days[i+1], 120+i, 121+i, 119+i)
        def events(hour):
            self.inputs.write_text(json.dumps({"earnings":{"ABB":[self.days[i]+hour for i in (80,250)]}}))
            return p.compare(self.info, config(strategies=pair))
        before = events("T03:44:59+00:00")
        after = events("T09:15:00+05:30")
        for key in ("training", "heldout"):
            self.assertEqual(len(before[key]["results"]["earnings"]["trades"]), 1)
            self.assertFalse(after[key]["results"]["earnings"]["trades"])

    def test_signal_boundaries(self):
        def match(key, **values):
            return p.RULES[key].matches(self.rows, values, False)
        self.assertTrue(match("breakout", setup="Breakout", vol=1.2))
        self.assertFalse(match("breakout", setup="Breakout", vol=1.19))
        self.assertTrue(match("pullback", sma20=449, sma50=420))
        self.assertFalse(match("pullback", sma20=400, sma50=420))
        self.assertTrue(match("relative", relative=5))
        self.assertFalse(match("relative", relative=4.99))
        self.assertTrue(match("contraction"))
        self.rows[-1][4] = 480
        self.assertTrue(match("momentum", rsi=75))
        self.assertFalse(match("momentum", rsi=75.1))

    def test_invalid_request_and_parallel_limit(self):
        for fields in (dict(capital=True),dict(slots=1.2),dict(slippage=-1),dict(risk=float("nan")),
                       dict(strategies=["baseline"]*2),dict(start="not-a-date"),dict(universe="Other")):
            with self.assertRaises(ValueError):
                server.write_api("/api/compare", config(**fields))
        with server.comparison_lock, self.assertRaisesRegex(ValueError, "running"):
            server.write_api("/api/compare", config())
