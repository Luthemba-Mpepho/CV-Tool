"""Accounts: who can log in, and the CV that belongs to each person."""
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import date
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from codes import fingerprint
from database import run
from settings import ai_limit, is_invited

EMAIL = re.compile(r"[a-z0-9._%+-]+@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}")
SHORTEST = 10
TOO_COMMON = {"password12", "password123", "password1234", "1234567890", "12345678910", "qwertyuiop", "qwerty1234",
              "iloveyou12", "0123456789", "1111111111", "abcdefghij", "welcome123", "passw0rd123"}
WRONG_TRIES, WAIT = 8, 15 * 60

# Checked when an email has no account, so a wrong email takes as long as a wrong password
# and nobody can use the timing to find out who has an account
NOBODY = generate_password_hash(secrets.token_hex(16))


class AccountProblem(Exception):
    """Something the person should be told about, in plain words."""


def clean_email(email):
    email = email.strip().lower()
    if len(email) > 200 or not EMAIL.fullmatch(email):
        raise AccountProblem("That doesn't look like an email address. Please check it.")
    return email


def check_invited(email):
    """While the site is invite-only, only people on the list can sign up. Existing accounts always work."""
    if not is_invited(email) and not run("SELECT 1 FROM users WHERE email = ?", (email,)):
        raise AccountProblem("CV Tool is only open to invited people for now, and this email isn't on the list. "
                             "Check that you typed the address you were invited with.")


def log_in(email, password):
    """Return the account if the email and password are right."""
    person, now = fingerprint("login:" + email), int(time.time())
    run("DELETE FROM wrong_logins WHERE last_try < ?", (now - WAIT,))
    wrong = run("SELECT tries FROM wrong_logins WHERE person = ?", (person,))
    if wrong and wrong[0]["tries"] >= WRONG_TRIES:
        raise AccountProblem("Too many wrong tries. Wait 15 minutes, or choose a new password with \"Forgot password\".")
    found = run("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
    if check_password_hash(found[0]["password"] if found else NOBODY, password[:200]) and found:
        run("DELETE FROM wrong_logins WHERE person = ?", (person,))
        return found[0]
    run("""INSERT INTO wrong_logins VALUES (?, 1, ?)
           ON CONFLICT (person) DO UPDATE SET tries = tries + 1, last_try = excluded.last_try""", (person, now))
    # Never say which of the two was wrong
    raise AccountProblem("That email and password don't match. Please try again.")


def set_password(email, password):
    """Runs once the email is confirmed. Makes the account, or gives an existing one a new password."""
    if len(password) < SHORTEST:
        raise AccountProblem(f"Please use at least {SHORTEST} characters. A few random words work well.")
    if len(password) > 200:
        raise AccountProblem("That password is too long. Please keep it under 200 characters.")
    if password.lower() in TOO_COMMON or password.lower() == email:
        raise AccountProblem("That password is too easy to guess. Please choose another one.")
    first = not run("SELECT 1 FROM users LIMIT 1")
    run("""INSERT INTO users (email, password, login_key) VALUES (?, ?, ?)
           ON CONFLICT (email) DO UPDATE SET password = excluded.password, login_key = excluded.login_key""",
        (email, generate_password_hash(password), secrets.token_hex(16)))
    run("DELETE FROM wrong_logins WHERE person = ?", (fingerprint("login:" + email),))
    user = run("SELECT * FROM users WHERE email = ?", (email,))[0]
    if first:
        bring_in_old_files(user["id"])
    return user


def find_user(number, login_key):
    """The account for this login, or None if the password has changed since."""
    found = run("SELECT * FROM users WHERE id = ?", (number,))
    return found[0] if found and secrets.compare_digest(found[0]["login_key"], login_key or "") else None


def delete_account(user, password):
    """Delete the account. The database removes the CV and applications with it."""
    if not check_password_hash(user["password"], password[:200]):
        raise AccountProblem("That's not your password, so nothing was deleted.")
    run("DELETE FROM users WHERE id = ?", (user["id"],))


# ---------- The CV ----------

def load_cv(user_id):
    """This person's CV, or None if they haven't saved one."""
    found = run("SELECT cv FROM cvs WHERE user_id = ?", (user_id,))
    return json.loads(found[0]["cv"]) if found else None


def save_cv(user_id, cv):
    run("INSERT OR REPLACE INTO cvs VALUES (?, ?)", (user_id, json.dumps(cv, ensure_ascii=False)))


def use_ai(user_id):
    """Count one use of the AI. False if this person has had their share for today."""
    today = date.today().isoformat()
    return bool(run("""INSERT INTO ai_use VALUES (?, ?, 1) ON CONFLICT (user_id) DO UPDATE
                       SET used = CASE WHEN day = excluded.day THEN used + 1 ELSE 1 END, day = excluded.day
                       WHERE day != excluded.day OR used < ? RETURNING used""", (user_id, today, ai_limit())))


# ---------- From before we had accounts ----------

def bring_in_old_files(user_id, folder=Path(__file__).parent):
    """Give the very first account the CV and applications that were saved before logins existed."""
    if (folder / "cv_data.json").exists():
        save_cv(user_id, json.loads((folder / "cv_data.json").read_text(encoding="utf-8")))
    if (folder / "applications.db").exists():
        columns = "token, job_title, company, status, added, applied_on, layout, cv"
        with closing(sqlite3.connect(folder / "applications.db")) as old:
            for row in old.execute(f"SELECT {columns} FROM applications ORDER BY id").fetchall():
                run(f"INSERT INTO applications (user_id, {columns}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (user_id, *row))
