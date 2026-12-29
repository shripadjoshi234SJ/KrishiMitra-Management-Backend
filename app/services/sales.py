"""Sales service: stock-validated invoices with COGS snapshots for accurate profit."""
from fastapi import HTTPException

from ..utils.helpers import parse_object_id, round2, utcnow
from .inventory import record_movement


async def create_sale(db, owner: dict, data) -> dict:
    owner_id = owner["_id"]
    products = {}
    for item in data.items:
        pid = parse_object_id(item.product_id, "product_id")
        product = await db.products.find_one({"_id": pid, "owner_id": owner_id})
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        if item.quantity > int(product.get("quantity", 0)):
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock for {product['name']} (available {product.get('quantity', 0)})",
            )
        if pid in products:
            raise HTTPException(status_code=400, detail="Duplicate product in sale items")
        products[pid] = product

    subtotal = 0.0
    cogs = 0.0
    items = []
    for item in data.items:
        pid = parse_object_id(item.product_id, "product_id")
        product = products[pid]
        line_total = round2(item.quantity * product.get("selling_price", 0))
        cost = round2(item.quantity * float(product.get("avg_cost", product.get("purchase_price", 0)) or 0))
        subtotal += line_total
        cogs += cost
        items.append(
            {
                "product_id": pid,
                "name": product["name"],
                "quantity": int(item.quantity),
                "unit_price": round2(product.get("selling_price", 0)),
                "unit_cost": round2(product.get("avg_cost", 0)),
                "total": line_total,
                "cost_total": cost,
            }
        )

    discount = round2(min(data.discount, subtotal))
    taxable = round2(subtotal - discount)
    tax_amount = round2(taxable * data.tax_rate / 100.0)
    total_amount = round2(taxable + tax_amount)

    count = await db.sales.count_documents({"owner_id": owner_id})
    invoice_number = f"INV-{count + 1:05d}"
    sale_doc = {
        "owner_id": owner_id,
        "invoice_number": invoice_number,
        "customer_name": data.customer_name or "Walk-in Customer",
        "customer_mobile": data.customer_mobile or "",
        "items": items,
        "subtotal": round2(subtotal),
        "discount": discount,
        "tax_rate": round2(data.tax_rate),
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "cogs": round2(cogs),
        "gross_profit": round2(taxable - cogs),
        "payment_method": data.payment_method or "cash",
        "sale_date": data.sale_date.replace(tzinfo=None) if data.sale_date else utcnow(),
        "created_at": utcnow(),
    }
    result = await db.sales.insert_one(sale_doc)
    sale_doc["_id"] = result.inserted_id

    # Atomic decrements guard against concurrent sales overselling stock.
    applied = []
    for item in data.items:
        pid = parse_object_id(item.product_id, "product_id")
        update = await db.products.update_one(
            {"_id": pid, "owner_id": owner_id, "quantity": {"$gte": item.quantity}},
            {"$inc": {"quantity": -item.quantity}, "$set": {"updated_at": utcnow()}},
        )
        if update.modified_count != 1:
            for done_pid, done_qty in applied:
                await db.products.update_one({"_id": done_pid}, {"$inc": {"quantity": done_qty}})
            await db.sales.delete_one({"_id": sale_doc["_id"]})
            raise HTTPException(status_code=409, detail="Stock changed during checkout, please retry")
        applied.append((pid, item.quantity))

    for item, line in zip(data.items, items):
        pid = parse_object_id(item.product_id, "product_id")
        product = products[pid]
        new_qty = int(product.get("quantity", 0)) - item.quantity
        await record_movement(
            db, owner_id, product, int(product.get("quantity", 0)), new_qty, "sale", item.quantity,
            product.get("avg_cost", 0), reference=sale_doc["_id"], note=f"Sale {invoice_number}",
        )
    return sale_doc
