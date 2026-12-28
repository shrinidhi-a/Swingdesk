"""Broad ranking: dated inputs, repeatability, and independent portfolio studies."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import market as m, portfolio as p, scoring as s, server


class Ranking(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(m, "DATA", root))
        self.enterContext(patch.object(m, "CALENDAR", root/"holidays.json"))
        self.enterContext(patch.object(server, "JOURNAL", root/"desk.json"))
        self.inputs = root/"fundamentals.json"
        self.symbols = sorted(k for k, (_, sector) in m.UNIVERSE.items() if sector == "Capital Goods")[:7]
        self.symbol = self.symbols[0]
        self.enterContext(patch.dict(m.GROUPS, {"Nifty 500": self.symbols, "Nifty 50": self.symbols[:2]}))
        self.days = [(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(145)]
        self.rows = [[day, 100+i, 100.5+i, 99.5+i, 100+i, 1000000] for i, day in enumerate(self.days)]
        self.index = [[d, 200, 201, 199, 200, 1] for d in self.days]
        self.quotes = {symbol: [row[:] for row in self.rows] for symbol in self.symbols}
        self.quotes["NIFTY 50"] = self.index
        self.quotes["INDIA VIX"] = [[d, 12, 13, 11, 12, 0] for d in self.days]
        self.info = dict(date=self.days[-1], quotes=self.quotes, failed=[], scanned=self.days[-1]+"T17:00:00+05:30")
        self.config = dict(strategies=["baseline","broad"], universe="Nifty 500", capital=100000,
                           slots=2, days=7, training=60, risk=.5, allocation=20, brokerage=0, slippage=5)

    def filing(self, stamp, roe=25, growth=30):
        return dict(published=stamp, roe=roe, salesGrowth=growth)

    def write(self, *records):
        self.inputs.write_text(json.dumps({self.symbol: records}))

    def test_publication_cutoff_in_ist_and_expiry(self):
        self.write(self.filing("2026-01-02T10:00:00+00:00"), self.filing("2026-01-02T15:29:59+05:30", 0, -10))
        rows = s.filings()[self.symbol]
        self.assertIsNone(s.published(rows, "2026-01-01"))
        self.assertEqual(s.published(rows, "2026-01-02")[1], (0,-10))
        self.assertEqual(s.published(rows, "2026-01-03")[1], (25,30))
        self.assertIsNotNone(s.published(rows, "2026-07-01"))
        self.assertIsNone(s.published(rows, "2026-07-02"))

    def test_bad_filings_fail_closed_without_changing_original(self):
        stamp = self.days[60]+"T10:00:00+05:30"
        for bad in [(self.filing(self.days[60]),), (self.filing(stamp, True),),
                    (self.filing(stamp, float("nan")),), (self.filing(stamp),self.filing(stamp))]:
            self.write(*bad)
            with self.assertRaisesRegex(ValueError, "fundamentals"):
                p.compare(self.info, self.config)
        with patch.object(m, "snapshot", return_value=self.info):
            market = server.dashboard()["market"]
            self.assertIn("error", market["ranking"])
            self.assertIn("score", market["stocks"][0])
        original = p.compare(self.info, dict(self.config, strategies=["baseline","breakout"]))
        self.assertIsNone(original["ranking"])
        self.assertIsNone(original["heldout"]["study"])
        self.assertFalse(server.JOURNAL.exists())

    def test_neutral_missing_inputs_and_reconciliation(self):
        session = s.Session(self.index, {}, [], {"label":"Insufficient data"}, {})
        self.assertIsNone(s.describe(session, self.symbol, self.rows[-50:]))
        broad = s.describe(session, self.symbol, self.rows)
        self.assertEqual(broad["missing"], ["fundamentals","sector","market"])
        self.assertEqual(broad["coverage"], 65)
        self.assertEqual(broad["points"]["fundamentals"], 7.5)
        self.assertAlmostEqual(sum(broad["points"].values()), broad["total"])
        self.write(self.filing(self.days[-1]+"T09:00:00+05:30", 0, -10))
        session = s.Session(self.index, self.quotes, self.symbols, {"label":"Bearish"}, s.filings())
        scored = s.describe(session, self.symbol, self.rows)
        self.assertEqual(scored["points"]["fundamentals"], 0)
        self.assertEqual(scored["points"]["market"], 0)
        self.assertEqual(scored["coverage"], 100)
        self.assertAlmostEqual(sum(scored["points"].values()), scored["total"])
        self.assertEqual(scored["total"], s.scores(session.factors(self.symbol, self.rows))["broad"])
        self.assertTrue(all(0 <= v <= s.WEIGHTS[k] for k,v in scored["points"].items()))

    def test_flat_and_tied_prices(self):
        session = s.Session(self.index, self.quotes, self.symbols, {"label":"Sideways"}, {})
        flat = [[d,100,100,100,100,1000000] for d in self.days]  # ₹10 crore turnover
        values = session.factors(self.symbol, flat)
        for key in ("momentum","relative","volume","market","liquidity"):
            self.assertEqual(values[key], .5)
        self.assertAlmostEqual(values["breakout"], (5/6+.5)/2)
        self.assertEqual(s.scores({k:None for k in s.WEIGHTS}), {name:50 for name in s.PROFILES})

    def test_weight_validation_and_sensitivity(self):
        for bad in (None, {}, dict(s.WEIGHTS,extra=0), dict(s.WEIGHTS,sector=11),
                    dict(s.WEIGHTS,sector=-1,momentum=31), dict(s.WEIGHTS,liquidity=True,sector=14),
                    dict(s.WEIGHTS,liquidity=5.0)):
            with self.assertRaises(ValueError):
                s.validate(bad)
        with self.assertRaisesRegex(ValueError, "weights"):
            p.settings(dict(self.config, weights={"momentum":100}))
        for weights in s.PROFILES.values():
            s.validate(weights)
        values = dict.fromkeys(s.WEIGHTS, 0)
        values["momentum"] = 1
        self.assertEqual(s.scores(values), {"broad":20,"momentumTilt":25,"sectorTilt":15})

    def test_ties_and_band_boundaries(self):
        candidates = [(symbol,dict(score=n, broad=n, momentumTilt=n, sectorTilt=n, relative=rs))
                      for symbol, n, rs in [("X",49.9,9),("D",50,8),("B",65,1),("A",65,1),
                                            ("C",65,2),("Y",80,0),("Z",100,0)]]
        samples = s.selections(candidates)
        self.assertEqual([k for k,_ in samples["broad"]], ["Z","Y","C","A","B"])
        self.assertEqual(samples, s.selections(list(reversed(candidates))))
        self.assertEqual([len(samples["broad:"+band]) for band in s.BANDS], [1,1,3,2])

    def test_dashboard_replay_and_independent_filters(self):
        run = p.compare(self.info, self.config)
        self.assertEqual(run, p.compare(self.info, self.config))
        filtered = p.compare(self.info, dict(self.config, universe="Nifty 50"))
        for key in ("training", "heldout"):
            r = run[key]
            result = r["results"]["broad"]
            self.assertTrue(result["trades"])
            self.assertEqual(result["trades"], filtered[key]["results"]["broad"]["trades"])
            self.assertEqual(r["study"]["dated"], 0)
            samples = r["study"]["results"]
            self.assertEqual(samples["All"], samples["Bullish"])
            self.assertEqual(samples["Bearish"]["score"]["trades"], 0)
            self.assertEqual(samples["All"]["broad"]["net"], result["net"])
            self.assertEqual(samples["All"]["broad"]["expectancy"], result["expectancy"])
            self.assertEqual(samples["All"]["broad"]["drawdown"], result["drawdown"])
        trade = run["heldout"]["results"]["broad"]["trades"][0]
        day = trade["signal"]
        quotes = {k:[b for b in bars if b[0]<=day] for k,bars in self.quotes.items()}
        with patch.object(m, "snapshot", return_value=dict(self.info, date=day, quotes=quotes)), \
                patch.object(m, "expected_close", return_value=day), patch.object(m, "fundamentals") as live:
            stocks = server.dashboard()["market"]["stocks"]
            live.assert_not_called()
        stock = next(stock for stock in stocks if stock["symbol"] == trade["symbol"])
        self.assertEqual(stock["broad"]["total"], trade["broadScore"])
        self.assertEqual(stock["score"], trade["setupScore"])
        self.assertEqual(trade["scoreCoverage"], 85)
        self.assertLess(day, trade["start"])

    def test_future_publications_cannot_change_earlier_rank_or_returns(self):
        before = p.compare(self.info, self.config)
        self.write(self.filing(before["training"]["dates"][-1]+"T15:30:00+05:30"))
        after = p.compare(self.info, self.config)
        self.assertEqual(before["training"], after["training"])
        self.assertNotEqual(before["data"]["fingerprint"], after["data"]["fingerprint"])
        self.assertGreater(after["heldout"]["study"]["dated"], 0)
        self.assertEqual(before["heldout"]["results"]["baseline"]["equity"],
                         after["heldout"]["results"]["baseline"]["equity"])
        self.assertTrue(any(t["scoreCoverage"] == 100 for t in after["heldout"]["results"]["broad"]["trades"]))
