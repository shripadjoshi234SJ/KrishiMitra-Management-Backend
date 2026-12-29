"""Expense routes with monthly and yearly summaries."""
from fastapi import APIRouter, Depends, HTTPException

from ..database.connection import db
from ..schemas.business import ExpenseCreate, ExpenseUpdate
from ..schemas.common import EXPENSE_CATEGORIES
from ..services import audit, expenses as expense_service
from ..utils.deps import require_owner
from ..utils.helpers import parse_date, parse_object_id, round2, serialize, utcnow

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.get("")
async def list_expenses(
    date_from: str = "",
    date_to: str = "",
    category: str = "",
    limit: int = 200,
    owner: dict = Depends(require_owner),
):
    query = {"owner_id": owner["_id"]}
    range_query = {}
    if date_from:
        range_query["$gte"] = parse_date(date_from)
    if date_to:
        range_query["$lte"] = parse_date(date_to)
    if range_query:
        query["expense_date"] = range_query
    if category:
        query["category"] = category
    total = await db.expenses.count_documents(query)
    cursor = db.expenses.find(query).sort("expense_date", -1).limit(limit)
    items = [serialize(doc) async for doc in cursor]
    return {"items": items, "total": total}


@router.get("/categories")
async def categories():
    return {"categories": list(EXPENSE_CATEGORIES)}


@router.get("/summary")
async def summary(owner: dict = Depends(require_owner)):
    now = utcnow()
    monthly = {}
    yearly = {}
    monthly_total = yearly_total = 0.0
    async for expense in db.expenses.find({"owner_id": owner["_id"]}):
        amount = float(expense.get("amount", 0))
        date = expense.get("expense_date")
        month_key = date.strftime("%Y-%m") if date else "unknown"
        year_key = date.strftime("%Y") if date else "unknown"
        monthly[month_key] = round2(monthly.get(month_key, 0) + amount)
        yearly[year_key] = round2(yearly.get(year_key, 0) + amount)
        if date and date.year == now.year and date.month == now.month:
            monthly_total += amount
        if date and date.year == now.year:
            yearly_total += amount
    return {
        "monthly_total": round2(monthly_total),
        "yearly_total": round2(yearly_total),
        "by_month": [{"month": k, "amount": v} for k, v in sorted(monthly.items())],
        "by_year": [{"year": k, "amount": v} for k, v in sorted(yearly.items())],
    }


@router.post("", status_code=201)
async def create_expense(body: ExpenseCreate, owner: dict = Depends(require_owner)):
    doc = await expense_service.create_expense(db, owner, body)
    await audit.log_action(db, owner, "create", "expense", doc["_id"], {"category": doc["category"], "amount": doc["amount"]})
    return serialize(doc)


async def _owned_expense(owner_id, expense_id):
    expense = await db.expenses.find_one({"_id": parse_object_id(expense_id, "expense_id"), "owner_id": owner_id})
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    return expense


@router.put("/{expense_id}")
async def update_expense(expense_id: str, body: ExpenseUpdate, owner: dict = Depends(require_owner)):
    expense = await _owned_expense(owner["_id"], expense_id)
    updated = await expense_service.update_expense(db, owner, expense["_id"], body)
    await audit.log_action(db, owner, "update", "expense", expense["_id"], {"category": updated.get("category")})
    return serialize(updated)


@router.delete("/{expense_id}", status_code=204)
async def delete_expense(expense_id: str, owner: dict = Depends(require_owner)):
    expense = await _owned_expense(owner["_id"], expense_id)
    await db.expenses.delete_one({"_id": expense["_id"]})
    await audit.log_action(db, owner, "delete", "expense", expense["_id"], {"category": expense.get("category")})
    return None
