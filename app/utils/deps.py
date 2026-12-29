"""Authentication and role-based authorization dependencies."""
from typing import Optional

from bson import ObjectId
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from ..database.connection import db
from . import security
from .helpers import public_user

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_current_user(token: Optional[str] = Depends(oauth2_scheme)) -> dict:
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = security.decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    try:
        user = await db.users.find_one({"_id": ObjectId(payload.get("sub", ""))})
    except Exception:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if not user:
        raise HTTPException(status_code=401, detail="User no longer exists")
    user["id"] = str(user["_id"])
    return user


async def require_owner(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner access required")
    return user


async def require_farmer(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "farmer":
        raise HTTPException(status_code=403, detail="Farmer access required")
    return user


def current_user_public(user: dict) -> dict:
    return public_user(user)


__all__ = ["get_current_user", "require_owner", "require_farmer", "oauth2_scheme", "current_user_public"]
