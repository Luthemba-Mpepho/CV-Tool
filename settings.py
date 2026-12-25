"""Private settings, such as keys and passwords. They live in the .env file, never in the code."""
import os
import secrets
from pathlib import Path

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
    file = FOLDER / "secret_key.txt"
    if not file.exists():
        file.write_text(secrets.token_hex(32), encoding="utf-8")
    return file.read_text(encoding="utf-8").strip()
