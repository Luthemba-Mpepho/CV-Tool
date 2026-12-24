"""Talks to the AI model on Azure. Job match and Tailor both use this file."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from cv_import import EMAIL, ID_NUMBER, PHONE


def read_settings():
    """Read the address, key and model name from the .env file (or from Azure once we're live)."""
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).parent / ".env", override=True)
    except ModuleNotFoundError:
        pass
    names = ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT")
    return [os.environ.get(name, "").strip() for name in names]


def cv_for_ai(cv):
    """The CV without the person's name, email, phone and ID number. The model doesn't need them to judge a fit."""
    useful = {key: cv.get(key) for key in ("title", "location", "summary", "skills", "jobs", "education", "additional")}
    text = json.dumps(useful, ensure_ascii=False, indent=1)
    if cv.get("name"):
        text = re.sub(re.escape(cv["name"]), "[name]", text, flags=re.I)
    text = ID_NUMBER.sub("[id number]", text)
    return PHONE.sub(lambda m: "[phone]" if len(re.sub(r"\D", "", m[0])) >= 9 and not re.match(r"(19|20)\d\d\D", m[0])
                     else m[0], EMAIL.sub("[email]", text))


def ask_ai(instructions, message, shape):
    """Send a question to the model and get its answer back in the exact shape we asked for.

    Returns None if the AI isn't set up or can't be reached, so the caller can carry on without it.
    """
    endpoint, key, deployment = read_settings()
    if not (endpoint and key and deployment):
        return None
    try:
        from openai import OpenAI

        address = urlsplit(endpoint)
        client = OpenAI(base_url=f"{address.scheme}://{address.netloc}/openai/v1/", api_key=key,
                        timeout=90, max_retries=1)
        reply = client.chat.completions.create(
            model=deployment,
            messages=[{"role": "system", "content": instructions}, {"role": "user", "content": message}],
            response_format={"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": shape}},
        )
        return json.loads(reply.choices[0].message.content)
    except Exception as error:  # whatever goes wrong, the person can still use the page
        print(f"\n*** The Azure AI didn't answer.\n*** {type(error).__name__}: {error}\n")
        return None
