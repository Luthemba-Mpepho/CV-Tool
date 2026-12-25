"""Private settings, such as keys and passwords. They live in the .env file, never in the code."""
import os
import secrets
from pathlib import Path

from storage import DATA, ON_AZURE

FOLDER = Path(__file__).parent


def setting(name):
    """Read one setting from the .env file (or from Azure once we're live). Missing ones come back as ""."""
    try:
        from dotenv import load_dotenv
        load_dotenv(FOLDER / ".env", override=True)
    except ModuleNotFoundError:
        pass
    return os.environ.get(name, "").strip()


def secret_key():
    """A long random password only this app knows. We make it once and keep it in a file that Git ignores."""
    if setting("SECRET_KEY"):
        return setting("SECRET_KEY")
    file = DATA / "secret_key.txt"
    if not file.exists():
        file.write_text(secrets.token_hex(32), encoding="utf-8")
    return file.read_text(encoding="utf-8").strip()


def anyone_can_join():
    """Open to everyone on your laptop. On the live site, only if INVITED_EMAILS says 'anyone'."""
    invited = setting("INVITED_EMAILS").lower()
    return invited == "anyone" or (not invited and not ON_AZURE)


def is_invited(email):
    return anyone_can_join() or email in setting("INVITED_EMAILS").lower().replace(",", " ").replace(";", " ").split()


def ai_limit():
    """How many times a day each person can use the AI, so nobody can run up the bill."""
    number = setting("AI_DAILY_LIMIT")
    return int(number) if number.isdecimal() else 20
