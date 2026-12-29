"""Sales routes with stock validation and invoice PDF download."""
from fastapi import APIRouter, Depends, HTTPException, Response

from ..database.connection import db
from ..schemas.business import SaleCreate
from ..services import audit, pdf, sales as sales_service
from ..utils.deps import require_owner
from ..utils.helpers import parse_date, parse_object_id, serialize

router = APIRouter(prefix="/sales", tags=["sales"])


async def _owned_sale(db_, owner_id, sale_id):
    sale = await db_.sales.find_one({"_id": parse_object_id(sale_id, "sale_id"), "owner_id": owner_id})
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    return sale


@router.get("")
async def list_sales(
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
        query["sale_date"] = range_query
    if search:
        query["$or"] = [
            {"invoice_number": {"$regex": search, "$options": "i"}},
            {"customer_name": {"$regex": search, "$options": "i"}},
            {"customer_mobile": {"$regex": search, "$options": "i"}},
        ]
    total = await db.sales.count_documents(query)
    cursor = db.sales.find(query).sort("sale_date", -1).limit(limit)
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": total}


@router.post("", status_code=201)
async def create_sale(body: SaleCreate, owner: dict = Depends(require_owner)):
    doc = await sales_service.create_sale(db, owner, body)
    await audit.log_action(
        db, owner, "create", "sale", doc["_id"], {"invoice": doc["invoice_number"], "total": doc["total_amount"]}
    )
    return serialize(doc)


@router.get("/{sale_id}")
async def get_sale(sale_id: str, owner: dict = Depends(require_owner)):
    sale = await _owned_sale(db, owner["_id"], sale_id)
    return serialize(sale)


@router.get("/{sale_id}/pdf")
async def sale_pdf(sale_id: str, owner: dict = Depends(require_owner)):
    sale = await _owned_sale(db, owner["_id"], sale_id)
    content = pdf.build_invoice_pdf("Sales Invoice", serialize(sale), owner.get("shop") or {})
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{sale["invoice_number"]}.pdf"'
    })


@router.delete("/{sale_id}", status_code=204)
async def delete_sale(sale_id: str, owner: dict = Depends(require_owner)):
    sale = await _owned_sale(db, owner["_id"], sale_id)
    await db.sales.delete_one({"_id": sale["_id"]})
    await audit.log_action(db, owner, "delete", "sale", sale["_id"], {"invoice": sale["invoice_number"]})
    return None
