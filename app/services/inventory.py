"""Inventory service: stock adjustments, alerts, movement history."""
from datetime import timedelta

from fastapi import HTTPException

from ..utils.helpers import parse_object_id, round2, serialize, utcnow
from .products import get_owned_product


async def adjust_stock(db, owner: dict, product_id: str, quantity: int, kind: str, note: str = "", reference=None):
    product = await get_owned_product(db, owner["_id"], product_id)
    previous = int(product.get("quantity", 0))
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero")
    if kind not in ("in", "out"):
        raise HTTPException(status_code=400, detail="kind must be 'in' or 'out'")
    new_qty = previous + quantity if kind == "in" else previous - quantity
    if new_qty < 0:
        raise HTTPException(status_code=400, detail="Insufficient stock: cannot go negative")
    await db.products.update_one({"_id": product["_id"]}, {"$set": {"quantity": new_qty, "updated_at": utcnow()}})
    movement = {
        "owner_id": owner["_id"],
        "product_id": product["_id"],
        "product_name": product["name"],
        "type": kind,
        "quantity": abs(quantity),
        "previous_qty": previous,
        "new_qty": new_qty,
        "unit_cost": round2(product.get("avg_cost", 0)),
        "reference": str(reference) if reference else None,
        "note": note or "",
        "user_id": owner["_id"],
        "created_at": utcnow(),
    }
    await db.stock_movements.insert_one(movement)
    return {"product_id": str(product["_id"]), "name": product["name"], "previous_qty": previous, "new_qty": new_qty}


async def record_movement(db, owner_id, product, previous_qty, new_qty, mtype, quantity, unit_cost, reference=None, note=""):
    await db.stock_movements.insert_one(
        {
            "owner_id": owner_id,
            "product_id": product["_id"],
            "product_name": product["name"],
            "type": mtype,
            "quantity": abs(quantity),
            "previous_qty": previous_qty,
            "new_qty": new_qty,
            "unit_cost": round2(unit_cost),
            "reference": str(reference) if reference else None,
            "note": note or "",
            "user_id": owner_id,
            "created_at": utcnow(),
        }
    )


async def low_stock_products(db, owner_id, limit: int = 200):
    cursor = db.products.find({"owner_id": owner_id}).sort("quantity", 1)
    items = []
    async for product in cursor:
        if product.get("quantity", 0) <= product.get("min_stock_level", 0):
            items.append(product)
        if len(items) >= limit:
            break
    return items


async def expiring_products(db, owner_id, days: int = 30, limit: int = 200):
    now = utcnow()
    horizon = now + timedelta(days=days)
    cursor = db.products.find(
        {"owner_id": owner_id, "expiry_date": {"$ne": None, "$lte": horizon}},
    ).sort("expiry_date", 1)
    items = []
    async for product in cursor:
        item = serialize(product)
        item["expired"] = bool(product["expiry_date"] <= now)
        item["days_left"] = (product["expiry_date"] - now).days
        items.append(item)
        if len(items) >= limit:
            break
    return items


async def movement_history(db, owner_id, product_id=None, movement_type=None, start=None, end=None, limit: int = 100, skip: int = 0):
    query = {"owner_id": owner_id}
    if product_id:
        query["product_id"] = parse_object_id(product_id, "product_id")
    if movement_type:
        query["type"] = movement_type
    if start or end:
        query["created_at"] = {}
        if start:
            query["created_at"]["$gte"] = start
        if end:
            query["created_at"]["$lte"] = end
    total = await db.stock_movements.count_documents(query)
    cursor = (
        db.stock_movements.find(query).sort("created_at", -1).skip(skip).limit(limit)
    )
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": total}
