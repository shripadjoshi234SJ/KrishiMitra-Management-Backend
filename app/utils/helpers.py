"""Small shared helpers: ids, time, money and document serialization."""
from datetime import datetime, timezone
from typing import Any, Optional

from bson import ObjectId
from fastapi import HTTPException


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def parse_object_id(value: str, field: str = "id") -> ObjectId:
    try:
        return ObjectId(value)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid {field}")


def parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        text = value.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed.replace(microsecond=0)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid date value: {value}")


def round2(value: Any) -> float:
    try:
        return round(float(value or 0) + 0.0, 2)
    except (TypeError, ValueError):
        return 0.0


def serialize(value: Any) -> Any:
    """Recursively convert Mongo documents into JSON-safe structures."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat() + "Z"
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            key = "id" if key == "_id" else key
            out[key] = serialize(item)
        return out
    if isinstance(value, (list, tuple)):
        return [serialize(v) for v in value]
    return value


def public_user(user: dict) -> dict:
    """User document without secrets, with plain ids."""
    data = serialize(user)
    data.pop("password_hash", None)
    data["_id"] = data.get("id")
    return data


def month_key(moment: datetime) -> str:
    return moment.strftime("%Y-%m")
