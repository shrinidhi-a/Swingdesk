"""Persistent hosted sign-in history and demo usage for the primary administrator."""
import copy
import datetime as dt
import json
import logging
import os
import re
import secrets
import tempfile
import threading
from pathlib import Path

from . import market as m

FILE = "audit.json"
MAX_SESSIONS = 5000
MAX_ATTEMPTS = 2000
MAX_EVENTS = 400
END_REASONS = {"signed_out", "expired", "replaced", "session_limit", "restart"}
END_LABELS = {
    "signed_out": "Signed out",
    "expired": "Session expired",
    "replaced": "Replaced by a new sign-in",
    "session_limit": "Ended by the session limit",
    "restart": "Ended by a service restart",
}
EVENT_KINDS = {"start", "page", "action", "end"}
ATTEMPT_EVENTS = {"failed", "blocked", "invalid"}
ROLES = {"admin", "member", "guest", "unknown"}
SESSION_KEYS = {"id", "kind", "username", "role", "started", "lastSeen", "expires",
                "ended", "endReason", "ip", "agent", "browser", "os", "requests", "events"}
ATTEMPT_KEYS = {"id", "at", "username", "role", "event", "detail", "ip", "agent", "browser", "os"}
EVENT_KEYS = {"at", "kind", "label"}

_lock = threading.RLock()
_state = None
_path = None


def clear_cache():
    global _state, _path
    with _lock:
        _state = None
        _path = None


def _empty():
    return {"sessions": [], "attempts": []}


def _stamp(clock=None):
    return (clock or m.now()).replace(microsecond=0).isoformat()


def _check_time(value):
    if not isinstance(value, str):
        raise ValueError("Invalid audit timestamp.")
    parsed = dt.datetime.fromisoformat(value)
    if parsed.utcoffset() != dt.timedelta(hours=5, minutes=30):
        raise ValueError("Invalid audit timestamp.")


def _check_text(value, limit, *, empty=True):
    if not isinstance(value, str) or len(value) > limit or (not empty and not value):
        raise ValueError("Invalid audit text.")
    if any(ord(ch) < 32 for ch in value):
        raise ValueError("Invalid audit text.")


def validate(state):
    if not isinstance(state, dict) or set(state) != {"sessions", "attempts"}:
        raise ValueError("Invalid access audit log.")
    sessions, attempts = state["sessions"], state["attempts"]
    if not isinstance(sessions, list) or not isinstance(attempts, list):
        raise ValueError("Invalid access audit log.")
    if len(sessions) > MAX_SESSIONS or len(attempts) > MAX_ATTEMPTS:
        raise ValueError("Access audit log is too large.")
    ids = set()
    for record in sessions:
        if not isinstance(record, dict) or set(record) != SESSION_KEYS:
            raise ValueError("Invalid audit session.")
        _check_text(record["id"], 64, empty=False)
        if record["id"] in ids:
            raise ValueError("Duplicate audit session.")
        ids.add(record["id"])
        if record["kind"] not in ("private", "demo") or record["role"] not in ROLES:
            raise ValueError("Invalid audit session.")
        _check_text(record["username"], 64, empty=False)
        for key in ("started", "lastSeen", "expires"):
            _check_time(record[key])
        if record["ended"] is None:
            if record["endReason"] is not None:
                raise ValueError("Invalid audit end.")
        else:
            _check_time(record["ended"])
            if record["endReason"] not in END_REASONS:
                raise ValueError("Invalid audit end reason.")
        for key, limit in (("ip", 64), ("agent", 400), ("browser", 40), ("os", 40)):
            _check_text(record[key], limit)
        if type(record["requests"]) is not int or record["requests"] < 0:
            raise ValueError("Invalid audit request count.")
        events = record["events"]
        if not isinstance(events, list) or len(events) > MAX_EVENTS:
            raise ValueError("Invalid audit events.")
        for event in events:
            if not isinstance(event, dict) or set(event) != EVENT_KEYS:
                raise ValueError("Invalid audit event.")
            _check_time(event["at"])
            if event["kind"] not in EVENT_KINDS:
                raise ValueError("Invalid audit event.")
            _check_text(event["label"], 200, empty=False)
    for record in attempts:
        if not isinstance(record, dict) or set(record) != ATTEMPT_KEYS:
            raise ValueError("Invalid audit attempt.")
        _check_text(record["id"], 64, empty=False)
        if record["id"] in ids:
            raise ValueError("Duplicate audit record.")
        ids.add(record["id"])
        _check_time(record["at"])
        _check_text(record["username"], 64)
        if record["role"] not in ROLES or record["event"] not in ATTEMPT_EVENTS:
            raise ValueError("Invalid audit attempt.")
        _check_text(record["detail"], 200, empty=False)
        for key, limit in (("ip", 64), ("agent", 400), ("browser", 40), ("os", 40)):
            _check_text(record[key], limit)


def _load():
    global _state, _path
    path = m.DATA / FILE
    if _state is not None and _path == path:
        return _state
    try:
        state = json.loads(path.read_bytes())
        validate(state)
    except FileNotFoundError:
        state = _empty()
    except Exception:
        logging.exception("Invalid access audit log; starting a new log")
        state = _empty()
    _state, _path = state, path
    return _state


def _save(state):
    global _state, _path
    path = m.DATA / FILE
    payload = json.dumps(state, allow_nan=False, separators=(",", ":")).encode()
    with tempfile.NamedTemporaryFile(dir=m.DATA, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    _state, _path = state, path


def _find(state, sid):
    return next((record for record in reversed(state["sessions"]) if record["id"] == sid), None)


def _clean(value, limit):
    return " ".join(str(value).split())[:limit]


def parse_agent(agent):
    text = (agent or "")[:400]
    browser = "Unknown"
    for token, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Chrome/", "Chrome"),
                        ("Firefox/", "Firefox"), ("Safari/", "Safari")):
        if token in text:
            match = re.search(re.escape(token)+r"([\d.]+)", text)
            browser = name + (" " + match[1].split(".")[0] if match else "")
            break
    if "iPhone" in text or "iPad" in text:
        system = "iOS"
    elif "Android" in text:
        system = "Android"
    elif "Windows" in text:
        system = "Windows"
    elif "Mac OS X" in text or "Macintosh" in text:
        system = "macOS"
    elif "CrOS" in text:
        system = "ChromeOS"
    elif "Linux" in text:
        system = "Linux"
    else:
        system = "Unknown"
    return browser[:40], system[:40]


def start_session(kind, username, role, ip, agent, ttl):
    clock = m.now()
    started = _stamp(clock)
    expires = _stamp(clock + dt.timedelta(seconds=ttl))
    sid = secrets.token_hex(5)
    browser, system = parse_agent(agent)
    record = {
        "id": sid, "kind": kind, "username": _clean(username, 64), "role": role,
        "started": started, "lastSeen": started, "expires": expires,
        "ended": None, "endReason": None, "ip": _clean(ip, 64), "agent": _clean(agent, 400),
        "browser": browser, "os": system, "requests": 1,
        "events": [{"at": started, "kind": "start", "label": "Started demo visit" if kind == "demo" else "Signed in"}],
    }
    with _lock:
        state = _load()
        state["sessions"].append(record)
        if len(state["sessions"]) > MAX_SESSIONS:
            state["sessions"] = state["sessions"][-MAX_SESSIONS:]
        _save(state)
    return sid, started, expires


def touch(sid, persist=False):
    with _lock:
        state = _load()
        record = _find(state, sid)
        if record and record["ended"] is None:
            record["lastSeen"] = _stamp()
            record["requests"] += 1
            if persist:
                _save(state)


def add_event(sid, kind, label):
    if kind not in ("page", "action"):
        raise ValueError("Invalid activity event.")
    with _lock:
        state = _load()
        record = _find(state, sid)
        if record and record["ended"] is None:
            clock = _stamp()
            record["lastSeen"] = clock
            record["events"].append({"at": clock, "kind": kind, "label": _clean(label, 200)})
            if len(record["events"]) > MAX_EVENTS:
                record["events"] = record["events"][-MAX_EVENTS:]
            _save(state)


def end_session(sid, reason, at=None):
    if reason not in END_REASONS:
        raise ValueError("Invalid session end reason.")
    with _lock:
        state = _load()
        record = _find(state, sid)
        if record and record["ended"] is None:
            ended = at or _stamp()
            _check_time(ended)
            record["ended"] = ended
            record["endReason"] = reason
            record["events"].append({"at": ended, "kind": "end", "label": END_LABELS[reason]})
            if len(record["events"]) > MAX_EVENTS:
                record["events"] = record["events"][-MAX_EVENTS:]
            _save(state)


def record_attempt(username, role, event, detail, ip, agent):
    if role not in ROLES or event not in ATTEMPT_EVENTS:
        raise ValueError("Invalid sign-in attempt.")
    browser, system = parse_agent(agent)
    record = {
        "id": secrets.token_hex(5), "at": _stamp(), "username": _clean(username, 64), "role": role,
        "event": event, "detail": _clean(detail, 200), "ip": _clean(ip, 64), "agent": _clean(agent, 400),
        "browser": browser, "os": system,
    }
    with _lock:
        state = _load()
        state["attempts"].append(record)
        if len(state["attempts"]) > MAX_ATTEMPTS:
            state["attempts"] = state["attempts"][-MAX_ATTEMPTS:]
        _save(state)


def boot():
    """Close sessions that were active when the previous process stopped."""
    with _lock:
        state = _load()
        changed = False
        clock = _stamp()
        for record in state["sessions"]:
            if record["ended"] is None:
                record["ended"] = clock
                record["endReason"] = "restart"
                record["events"].append({"at": clock, "kind": "end", "label": END_LABELS["restart"]})
                if len(record["events"]) > MAX_EVENTS:
                    record["events"] = record["events"][-MAX_EVENTS:]
                changed = True
        if changed:
            _save(state)


def report():
    clock = m.now()
    now = _stamp(clock)
    today = clock.date().isoformat()
    with _lock:
        state = copy.deepcopy(_load())
    sessions = list(reversed(state["sessions"]))
    attempts = list(reversed(state["attempts"]))
    private = [s for s in sessions if s["kind"] == "private"]
    demos = [s for s in sessions if s["kind"] == "demo"]
    completed = [s for s in demos if s["ended"]]
    def seconds(start, end):
        return max(0, int((dt.datetime.fromisoformat(end)-dt.datetime.fromisoformat(start)).total_seconds()))
    average = round(sum(seconds(s["started"], s["ended"]) for s in completed)/len(completed)) if completed else None
    stats = {
        "activePrivate": sum(s["ended"] is None for s in private),
        "activeDemo": sum(s["ended"] is None for s in demos),
        "privateToday": sum(s["started"][:10] == today for s in private),
        "demoToday": sum(s["started"][:10] == today for s in demos),
        "attemptsToday": sum(a["at"][:10] == today for a in attempts),
        "privateTotal": len(private),
        "demoTotal": len(demos),
        "demoAverageSeconds": average,
    }
    return {"now": now, "stats": stats, "sessions": sessions, "attempts": attempts,
            "limits": {"sessions": MAX_SESSIONS, "attempts": MAX_ATTEMPTS, "events": MAX_EVENTS}}
