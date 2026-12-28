"""Disposable hosted workspaces seeded only from examples and public prices."""
import datetime as dt
import json
import shutil
import tempfile
from pathlib import Path

from . import forward, market as m, news, refresh, server

WATCH = ("ITC", "INFY", "RELIANCE", "HDFCBANK", "TCS", "SBIN", "LT", "SUNPHARMA")


def examples(info):
    desk = dict(server.default_state(), capital=250000, watch=[s for s in WATCH if s in m.UNIVERSE])
    today = m.now().date()
    quotes = info.get("quotes", {})
    for i, symbol in enumerate(desk["watch"][:6]):
        rows = quotes.get(symbol) or []
        price = rows[-1][4] if rows else 500
        buy = round(price * (.96 if i % 2 == 0 else 1.02), 2)
        qty = max(1, int(15000 / buy))
        def date(offset):
            if len(rows) >= offset and rows[-offset][0] <= today.isoformat():
                return rows[-offset][0]
            return (today-dt.timedelta(days=offset)).isoformat()
        trade = dict(symbol=symbol, paper=i >= 3, qty=qty, fees=15)
        server.update(desk, "fill", dict(trade, side="Buy", day=date(10-i), price=buy,
                                        stop=buy*.96, target=buy*1.08, note="Sample breakout entry"))
        if i in (2, 5):
            server.update(desk, "fill", dict(trade, side="Sell", day=date(2), price=price,
                                            note="Sample exit"))
    return desk


class Demo:
    def __init__(self):
        self.root = m.DATA/"demo-sessions"
        self.root.mkdir(mode=0o700, exist_ok=True)
        # A process restart invalidates all cookies, including interrupted visits.
        for path in self.root.glob("visit-*"):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
        self.public = server.Workspace(self.root, demo=self.root)
        self.slot = None

    def refresh(self):
        """Populate a public news cache independently of private company searches."""
        clock = m.now()
        slot = (clock.date(), refresh.latest_slot(clock, news.SLOTS))
        if slot != self.slot:
            with m.using(self.public):
                if self.public.research.start("news", WATCH, True):
                    self.slot = slot

    def visit(self):
        # In-flight requests and background jobs hold a reference until they finish.
        temp = tempfile.TemporaryDirectory(dir=self.root, prefix="visit-")
        visit = server.Workspace(Path(temp.name), demo=self.root, cache=self.public)
        visit.temp = temp
        try:
            with m.using(visit):
                view = server.market_view()
                server.journal().write_text(json.dumps(examples(view.info)))
                feed = self.root/news.FILE
                if feed.is_file():
                    shutil.copyfile(feed, visit.directory/news.FILE)
                forward.change(dict(action="start", rev=0, strategy="baseline", universe="Nifty 50",
                                    capital=100000, allocation=20, slots=5, risk=.5, days=7,
                                    slippage=5, brokerage=0), view)
                server.daily_list(publish=True)
                visit.observed = view.version[3]
                task, slot = refresh.research_slot(m.now())
                visit.slots[task] = slot
            return visit
        except BaseException:
            temp.cleanup()
            raise
