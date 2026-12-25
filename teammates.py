"""Teammate reviews: people you worked with review you, for a project you did together.

You add the project and send your teammates its link. They confirm a work email at that company first.
You choose which reviews employers can see, but the page always says how many there are in total.
"""
import hashlib
import re
import secrets
import sqlite3
from datetime import date

from database import run
from work_email import EMAIL, PERSONAL

HOW = {"teammate": "Teammate", "manager": "Manager", "report": "Reported to them", "client": "Client"}


class TeamProblem(Exception):
    """Something the person should be told about, in plain words."""


def clean_domain(text):
    """'https://www.Acme.co.za/about' or 'thandi@acme.co.za' -> 'acme.co.za'"""
    domain = re.sub(r"^(https?://)?(www\.)?", "", text.strip().lower()).split("/")[0].split("@")[-1]
    if not EMAIL.fullmatch("x@" + domain):
        raise TeamProblem("Please check the work email ending. It's the part after the @, such as acme.co.za.")
    if domain in PERSONAL:
        raise TeamProblem("Please use the company's own email ending. Anyone can open an address there.")
    return domain


# ---------- Projects ----------

def add_project(user_id, name, company, domain, about):
    if not name or not company:
        raise TeamProblem("Please fill in the project and the company.")
    run("INSERT INTO projects (user_id, link, name, company, domain, about) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, secrets.token_urlsafe(16), name, company, clean_domain(domain), about))


def remove_project(user_id, number):
    run("DELETE FROM projects WHERE id = ? AND user_id = ?", (number, user_id))


def find_project(link):
    """The project behind an invite link, or None."""
    found = run("SELECT * FROM projects WHERE link = ?", (link,))
    return found[0] if found else None


def stars(number):
    return "★" * number + "☆" * (5 - number)


def projects(user_id, only_shown=False):
    """This person's projects, newest first, each with its reviews."""
    result = []
    for project in run("SELECT * FROM projects WHERE user_id = ? ORDER BY id DESC", (user_id,)):
        rows = run("SELECT * FROM team_reviews WHERE project_id = ? ORDER BY id DESC", (project["id"],))
        reviews = [dict(row, stars=stars(row["rating"]), how=HOW[row["how"]],
                        month=f"{date.fromisoformat(row['month'] + '-01'):%B %Y}")
                   for row in rows if row["shown"] or not only_shown]
        if reviews or not only_shown:
            result.append(dict(project, reviews=reviews))
    return result


def totals(user_id):
    """How many reviews there are, how many are shown, and the average of the ones that are shown."""
    row = run("""SELECT COUNT(*) AS total, COALESCE(SUM(shown), 0) AS shown,
                        ROUND(AVG(CASE WHEN shown THEN rating END), 1) AS average
                 FROM team_reviews JOIN projects ON projects.id = project_id WHERE user_id = ?""", (user_id,))[0]
    return dict(row)


# ---------- Reviews ----------

def has_reviewed(project_id, person):
    return bool(run("SELECT 1 FROM team_reviews WHERE project_id = ? AND person = ?", (project_id, person)))


def add_review(project_id, person, rating, how, words, name):
    """Save a review. It stays hidden until its owner shows it. Returns the key that lets the writer remove it."""
    if not 1 <= rating <= 5:
        raise TeamProblem("Please choose from 1 to 5 stars.")
    if how not in HOW:
        raise TeamProblem("Please choose how you worked together.")
    if len(words) < 20:
        raise TeamProblem("Please write a little more about what they did on the project.")
    key = secrets.token_urlsafe(12)
    try:
        run("""INSERT INTO team_reviews (project_id, person, rating, how, words, name, month, shown, remove_key)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
            (project_id, person, rating, how, words, name or None, f"{date.today():%Y-%m}",
             hashlib.sha256(key.encode()).hexdigest()))
    except sqlite3.IntegrityError:
        raise TeamProblem("You've already written a review for this project, or the project has been removed.")
    return key


def remove_review(link, key):
    """The writer removes their own review. True if there was one."""
    return bool(run("""DELETE FROM team_reviews WHERE remove_key = ?
                       AND project_id = (SELECT id FROM projects WHERE link = ?) RETURNING id""",
                    (hashlib.sha256(key.strip().encode()).hexdigest(), link)))


def show_review(user_id, number, shown):
    """The owner decides who sees a review. They can't change what it says."""
    run("""UPDATE team_reviews SET shown = ? WHERE id = ?
           AND project_id IN (SELECT id FROM projects WHERE user_id = ?)""", (int(shown), number, user_id))


# ---------- The page you send to employers ----------

def share_link(user_id):
    found = run("SELECT link FROM shares WHERE user_id = ?", (user_id,))
    return found[0]["link"] if found else None


def share(user_id, on):
    """Turning it off kills the old link for good. Turning it on again makes a new one."""
    if on:
        run("INSERT OR IGNORE INTO shares VALUES (?, ?)", (user_id, secrets.token_urlsafe(16)))
    else:
        run("DELETE FROM shares WHERE user_id = ?", (user_id,))


def shared_by(link):
    found = run("SELECT user_id FROM shares WHERE link = ?", (link,))
    return found[0]["user_id"] if found else None
