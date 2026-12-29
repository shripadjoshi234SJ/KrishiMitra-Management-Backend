"""Reports service: sales, purchases, expenses, profit and inventory reporting."""
from datetime import datetime

from ..utils.helpers import round2, serialize


def _default_range(start, end):
    now = datetime.utcnow()
    start = start or now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    end = end or now
    return start, end


async def sales_report(db, owner_id, start=None, end=None) -> dict:
    start, end = _default_range(start, end)
    rows = []
    revenue = cogs = tax = collected = 0.0
    query = {"owner_id": owner_id, "sale_date": {"$gte": start, "$lte": end}}
    async for sale in db.sales.find(query).sort("sale_date", -1):
        row = serialize(sale)
        rows.append(row)
        revenue += float(sale.get("subtotal", 0)) - float(sale.get("discount", 0))
        cogs += float(sale.get("cogs", 0))
        tax += float(sale.get("tax_amount", 0))
        collected += float(sale.get("total_amount", 0))
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "rows": rows,
        "summary": {
            "orders": len(rows),
            "revenue": round2(revenue),
            "cogs": round2(cogs),
            "tax": round2(tax),
            "gross_profit": round2(revenue - cogs),
            "collected": round2(collected),
        },
    }


async def purchases_report(db, owner_id, start=None, end=None) -> dict:
    start, end = _default_range(start, end)
    rows = []
    total = 0.0
    async for purchase in db.purchases.find(
        {"owner_id": owner_id, "purchase_date": {"$gte": start, "$lte": end}}
    ).sort("purchase_date", -1):
        rows.append(serialize(purchase))
        total += float(purchase.get("total_amount", 0))
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "rows": rows,
        "summary": {"purchases": len(rows), "total_amount": round2(total)},
    }


async def expenses_report(db, owner_id, start=None, end=None) -> dict:
    start, end = _default_range(start, end)
    rows = []
    by_category = {}
    total = 0.0
    async for expense in db.expenses.find(
        {"owner_id": owner_id, "expense_date": {"$gte": start, "$lte": end}}
    ).sort("expense_date", -1):
        rows.append(serialize(expense))
        amount = float(expense.get("amount", 0))
        by_category[expense.get("category", "Other")] = round2(by_category.get(expense.get("category", "Other"), 0) + amount)
        total += amount
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "rows": rows,
        "by_category": sorted(
            [{"category": k, "amount": v} for k, v in by_category.items()],
            key=lambda x: x["amount"],
            reverse=True,
        ),
        "summary": {"count": len(rows), "total": round2(total)},
    }


async def profit_report(db, owner_id, start=None, end=None) -> dict:
    """Net profit uses revenue - COGS - operating expenses (purchases excluded as they are inventory, not expense)."""
    start, end = _default_range(start, end)
    sales = await sales_report(db, owner_id, start, end)
    expenses = await expenses_report(db, owner_id, start, end)
    purchases = await purchases_report(db, owner_id, start, end)
    monthly = {}
    for row in sales["rows"]:
        key = row.get("sale_date", "")[:7]
        bucket = monthly.setdefault(key, {"month": key, "revenue": 0.0, "cogs": 0.0, "expenses": 0.0})
        bucket["revenue"] += float(row.get("subtotal", 0)) - float(row.get("discount", 0))
        bucket["cogs"] += float(row.get("cogs", 0))
    for row in expenses["rows"]:
        key = row.get("expense_date", "")[:7]
        bucket = monthly.setdefault(key, {"month": key, "revenue": 0.0, "cogs": 0.0, "expenses": 0.0})
        bucket["expenses"] += float(row.get("amount", 0))
    months = []
    revenue = cogs = operating = 0.0
    for key in sorted(monthly.keys()):
        bucket = monthly[key]
        bucket["revenue"] = round2(bucket["revenue"])
        bucket["cogs"] = round2(bucket["cogs"])
        bucket["expenses"] = round2(bucket["expenses"])
        bucket["gross_profit"] = round2(bucket["revenue"] - bucket["cogs"])
        bucket["net_profit"] = round2(bucket["revenue"] - bucket["cogs"] - bucket["expenses"])
        months.append(bucket)
        revenue += bucket["revenue"]
        cogs += bucket["cogs"]
        operating += bucket["expenses"]
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "monthly": months,
        "summary": {
            "revenue": round2(revenue),
            "cogs": round2(cogs),
            "gross_profit": round2(revenue - cogs),
            "operating_expenses": round2(operating),
            "net_profit": round2(revenue - cogs - operating),
            "inventory_purchased": purchases["summary"]["total_amount"],
            "orders": sales["summary"]["orders"],
        },
    }


async def inventory_report(db, owner_id) -> dict:
    rows = []
    total_value = potential = 0.0
    low_stock = 0
    async for product in db.products.find({"owner_id": owner_id}).sort("name", 1):
        qty = int(product.get("quantity", 0))
        avg = float(product.get("avg_cost", 0) or 0)
        sell = float(product.get("selling_price", 0) or 0)
        total_value += qty * avg
        potential += qty * sell
        if qty <= int(product.get("min_stock_level", 0)):
            low_stock += 1
        rows.append(serialize(product))
    return {
        "rows": rows,
        "summary": {
            "products": len(rows),
            "stock_value": round2(total_value),
            "potential_revenue": round2(potential),
            "low_stock": low_stock,
        },
    }
