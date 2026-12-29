"""Expense management service."""
from ..utils.helpers import round2, utcnow


async def create_expense(db, owner: dict, data) -> dict:
    doc = {
        "owner_id": owner["_id"],
        "category": data.category,
        "description": data.description or "",
        "amount": round2(data.amount),
        "expense_date": data.expense_date.replace(tzinfo=None) if data.expense_date else utcnow(),
        "created_at": utcnow(),
    }
    result = await db.expenses.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def update_expense(db, owner: dict, expense_id, data) -> dict:
    updates = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if "amount" in updates:
        updates["amount"] = round2(updates["amount"])
    if "expense_date" in updates and updates["expense_date"] is not None:
        updates["expense_date"] = updates["expense_date"].replace(tzinfo=None)
    if updates:
        await db.expenses.update_one({"_id": expense_id, "owner_id": owner["_id"]}, {"$set": updates})
    return await db.expenses.find_one({"_id": expense_id, "owner_id": owner["_id"]})
