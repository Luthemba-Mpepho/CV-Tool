"""The main database: accounts, CVs and applications, all in one file called cvtool.db.

Employer reviews are kept in a separate file on purpose, so an anonymous review never sits next to
the list of people who have accounts.
"""
import sqlite3
from contextlib import closing
from pathlib import Path

DATABASE = Path(__file__).parent / "cvtool.db"

# 'REFERENCES users ... ON DELETE CASCADE' ties each row to its owner: delete the account and it all goes
TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,              -- scrambled, never the real password
    login_key TEXT NOT NULL              -- changes with the password, which logs out every other device
);
CREATE TABLE IF NOT EXISTS cvs (
    user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    cv TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token TEXT,                          -- ties repeat downloads of one CV to one job
    job_title TEXT NOT NULL,
    company TEXT NOT NULL,
    status TEXT NOT NULL,
    added TEXT NOT NULL,
    applied_on TEXT,
    layout TEXT,
    cv TEXT,                             -- the exact CV made for this job
    UNIQUE (user_id, token)
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    link TEXT UNIQUE NOT NULL,           -- the hard-to-guess part of the invite link
    name TEXT NOT NULL, company TEXT NOT NULL, domain TEXT NOT NULL, about TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS team_reviews (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    person TEXT NOT NULL,                -- a fingerprint of the reviewer's email, to stop double reviews
    rating INTEGER NOT NULL, how TEXT NOT NULL, words TEXT NOT NULL,
    name TEXT,                           -- empty when the reviewer chose not to show it
    month TEXT NOT NULL, shown INTEGER NOT NULL, remove_key TEXT NOT NULL,
    UNIQUE (project_id, person)
);
CREATE TABLE IF NOT EXISTS shares (
    user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    link TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS codes (
    person TEXT PRIMARY KEY, code TEXT NOT NULL, expires INTEGER NOT NULL, tries INTEGER NOT NULL,
    sent INTEGER NOT NULL, last_sent INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS wrong_logins (person TEXT PRIMARY KEY, tries INTEGER NOT NULL, last_try INTEGER NOT NULL);
"""


def run(sql, values=()):
    """Open the database, run one instruction, save, and close it again.

    The ? marks in the SQL keep what people type separate from the instruction itself,
    so nobody can sneak in commands of their own (that attack is called SQL injection).
    """
    with closing(sqlite3.connect(DATABASE)) as connection:
        connection.row_factory = sqlite3.Row  # lets us write job["company"] instead of job[2]
        connection.executescript(TABLES)
        connection.execute("PRAGMA foreign_keys = ON")  # SQLite ignores the REFERENCES rules without this
        rows = connection.execute(sql, values).fetchall()
        connection.commit()
        return rows
