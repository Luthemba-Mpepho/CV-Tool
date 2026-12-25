"""Remembers the jobs you made a CV for, and what happened with each one.

Every function takes user_id, and every instruction to the database checks it.
That is what stops one person from seeing or changing another person's applications.
"""
import json
from datetime import date

from database import run

# What is stored -> what the person sees
STATUSES = {"saved": "Not applied yet", "applied": "Applied", "hired": "Hired", "rejected": "Rejected"}


def remember_cv(user_id, token, job_title, company, layout, cv):
    """Runs on every download. The first one adds the job, later ones update its CV but keep its status."""
    run("""INSERT INTO applications (user_id, token, job_title, company, status, added, layout, cv)
           VALUES (?, ?, ?, ?, 'saved', ?, ?, ?)
           ON CONFLICT (user_id, token) DO UPDATE SET job_title = excluded.job_title, company = excluded.company,
                                             layout = excluded.layout, cv = excluded.cv""",
        (user_id, token, job_title or "Untitled job", company, date.today().isoformat(), layout,
         json.dumps(cv, ensure_ascii=False)))


def add_job(user_id, job_title, company, status):
    """Add a job by hand, for example one you applied to before using this tool."""
    today = date.today().isoformat()
    run("INSERT INTO applications (user_id, job_title, company, status, added, applied_on) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, job_title, company, status, today, today if status == "applied" else None))


def set_status(user_id, number, status):
    """Change the status. Marking a job as applied also notes the date, once."""
    run("UPDATE applications SET status = ? WHERE id = ? AND user_id = ?", (status, number, user_id))
    if status == "applied":
        run("UPDATE applications SET applied_on = COALESCE(applied_on, ?) WHERE id = ? AND user_id = ?",
            (date.today().isoformat(), number, user_id))
    if status == "saved":
        run("UPDATE applications SET applied_on = NULL WHERE id = ? AND user_id = ?", (number, user_id))


def remove(user_id, number):
    run("DELETE FROM applications WHERE id = ? AND user_id = ?", (number, user_id))


def nice_date(text):
    day = date.fromisoformat(text)
    return f"{day.day} {day:%B %Y}"


def all_jobs(user_id):
    """All of this person's jobs, newest first."""
    jobs = [dict(row) for row in run("SELECT * FROM applications WHERE user_id = ? ORDER BY id DESC", (user_id,))]
    for job in jobs:
        job["added"] = nice_date(job["added"])
        job["applied_on"] = job["applied_on"] and nice_date(job["applied_on"])
    return jobs


def saved_cv(user_id, number):
    """The CV made for one job and its details, or None if there isn't one."""
    rows = run("SELECT * FROM applications WHERE id = ? AND user_id = ? AND cv IS NOT NULL", (number, user_id))
    return (json.loads(rows[0]["cv"]), rows[0]) if rows else None


def count(user_id):
    """The numbers at the top of the page. A job you were hired or rejected for is one you applied to."""
    found = {row["status"]: row["total"] for row in
             run("SELECT status, COUNT(*) AS total FROM applications WHERE user_id = ? GROUP BY status", (user_id,))}
    waiting, hired, rejected = (found.get(name, 0) for name in ("applied", "hired", "rejected"))
    return {"applied": waiting + hired + rejected, "waiting": waiting, "hired": hired, "rejected": rejected}
