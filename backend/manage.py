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

from . import audit, forward, market as m, news, server, shortlist

ACCOUNT = m.DATA / "account.json"
KEY = m.DATA / "backup.key"
BACKUPS = Path(os.environ.get("SWING_BACKUP_DIR", m.ROOT / ".backups"))
FILES = ("desk.json", "market.json", "holidays.json", forward.FILE, shortlist.FILE, news.FILE, audit.FILE)
PERSONAL = ("desk.json", forward.FILE, shortlist.FILE, news.FILE, "fundamentals.json", "backtest-inputs.json", "market.json")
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


def check_name(username):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", username):
        raise ValueError("Use 3–64 letters, digits, underscores, dots or dashes for the username.")


def account(username, password, reset=False, member=False):
    check_name(username)
    if not 14 <= len(password) <= 256 or not password.strip():
        raise ValueError("Use a password of 14–256 characters.")
    if member and not ACCOUNT.exists():
        raise ValueError("Initialize the owner first.")
    if ACCOUNT.exists() and not reset and not member:
        raise ValueError("Already initialized. Use reset to change the login.")
    config = json.loads(ACCOUNT.read_bytes()) if ACCOUNT.exists() else {}
    users = config.get("members", {})
    reserved = {name.lower() for name in users}
    if config.get("demo"):
        reserved.add("demo")
    if member:
        reserved.add(config["username"].lower())
        if reset and username not in users:
            raise ValueError("Unknown member.")
        if not reset and (username.lower() in reserved or (m.DATA/"members"/username).exists()):
            raise ValueError("Username or workspace already exists.")
    elif username.lower() in reserved:
        raise ValueError("Username already in use.")
    if not KEY.exists():
        if member or reset or any(BACKUPS.glob("*.sdb")):
            raise ValueError("Recover the original backup.key before proceeding.")
        atomic(KEY, Fernet.generate_key())
    Fernet(KEY.read_bytes())
    if member:
        config.setdefault("members", {})[username] = HASHER.hash(password)
        directory = m.DATA/"members"/username
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not reset:
            atomic(directory/"desk.json", json.dumps(server.default_state()).encode())
    else:
        config.update(username=username, hash=HASHER.hash(password))
    atomic(ACCOUNT, json.dumps(config).encode())


def enable_demo(enabled):
    config = json.loads(ACCOUNT.read_bytes())
    if enabled and any(name.lower() == "demo" for name in [config["username"], *config.get("members", {})]):
        raise ValueError("The demo username is already in use.")
    atomic(ACCOUNT, json.dumps(dict(config, demo=enabled)).encode())


def member_paths():
    root = m.DATA/"members"
    if root.exists():
        for path in root.iterdir():
            if path.is_dir() and not path.is_symlink():
                check_name(path.name)
                yield path


def data_files():
    for name in FILES:
        yield name, m.DATA/name
    for directory in member_paths():
        for name in PERSONAL:
            yield f"members/{directory.name}/{name}", directory/name


def validate(files, member=False):
    if not isinstance(files, dict) or not files:
        raise ValueError("Invalid backup file list.")
    groups = {}
    for name in files.keys() - set(PERSONAL if member else FILES):
        parts = name.split("/")
        if member or len(parts) != 3 or parts[0] != "members" or parts[2] not in PERSONAL:
            raise ValueError("Invalid backup file list.")
        check_name(parts[1])
        groups.setdefault(parts[1], {})[parts[2]] = files[name]
    for group in groups.values():
        validate(group, member=True)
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
    if audit.FILE in files:
        audit.validate(files[audit.FILE])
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
    files = {name: json.loads(path.read_bytes()) for name, path in data_files() if path.exists()}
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
    paths = dict(data_files())
    if any(path.exists() for path in paths.values()):
        try:
            safety = backup("before-restore")
        except (ValueError, TypeError, IndexError, KeyError, AttributeError):
            # Preserve damaged bytes for offline recovery without preventing a
            # known-good archive from replacing a corrupt live journal.
            import base64
            raw = {n: base64.b64encode(path.read_bytes()).decode()
                   for n, path in paths.items() if path.exists()}
            BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
            safety = BACKUPS / m.now().strftime("damaged-%Y%m%d-%H%M%S-%f.bin")
            atomic(safety, Fernet(KEY.read_bytes()).encrypt(json.dumps(raw).encode()))
        print("Pre-restore copy:", safety.name)
    # Publish the journal last. An old cache must not survive a restore.
    # Archives predating multi-user support must never erase other accounts.
    for name in files:
        if name.startswith("members/"):
            directory = (m.DATA/name).parent
            if directory.is_symlink():
                raise ValueError("Invalid member directory.")
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    members = {name.split("/")[1] for name in files if name.startswith("members/")}
    for name, path in reversed(list(data_files())):
        if name.startswith("members/") and path.parent.name not in members:
            continue
        if name in files:
            atomic(path, json.dumps(files[name], allow_nan=False).encode())
        else:
            path.unlink(missing_ok=True)
    audit.clear_cache()


def daily(clock):
    if not any(path.exists() for _, path in data_files()):
        return
    cutoff = clock.replace(hour=20, minute=0, second=0, microsecond=0)
    if clock < cutoff:
        cutoff -= dt.timedelta(days=1)
    last = max(BACKUPS.glob("daily-*.sdb"), default=None)
    if last is None or last.name < cutoff.strftime("daily-%Y%m%d-%H%M%S"):
        # Never age out journal backups if the data volume has been lost.
        if last is not None:
            previous = decode(last.read_bytes(), KEY.read_bytes())
            if any(name.endswith("desk.json") and not (m.DATA/name).exists() for name in previous):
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
    parser.add_argument("action", choices=("init", "reset", "add-user", "reset-user", "enable-demo",
                                          "disable-demo", "backup", "list", "restore", "verify", "import-journal"))
    parser.add_argument("archive", nargs="?", help="Archive filename in the backup volume, or - for stdin")
    parser.add_argument("--with-key", action="store_true", help="Read the 44-byte original key before the archive on stdin")
    args = parser.parse_args()
    if args.action in ("enable-demo", "disable-demo"):
        enable_demo(args.action == "enable-demo")
        print("Demo setting saved. Restart the app to apply.")
    elif args.action in ("init", "reset", "add-user", "reset-user"):
        username = input("Username: ").strip()
        password = getpass.getpass("Password (14+ characters): ")
        if not secrets.compare_digest(password.encode(), getpass.getpass("Confirm password: ").encode()):
            raise ValueError("Passwords differ.")
        account(username, password, args.action.startswith("reset"), args.action.endswith("-user"))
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
