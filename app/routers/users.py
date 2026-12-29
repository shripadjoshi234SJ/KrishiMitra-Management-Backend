"""User administration routes (owner scoped)."""
from fastapi import APIRouter, Depends, HTTPException

from ..database.connection import db
from ..services import audit
from ..utils.deps import require_owner
from ..utils.helpers import public_user

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
async def list_users(role: str = "", search: str = "", limit: int = 50, skip: int = 0, owner: dict = Depends(require_owner)):
    query = {}
    if role in ("owner", "farmer"):
        query["role"] = role
    if search:
        query["$or"] = [
            {"full_name": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
            {"mobile": {"$regex": search, "$options": "i"}},
        ]
    total = await db.users.count_documents(query)
    cursor = db.users.find(query).sort("created_at", -1).skip(skip).limit(limit)
    users = [public_user(doc) for doc in [d async for d in cursor]]
    return {"items": users, "total": total}


@router.get("/{user_id}")
async def get_user(user_id: str, owner: dict = Depends(require_owner)):
    from ..utils.helpers import parse_object_id

    user = await db.users.find_one({"_id": parse_object_id(user_id, "user_id")})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return public_user(user)


@router.delete("/{user_id}", status_code=204)
async def delete_user(user_id: str, owner: dict = Depends(require_owner)):
    from ..utils.helpers import parse_object_id

    user = await db.users.find_one({"_id": parse_object_id(user_id, "user_id")})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user["role"] == "owner" and user["_id"] == owner["_id"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own owner account")
    await db.users.delete_one({"_id": user["_id"]})
    await audit.log_action(db, owner, "delete", "user", user["_id"], {"deleted_user": user.get("full_name", "")})
    return None
