"""Audit log writer service."""
from ..utils.helpers import utcnow


async def log_action(db, user: dict, action: str, entity: str, entity_id=None, details=None) -> None:
    owner_id = user.get("_id") if user.get("role") == "owner" else user.get("owner_id")
    await db.audit_logs.insert_one(
        {
            "owner_id": owner_id,
            "user_id": user.get("_id"),
            "user_name": user.get("full_name", ""),
            "user_role": user.get("role", ""),
            "action": action,
            "entity": entity,
            "entity_id": str(entity_id) if entity_id else None,
            "details": details or {},
            "created_at": utcnow(),
        }
    )
