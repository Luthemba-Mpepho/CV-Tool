"""Checks that someone really has a work email at a company, by sending a code to it.

We never save the email address itself. We keep a fingerprint of it: the same address always gives the
same fingerprint, but nobody can turn a fingerprint back into the address.
"""
import hashlib
import hmac
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from settings import secret_key, setting

EMAIL = re.compile(r"[a-z0-9._%+-]+@((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})")
# Anyone can open one of these, so they don't prove where someone works
PERSONAL = set("""gmail.com googlemail.com yahoo.com yahoo.co.za yahoo.co.uk ymail.com outlook.com hotmail.com
hotmail.co.za hotmail.co.uk live.com live.co.za msn.com icloud.com me.com mac.com aol.com proton.me protonmail.com
pm.me gmx.com gmx.net mail.com zoho.com zohomail.com yandex.com tutanota.com tuta.io hey.com fastmail.com
webmail.co.za mweb.co.za telkomsa.net vodamail.co.za iafrica.com absamail.co.za lantic.net polka.co.za
mailinator.com guerrillamail.com 10minutemail.com tempmail.com yopmail.com""".split())

MINUTES, TRIES = 10, 5


class EmailProblem(Exception):
    """Something the person should be told about, in plain words."""


def company_domain(email):
    """'thandi@acme.co.za' -> 'acme.co.za'"""
    match = EMAIL.fullmatch(email.strip().lower())
    if not match:
        raise EmailProblem("That doesn't look like an email address. Please check it.")
    if match[1] in PERSONAL:
        raise EmailProblem("Please use your work email. A personal address can't show where you work.")
    return match[1]


def fingerprint(text):
    return hmac.new(secret_key().encode(), text.strip().lower().encode(), hashlib.sha256).hexdigest()


def new_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def expiry():
    return int(time.time()) + MINUTES * 60


def send_code(email, code, testing):
    """Email the code. While testing on a laptop with no email set up, show it in the terminal instead.

    Returns True if it was emailed.
    """
    server, user, password = setting("MAIL_SERVER"), setting("MAIL_USER"), setting("MAIL_PASSWORD")
    if not (server and user and password):
        if not testing:  # on the live site, showing the code anywhere else would defeat the check
            raise EmailProblem("We can't send codes right now. Please try again later.")
        print(f"\n*** TEST MODE: the code for {email} is {code}\n", flush=True)
        return False

    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "Your CV Tool code", user, email
    message.set_content(f"Your code is {code}\n\nIt works for {MINUTES} minutes. Type it in on CV Tool to confirm "
                        "your work email.\n\nIf you didn't ask for this, you can ignore this message.\n")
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
        raise EmailProblem("We couldn't send the code. Check the address and try again.")
    return True
