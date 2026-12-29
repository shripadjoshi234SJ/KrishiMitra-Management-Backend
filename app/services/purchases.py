"""Purchase service: creates purchases and updates inventory with weighted average cost."""
from fastapi import HTTPException

from ..utils.helpers import parse_object_id, round2, utcnow
from .inventory import record_movement


async def create_purchase(db, owner: dict, data) -> dict:
    owner_id = owner["_id"]
    supplier_id = parse_object_id(data.supplier_id, "supplier_id") if data.supplier_id else None
    supplier_name = data.supplier_name or ""
    if supplier_id:
        supplier = await db.suppliers.find_one({"_id": supplier_id, "owner_id": owner_id})
        if supplier:
            supplier_name = supplier["name"]

    items = []
    total = 0.0
    seen = set()
    for item in data.items:
        pid = parse_object_id(item.product_id, "product_id")
        if pid in seen:
            raise HTTPException(status_code=400, detail="Duplicate product in purchase items")
        seen.add(pid)
        product = await db.products.find_one({"_id": pid, "owner_id": owner_id})
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        line_total = round2(item.quantity * item.unit_price)
        total += line_total
        items.append(
            {
                "product_id": pid,
                "name": product["name"],
                "quantity": int(item.quantity),
                "unit_price": round2(item.unit_price),
                "total": line_total,
            }
        )

    count = await db.purchases.count_documents({"owner_id": owner_id})
    invoice_number = f"PUR-{count + 1:05d}"
    purchase_doc = {
        "owner_id": owner_id,
        "supplier_id": supplier_id,
        "supplier_name": supplier_name,
        "items": items,
        "total_amount": round2(total),
        "purchase_date": data.purchase_date.replace(tzinfo=None) if data.purchase_date else utcnow(),
        "invoice_number": invoice_number,
        "notes": data.notes or "",
        "created_at": utcnow(),
    }
    result = await db.purchases.insert_one(purchase_doc)
    purchase_doc["_id"] = result.inserted_id

    # Apply stock and weighted average cost updates for every line.
    for item in items:
        product = await db.products.find_one({"_id": item["product_id"]})
        previous_qty = int(product.get("quantity", 0))
        old_avg = float(product.get("avg_cost", product.get("purchase_price", 0)) or 0)
        new_qty = previous_qty + item["quantity"]
        blended = round2(((previous_qty * old_avg) + item["quantity"] * item["unit_price"]) / new_qty) if new_qty > 0 else item["unit_price"]
        await db.products.update_one(
            {"_id": product["_id"]},
            {
                "$set": {
                    "quantity": new_qty,
                    "avg_cost": blended,
                    "purchase_price": item["unit_price"],
                    "updated_at": utcnow(),
                }
            },
        )
        await record_movement(
            db, owner_id, product, previous_qty, new_qty, "purchase", item["quantity"], item["unit_price"],
            reference=purchase_doc["_id"], note=f"Purchase {invoice_number}",
        )
    return purchase_doc
