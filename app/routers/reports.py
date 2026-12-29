"""Report routes: JSON summaries plus downloadable PDFs."""
from fastapi import APIRouter, Depends, HTTPException, Response

from ..database.connection import db
from ..services import pdf, reports as reports_service
from ..utils.deps import require_owner
from ..utils.helpers import parse_date

router = APIRouter(prefix="/reports", tags=["reports"])


async def _range(date_from: str, date_to: str):
    return parse_date(date_from), parse_date(date_to)


@router.get("/sales")
async def sales(date_from: str = "", date_to: str = "", owner: dict = Depends(require_owner)):
    return await reports_service.sales_report(db, owner["_id"], *await _range(date_from, date_to))


@router.get("/purchases")
async def purchases(date_from: str = "", date_to: str = "", owner: dict = Depends(require_owner)):
    return await reports_service.purchases_report(db, owner["_id"], *await _range(date_from, date_to))


@router.get("/expenses")
async def expenses(date_from: str = "", date_to: str = "", owner: dict = Depends(require_owner)):
    return await reports_service.expenses_report(db, owner["_id"], *await _range(date_from, date_to))


@router.get("/profit")
async def profit(date_from: str = "", date_to: str = "", owner: dict = Depends(require_owner)):
    return await reports_service.profit_report(db, owner["_id"], *await _range(date_from, date_to))


@router.get("/inventory")
async def inventory(owner: dict = Depends(require_owner)):
    return await reports_service.inventory_report(db, owner["_id"])


@router.get("/{report_name}/pdf")
async def report_pdf(
    report_name: str,
    date_from: str = "",
    date_to: str = "",
    owner: dict = Depends(require_owner),
):
    start, end = await _range(date_from, date_to)
    summary_lines: list = []
    if report_name == "sales":
        data = await reports_service.sales_report(db, owner["_id"], start, end)
        headers = ["Invoice", "Date", "Customer", "Payment", "Items", "Total"]
        rows = [
            [r["invoice_number"], str(r.get("sale_date", ""))[:10], r.get("customer_name", ""),
             r.get("payment_method", ""), str(len(r.get("items", []))), f"{r.get('total_amount', 0):.2f}"]
            for r in data["rows"]
        ]
        s = data["summary"]
        summary_lines = [
            f"Orders: {s['orders']}   Revenue: Rs {s['revenue']:.2f}   COGS: Rs {s['cogs']:.2f}   Gross Profit: Rs {s['gross_profit']:.2f}"
        ]
        title = "Sales Report"
    elif report_name == "purchases":
        data = await reports_service.purchases_report(db, owner["_id"], start, end)
        headers = ["Invoice", "Date", "Supplier", "Items", "Total"]
        rows = [
            [r["invoice_number"], str(r.get("purchase_date", ""))[:10], r.get("supplier_name", ""),
             str(len(r.get("items", []))), f"{r.get('total_amount', 0):.2f}"]
            for r in data["rows"]
        ]
        summary_lines = [f"Purchases: {data['summary']['purchases']}   Total Amount: Rs {data['summary']['total_amount']:.2f}"]
        title = "Purchase Report"
    elif report_name == "expenses":
        data = await reports_service.expenses_report(db, owner["_id"], start, end)
        headers = ["Date", "Category", "Description", "Amount"]
        rows = [
            [str(r.get("expense_date", ""))[:10], r.get("category", ""), r.get("description", ""), f"{r.get('amount', 0):.2f}"]
            for r in data["rows"]
        ]
        summary_lines = [f"Expense Count: {data['summary']['count']}   Total: Rs {data['summary']['total']:.2f}"]
        title = "Expense Report"
    elif report_name == "profit":
        data = await reports_service.profit_report(db, owner["_id"], start, end)
        headers = ["Month", "Revenue", "COGS", "Gross Profit", "Expenses", "Net Profit"]
        rows = [
            [r["month"], f"{r['revenue']:.2f}", f"{r['cogs']:.2f}", f"{r['gross_profit']:.2f}",
             f"{r['expenses']:.2f}", f"{r['net_profit']:.2f}"]
            for r in data["monthly"]
        ]
        s = data["summary"]
        summary_lines = [
            f"Revenue: Rs {s['revenue']:.2f}   COGS: Rs {s['cogs']:.2f}   Gross Profit: Rs {s['gross_profit']:.2f}",
            f"Operating Expenses: Rs {s['operating_expenses']:.2f}   Net Profit: Rs {s['net_profit']:.2f}",
        ]
        title = "Profit Report"
    elif report_name == "inventory":
        data = await reports_service.inventory_report(db, owner["_id"])
        headers = ["Product", "Category", "Brand", "Qty", "Avg Cost", "Stock Value"]
        rows = [
            [r.get("name", ""), r.get("category", ""), r.get("brand", ""), str(r.get("quantity", 0)),
             f"{r.get('avg_cost', 0):.2f}", f"{(r.get('quantity', 0) or 0) * (r.get('avg_cost', 0) or 0):.2f}"]
            for r in data["rows"]
        ]
        s = data["summary"]
        summary_lines = [
            f"Products: {s['products']}   Stock Value: Rs {s['stock_value']:.2f}   Low Stock: {s['low_stock']}"
        ]
        title = "Inventory Report"
    else:
        raise HTTPException(status_code=404, detail="Unknown report type")

    subtitle = f"{title} - {(owner.get('shop') or {}).get('name', 'Krushi Kendra')} | Range: {str(data.get('from', ''))[:10]} to {str(data.get('to', ''))[:10]}"
    content = pdf.build_report_pdf(title, subtitle, headers, rows, summary_lines)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{report_name}-report.pdf"'
    })
