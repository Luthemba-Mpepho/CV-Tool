"""Works out which company a work email belongs to."""
import re

EMAIL = re.compile(r"[a-z0-9._%+-]+@((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})")
# Anyone can open one of these, so they don't prove where someone works
PERSONAL = set("""gmail.com googlemail.com yahoo.com yahoo.co.za yahoo.co.uk ymail.com outlook.com hotmail.com
hotmail.co.za hotmail.co.uk live.com live.co.za msn.com icloud.com me.com mac.com aol.com proton.me protonmail.com
pm.me gmx.com gmx.net mail.com zoho.com zohomail.com yandex.com tutanota.com tuta.io hey.com fastmail.com
webmail.co.za mweb.co.za telkomsa.net vodamail.co.za iafrica.com absamail.co.za lantic.net polka.co.za
mailinator.com guerrillamail.com 10minutemail.com tempmail.com yopmail.com""".split())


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
