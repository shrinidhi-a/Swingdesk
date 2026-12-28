import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import market as m, news, refresh, server


def rss(title="Infosys wins contract", date="28-Dec-2026 16:30:00", link="https://news.google.com/articles/test"):
    return (f"<rss><channel><item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate>"
            "<description>Infosys Limited wins contract</description></item></channel></rss>").encode()


class NewsTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(m, "DATA", root))
        self.clock = dt.datetime(2026, 12, 28, 17, tzinfo=m.IST)
        self.now = self.enterContext(patch.object(m, "now", return_value=self.clock))
        self.feed = self.enterContext(patch.object(news, "fetch_feed", return_value=rss()))

    def test_archive_dedup_restart_stale_and_outage(self):
        news.refresh(["INFY"], single=True)
        news.refresh(["INFY"], single=True)
        news._read.cache_clear()
        row, = news.recent("INFY")
        self.assertEqual(row["seen"], self.clock.isoformat())
        self.assertEqual(row["symbols"], ["INFY"])
        news.validate(news.read())
        for raw, status in [(b"<rss><channel/></rss>", "Empty"), (rss(date="01-Jan-2024 16:00:00"), "Stale"),
                            (b"<broken>", "Unavailable")]:
            self.feed.return_value = raw
            news.refresh(["INFY"], single=True)
            self.assertEqual(news.read()["health"]["Stock:INFY"]["status"], status)
            self.assertEqual(server.read_api("/api/news", "INFY")["items"][0]["id"], row["id"])
        self.now.return_value += dt.timedelta(days=8)
        self.assertEqual(news.recent(), [])

    def test_matching_timestamp_and_bad_links(self):
        for link in ["http://news.google.com", "https://evilnews.google.com/x", "javascript:alert(1)"]:
            self.assertFalse(news.parse("Companies", rss(link=link), self.clock)[0])
        self.assertFalse(news.parse("Companies", rss("InfosysXYZ today"), self.clock)[0][0]["symbols"])
        self.assertEqual(news.timestamp("Mon, 28 Dec 2026 11:00:00 GMT").hour, 16)
        self.assertEqual(news.timestamp("24 Dec, 2026 +0530").day, 24)
        raw = rss("Infosys Limited", link="https://nsearchives.nseindia.in/test.pdf")
        row, = news.parse("NSE", raw, self.clock)[0]
        self.assertEqual(row["symbols"], ["INFY"])
        self.assertEqual(len(list(news.unique([row, dict(row, url="other")]))), 1)
        with self.assertRaises(ValueError):
            news.parse("NSE", rss(date="28-Dec-2026 18:00:00"), self.clock)

    def test_slots(self):
        with patch.object(m, "trading_day", return_value=True):
            for slot in news.SLOTS:
                h, minute = divmod(slot, 60)
                self.assertEqual(refresh.research_slot(self.clock.replace(hour=h, minute=minute))[1],
                                 f"2026-12-28:{slot}")

    def test_exchange_and_listed_company_have_distinct_keys(self):
        self.feed.return_value = rss("Infosys Ltd (500209)", link="https://www.bseindia.com/report.pdf")
        name, rows, status = news.collect("BSE")
        self.assertEqual((name, status, rows[0]["symbols"]), ("BSE", "Ready", ["INFY"]))
        self.assertFalse(news.collect("Stock:BSE")[1])

    def test_preferences_and_marks_survive_refresh(self):
        news.refresh(["INFY"], single=True)
        row, = news.recent()
        server.write_api("/api/news", {"read": [row["id"]]})
        news.configure(dict(disabled=["Companies"], cadence="Manual only"))
        self.assertFalse(news.scheduled(self.clock))
        self.feed.reset_mock()
        news.refresh(["INFY"], single=True)
        self.feed.assert_not_called()
        self.assertEqual(server.read_api("/api/news")["read"], [row["id"]])
        with self.assertRaises(ValueError):
            news.configure(dict(disabled=["unknown"], cadence="Manual only"))

    def test_meeting_revisions_ex_dates_and_stale_retention(self):
        row = dict(bm_symbol="INFY", bm_date="29-Dec-2026", bm_purpose="Financial Results")
        changed = dict(row, oriiginalMeetingDate=row["bm_date"], proposedMeetingDate="30-Dec-2026")
        meetings = [row, changed, dict(changed, bm_purpose="Board Meeting")]
        action = dict(symbol="ITC", exDate="31-Dec-2026", subject="Stock split")
        with patch.object(m, "fetch", side_effect=lambda u: json.dumps(meetings if "board" in u else [action])):
            news.refresh([])
        with patch.object(m, "fetch", side_effect=OSError):
            news.refresh([])
        c = news.upcoming(self.clock)
        self.assertEqual([(x["kind"], x["day"]) for x in c["events"]],
                         [("Results", "2026-12-30"), ("Ex-date", "2026-12-31")])
        self.assertEqual(set(c["problems"]), news.CALENDAR.keys())
        with patch.object(m, "fetch", return_value="[]"):
            news.refresh([])
        self.assertFalse(news.upcoming(self.clock)["events"])

    def test_event_horizon_counts_sessions(self):
        with patch.object(m, "trading_day", side_effect=lambda d:d.weekday()<5 and d.day!=1):
            self.assertEqual(news.horizon("2026-12-28", 5), "2027-01-04")

    def test_independent_labels_and_score(self):
        def story(title, feed="NSE", days=0, symbols=("INFY",)):
            return news.assess(dict(id=title, title=title, symbols=symbols, feed=feed,
                                    published=(self.clock-dt.timedelta(days=days)).isoformat()), self.clock)
        gain = story("Infosys wins contract")
        self.assertEqual(gain["points"], 40)
        self.assertEqual(story("Infosys wins contract", "Companies")["points"], 20)
        self.assertEqual(story("Infosys wins contract", days=4)["points"], 14)
        for text in ("Infosys denies fraud", "Profit may rise", "No penalty imposed", "Loss of share certificate",
                     "Profit rises but revenue falls", "Trading window closure under insider trading regulations"):
            self.assertIsNone(news.score([story(text)])["value"])
        self.assertEqual(story("Infosys profit rises", symbols=("INFY", "TCS"))["points"], 0)
        loss = story("Auditor resigns")
        self.assertEqual(loss["category"], "Audit")
        result = news.score([gain, story("Infosys secures contract", "Business Standard"), loss])
        self.assertEqual(story("Vendor wins contract from Infosys", "Companies")["points"], 0)
        self.assertTrue(result["conflict"])
        self.assertEqual(result["value"], 0)
        self.assertEqual(len(result["evidence"]), 2)
        self.assertEqual(news.score([loss, story("Credit rating downgraded"), story("Profit falls")])["value"], -100)
        self.assertEqual(news.score([gain, story("Profit rises"), story("Reduces debt")])["value"], 100)
