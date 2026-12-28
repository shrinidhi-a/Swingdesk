"""Single-worker replays. Only completed runs for the current inputs can be reused."""
import json
import threading
import uuid
from collections import OrderedDict

from . import conditions, market as m, news, portfolio, scoring


def inputs():
    versions = []
    for path in (m.market_file(), m.personal()/"fundamentals.json", m.personal()/"backtest-inputs.json"):
        try:
            stat = path.stat()
            versions.append((stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
        except FileNotFoundError:
            versions.append(None)
    return (portfolio.VERSION, conditions.VERSION, scoring.VERSION, *versions)


class Worker:
    def __init__(self):
        self.busy = threading.Lock()
        self.lock = threading.Lock()
        self.jobs = OrderedDict()
        self.prepared = {}
        self.version = None

    def get(self, ticket):
        with self.lock:
            job = self.jobs.get(ticket)
            if not job or job["scope"] != m.personal() or job["version"] != inputs():
                raise ValueError("Market data changed or run expired. Run the test again.")
            return job["response"].copy()

    def run(self, kind, params, background):
        version = inputs()
        # Freeze evidence for this run. A news update changes comparison reuse
        # without invalidating price signals, trading books or an in-flight run.
        observations = news.read()["items"] if kind == "compare" else None
        key = (kind, json.dumps(params, sort_keys=True, allow_nan=False),
               news.fingerprint(observations) if observations is not None else None)
        with self.lock:
            for ticket, job in list(self.jobs.items()):
                if job["scope"] == m.personal() and job["version"] == version and job["key"] == key:
                    if "result" in job["response"]:
                        self.jobs.move_to_end(ticket)
                        return dict(job["response"], cached=True) if background else job["response"]["result"]
                    if background and "error" not in job["response"]:
                        return job["response"].copy()
            if not self.busy.acquire(blocking=False):
                raise ValueError("A backtest is running. Try again shortly.")
            if version != self.version:
                self.prepared.clear()
                self.jobs.clear()
                self.version = version
            while len(self.jobs) >= 4:
                self.jobs.popitem(last=False)
            ticket = uuid.uuid4().hex
            response = dict(ticket=ticket, label="Preparing data", progress=1)
            self.jobs[ticket] = dict(scope=m.personal(), version=version, key=key, response=response)

        def progress(label, value):
            with self.lock:
                response.update(label=label, progress=value)

        def work():
            try:
                info = m.snapshot()
                if not info:
                    raise ValueError("Run a closing scan first.")
                if kind == "compare":
                    result = portfolio.compare(info, params, prepared=self.prepared, progress=progress,
                                               observations=observations)
                else:
                    progress("Testing setup rules", 10)
                    result = m.backtest(info, **params, progress=progress)
                if inputs() != version:
                    raise ValueError("Market data changed. Run the test again.")
                with self.lock:
                    response.update(result=result, label="Complete", progress=100)
                return result
            except Exception as exc:
                message = str(exc) if isinstance(exc, ValueError) else "Backtest failed. Check the market data."
                with self.lock:
                    response.update(error=message)
                if not background:
                    raise
            finally:
                self.busy.release()

        if not background:
            return work()
        m.spawn(work)
        return self.get(ticket)


worker = Worker()
