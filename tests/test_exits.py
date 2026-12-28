"""Completed-candle exit paths and held-out comparisons, without any journals."""
import copy
import unittest

from backend import conditions, exits, portfolio as p


def candle(day, opening=100, high=102, low=99, close=101):
    return [f"2026-04-{day:02d}", opening, high, low, close, 1000]


PLAN = dict(day="2026-04-01", entry=100, stop=95, target=110, atr=2)
BASE = dict(capital=100000, allocation=20, risk=.5, days=7, slots=1, slippage=0, brokerage=0)


def start(rule, bar=None, **settings):
    a = p.Portfolio({**BASE, **settings, "exitRule": rule})
    a.step("baseline", [("A", PLAN)], {"A": bar or candle(2)}, False)
    return a


class ExitTests(unittest.TestCase):
    def test_configuration_bounds(self):
        self.assertEqual(exits.settings({}), {})
        self.assertEqual(len(exits.settings({}, study=True)), 6)
        for invalid in [None, [], {"trail": 0}, {"partial": 100}, {"partial": True}, {"extend": 1.5},
                        {"momentum": 0}, {"unknown": 1}, {"atr": float("nan")}, {"breakeven": 2},
                        {"atr": 1, "trail": 4}]:
            with self.assertRaises(ValueError):
                exits.settings(invalid)

    def test_trail_uses_completed_closes_and_never_falls(self):
        for rule, expected in [({"trail": 3}, 101.85), ({"atr": 2}, 101), ({"breakeven": 1}, 100)]:
            a = start(rule, candle(2, 100, 109, 96, 105))
            self.assertEqual(a.book["A"]["stop"], expected)
            self.assertEqual(a.events[0]["stop"], 95)
            self.assertEqual(a.events[1]["previous"], 95)
            prior = copy.deepcopy(a.events)
            a.settle({"A": candle(3, 105, 109, 102, 103)})
            self.assertEqual(a.book["A"]["stop"], expected)
            self.assertEqual(a.events, prior)
            a.settle({"A": candle(4, 98, 112, 97, 108)})
            self.assertEqual((a.trades[0]["reason"], a.trades[0]["exit"]), ("Gap down", 98))

    def test_partial_odd_lot_then_stop_and_single_buy_brokerage(self):
        a = start({"partial": 50}, candle(2, 100, 106, 99, 104), risk=.495, brokerage=10)
        buy, sale = a.events
        self.assertEqual((buy["qty"], sale["qty"], sale["remaining"]), (99, 49, 50))
        self.assertEqual(buy["fee"], p.costs(9900, True, 10, intraday_buy=4900))
        self.assertEqual(sale["fee"], p.costs(49*105, False, 10, True))
        self.assertFalse(a.trades)
        self.assertEqual(a.realized, sale["pnl"])
        self.assertAlmostEqual(a.book["A"]["buyFee"]+sale["buyFee"], buy["fee"])
        a.settle({"A": candle(3, 103, 109, 100, 105)})
        self.assertEqual(len(a.events), 2)
        a.settle({"A": candle(4, 100, 108, 94, 96)})
        final = a.events[-1]
        self.assertEqual((final["qty"], final["remaining"], final["reason"]), (50, 0, "Stop"))
        self.assertEqual(final["fee"], p.costs(50*95, False, 10))
        trade, = a.trades
        self.assertEqual(trade["qty"], 99)
        self.assertAlmostEqual(trade["pnl"], sale["pnl"]+final["pnl"])
        self.assertAlmostEqual(trade["fees"], sum(e["fee"] for e in a.events))
        self.assertAlmostEqual(a.cash, 100000+trade["pnl"])
        self.assertEqual(a.report()["expectancy"], trade["pnl"])

    def test_partial_and_target_on_entry_day(self):
        a = start({"partial": 35}, candle(2, 100, 112, 99, 111), brokerage=11, slippage=5)
        buy, first, final = a.events
        self.assertEqual(buy["fee"], p.costs(buy["qty"]*buy["price"], True, 11, True))
        self.assertEqual(first["price"], round(105*.9995, 2))
        self.assertEqual(final["price"], round(110*.9995, 2))
        self.assertEqual(first["qty"], buy["qty"]*35//100)
        self.assertEqual(first["qty"]+final["qty"], buy["qty"])
        self.assertAlmostEqual(first["buyFee"]+final["buyFee"], buy["fee"])
        self.assertAlmostEqual(a.cash, 100000+first["pnl"]+final["pnl"])
        self.assertFalse(a.book)

    def test_stop_beats_ambiguous_partial_but_open_is_known(self):
        a = start({"partial": 50}, candle(2, 100, 106, 92, 103))
        self.assertEqual(len(a.events), 2)
        self.assertTrue(a.events[1]["ambiguous"])
        self.assertEqual(a.events[1]["price"], 95)
        a = start({"partial": 50})
        a.settle({"A": candle(3, 106, 109, 92, 104)})
        self.assertEqual([e["price"] for e in a.events], [100, 106, 95])
        a = start({"partial": 50})
        a.settle({"A": candle(3, 111, 112, 94, 104)})
        self.assertEqual([e["price"] for e in a.events], [100, 111])

    def test_partial_rounds_down_and_never_sells_below_entry_on_gap(self):
        for settings, opening in [({"risk": .005}, 100), ({}, 106)]:
            a = start({"partial": 50}, candle(2, opening, 109, 98, 108), **settings)
            self.assertEqual(len(a.events), 1)
            self.assertNotIn("partialQty", a.book["A"])

    def test_extension_only_once_or_exit_on_time(self):
        for close, extended in [(104, False), (105, True)]:
            a = start({"extend": 2}, days=2)
            a.settle({"A": candle(3, 102, 109, 99, close)})
            if not extended:
                self.assertEqual(a.trades[0]["reason"], "Time")
                continue
            self.assertEqual(a.book["A"]["timeout"], 4)
            for day in (4, 5):
                a.settle({"A": candle(day, 105, 109, 103, 108)}, exit_overdue=True)
            self.assertEqual((a.trades[0]["reason"], a.trades[0]["age"]), ("Extended time", 4))
        a = start({"extend": 3}, days=2)
        a.settle({})
        a.settle({"A": candle(4, 107, 109, 101, 108)}, exit_overdue=True)
        self.assertEqual(a.trades[0]["reason"], "Overdue time exit")

    def test_weak_momentum_waits_for_an_observed_open(self):
        a = start({"momentum": 2})
        a.settle({"A": candle(3, 101, 103, 99, 100)})
        a.settle({"A": candle(4, 100, 101, 98, 99)})
        self.assertTrue(a.book["A"]["weak"])
        self.assertFalse(a.trades)
        a.settle({})
        a.settle({"A": candle(6, 97, 112, 90, 103)})
        self.assertEqual((a.trades[0]["reason"], a.trades[0]["exit"]), ("Weak momentum", 97))

    def test_heldout_uses_same_signals_and_keeps_partial_realized_separate(self):
        c = dict(BASE, strategies=["baseline"], exitValues=exits.settings({}, study=True))
        signals = [({"baseline": [("A", PLAN)]}, {"A": candle(2, 100, 106, 99, 104)},
                    1, 0, {"label": conditions.UNKNOWN})]
        results = p.exit_study(c, signals)["baseline"]
        self.assertEqual(len(results), 7)
        for r in results.values():
            self.assertEqual(r["events"][0]["price"], 100)
            self.assertEqual(r["events"][0]["qty"], 100)
            self.assertTrue(r["events"][0]["at"].endswith("+05:30"))
            self.assertEqual(r["closed"], 0)
            self.assertIsNone(r["expectancy"])
            self.assertAlmostEqual(r["cash"]+r["openValue"], 100000+r["realized"]+r["unrealized"])
        self.assertEqual(results["fixed"]["realized"], 0)
        partial = results["partial"]
        self.assertEqual(partial["openValue"], 5200)
        self.assertGreater(partial["realized"], 0)
        self.assertLess(partial["exposure"], results["fixed"]["exposure"])
        self.assertEqual(p.exit_study(c, signals)["baseline"], results)
