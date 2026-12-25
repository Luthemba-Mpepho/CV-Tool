"""Where the site keeps its data, and how it opens a database there safely.

On your laptop that's the project folder. On Azure it's /home/data, because everything else there is
wiped whenever we update the site.
"""
import os
import sqlite3
import time
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

ON_AZURE = bool(os.environ.get("WEBSITE_HOSTNAME"))  # Azure sets this by itself
DATA = Path("/home/data") if ON_AZURE else Path(__file__).parent
DATA.mkdir(parents=True, exist_ok=True)

BACKUP_DAYS = 7
last_backup = None
ready = set()  # databases whose tables we've already made since the app started


def connect(path):
    """Open a database file. Azure's shared disk doesn't support SQLite's normal way of locking a file
    while it's being changed, so there we use its other way: a small marker next to the file."""
    if not ON_AZURE:
        return sqlite3.connect(path, timeout=15)
    marker = Path(f"{path}.lock")
    try:
        if time.time() - marker.stat().st_mtime > 60:  # left behind by a crash: our changes take less than a second
            marker.rmdir()
    except OSError:
        pass  # no marker, which is normal
    return sqlite3.connect(f"file:{path}?vfs=unix-dotfile", uri=True, timeout=15)


def open_database(path, tables):
    """Open a database, and make its tables the first time."""
    connection = connect(path)
    connection.row_factory = sqlite3.Row  # lets us write job["company"] instead of job[2]
    if str(path) not in ready:
        connection.executescript(tables)
        ready.add(str(path))
    connection.execute("PRAGMA foreign_keys = ON")  # SQLite ignores the REFERENCES rules without this
    return closing(connection)


def back_up(path):
    """Copy a database the first time the site is used each day, and delete copies older than a week.

    Employer reviews are left out on purpose. Comparing one day's copy with the next would show which
    person and which review were added together, and that would break the promise of staying anonymous.
    """
    global last_backup
    today = date.today()
    if last_backup == today:
        return
    last_backup = today
    folder = DATA / "backups"
    folder.mkdir(exist_ok=True)
    copy = folder / f"{path.stem}-{today}.db"
    if path.exists() and not copy.exists():
        with closing(connect(path)) as source, closing(connect(copy)) as target:
            source.backup(target)
    for old in folder.glob(f"{path.stem}-*.db"):
        if old.name < f"{path.stem}-{today - timedelta(days=BACKUP_DAYS)}.db":
            old.unlink()
