"""Product management service (owner scoped)."""
from typing import Optional

from fastapi import HTTPException

from ..utils.helpers import round2, utcnow


async def build_product_doc(owner_id, data) -> dict:
    purchase_price = round2(data.purchase_price)
    return {
        "owner_id": owner_id,
        "name": data.name.strip(),
        "category": data.category.strip(),
        "brand": data.brand or "",
        "description": data.description or "",
        "image_url": data.image_url or "",
        "purchase_price": purchase_price,
        "avg_cost": purchase_price,
        "selling_price": round2(data.selling_price),
        "quantity": int(data.quantity or 0),
        "min_stock_level": int(data.min_stock_level or 0),
        "expiry_date": data.expiry_date.replace(tzinfo=None) if data.expiry_date else None,
        "batch_number": data.batch_number or "",
        "created_at": utcnow(),
        "updated_at": utcnow(),
    }


async def create_product(db, owner: dict, data) -> dict:
    doc = await build_product_doc(owner["_id"], data)
    result = await db.products.insert_one(doc)
    doc["_id"] = result.inserted_id
    if doc["quantity"] > 0:
        await db.stock_movements.insert_one(
            {
                "owner_id": owner["_id"],
                "product_id": doc["_id"],
                "product_name": doc["name"],
                "type": "initial",
                "quantity": doc["quantity"],
                "previous_qty": 0,
                "new_qty": doc["quantity"],
                "unit_cost": doc["avg_cost"],
                "reference": None,
                "note": "Opening stock",
                "user_id": owner["_id"],
                "created_at": utcnow(),
            }
        )
    return doc


async def get_owned_product(db, owner_id, product_id):
    from ..utils.helpers import parse_object_id

    product = await db.products.find_one({"_id": parse_object_id(product_id, "product_id"), "owner_id": owner_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


async def update_product(db, owner: dict, product_id: str, data) -> dict:
    product = await get_owned_product(db, owner["_id"], product_id)
    updates = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None or k == "expiry_date"}
    if "expiry_date" in updates and updates["expiry_date"] is not None:
        updates["expiry_date"] = updates["expiry_date"].replace(tzinfo=None)
    if "purchase_price" in updates:
        # Manual edit of purchase price only affects future costing when no stock exists.
        if product.get("quantity", 0) <= 0:
            updates["avg_cost"] = round2(updates["purchase_price"])
    if "selling_price" in updates:
        updates["selling_price"] = round2(updates["selling_price"])
    if "min_stock_level" in updates:
        updates["min_stock_level"] = int(updates["min_stock_level"])
    updates["updated_at"] = utcnow()
    await db.products.update_one({"_id": product["_id"]}, {"$set": updates})
    updated = await db.products.find_one({"_id": product["_id"]})
    return updated


async def delete_product(db, owner: dict, product_id: str) -> None:
    product = await get_owned_product(db, owner["_id"], product_id)
    await db.products.delete_one({"_id": product["_id"]})
    await db.stock_movements.delete_many({"product_id": product["_id"]})


def product_public(product: dict, shop: Optional[dict] = None) -> dict:
    from ..utils.helpers import serialize

    data = serialize(product)
    data["stock_value"] = round2(product.get("quantity", 0) * product.get("avg_cost", 0))
    data["low_stock"] = product.get("quantity", 0) <= product.get("min_stock_level", 0)
    if shop:
        data["shop"] = shop
    return data
