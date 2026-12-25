"""Six-digit codes that prove someone can open an email inbox. Used for accounts and for employer reviews."""
import hashlib
import hmac
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr

from database import run
from settings import secret_key, setting

MINUTES, TRIES = 10, 5


class CodeProblem(Exception):
    """Something the person should be told about, in plain words."""


def fingerprint(text):
    """The same text always gives the same fingerprint, but nobody can turn it back into the text."""
    return hmac.new(secret_key().encode(), text.strip().lower().encode(), hashlib.sha256).hexdigest()


def new_code(person):
    """Make a code for this person. Limits how often, so nobody can flood someone's inbox."""
    now, code = int(time.time()), f"{secrets.randbelow(1_000_000):06d}"
    run("DELETE FROM codes WHERE last_sent < ?", (now - 3600,))
    old = run("SELECT * FROM codes WHERE person = ?", (person,))
    if old and now - old[0]["last_sent"] < 60:
        raise CodeProblem("We just sent a code. Please wait a minute before asking for another one.")
    if old and old[0]["sent"] >= 5:
        raise CodeProblem("That's too many codes for one address. Please try again in an hour.")
    run("INSERT OR REPLACE INTO codes VALUES (?, ?, ?, 0, ?, ?)",
        (person, fingerprint(person + code), now + MINUTES * 60, (old[0]["sent"] if old else 0) + 1, now))
    return code


def check_code(person, code):
    """True if the code is right. Five wrong tries and the code stops working."""
    # Count the try first, so sending many guesses at the same moment doesn't get around the limit
    row = run("""UPDATE codes SET tries = tries + 1 WHERE person = ? AND expires >= ? AND tries < ?
                 RETURNING code""", (person, int(time.time()), TRIES))
    if not row:
        raise CodeProblem("That code doesn't work any more. Please ask for a new one.")
    right = secrets.compare_digest(row[0]["code"], fingerprint(person + re.sub(r"\D", "", code)))
    if right:  # a used code is switched off, but the row stays so the limits above still count
        run("UPDATE codes SET tries = ? WHERE person = ?", (TRIES, person))
    return right


def send_code(email, code, testing):
    """Email the code. While testing on a laptop with no email set up, show it in the terminal instead.

    Returns True if it was emailed.
    """
    server, user, password = setting("MAIL_SERVER"), setting("MAIL_USER"), setting("MAIL_PASSWORD")
    if not (server and user and password):
        if not testing:  # on the live site, showing the code anywhere else would defeat the check
            raise CodeProblem("We can't send codes right now. Please try again later.")
        print(f"\n*** TEST MODE: the code for {email} is {code}\n", flush=True)
        return False

    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "Your CV Tool code", formataddr(("CV Tool", user)), email
    message.set_content(f"Your code is {code}\n\nIt works for {MINUTES} minutes. Type it in on CV Tool to confirm "
                        "your email address. We will never ask you for this code by phone or message.\n\n"
                        "If you didn't ask for this, you can ignore this email.\n")
    port = int(setting("MAIL_PORT") or 465)
    try:
        if port == 465:
            connection = smtplib.SMTP_SSL(server, port, timeout=20, context=ssl.create_default_context())
        else:
            connection = smtplib.SMTP(server, port, timeout=20)
        with connection:
            if port != 465:
                connection.starttls(context=ssl.create_default_context())
            connection.login(user, password)
            connection.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        print(f"\n*** The code email didn't send.\n*** {type(error).__name__}: {error}\n", flush=True)
        raise CodeProblem("We couldn't send the code. Check the address and try again.")
    return True
