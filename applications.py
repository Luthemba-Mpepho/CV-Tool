"""Remembers the jobs you made a CV for, and what happened with each one.

They live in a small database: one file called applications.db, next to app.py.
A database is better than a plain file here because we add, change and count lots of small records.
"""
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

DATABASE = Path(__file__).parent / "applications.db"

# What is stored -> what the person sees
STATUSES = {"saved": "Not applied yet", "applied": "Applied", "hired": "Hired", "rejected": "Rejected"}


def run(sql, values=()):
    """Open the database, run one instruction, save, and close it again.

    The ? marks in the SQL keep what people type separate from the instruction itself,
    so nobody can sneak in commands of their own (that attack is called SQL injection).
    """
    with closing(sqlite3.connect(DATABASE)) as connection:
        connection.row_factory = sqlite3.Row  # lets us write job["company"] instead of job[2]
        connection.execute("""CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY,
            token TEXT UNIQUE,              -- ties repeat downloads of one CV to one job
            job_title TEXT NOT NULL,
            company TEXT NOT NULL,
            status TEXT NOT NULL,
            added TEXT NOT NULL,
            applied_on TEXT,
            layout TEXT,
            cv TEXT                         -- the exact CV made for this job
        )""")
        rows = connection.execute(sql, values).fetchall()
        connection.commit()
        return rows


def remember_cv(token, job_title, company, layout, cv):
    """Runs on every download. The first one adds the job, later ones update its CV but keep its status."""
    run("""INSERT INTO applications (token, job_title, company, status, added, layout, cv)
           VALUES (?, ?, ?, 'saved', ?, ?, ?)
           ON CONFLICT (token) DO UPDATE SET job_title = excluded.job_title, company = excluded.company,
                                             layout = excluded.layout, cv = excluded.cv""",
        (token, job_title or "Untitled job", company, date.today().isoformat(), layout,
         json.dumps(cv, ensure_ascii=False)))


def add_job(job_title, company, status):
    """Add a job by hand, for example one you applied to before using this tool."""
    today = date.today().isoformat()
    run("INSERT INTO applications (job_title, company, status, added, applied_on) VALUES (?, ?, ?, ?, ?)",
        (job_title, company, status, today, today if status == "applied" else None))


def set_status(number, status):
    """Change the status. Marking a job as applied also notes the date, once."""
    run("UPDATE applications SET status = ? WHERE id = ?", (status, number))
    if status == "applied":
        run("UPDATE applications SET applied_on = COALESCE(applied_on, ?) WHERE id = ?",
            (date.today().isoformat(), number))
    if status == "saved":
        run("UPDATE applications SET applied_on = NULL WHERE id = ?", (number,))


def remove(number):
    run("DELETE FROM applications WHERE id = ?", (number,))


def nice_date(text):
    day = date.fromisoformat(text)
    return f"{day.day} {day:%B %Y}"


def all_jobs():
    """Every job, newest first."""
    jobs = [dict(row) for row in run("SELECT * FROM applications ORDER BY id DESC")]
    for job in jobs:
        job["added"] = nice_date(job["added"])
        job["applied_on"] = job["applied_on"] and nice_date(job["applied_on"])
    return jobs


def saved_cv(number):
    """The CV made for one job and its details, or None if there isn't one."""
    rows = run("SELECT * FROM applications WHERE id = ? AND cv IS NOT NULL", (number,))
    return (json.loads(rows[0]["cv"]), rows[0]) if rows else None


def count():
    """The numbers at the top of the page. A job you were hired or rejected for is one you applied to."""
    found = {row["status"]: row["total"] for row in
             run("SELECT status, COUNT(*) AS total FROM applications GROUP BY status")}
    waiting, hired, rejected = (found.get(name, 0) for name in ("applied", "hired", "rejected"))
    return {"applied": waiting + hired + rejected, "waiting": waiting, "hired": hired, "rejected": rejected}
