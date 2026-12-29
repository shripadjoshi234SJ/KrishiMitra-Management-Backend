"""AI assistant service with optional LLM provider and a rule-based fallback."""
import json
import logging
from datetime import timedelta

import httpx

from .. import config
from ..utils.helpers import round2, utcnow
from .dashboard import _month_start, _start_of_day, _sum_expenses, _sum_sales

logger = logging.getLogger("krushimitra.assistant")


async def _build_context(db, owner: dict) -> dict:
    owner_id = owner["_id"]
    now = utcnow()
    month = await _sum_sales(db, owner_id, _month_start(now))
    today = await _sum_sales(db, owner_id, _start_of_day(now))
    month_expenses = await _sum_expenses(db, owner_id, _month_start(now))
    low_stock = []
    expiring = []
    top_sold = {}
    async for product in db.products.find({"owner_id": owner_id}):
        if int(product.get("quantity", 0)) <= int(product.get("min_stock_level", 0)):
            low_stock.append({"name": product["name"], "quantity": product.get("quantity", 0)})
        expiry = product.get("expiry_date")
        if expiry and expiry <= now + timedelta(days=30):
            expiring.append({"name": product["name"], "days_left": (expiry - now).days})
    async for sale in db.sales.find({"owner_id": owner_id, "sale_date": {"$gte": now - timedelta(days=30)}}):
        for item in sale.get("items", []):
            top_sold[item.get("name", "")] = top_sold.get(item.get("name", ""), 0) + int(item.get("quantity", 0))
    top = sorted(top_sold.items(), key=lambda kv: kv[1], reverse=True)[:5]
    return {
        "shop": owner.get("shop", {}),
        "month_revenue": month["revenue"],
        "month_cogs": month["cogs"],
        "month_gross_profit": month["gross_profit"],
        "month_expenses": month_expenses,
        "month_net_profit": round2(month["gross_profit"] - month_expenses),
        "today_sales": today["order_value"],
        "today_orders": today["orders"],
        "low_stock": low_stock[:10],
        "expiring_soon": expiring[:10],
        "top_products_last_30_days": [{"name": name, "qty": qty} for name, qty in top],
    }


def _rule_based_answer(message: str, context: dict) -> str:
    text = message.lower()
    currency = "Rs"
    if any(word in text for word in ("profit", "income", "earning", "मुनाफा")):
        return (
            f"This month: revenue {currency} {context['month_revenue']}, cost of goods sold {currency} {context['month_cogs']}, "
            f"operating expenses {currency} {context['month_expenses']}. Gross profit {currency} {context['month_gross_profit']}, "
            f"net profit {currency} {context['month_net_profit']}. Unsold inventory purchases are not counted as expenses."
        )
    if any(word in text for word in ("sale", "revenue", "today", "आज")):
        return (
            f"Today you recorded {context['today_orders']} sale(s) worth {currency} {context['today_sales']}. "
            f"This month revenue is {currency} {context['month_revenue']}."
        )
    if any(word in text for word in ("expense", "cost", "bill", "खर्च")):
        low = [f"{e['name']} ({e['days_left']} days)" for e in context["expiring_soon"]]
        return (
            f"Operating expenses this month total {currency} {context['month_expenses']}. These include rent, salaries, bills and other "
            f"shop running costs. Inventory purchases are tracked separately so profit stays accurate."
            + (f" Expiring soon: {', '.join(low)}." if low else "")
        )
    if any(word in text for word in ("stock", "inventory", "reorder", "स्टॉक")):
        items = [f"{p['name']} (qty {p['quantity']})" for p in context["low_stock"]]
        return "Low stock products right now: " + (", ".join(items) if items else "none - all products are above minimum levels.")
    if any(word in text for word in ("expire", "expiry", "expiring")):
        items = [f"{e['name']} ({e['days_left']} days)" for e in context["expiring_soon"]]
        return "Products expiring within 30 days: " + (", ".join(items) if items else "none found.")
    if any(word in text for word in ("top", "best", "fast", "selling")):
        top = context["top_products_last_30_days"]
        if top:
            return "Best sellers in the last 30 days: " + ", ".join(f"{p['name']} ({p['qty']} units)" for p in top)
        return "No sales recorded in the last 30 days yet."
    if any(word in text for word in ("help", "what can", "features")):
        return (
            "You can ask me about: monthly profit, today's sales, expenses, low stock items, expiring products, "
            "best selling products, or reorder suggestions. Try asking 'what is my net profit this month?'."
        )
    return (
        f"I can answer questions about your shop's sales, profit, expenses, stock and expiry alerts. "
        f"Quick snapshot: this month revenue {currency} {context['month_revenue']}, net profit {currency} {context['month_net_profit']}, "
        f"low stock items {len(context['low_stock'])}."
    )


async def answer(db, owner: dict, message: str) -> dict:
    context = await _build_context(db, owner)
    if config.OPENAI_API_KEY:
        try:
            payload = {
                "model": config.OPENAI_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are KrushiMitra, an assistant for Indian agricultural shop (Krushi Kendra) owners. "
                            "Answer briefly using only the JSON shop context provided. Currency is Indian Rupees."
                        ),
                    },
                    {"role": "user", "content": f"Shop context: {json.dumps(context)}\n\nQuestion: {message}"},
                ],
                "temperature": 0.2,
                "max_tokens": 400,
            }
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(
                    f"{config.OPENAI_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"},
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                answer_text = data["choices"][0]["message"]["content"].strip()
                return {"answer": answer_text, "source": "ai", "context": context}
        except Exception as exc:
            logger.warning("AI provider unavailable, using fallback: %s", exc)
    return {"answer": _rule_based_answer(message, context), "source": "rules", "context": context}
