"""Purchase routes with invoice PDF download."""
from fastapi import APIRouter, Depends, HTTPException, Response

from ..database.connection import db
from ..schemas.business import PurchaseCreate
from ..services import audit, pdf, purchases as purchase_service
from ..utils.deps import require_owner
from ..utils.helpers import parse_date, parse_object_id, serialize

router = APIRouter(prefix="/purchases", tags=["purchases"])


async def _owned_purchase(db_, owner_id, purchase_id):
    purchase = await db_.purchases.find_one({"_id": parse_object_id(purchase_id, "purchase_id"), "owner_id": owner_id})
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return purchase


@router.get("")
async def list_purchases(
    date_from: str = "",
    date_to: str = "",
    search: str = "",
    limit: int = 100,
    owner: dict = Depends(require_owner),
):
    query = {"owner_id": owner["_id"]}
    range_query = {}
    if date_from:
        range_query["$gte"] = parse_date(date_from)
    if date_to:
        range_query["$lte"] = parse_date(date_to)
    if range_query:
        query["purchase_date"] = range_query
    if search:
        query["$or"] = [
            {"invoice_number": {"$regex": search, "$options": "i"}},
            {"supplier_name": {"$regex": search, "$options": "i"}},
            {"notes": {"$regex": search, "$options": "i"}},
        ]
    total = await db.purchases.count_documents(query)
    cursor = db.purchases.find(query).sort("purchase_date", -1).limit(limit)
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": total}


@router.post("", status_code=201)
async def create_purchase(body: PurchaseCreate, owner: dict = Depends(require_owner)):
    doc = await purchase_service.create_purchase(db, owner, body)
    await audit.log_action(
        db, owner, "create", "purchase", doc["_id"], {"invoice": doc["invoice_number"], "total": doc["total_amount"]}
    )
    return serialize(doc)


@router.get("/{purchase_id}")
async def get_purchase(purchase_id: str, owner: dict = Depends(require_owner)):
    purchase = await _owned_purchase(db, owner["_id"], purchase_id)
    return serialize(purchase)


@router.get("/{purchase_id}/pdf")
async def purchase_pdf(purchase_id: str, owner: dict = Depends(require_owner)):
    purchase = await _owned_purchase(db, owner["_id"], purchase_id)
    content = pdf.build_invoice_pdf("Purchase Invoice", serialize(purchase), owner.get("shop") or {})
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{purchase["invoice_number"]}.pdf"'
    })


@router.delete("/{purchase_id}", status_code=204)
async def delete_purchase(purchase_id: str, owner: dict = Depends(require_owner)):
    purchase = await _owned_purchase(db, owner["_id"], purchase_id)
    await db.purchases.delete_one({"_id": purchase["_id"]})
    await audit.log_action(db, owner, "delete", "purchase", purchase["_id"], {"invoice": purchase["invoice_number"]})
    return None
