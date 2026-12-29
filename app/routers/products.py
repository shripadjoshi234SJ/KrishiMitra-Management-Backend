"""Product routes: owner CRUD, farmer read-only catalog, QR code images."""
import io
from datetime import timedelta

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse

from ..database.connection import db
from ..schemas.business import ProductCreate, ProductUpdate
from ..services import audit, products as product_service
from ..utils.deps import get_current_user, require_owner
from ..utils.helpers import parse_object_id, serialize, utcnow

router = APIRouter(prefix="/products", tags=["products"])


async def _shop_for(owner_id):
    owner = await db.users.find_one({"_id": owner_id})
    if owner and owner.get("shop"):
        return serialize(owner["shop"])
    return None


@router.get("")
async def list_products(
    search: str = "",
    category: str = "",
    sort: str = Query("created_at", pattern="^(name|category|quantity|selling_price|created_at|expiry_date)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    low_stock: bool = False,
    expiring: bool = False,
    in_stock: bool = False,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    user: dict = Depends(get_current_user),
):
    query: dict = {}
    if user["role"] == "owner":
        query["owner_id"] = user["_id"]
        now = utcnow()
        if low_stock:
            query["$expr"] = {"$lte": [{"$ifNull": ["$quantity", 0]}, {"$ifNull": ["$min_stock_level", 0]}]}
        if expiring:
            query["expiry_date"] = {"$ne": None, "$lte": now + timedelta(days=30)}
        if in_stock:
            query["quantity"] = {"$gt": 0}
        if category:
            query["category"] = category
    else:
        query["quantity"] = {"$gt": 0}
        if category:
            query["category"] = category
        if low_stock:
            query["$expr"] = {"$lte": [{"$ifNull": ["$quantity", 0]}, {"$ifNull": ["$min_stock_level", 0]}]}

    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"brand": {"$regex": search, "$options": "i"}},
            {"category": {"$regex": search, "$options": "i"}},
            {"batch_number": {"$regex": search, "$options": "i"}},
        ]

    direction = 1 if order == "asc" else -1
    total = await db.products.count_documents(query)
    cursor = db.products.find(query).sort(sort, direction).skip((page - 1) * limit).limit(limit)
    items = []
    async for product in cursor:
        shop = await _shop_for(product["owner_id"]) if user["role"] != "owner" else None
        items.append(product_service.product_public(product, shop))
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.get("/categories/list")
async def categories(user: dict = Depends(get_current_user)):
    if user["role"] == "owner":
        values = await db.products.distinct("category", {"owner_id": user["_id"]})
    else:
        values = await db.products.distinct("category", {"quantity": {"$gt": 0}})
    return {"categories": sorted([v for v in values if v])}


@router.post("", status_code=201)
async def create_product(body: ProductCreate, owner: dict = Depends(require_owner)):
    doc = await product_service.create_product(db, owner, body)
    await audit.log_action(db, owner, "create", "product", doc["_id"], {"name": doc["name"]})
    return product_service.product_public(doc)


async def _load_product(product_id: str, user: dict):
    pid = parse_object_id(product_id, "product_id")
    if user["role"] == "owner":
        return await product_service.get_owned_product(db, user["_id"], product_id), None
    product = await db.products.find_one({"_id": pid})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product, await _shop_for(product["owner_id"])


@router.get("/{product_id}")
async def get_product(product_id: str, user: dict = Depends(get_current_user)):
    product, shop = await _load_product(product_id, user)
    return product_service.product_public(product, shop)


@router.put("/{product_id}")
async def update_product(product_id: str, body: ProductUpdate, owner: dict = Depends(require_owner)):
    updated = await product_service.update_product(db, owner, product_id, body)
    await audit.log_action(db, owner, "update", "product", updated["_id"], {"name": updated["name"]})
    return product_service.product_public(updated)


@router.delete("/{product_id}", status_code=204)
async def delete_product(product_id: str, owner: dict = Depends(require_owner)):
    product = await product_service.get_owned_product(db, owner["_id"], product_id)
    await product_service.delete_product(db, owner, product_id)
    await audit.log_action(db, owner, "delete", "product", product["_id"], {"name": product["name"]})
    return None


@router.get("/{product_id}/qr")
async def product_qr(product_id: str, user: dict = Depends(get_current_user)):
    product, _ = await _load_product(product_id, user)
    payload = f"KM|{str(product['_id'])}"
    image = qrcode.make(payload, box_size=10, border=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png", headers={"Cache-Control": "no-store"})
