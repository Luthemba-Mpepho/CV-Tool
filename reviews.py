"""Employer reviews. Every review comes from someone who confirmed a work email at that company.

How an anonymous review stays anonymous, even from us:
- The table of reviews has no email address or fingerprint in it.
- The table of people who have reviewed says WHO has reviewed a company, but not WHICH review is theirs.
- Neither table keeps the order things were added in, and a review only shows its month. Otherwise you
  could line the two tables up and work it out.
"""
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import date
from pathlib import Path

from cv_import import EMAIL, PHONE
from work_email import TRIES, expiry, fingerprint, new_code

DATABASE = Path(__file__).parent / "reviews.db"
RATINGS = {"overall": "Overall", "management": "Management", "colleagues": "Colleagues", "pay": "Pay and benefits"}

# WITHOUT ROWID stops SQLite from numbering the rows in the order they arrive
TABLES = """
CREATE TABLE IF NOT EXISTS companies (domain TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY, domain TEXT NOT NULL, month TEXT NOT NULL,
    overall INTEGER NOT NULL, management INTEGER NOT NULL, colleagues INTEGER NOT NULL, pay INTEGER NOT NULL,
    good TEXT NOT NULL, better TEXT NOT NULL,
    name TEXT, job_title TEXT,           -- empty when the review is anonymous
    remove_key TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reviewers (person TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS codes (
    person TEXT PRIMARY KEY, code TEXT NOT NULL, expires INTEGER NOT NULL, tries INTEGER NOT NULL,
    sent INTEGER NOT NULL, last_sent INTEGER NOT NULL
);
"""

# Signs that a review names a person. It won't catch everything, so the form asks people not to as well.
TITLES = r"(?i:manager|boss|supervisor|colleague|director|ceo|owner|team leader|mr|mrs|ms|miss|dr|prof)"
NAMES_SOMEONE = re.compile(rf"\b{TITLES}\.?,? (?!I\b|The\b|And\b|But\b|Was\b|Is\b)[A-Z][a-z]+")


class ReviewProblem(Exception):
    """Something the person should be told about, in plain words."""


def open_database():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.executescript(TABLES)
    return closing(connection)


# ---------- Confirming a work email ----------

def start_check(person):
    """Make a code for this person. Limits how often, so nobody can flood someone's inbox."""
    now, code = int(time.time()), new_code()
    with open_database() as db:
        db.execute("DELETE FROM codes WHERE last_sent < ?", (now - 3600,))
        old = db.execute("SELECT * FROM codes WHERE person = ?", (person,)).fetchone()
        if old and now - old["last_sent"] < 60:
            raise ReviewProblem("We just sent a code. Please wait a minute before asking for another one.")
        if old and old["sent"] >= 5:
            raise ReviewProblem("That's too many codes for one address. Please try again in an hour.")
        db.execute("INSERT OR REPLACE INTO codes VALUES (?, ?, ?, 0, ?, ?)",
                   (person, fingerprint(person + code), expiry(), (old["sent"] if old else 0) + 1, now))
        db.commit()
    return code


def check_code(person, code):
    """True if the code is right. Five wrong tries and the code stops working."""
    with open_database() as db:
        row = db.execute("SELECT * FROM codes WHERE person = ?", (person,)).fetchone()
        if not row or row["expires"] < time.time() or row["tries"] >= TRIES:
            raise ReviewProblem("That code doesn't work any more. Please ask for a new one.")
        right = secrets.compare_digest(row["code"], fingerprint(person + re.sub(r"\D", "", code)))
        # A used code is switched off, but we remember it was sent so the limits above still count
        db.execute("UPDATE codes SET tries = ? WHERE person = ?", (TRIES if right else row["tries"] + 1, person))
        db.commit()
    return right


# ---------- Writing and removing a review ----------

def has_reviewed(person):
    with open_database() as db:
        return db.execute("SELECT 1 FROM reviewers WHERE person = ?", (person,)).fetchone() is not None


def check_words(*texts):
    for text in texts:
        if NAMES_SOMEONE.search(text):
            raise ReviewProblem("It looks like you named someone. Please write about the job or the role instead, "
                                "such as \"my manager\", without the name.")
        phones = [p for p in PHONE.findall(text) if len(re.sub(r"\D", "", p)) >= 9]  # not '2020 - 2024'
        if EMAIL.search(text) or phones:
            raise ReviewProblem("Please take out any email addresses and phone numbers.")


def publish(person, domain, company, scores, good, better, name, job_title):
    """Save the review. Returns the private key that lets its writer remove it later."""
    if not all(1 <= scores.get(key, 0) <= 5 for key in RATINGS):
        raise ReviewProblem("Please choose a score from 1 to 5 for each one.")
    if len(good) + len(better) < 30:
        raise ReviewProblem("Please write a little more, so your review helps someone.")
    check_words(good, better)
    key = secrets.token_urlsafe(12)
    with open_database() as db:
        try:
            db.execute("INSERT INTO reviewers VALUES (?)", (person,))
        except sqlite3.IntegrityError:
            raise ReviewProblem("You've already reviewed this company.")
        db.execute("INSERT OR IGNORE INTO companies VALUES (?, ?)", (domain, company))
        db.execute("INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (secrets.token_hex(16), domain, f"{date.today():%Y-%m}", *(scores[k] for k in RATINGS),
                    good, better, name or None, job_title or None, hashlib.sha256(key.encode()).hexdigest()))
        db.commit()
    return key


def remove_review(key):
    """Delete the review this key belongs to. True if there was one."""
    with open_database() as db:
        gone = db.execute("DELETE FROM reviews WHERE remove_key = ?",
                          (hashlib.sha256(key.strip().encode()).hexdigest(),)).rowcount
        db.execute("DELETE FROM companies WHERE domain NOT IN (SELECT domain FROM reviews)")
        db.commit()
    return gone > 0


# ---------- Reading reviews ----------

AVERAGES = ", ".join(f"ROUND(AVG({key}), 1) AS {key}" for key in RATINGS)


def companies(search=""):
    """Companies with their average scores, by name."""
    like = "%" + re.sub(r"([%_\\])", r"\\\1", search) + "%"
    with open_database() as db:
        return db.execute(f"""SELECT companies.*, COUNT(*) AS total, {AVERAGES} FROM companies JOIN reviews USING (domain)
                              WHERE companies.name LIKE ? ESCAPE '\\' OR domain LIKE ? ESCAPE '\\'
                              GROUP BY domain ORDER BY companies.name COLLATE NOCASE""", (like, like)).fetchall()


def company_name(domain):
    with open_database() as db:
        row = db.execute("SELECT name FROM companies WHERE domain = ?", (domain,)).fetchone()
    return row["name"] if row else None


def company(domain):
    """One company with its averages and reviews, or None."""
    with open_database() as db:
        top = db.execute(f"""SELECT companies.*, COUNT(*) AS total, {AVERAGES} FROM companies JOIN reviews USING (domain)
                             WHERE domain = ? GROUP BY domain""", (domain,)).fetchone()
        rows = db.execute("SELECT * FROM reviews WHERE domain = ? ORDER BY month DESC, id", (domain,)).fetchall()
    if not top:
        return None
    return top, [dict(row, month=f"{date.fromisoformat(row['month'] + '-01'):%B %Y}") for row in rows]
