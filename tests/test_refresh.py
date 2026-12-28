import datetime as dt
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import market as m, refresh, replay, server


def bar(day, close=100, volume=200):
    return [day, close, close+1, close-1, close, volume]


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for module, key, value in [(m,"DATA",root), (m,"SNAPSHOT",root/"market.json"),
                                   (m,"CALENDAR",root/"holidays.json"), (server,"JOURNAL",root/"desk.json"),
                                   (m,"UNIVERSE",{s:m.UNIVERSE[s] for s in list(m.GROUPS["Nifty 50"])[:10]}),
                                   (server,"view",None)]:
            self.enterContext(patch.object(module,key,value))
        self.clock = dt.datetime(2026,12,29,17,tzinfo=m.IST)
        self.now = self.enterContext(patch.object(m,"now",return_value=self.clock))
        self.day = self.clock.date().isoformat()
        self.prior = "2026-12-28"
        self.symbol = next(iter(m.UNIVERSE))
        self.days = m.recent_days(self.prior,60)[::-1]
        rows = [bar(d) for d in self.days]
        self.saved = dict(date=self.prior, scanned=self.prior+"T17:00:01+05:30", failed=[],
                          quotes=dict.fromkeys([*m.INDICES,*m.UNIVERSE],rows))
        m.SNAPSHOT.write_text(json.dumps(self.saved))
        self.reports = self.enterContext(patch.object(m,"exchange_bars",side_effect=self.report))
        self.download = self.enterContext(patch.object(m,"candles",return_value=[]))

    def report(self,day,index):
        return {s:bar(day,101,500) for s in (m.INDICES if index else m.UNIVERSE)}

    def test_probe_and_partial_early_reports_cannot_publish(self):
        self.now.return_value = self.clock.replace(hour=15,minute=45)
        self.assertTrue(m.scan("probe")["provisional"])
        self.now.return_value = self.clock.replace(hour=16)
        self.reports.side_effect = lambda d,i: {} if i else self.report(d,i)
        self.assertEqual(m.scan("early")["available"],10)
        self.assertEqual(m.snapshot(),self.saved)
        self.download.assert_not_called()

    def test_early_publication_and_reconciliation(self):
        self.now.return_value = self.clock.replace(hour=16)
        before = m.snapshot()
        result = m.scan("early")
        self.assertEqual(result["date"],self.day)
        self.assertEqual(before,self.saved)
        self.assertEqual(result["quotes"][self.symbol][-2:],[bar(self.prior,101,500),bar(self.day,101,500)])
        self.assertEqual(self.reports.call_count,4)
        self.download.assert_not_called()
        self.assertEqual(server.read_api("/api/status")["expected"],self.day)
        self.assertTrue(server.scan_due(result,self.clock))
        self.assertFalse(server.scan_due(result,self.now.return_value))
        self.assertEqual(m.scan()["scanned"],result["scanned"])

    def test_missing_symbol_only_and_repair(self):
        def partial(day,index):
            rows = self.report(day,index)
            rows.pop(self.symbol,None)
            return rows
        self.reports.side_effect = partial
        self.download.return_value = [bar(self.prior)]
        result = m.scan()
        self.assertEqual(result["failed"],[self.symbol])
        self.download.assert_called_once_with(self.symbol,self.day,"1mo")
        self.reports.side_effect = self.report
        repaired = m.scan("repair")
        self.assertFalse(repaired["failed"])
        self.assertEqual(repaired["refresh"]["requested"],1)
        self.assertEqual(repaired["refresh"]["reports"],2)
        self.assertEqual(repaired["refresh"]["history"],0)
        self.assertEqual(repaired["quotes"][self.symbol][-1],bar(self.day,101,500))

    def test_short_absence_uses_bulk_files_and_requires_every_benchmark_day(self):
        self.now.return_value = self.clock+dt.timedelta(days=1)
        self.reports.side_effect = lambda d,i: {} if i and d == self.day else self.report(d,i)
        with self.assertRaisesRegex(RuntimeError,"Missing Nifty"):
            m.scan()
        self.assertEqual(m.snapshot(),self.saved)
        self.download.reset_mock()
        self.reports.side_effect = self.report
        result = m.scan()
        self.assertEqual(result["refresh"]["reports"],6)
        self.assertEqual(result["quotes"][self.symbol][-2][0],self.day)
        self.download.assert_not_called()

    def test_no_hourly_repetition_after_a_failed_close(self):
        clocks = [self.clock.replace(hour=h) for h in (17,17,18,19,20,21,22)]
        self.now.side_effect = clocks
        modes = []
        with patch.object(m,"refresh_calendar"), patch.object(refresh.research,"start",return_value=True), \
                patch.object(server,"start_scan",side_effect=lambda mode: modes.append(mode) or True), \
                patch.object(server.time,"sleep",side_effect=[None]*(len(clocks)-1)+[StopIteration]):
            with self.assertRaises(StopIteration):
                server.scheduler()
        self.assertEqual(modes,["close","close","close"])

    def test_split_rebase_and_exchange_volume(self):
        rows = [bar(d) for d in self.days]
        changed = [bar(d,50) for d in self.days]+[bar(self.day,50)]
        self.download.side_effect = [changed[-10:], changed]
        self.assertEqual(m.download_history(self.symbol,rows,self.day,False),changed)
        self.assertEqual(self.download.call_count,2)
        merged,known,valid = m.reconcile_rows(rows,changed,[bar(self.prior),bar(self.day,50,600)],
                                              self.day,{self.prior})
        self.assertTrue(valid)
        self.assertEqual(merged[-2:], [bar(self.prior,50),bar(self.day,50,600)])
        self.assertEqual(known,{self.day})
        self.assertEqual(m.reconcile_rows(merged,changed,[],self.day,known)[0],merged)
        self.assertFalse(m.reconcile_rows(rows,changed[-10:],[],self.day,set())[2])

    def test_unresolved_shock_quarantined(self):
        def report(day,index):
            rows = self.report(day,index)
            if not index and day==self.day:
                rows[self.symbol] = bar(day,50)
            return rows
        self.reports.side_effect = report
        info = m.scan()
        self.assertEqual(info["failed"],[self.symbol])
        self.assertEqual(info["quotes"][self.symbol][-1][0],self.prior)

    def test_scheduled_windows_and_holidays(self):
        for hour,minute,mode in [(9,15,None),(15,44,None),(15,45,"probe"),(16,30,"early")]:
            self.assertEqual(refresh.schedule(self.clock.replace(hour=hour,minute=minute),self.saved,False)[0],mode)
        m.CALENDAR.write_text(json.dumps([self.day]))
        self.assertEqual(refresh.schedule(self.clock.replace(hour=16),self.saved,False),(None,None))
        self.assertEqual(refresh.research_slot(self.clock),(None,None))
        self.assertEqual(refresh.next_scan(self.clock,self.saved)["at"][:10],"2026-12-30")
        weekend = self.clock+dt.timedelta(days=4)
        self.assertEqual(refresh.schedule(weekend,self.saved,False)[0],"reconcile")
        self.assertEqual(refresh.research_slot(weekend)[0],"reference")

    def test_cached_views_partial_writes_and_invalidation(self):
        with patch.object(m,"overview",wraps=m.overview) as calculate:
            head = server.read_api("/api/market")
            short = server.read_api("/api/stocks")
            detail = server.read_api("/api/stock",self.symbol)
            self.assertEqual(head["marketRev"],short["marketRev"])
            self.assertEqual(head["marketRev"],detail["marketRev"])
            self.assertNotIn("rows",short["stocks"][0])
            self.assertIn("checks",detail["stock"])
            update = server.write_api("/api/watch",dict(partial=True,rev=0,symbol=self.symbol))
            self.assertEqual(set(update),{"desk"})
            self.assertEqual(update["desk"]["watch"],[self.symbol])
            self.assertEqual(server.read_api("/api/status")["deskRev"],1)
            self.assertEqual(calculate.call_count,1)
            (m.DATA/"fundamentals.json").write_text("{}")
            self.assertNotEqual(server.read_api("/api/status")["marketRev"],head["marketRev"])
            self.assertEqual(calculate.call_count,2)

    def test_blank_state_revision_stable(self):
        m.SNAPSHOT.unlink()
        self.assertEqual(server.read_api("/api/status")["marketRev"],server.read_api("/api/stocks")["marketRev"])

    def test_background_backtests_deduplicate_and_expire(self):
        worker = replay.Worker()
        release = threading.Event()
        def simulate(*args,**kwargs):
            release.wait(2)
            return {"trades":[]}
        with patch.object(m,"backtest",side_effect=simulate) as run:
            first = worker.run("backtest",{},True)
            self.assertEqual(first["ticket"],worker.run("backtest",{},True)["ticket"])
            with self.assertRaisesRegex(ValueError,"running"):
                worker.run("backtest",dict(days=2),True)
            release.set()
            self.assertTrue(worker.busy.acquire(timeout=3))
            worker.busy.release()
            self.assertTrue(worker.run("backtest",{},True)["cached"])
            self.assertEqual(run.call_count,1)
            (m.DATA/"backtest-inputs.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"expired"):
                worker.get(first["ticket"])

    def test_research_uses_only_tracked_symbols_and_dated_invalidations(self):
        research = refresh.Research()
        with patch.object(refresh,"releases",return_value={self.symbol:"published"}), \
                patch.object(m,"fundamentals",return_value={"ROE":"4%"}) as ratios, \
                patch.object(refresh.news,"refresh",return_value={}) as news:
            result = research.run("research",[self.symbol,self.symbol,"UNKNOWN"])
            self.assertEqual(result["ratiosReady"],1)
            news.assert_called_once_with([self.symbol],single=False)
            ratios.assert_called_once_with(self.symbol,self.clock.date(),"published")
            self.assertFalse((m.DATA/"fundamentals.json").exists())
