"""Customer CRUD routes."""
from fastapi import APIRouter, Depends, HTTPException

from ..database.connection import db
from ..schemas.business import CustomerCreate
from ..services import audit
from ..utils.deps import require_owner
from ..utils.helpers import parse_object_id, serialize, utcnow

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("")
async def list_customers(search: str = "", owner: dict = Depends(require_owner)):
    query = {"owner_id": owner["_id"]}
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"mobile": {"$regex": search, "$options": "i"}},
        ]
    cursor = db.customers.find(query).sort("name", 1)
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": len(items)}


@router.post("", status_code=201)
async def create_customer(body: CustomerCreate, owner: dict = Depends(require_owner)):
    doc = {**body.model_dump(), "owner_id": owner["_id"], "created_at": utcnow()}
    result = await db.customers.insert_one(doc)
    doc["_id"] = result.inserted_id
    await audit.log_action(db, owner, "create", "customer", doc["_id"], {"name": doc["name"]})
    return serialize(doc)


@router.delete("/{customer_id}", status_code=204)
async def delete_customer(customer_id: str, owner: dict = Depends(require_owner)):
    doc = await db.customers.find_one({"_id": parse_object_id(customer_id, "customer_id"), "owner_id": owner["_id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Customer not found")
    await db.customers.delete_one({"_id": doc["_id"]})
    await audit.log_action(db, owner, "delete", "customer", doc["_id"], {"name": doc.get("name")})
    return None
