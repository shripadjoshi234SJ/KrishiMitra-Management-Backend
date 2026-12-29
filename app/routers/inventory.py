"""Inventory routes: alerts, stock in/out and movement history."""
from fastapi import APIRouter, Depends, Query

from ..database.connection import db
from ..schemas.business import StockAdjust
from ..services import audit, inventory as inventory_service, products as product_service
from ..utils.deps import require_owner
from ..utils.helpers import parse_date, serialize

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("")
async def inventory_overview(owner: dict = Depends(require_owner)):
    low_stock = await inventory_service.low_stock_products(db, owner["_id"])
    expiring = await inventory_service.expiring_products(db, owner["_id"])
    total_products = await db.products.count_documents({"owner_id": owner["_id"]})
    stock_value = potential = 0.0
    async for product in db.products.find({"owner_id": owner["_id"]}):
        qty = int(product.get("quantity", 0))
        stock_value += qty * float(product.get("avg_cost", 0) or 0)
        potential += qty * float(product.get("selling_price", 0) or 0)
    return {
        "stats": {
            "total_products": total_products,
            "low_stock_count": len(low_stock),
            "expiring_count": len(expiring),
            "expired_count": len([e for e in expiring if e.get("expired")]),
            "stock_value": round(stock_value, 2),
            "potential_revenue": round(potential, 2),
        },
        "low_stock": [product_service.product_public(p) for p in low_stock],
        "expiring": expiring,
    }


@router.post("/stock-in")
async def stock_in(body: StockAdjust, owner: dict = Depends(require_owner)):
    result = await inventory_service.adjust_stock(db, owner, body.product_id, abs(body.quantity), "in", body.note)
    await audit.log_action(db, owner, "stock_in", "inventory", body.product_id, result)
    return result


@router.post("/stock-out")
async def stock_out(body: StockAdjust, owner: dict = Depends(require_owner)):
    result = await inventory_service.adjust_stock(db, owner, body.product_id, -abs(body.quantity), "out", body.note)
    await audit.log_action(db, owner, "stock_out", "inventory", body.product_id, result)
    return result


@router.get("/history")
async def history(
    product_id: str = "",
    movement_type: str = Query("", pattern="^(|initial|in|out|purchase|sale)$"),
    date_from: str = "",
    date_to: str = "",
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    owner: dict = Depends(require_owner),
):
    result = await inventory_service.movement_history(
        db,
        owner["_id"],
        product_id=product_id or None,
        movement_type=movement_type or None,
        start=parse_date(date_from),
        end=parse_date(date_to),
        limit=limit,
        skip=skip,
    )
    return result


@router.get("/movements/{product_id}")
async def product_movements(product_id: str, limit: int = 100, owner: dict = Depends(require_owner)):
    from ..utils.helpers import parse_object_id

    product = await db.products.find_one({"_id": parse_object_id(product_id, "product_id"), "owner_id": owner["_id"]})
    items = [serialize(doc) async for doc in db.stock_movements.find({"product_id": product["_id"]}).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": len(items)}
