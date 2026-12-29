"""Authentication routes: register, login, profile and logout."""
from fastapi import APIRouter, Depends, HTTPException

from ..database.connection import db
from ..schemas.common import LoginRequest, ProfileUpdate, PasswordChange, RegisterRequest, TokenResponse
from ..services import audit
from ..utils import security
from ..utils.deps import get_current_user
from ..utils.helpers import public_user, utcnow

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(body: RegisterRequest):
    if body.role == "owner" and not body.shop:
        raise HTTPException(status_code=400, detail="Shop details are required for owner registration")
    if await db.users.find_one({"email": body.email.lower()}):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    if await db.users.find_one({"mobile": body.mobile}):
        raise HTTPException(status_code=409, detail="An account with this mobile number already exists")
    user = {
        "full_name": body.full_name.strip(),
        "email": str(body.email).lower(),
        "mobile": body.mobile,
        "password_hash": security.hash_password(body.password),
        "role": body.role,
        "shop": body.shop.model_dump() if (body.role == "owner" and body.shop) else None,
        "created_at": utcnow(),
        "updated_at": utcnow(),
    }
    result = await db.users.insert_one(user)
    user["_id"] = result.inserted_id
    user["id"] = str(user["_id"])
    await audit.log_action(db, user, "register", "user", user["_id"], {"role": body.role})
    token = security.create_access_token(str(user["_id"]), user["role"])
    return {"access_token": token, "token_type": "bearer", "user": public_user(user)}


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest):
    identifier = body.identifier.strip().lower()
    user = await db.users.find_one({"$or": [{"email": identifier}, {"mobile": body.identifier.strip()}]})
    if not user or not security.verify_password(body.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    user["id"] = str(user["_id"])
    await audit.log_action(db, user, "login", "user", user["_id"], {})
    token = security.create_access_token(str(user["_id"]), user["role"])
    return {"access_token": token, "token_type": "bearer", "user": public_user(user)}


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return public_user(user)


@router.put("/me")
async def update_me(body: ProfileUpdate, user: dict = Depends(get_current_user)):
    updates = {}
    if body.full_name:
        updates["full_name"] = body.full_name.strip()
    if body.shop is not None and user["role"] == "owner":
        updates["shop"] = body.shop.model_dump()
    if updates:
        updates["updated_at"] = utcnow()
        await db.users.update_one({"_id": user["_id"]}, {"$set": updates})
    updated = await db.users.find_one({"_id": user["_id"]})
    updated["id"] = str(updated["_id"])
    await audit.log_action(db, user, "update_profile", "user", user["_id"], updates)
    return public_user(updated)


@router.put("/password")
async def change_password(body: PasswordChange, user: dict = Depends(get_current_user)):
    stored = await db.users.find_one({"_id": user["_id"]})
    if not security.verify_password(body.current_password, stored.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": security.hash_password(body.new_password), "updated_at": utcnow()}},
    )
    await audit.log_action(db, user, "change_password", "user", user["_id"], {})
    return {"detail": "Password updated"}


@router.post("/logout")
async def logout(user: dict = Depends(get_current_user)):
    await audit.log_action(db, user, "logout", "user", user["_id"], {})
    return {"detail": "Logged out"}
