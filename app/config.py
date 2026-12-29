"""Application configuration loaded from environment variables."""
import os
import re
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()


def _sanitize_mongo_uri(uri: str) -> str:
    """Make a Mongo URI safe even when the .env file contains raw passwords.

    Common user mistakes handled here:
    - placeholder brackets around credentials, e.g. user:<pass>@host
    - one or more raw '@' or ':' characters inside the password
    - surrounding quotes/whitespace

    Credentials are percent-encoded so pymongo never rejects the URI; nothing is logged.
    """
    cleaned = (uri or "").strip().strip('"').strip("'").replace("<", "").replace(">", "").replace(" ", "")
    separator = "://"
    pos = cleaned.find(separator)
    if pos == -1 or not cleaned.startswith("mongodb"):
        return cleaned

    scheme = cleaned[: pos + len(separator)]
    remainder = cleaned[pos + len(separator) :]

    boundary = re.search(r"[/?#]", remainder)
    authority = remainder[: boundary.start()] if boundary else remainder
    tail = remainder[len(authority) :]

    at_sign = authority.rfind("@")
    if at_sign != -1:
        userinfo = authority[:at_sign]
        host_part = authority[at_sign + 1 :]
        username, has_colon, password = userinfo.partition(":")
        safe_userinfo = quote_plus(username)
        if has_colon:
            safe_userinfo += ":" + quote_plus(password)
        authority = f"{safe_userinfo}@{host_part}"

    return scheme + authority + tail


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


MONGODB_URI = _sanitize_mongo_uri(os.getenv("MONGODB_URI", "mongodb://localhost:27017"))
MONGODB_DB = os.getenv("MONGODB_DB", "krushimitra")

JWT_SECRET = os.getenv("JWT_SECRET", "krushimitra-dev-secret-change-me")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = _int("JWT_EXPIRE_MINUTES", 60 * 24 * 7)

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
