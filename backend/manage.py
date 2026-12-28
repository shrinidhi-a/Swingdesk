"""Offline account management and authenticated, encrypted backup archives."""
import argparse
import datetime as dt
import getpass
import json
import logging
import os
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path

from argon2 import PasswordHasher
from cryptography.fernet import Fernet

from . import market as m
from . import forward, server, shortlist, news

ACCOUNT = m.DATA / "account.json"
KEY = m.DATA / "backup.key"
BACKUPS = Path(os.environ.get("SWING_BACKUP_DIR", m.ROOT / ".backups"))
FILES = ("desk.json", "market.json", "holidays.json", forward.FILE, shortlist.FILE, news.FILE)
HASHER = PasswordHasher()
RETENTION = 30


def atomic(path, contents):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(contents)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def account(username, password, reset=False):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", username):
        raise ValueError("Use 3–64 letters, digits, underscores, dots or dashes for the username.")
    if not 14 <= len(password) <= 256 or not password.strip():
        raise ValueError("Use a password of 14–256 characters.")
    if ACCOUNT.exists() and not reset:
        raise ValueError("Already initialized. Use reset to change the login.")
    if not KEY.exists():
        if reset or any(BACKUPS.glob("*.sdb")):
            raise ValueError("Recover the original backup.key before proceeding.")
        atomic(KEY, Fernet.generate_key())
    Fernet(KEY.read_bytes())
    atomic(ACCOUNT, json.dumps({"username": username, "hash": HASHER.hash(password)}).encode())


def validate(files):
    if not files or set(files) - set(FILES):
        raise ValueError("Invalid backup file list.")
    if "desk.json" in files:
        desk = files["desk.json"]
        if not isinstance(desk, dict) or not server.default_state().keys() <= desk.keys():
            raise ValueError("Invalid journal.")
        for paper in (False, True):
            server.ledger(desk["fills"], paper)
    if "market.json" in files:
        m.overview(files["market.json"])
    if forward.FILE in files:
        forward.validate(files[forward.FILE])
    if shortlist.FILE in files:
        shortlist.validate(files[shortlist.FILE])
    if news.FILE in files:
        news.validate(files[news.FILE])
    if "holidays.json" in files:
        for day in files["holidays.json"]:
            dt.date.fromisoformat(day)


def decode(blob, key):
    document = json.loads(Fernet(key).decrypt(blob))
    if document.get("format") != "swingdesk-1":
        raise ValueError("Unsupported archive format.")
    validate(document["files"])
    return document["files"]


def backup(prefix="manual", clock=None):
    clock = clock or m.now()
    key = KEY.read_bytes()
    # Writers publish whole JSON files by atomic rename. Credentials and keys
    # are deliberately excluded from the archive and from restored data.
    files = {name: json.loads((m.DATA / name).read_bytes())
             for name in FILES if (m.DATA / name).exists()}
    if not files:
        raise ValueError("No data to back up yet.")
    payload = json.dumps({"format": "swingdesk-1", "created": clock.isoformat(), "files": files},
                         allow_nan=False, separators=(",", ":")).encode()
    encrypted = Fernet(key).encrypt(payload)
    decode(encrypted, key)
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = clock.strftime("%Y%m%d-%H%M%S-%f")
    target = BACKUPS / f"{prefix}-{stamp}.sdb"
    atomic(target, encrypted)
    if target.read_bytes() != encrypted:
        target.unlink()
        raise OSError("Backup verification failed.")
    if prefix == "daily":
        for old in sorted(BACKUPS.glob("daily-*.sdb"), reverse=True)[RETENTION:]:
            old.unlink()
    return target


def restore(blob, key):
    files = decode(blob, key)
    if any((m.DATA / name).exists() for name in FILES):
        try:
            safety = backup("before-restore")
        except (ValueError, TypeError, IndexError, KeyError, AttributeError):
            # Preserve damaged bytes for offline recovery without preventing a
            # known-good archive from replacing a corrupt live journal.
            import base64
            raw = {n: base64.b64encode((m.DATA / n).read_bytes()).decode()
                   for n in FILES if (m.DATA / n).exists()}
            BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
            safety = BACKUPS / m.now().strftime("damaged-%Y%m%d-%H%M%S-%f.bin")
            atomic(safety, Fernet(KEY.read_bytes()).encrypt(json.dumps(raw).encode()))
        print("Pre-restore copy:", safety.name)
    # Publish the journal last. An old cache must not survive a restore.
    for name in reversed(FILES):
        path = m.DATA / name
        if name in files:
            atomic(path, json.dumps(files[name], allow_nan=False).encode())
        else:
            path.unlink(missing_ok=True)


def daily(clock):
    if not any((m.DATA / name).exists() for name in FILES):
        return
    cutoff = clock.replace(hour=20, minute=0, second=0, microsecond=0)
    if clock < cutoff:
        cutoff -= dt.timedelta(days=1)
    last = max(BACKUPS.glob("daily-*.sdb"), default=None)
    if last is None or last.name < cutoff.strftime("daily-%Y%m%d-%H%M%S"):
        # Never age out journal backups if the data volume has been lost.
        if last is not None and not (m.DATA / "desk.json").exists():
            if "desk.json" in decode(last.read_bytes(), KEY.read_bytes()):
                raise RuntimeError("Journal missing; retaining previous backups.")
        print("Verified daily backup:", backup("daily", clock).name, flush=True)


def backup_loop():
    while True:
        try:
            daily(m.now())
            latest = max(BACKUPS.glob("daily-*.sdb"), default=None)
            if latest:
                stamp = dt.datetime.strptime(latest.name, "daily-%Y%m%d-%H%M%S-%f.sdb")
                server.status["backupAt"] = stamp.replace(tzinfo=m.IST).isoformat()
            server.status["backupError"] = False
        except Exception:
            server.status["backupError"] = True
            logging.exception("Automatic backup failed; will retry in five minutes")
        time.sleep(300)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "reset", "backup", "list", "restore", "verify", "import-journal"))
    parser.add_argument("archive", nargs="?", help="Archive filename in the backup volume, or - for stdin")
    parser.add_argument("--with-key", action="store_true", help="Read the 44-byte original key before the archive on stdin")
    args = parser.parse_args()
    if args.action in ("init", "reset"):
        username = input("Username: ").strip()
        password = getpass.getpass("Password (14+ characters): ")
        if not secrets.compare_digest(password.encode(), getpass.getpass("Confirm password: ").encode()):
            raise ValueError("Passwords differ.")
        account(username, password, args.action == "reset")
        print("Account saved. Start or restart the app to use these credentials.")
    elif args.action == "backup":
        print(backup().name)
    elif args.action == "list":
        for path in sorted(BACKUPS.glob("*.sdb")):
            print(path.name)
    elif args.action == "import-journal":
        if (m.DATA / "desk.json").exists():
            raise ValueError("An existing journal cannot be overwritten by import.")
        desk = json.load(sys.stdin)
        validate({"desk.json": desk})
        atomic(m.DATA / "desk.json", json.dumps(desk, allow_nan=False).encode())
        print("Imported journal. Backup:", backup().name)
    else:
        if args.with_key and args.archive != "-":
            raise ValueError("--with-key requires stdin (-).")
        key = sys.stdin.buffer.read(44) if args.with_key else KEY.read_bytes()
        if args.archive == "-":
            blob = sys.stdin.buffer.read().strip()
        elif args.archive and re.fullmatch(r"[\w-]+\.sdb", args.archive):
            blob = (BACKUPS / args.archive).read_bytes()
        else:
            raise ValueError("Supply a .sdb filename or - for stdin.")
        if args.action == "restore":
            restore(blob, key)
            print("Restored application data. Login and current backup key unchanged.")
        else:
            print("Verified:", ", ".join(decode(blob, key)))


if __name__ == "__main__":
    main()
