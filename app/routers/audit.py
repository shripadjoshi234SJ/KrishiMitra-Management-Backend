"""Audit log routes (owner scoped)."""
from fastapi import APIRouter, Depends

from ..database.connection import db
from ..utils.deps import require_owner
from ..utils.helpers import parse_date, serialize

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
async def list_logs(
    action: str = "",
    entity: str = "",
    date_from: str = "",
    date_to: str = "",
    limit: int = 200,
    owner: dict = Depends(require_owner),
):
    query = {"owner_id": owner["_id"]}
    if action:
        query["action"] = action
    if entity:
        query["entity"] = entity
    range_query = {}
    if date_from:
        range_query["$gte"] = parse_date(date_from)
    if date_to:
        range_query["$lte"] = parse_date(date_to)
    if range_query:
        query["created_at"] = range_query
    total = await db.audit_logs.count_documents(query)
    cursor = db.audit_logs.find(query).sort("created_at", -1).limit(limit)
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": total}
