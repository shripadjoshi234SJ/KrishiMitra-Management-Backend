"""Supplier CRUD routes."""
from fastapi import APIRouter, Depends, HTTPException

from ..database.connection import db
from ..schemas.business import SupplierCreate, SupplierUpdate
from ..services import audit
from ..utils.deps import require_owner
from ..utils.helpers import parse_object_id, serialize, utcnow

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


@router.get("")
async def list_suppliers(search: str = "", owner: dict = Depends(require_owner)):
    query = {"owner_id": owner["_id"]}
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"contact_person": {"$regex": search, "$options": "i"}},
            {"mobile": {"$regex": search, "$options": "i"}},
        ]
    cursor = db.suppliers.find(query).sort("name", 1)
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": len(items)}


@router.post("", status_code=201)
async def create_supplier(body: SupplierCreate, owner: dict = Depends(require_owner)):
    doc = {**body.model_dump(), "owner_id": owner["_id"], "created_at": utcnow(), "updated_at": utcnow()}
    result = await db.suppliers.insert_one(doc)
    doc["_id"] = result.inserted_id
    await audit.log_action(db, owner, "create", "supplier", doc["_id"], {"name": doc["name"]})
    return serialize(doc)


async def _owned(owner_id, supplier_id):
    doc = await db.suppliers.find_one({"_id": parse_object_id(supplier_id, "supplier_id"), "owner_id": owner_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return doc


@router.put("/{supplier_id}")
async def update_supplier(supplier_id: str, body: SupplierUpdate, owner: dict = Depends(require_owner)):
    doc = await _owned(owner["_id"], supplier_id)
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if updates:
        updates["updated_at"] = utcnow()
        await db.suppliers.update_one({"_id": doc["_id"]}, {"$set": updates})
    updated = await db.suppliers.find_one({"_id": doc["_id"]})
    await audit.log_action(db, owner, "update", "supplier", doc["_id"], {"name": updated.get("name")})
    return serialize(updated)


@router.delete("/{supplier_id}", status_code=204)
async def delete_supplier(supplier_id: str, owner: dict = Depends(require_owner)):
    doc = await _owned(owner["_id"], supplier_id)
    await db.suppliers.delete_one({"_id": doc["_id"]})
    await audit.log_action(db, owner, "delete", "supplier", doc["_id"], {"name": doc.get("name")})
    return None
