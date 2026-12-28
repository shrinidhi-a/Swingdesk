"""End-of-day forward execution on isolated daily snapshots."""
import datetime as dt
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend import forward as f, market as m, server, portfolio as p


class Simulation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.path = root / f.FILE
        self.symbol = "ITC"
        self.day = "2026-12-24"
        self.next = "2026-12-28"
        self.after = "2026-12-29"
        for module, key, value in [(m, "DATA", root), (m, "CALENDAR", root/"holidays.json"),
                                   (m, "SNAPSHOT", root/"market.json"), (server, "JOURNAL", root/"desk.json"),
                                   (m, "GROUPS", {**m.GROUPS, "Nifty 50": [self.symbol]}),
                                   (server, "view", None), (server, "activity", {}),
                                   (server, "status", dict(rev=0, running=False, error=""))]:
            self.enterContext(patch.object(module, key, value))
        m.CALENDAR.write_text('["2026-12-25"]')
        server.JOURNAL.write_text(json.dumps(dict(server.default_state(), watch=["ITC"])))
        self.now = self.enterContext(patch.object(m, "now"))
        self.clock(self.day)
        days = m.recent_days(self.day, 60)[::-1]
        self.rows = [[d, i+41, i+42, i+40, i+41, 1000] for i, d in enumerate(days)]
        self.index = [[d, 100, 101, 99, 100, 1000] for d in days]
        self.publish(self.day)

    def clock(self, day, time="17:10"):
        self.now.return_value = dt.datetime.fromisoformat(day+"T"+time).replace(tzinfo=m.IST)

    def publish(self, day, values=None, failed=False):
        if values:
            self.rows.append([day, *values, 1000])
            self.index.append([day, 100, 101, 99, 100, 1000])
        self.clock(day)
        info = dict(date=day, scanned=day+"T17:00:00+05:30",
                    quotes={"NIFTY 50": self.index, self.symbol: self.rows}, failed=[self.symbol] if failed else [])
        temp = m.SNAPSHOT.with_suffix(".tmp")
        temp.write_text(json.dumps(info))
        temp.replace(m.SNAPSHOT)
        return server.market_view()

    def start(self, **changes):
        fields = dict(rev=0, action="start", strategy="baseline", universe="Nifty 50", capital=100000,
                      slots=1, risk=.5, allocation=20, brokerage=10, slippage=5, days=7)
        return server.write_api("/api/automated", {**fields, **changes})["accounts"][-1]

    def change(self, action):
        state = f.read()
        return server.write_api("/api/automated", dict(action=action, rev=state["rev"],
                                                        id=state["accounts"][0]["id"]))["accounts"][0]

    def close(self, day, values, failed=False):
        view = self.publish(day, values, failed)
        self.assertTrue(f.process(view))
        return f.read()["accounts"][0]

    def test_off_by_default_no_journal_writes_and_replay(self):
        journal = server.JOURNAL.read_bytes()
        self.assertFalse(f.process(server.market_view()))
        self.assertFalse(self.path.exists())
        a = self.start()
        plan, = a["plans"]
        self.assertEqual(plan["due"], self.next)
        self.assertEqual(plan["day"], self.day)
        self.assertLess(plan["saved"], f.opening(self.next))
        self.assertFalse(a["book"])
        view = self.publish(self.next, [102, 103, 101, 102])
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(f.process, [view]*4)), 1)
        committed = self.path.read_bytes()
        server.view = None
        with patch.object(m, "scan", return_value=m.snapshot()):
            server.perform_scan()
        self.assertFalse(server.status["error"])
        self.assertEqual(committed, self.path.read_bytes())
        a = f.read()["accounts"][0]
        self.assertEqual(sum(e["kind"] == "Buy" for e in a["events"]), 1)
        self.assertEqual(journal, server.JOURNAL.read_bytes())
        self.assertEqual(server.read_api("/api/automated", a["id"]), a)

    def test_no_retroactive_entry_or_old_close(self):
        old = server.market_view()
        self.clock(self.next, "09:15")
        self.assertFalse(self.start()["plans"])
        a = self.close(self.next, [102, 103, 101, 102])
        self.assertFalse(a["book"])
        self.assertFalse(f.process(old))
        self.assertEqual(a["last"], self.next)
        view = self.publish(self.after, [104, 105, 103, 104])
        view.info["provisional"] = True
        self.assertFalse(f.process(view))
        view.info.pop("provisional")
        self.clock("2026-12-30", "09:16")
        self.assertFalse(f.process(view))

    def test_conflicting_hits_flag_stop_first_and_same_day_fees(self):
        plan, = self.start()["plans"]
        a = self.close(self.next, [102, 109, 96, 101])
        trade, = [e for e in a["events"] if e["kind"] == "Sell"]
        self.assertTrue(trade["ambiguous"])
        self.assertEqual(trade["reason"], "Stop")
        self.assertEqual(trade["price"], round(plan["stop"]*.9995, 2))
        buy, = [e for e in a["events"] if e["kind"] == "Buy"]
        self.assertEqual(buy["fee"], p.costs(buy["qty"]*buy["price"], True, 10, True))
        self.assertEqual(a["equity"], round(100000 + trade["pnl"], 2))
        self.assertEqual(a["cash"], a["equity"])
        self.assertFalse(a["book"])

    def test_ambiguous_low_before_trigger_skips_entry(self):
        self.start()
        a = self.close(self.next, [100, 109, 96, 102])
        self.assertTrue(any(e.get("ambiguous") and e["kind"] == "Expired" for e in a["events"]))
        self.assertEqual(a["cash"], 100000)

    def test_untriggered_gap_and_missing_bars_expire(self):
        a = self.start()
        for bar, failed, text in [([100,101,99,100],False,"Trigger"), ([108,109,102,105],False,"Gap"),
                                  ([102,103,101,102],True,"Missing")]:
            self.rows = self.rows[:60]
            self.index = self.index[:60]
            self.path.write_text(json.dumps(dict(rev=1, accounts=[a])))
            result = self.close(self.next, bar, failed)
            self.assertFalse(result["book"])
            self.assertTrue(any(text in e.get("reason","") for e in result["events"]))

    def test_entry_size_and_gap_exit(self):
        plan, = self.start()["plans"]
        a = self.close(self.next, [103,104,101,103])
        lot = a["book"][self.symbol]
        self.assertLess(lot["qty"], plan["qty"])
        self.assertEqual(lot["entry"], round(103*1.0005, 2))
        self.assertLessEqual(100000-a["cash"], plan["budget"])
        stop = round(lot["stop"]*.9995, 2)
        self.assertLessEqual(100000-a["cash"]-lot["qty"]*stop+p.costs(lot["qty"]*stop,False,10), plan["risk"])
        a = self.close(self.after, [96,107,95,100])
        trade, = [e for e in a["events"] if e["kind"]=="Sell"]
        self.assertEqual(trade["reason"], "Gap down")
        self.assertEqual(trade["price"], round(96*.9995, 2))
        self.assertFalse(trade["ambiguous"])

    def test_partial_restart_preserves_cost_basis_and_no_second_partial(self):
        journal = server.JOURNAL.read_bytes()
        a = self.start(exitRule={"partial": 40})
        self.assertTrue(a["plans"][0]["partialQty"])
        a = self.close(self.next, [102,105,101,104])
        buy, sale = [e for e in a["events"] if e["kind"] in ("Buy", "Sell")]
        self.assertEqual(sale["qty"], buy["qty"]*40//100)
        self.assertEqual(a["book"][self.symbol]["qty"], sale["remaining"])
        self.assertEqual(a["realized"], sale["pnl"])
        self.assertAlmostEqual(a["unrealized"], (104-buy["price"])*sale["remaining"]-buy["fee"]+sale["buyFee"])
        server.view = None
        self.assertFalse(f.process(server.market_view()))
        a = self.close(self.after, [104,109,100,108])
        sales = [e for e in a["events"] if e["kind"] == "Sell"]
        self.assertEqual(len(sales), 2)
        self.assertEqual(sum(e["qty"] for e in sales), buy["qty"])
        self.assertAlmostEqual(a["realized"], sum(e["pnl"] for e in sales))
        self.assertEqual(a["unrealized"], 0)
        self.assertFalse(a["book"])
        self.assertEqual(journal, server.JOURNAL.read_bytes())
        sales[0]["remaining"] += 1
        with self.assertRaises(ValueError):
            f.validate(dict(rev=1, accounts=[a]))

    def test_stops_survive_restart_and_legacy_account_keeps_running(self):
        old = self.start()
        self.assertNotIn("exitRule", old["config"])
        with self.assertRaises(ValueError):
            self.start(rev=1, exitRule={})
        self.start(rev=1, exitRule={"trail": 1})
        self.close(self.next, [102,105,101,104])
        fixed, trail = f.read()["accounts"]
        self.assertEqual(fixed["book"][self.symbol]["stop"], old["plans"][0]["stop"])
        self.assertEqual(trail["book"][self.symbol]["stop"], 102.96)
        update, = [e for e in trail["events"] if e["kind"] == "Update"]
        self.assertTrue(update["at"].startswith(self.next))
        self.assertEqual(update["stop"], 102.96)
        server.view = None
        self.close(self.after, [102,105,101,104])
        fixed, trail = f.read()["accounts"]
        self.assertTrue(fixed["book"])
        self.assertFalse(trail["book"])
        self.assertTrue(any(e.get("reason") == "Gap down" for e in trail["events"]))
        self.assertTrue(all(a["current"] for a in f.report(f.read())["accounts"]))

    def test_stale_marks_and_missed_sessions(self):
        self.start()
        self.close(self.next, [102,103,101,102])
        a = self.close(self.after, [102,110,99,102], True)
        self.assertEqual(a["stale"], [self.symbol])
        self.assertFalse(a["plans"])
        self.assertEqual(a["book"][self.symbol]["marked"], self.next)
        a = self.close("2026-12-30", [102,110,101,103])
        self.assertFalse(a["stale"])
        self.assertTrue(any(e.get("reason")=="Target" for e in a["events"]))

    def test_pause_resume_skips_missed_entry(self):
        self.start()
        self.change("pause")
        self.change("resume")
        self.assertEqual(len(f.read()["accounts"][0]["plans"]), 1)
        self.change("pause")
        self.assertFalse(f.process(self.publish(self.next, [102,103,101,102])))
        a = self.change("resume")
        self.assertFalse(a["book"])
        self.assertTrue(any(e.get("reason") == "Paused at open" for e in a["events"]))
        self.assertEqual(a["last"], self.next)

    def confirmed(self, account, action, **overrides):
        fields = dict(action=action, id=account["id"], rev=f.read()["rev"], confirmed=True)
        return server.write_api("/api/automated", {**fields, **overrides})["accounts"]

    def test_stop_cancels_plans_permanently_and_allows_fresh_start(self):
        original = self.start()
        self.change("pause")
        with self.assertRaisesRegex(ValueError, "Confirm"):
            self.confirmed(original, "stop", confirmed=False)
        stopped, = self.confirmed(original, "stop")
        self.assertFalse(stopped["active"])
        self.assertFalse(stopped["plans"])
        self.assertEqual([e["kind"] for e in stopped["events"][-2:]], ["Cancelled", "Stopped"])
        with self.assertRaises(ValueError):
            self.change("resume")
        with self.assertRaises(ValueError):
            self.confirmed(stopped, "stop")
        new = self.start(rev=f.read()["rev"])
        self.assertNotEqual(original["id"], new["id"])
        self.close(self.next, [102,103,101,102])
        self.assertEqual(server.read_api("/api/automated")["accounts"][0], stopped)
        self.assertIn(self.symbol, f.read()["accounts"][1]["book"])

    def test_stop_freezes_open_lots_without_sale_and_delete_preserves_others(self):
        journal = server.JOURNAL.read_bytes()
        self.start()
        self.start(rev=1, strategy="relative")
        open_account = self.close(self.next, [102,103,101,102])
        stopped, other = self.confirmed(open_account, "stop")
        for key in ("cash", "equity", "realized", "unrealized", "book", "daily"):
            self.assertEqual(stopped[key], open_account[key])
        self.assertFalse(any(e["kind"] == "Sell" for e in stopped["events"]))
        before = self.path.read_bytes()
        for override in [dict(confirmed="yes"), dict(rev=0), dict(id="unknown")]:
            with self.assertRaises(ValueError):
                self.confirmed(stopped, "delete", **override)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.confirmed(stopped, "delete"), [other])
        with self.assertRaises(ValueError):
            server.read_api("/api/automated", stopped["id"])
        self.assertEqual(self.confirmed(other, "delete"), [])
        self.assertFalse(f.process(self.publish(self.after, [102,109,97,102])))
        self.assertEqual(f.read()["accounts"], [])
        self.assertEqual(server.JOURNAL.read_bytes(), journal)

    def test_missing_session_never_extends_entry_or_time_exit(self):
        self.start(days=2)
        self.start(rev=1, strategy="relative", days=1)
        self.close(self.next, [102,103,101,102])
        self.publish(self.after, [104,110,101,103])  # server missed this session
        self.close("2026-12-30", [103,110,100,105])
        held, pending = f.read()["accounts"]
        sell, = [e for e in held["events"] if e["kind"] == "Sell"]
        self.assertEqual(sell["reason"], "Overdue time exit")
        self.assertEqual(sell["price"], round(103*.9995, 2))
        self.assertTrue(any(e.get("reason") == "Missed session" for e in pending["events"]))
        self.assertFalse(any(e.get("day") == "2026-12-30" and e["kind"] == "Buy" for e in pending["events"]))

    def test_rebased_prior_price_and_future_scan_are_not_fills(self):
        self.start()
        self.rows[-1][4] = 50
        view = self.publish(self.next, [102,103,101,102])
        self.clock(self.next, "16:20")
        self.assertFalse(f.process(view))
        self.clock(self.next)
        self.assertTrue(f.process(view))
        a = f.read()["accounts"][0]
        self.assertTrue(any(e.get("reason") == "Missing or changed price history" for e in a["events"]))
        self.assertFalse(a["book"])

    def test_independent_accounts_limits_and_version_lock(self):
        a = self.start(capital=1000, allocation=1)
        self.assertFalse(a["plans"])
        b = self.start(rev=1, strategy="relative")
        self.assertNotEqual(a["id"], b["id"])
        with self.assertRaises(ValueError):
            self.start(rev=2, strategy="relative")
        with self.assertRaises(ValueError):
            self.start(rev=1, slots=2)
        with self.assertRaises(ValueError):
            self.start(rev=2, risk=0)
        view = self.publish(self.next, [102,103,101,102])
        with patch.object(f, "VERSION", "future"):
            self.assertFalse(f.process(view))
            self.assertFalse(server.read_api("/api/automated")["accounts"][0]["current"])
        self.assertTrue(f.process(view))
        a, b = f.read()["accounts"]
        self.assertEqual(a["cash"], 1000)
        self.assertIn(self.symbol, b["book"])

    def test_time_exit_and_recovery_after_failed_commit(self):
        self.start(days=2)
        view = self.publish(self.next, [102,103,101,102])
        with patch.object(f.os, "replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                f.process(view)
        self.assertEqual(f.read()["rev"], 1)
        self.assertTrue(f.process(view))
        a = self.close(self.after, [102,103,101,102])
        self.assertTrue(any(e.get("reason") == "Time" for e in a["events"]))
        self.assertEqual(len(a["daily"]), 3)
        self.assertAlmostEqual(a["equity"]-100000, sum(r["pnl"] for r in a["daily"]))
        a["cash"] += 1
        with self.assertRaises(ValueError):
            f.validate(dict(rev=1,accounts=[a]))

    def test_encrypted_restore_and_reconcile_after_costs(self):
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
        self.start()
        self.start(rev=1, strategy="relative", days=1)
        self.start(rev=2, exitRule={"partial": 50})
        self.close(self.next, [102,105,101,102])
        before = f.read()
        blob = manage.backup().read_bytes()
        self.assertNotIn(b"automated.json", blob)
        self.close(self.after, [102,108,101,106])
        manage.restore(blob, key)
        self.assertEqual(before, f.read())
        self.assertFalse(f.process(server.market_view()))
        first, second, partial = f.read()["accounts"]
        self.assertGreater(partial["book"][self.symbol]["sold"], 0)
        self.assertNotIn("partialQty", partial["book"][self.symbol])
        self.assertGreater(partial["realized"], 0)
        lot = first["book"][self.symbol]
        self.assertAlmostEqual(first["cash"] + lot["qty"]*lot["mark"], first["equity"])
        self.assertAlmostEqual(first["unrealized"], (lot["mark"]-lot["entry"])*lot["qty"]-lot["buyFee"])
        buy, sell = [e for e in second["events"] if e["kind"] in ("Buy", "Sell")]
        self.assertAlmostEqual(second["cash"], 100000+(sell["price"]-buy["price"])*buy["qty"]-buy["fee"]-sell["fee"])
        self.assertEqual(second["realized"], sell["pnl"])
        manage.restore(old, key)
        self.assertFalse(self.path.exists())
        self.assertEqual(server.state()["watch"], ["ITC"])
