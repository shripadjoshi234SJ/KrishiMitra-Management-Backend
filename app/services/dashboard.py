"""Dashboard service: owner KPIs, charts, alerts and farmer catalog stats."""
import math
from datetime import datetime, timedelta

from ..utils.helpers import round2, serialize, utcnow


def _start_of_day(moment: datetime) -> datetime:
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def _month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def _sum_sales(db, owner_id, start, end=None):
    query = {"owner_id": owner_id, "sale_date": {"$gte": start}}
    if end:
        query["sale_date"]["$lt"] = end
    revenue = cogs = tax = orders = 0.0
    count = 0
    async for sale in db.sales.find(query):
        revenue += float(sale.get("subtotal", 0)) - float(sale.get("discount", 0))
        cogs += float(sale.get("cogs", 0))
        tax += float(sale.get("tax_amount", 0))
        orders += float(sale.get("total_amount", 0))
        count += 1
    return {
        "revenue": round2(revenue),
        "cogs": round2(cogs),
        "tax": round2(tax),
        "gross_profit": round2(revenue - cogs),
        "order_value": round2(orders),
        "orders": count,
    }


async def _sum_expenses(db, owner_id, start, end=None):
    query = {"owner_id": owner_id, "expense_date": {"$gte": start}}
    if end:
        query["expense_date"]["$lt"] = end
    total = 0.0
    async for expense in db.expenses.find(query):
        total += float(expense.get("amount", 0))
    return round2(total)


async def owner_dashboard(db, owner: dict) -> dict:
    owner_id = owner["_id"]
    now = utcnow()
    total_products = await db.products.count_documents({"owner_id": owner_id})

    stock_value = potential_value = 0.0
    low_stock_items = []
    expiring_items = []
    category_counts = {}
    async for product in db.products.find({"owner_id": owner_id}):
        qty = int(product.get("quantity", 0))
        avg = float(product.get("avg_cost", 0) or 0)
        sell = float(product.get("selling_price", 0) or 0)
        stock_value += qty * avg
        potential_value += qty * sell
        category_counts[product.get("category", "Other")] = category_counts.get(product.get("category", "Other"), 0) + 1
        if qty <= int(product.get("min_stock_level", 0)):
            low_stock_items.append(product)
        expiry = product.get("expiry_date")
        if expiry and expiry <= now + timedelta(days=30):
            expiring_items.append(product)

    todays = await _sum_sales(db, owner_id, _start_of_day(now))
    month = await _sum_sales(db, owner_id, _month_start(now))
    monthly_expenses = await _sum_expenses(db, owner_id, _month_start(now))
    yearly = await _sum_sales(db, owner_id, _month_start(now).replace(month=1))
    year_expenses = await _sum_expenses(db, owner_id, _month_start(now).replace(month=1))

    series = []
    cursor_month = (_month_start(now) - timedelta(days=1)).replace(day=1)
    months = []
    for _ in range(12):
        months.append(cursor_month)
        cursor_month = (cursor_month - timedelta(days=1)).replace(day=1)
    for start in reversed(months):
        end = (start + timedelta(days=32)).replace(day=1)
        sales = await _sum_sales(db, owner_id, start, end)
        expenses_total = await _sum_expenses(db, owner_id, start, end)
        series.append(
            {
                "month": start.strftime("%b %Y"),
                "sales": sales["revenue"],
                "expenses": expenses_total,
                "profit": round2(sales["revenue"] - sales["cogs"] - expenses_total),
            }
        )

    recent_sales = [serialize(doc) async for doc in db.sales.find({"owner_id": owner_id}).sort("created_at", -1).limit(5)]
    recent_purchases = [serialize(doc) async for doc in db.purchases.find({"owner_id": owner_id}).sort("created_at", -1).limit(5)]
    recent_activity = [serialize(doc) async for doc in db.audit_logs.find({"owner_id": owner_id}).sort("created_at", -1).limit(8)]

    sold_by_product = {}
    since = now - timedelta(days=90)
    async for sale in db.sales.find({"owner_id": owner_id, "sale_date": {"$gte": since}}):
        for item in sale.get("items", []):
            pid = str(item.get("product_id"))
            sold_by_product[pid] = sold_by_product.get(pid, 0) + int(item.get("quantity", 0))

    reorder_suggestions = []
    fast_moving = []
    async for product in db.products.find({"owner_id": owner_id}):
        pid = str(product["_id"])
        monthly_rate = sold_by_product.get(pid, 0) / 3.0
        qty = int(product.get("quantity", 0))
        min_level = int(product.get("min_stock_level", 0))
        if monthly_rate > 0:
            fast_moving.append({"id": pid, "name": product["name"], "monthly_rate": round2(monthly_rate)})
        if qty <= max(min_level, math.ceil(monthly_rate)):
            target = math.ceil(monthly_rate * 1.5 + min_level)
            reorder_suggestions.append(
                {
                    "id": pid,
                    "name": product["name"],
                    "category": product.get("category", ""),
                    "quantity": qty,
                    "min_stock_level": min_level,
                    "monthly_sales_rate": round2(monthly_rate),
                    "suggested_quantity": max(target - qty, 1),
                }
            )
    fast_moving = sorted(fast_moving, key=lambda x: x["monthly_rate"], reverse=True)[:6]

    return {
        "stats": {
            "total_products": total_products,
            "stock_value": round2(stock_value),
            "potential_revenue": round2(potential_value),
            "todays_sales": todays["order_value"],
            "todays_orders": todays["orders"],
            "monthly_sales": month["order_value"],
            "monthly_revenue": month["revenue"],
            "monthly_cogs": month["cogs"],
            "monthly_tax": month["tax"],
            "monthly_expenses": monthly_expenses,
            "monthly_gross_profit": month["gross_profit"],
            "monthly_net_profit": round2(month["gross_profit"] - monthly_expenses),
            "yearly_revenue": yearly["revenue"],
            "yearly_net_profit": round2(yearly["gross_profit"] - year_expenses),
            "low_stock_count": len(low_stock_items),
            "expiring_count": len(expiring_items),
        },
        "series": series,
        "categories": [
            {"category": name, "count": count, "value": round2(count)}
            for name, count in sorted(category_counts.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "recent_sales": recent_sales,
        "recent_purchases": recent_purchases,
        "recent_activity": recent_activity,
        "low_stock": [serialize(p) for p in sorted(low_stock_items, key=lambda p: p.get("quantity", 0))[:8]],
        "expiring": [
            {
                **serialize(p),
                "expired": bool(p.get("expiry_date") and p["expiry_date"] <= now),
                "days_left": (p["expiry_date"] - now).days if p.get("expiry_date") else None,
            }
            for p in sorted([p for p in expiring_items if p.get("expiry_date")], key=lambda p: p["expiry_date"])[:8]
        ],
        "reorder_suggestions": reorder_suggestions[:10],
        "fast_moving": fast_moving,
        "shop": owner.get("shop", {}),
    }


async def farmer_dashboard(db, farmer: dict) -> dict:
    now = utcnow()
    total_products = await db.products.count_documents({"quantity": {"$gt": 0}})
    total_shops = await db.users.count_documents({"role": "owner"})
    categories = await db.products.distinct("category")
    recent = []
    async for product in db.products.find({"quantity": {"$gt": 0}}).sort("created_at", -1).limit(8):
        item = serialize(product)
        item["low_stock"] = False
        recent.append(item)
    return {
        "stats": {
            "total_products": total_products,
            "total_shops": total_shops,
            "total_categories": len(categories),
            "generated_at": now.isoformat(),
        },
        "categories": categories,
        "recent_products": recent,
        "user": {"full_name": farmer.get("full_name", ""), "mobile": farmer.get("mobile", "")},
    }
