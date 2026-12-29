"""PDF generation for invoices and reports using ReportLab."""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND = colors.HexColor("#14532D")
ACCENT = colors.HexColor("#16A34A")
LIGHT = colors.HexColor("#DCFCE7")


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="KTitle", parent=styles["Title"], textColor=BRAND, fontSize=20))
    styles.add(ParagraphStyle(name="KSub", parent=styles["Normal"], textColor=colors.HexColor("#0F172A"), fontSize=9))
    styles.add(ParagraphStyle(name="KH", parent=styles["Normal"], textColor=BRAND, fontSize=11, fontName="Helvetica-Bold"))
    return styles


def _table(headers, rows, widths=None):
    data = [headers] + rows
    table = Table(data, colWidths=widths, repeatRows=1)
    style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), BRAND),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ]
    )
    table.setStyle(style)
    return table


def build_report_pdf(title: str, subtitle: str, headers, rows, summary_lines, widths=None) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=title, topMargin=14 * mm, bottomMargin=12 * mm)
    styles = _styles()
    story = [Paragraph("KrushiMitra", styles["KTitle"]), Paragraph(subtitle, styles["KSub"]), Spacer(1, 6)]
    story.append(Spacer(1, 8))
    story.append(_table(headers, rows, widths))
    story.append(Spacer(1, 10))
    for line in summary_lines:
        story.append(Paragraph(line, styles["KH"]))
    doc.build(story)
    return buffer.getvalue()


def build_invoice_pdf(kind: str, doc_data: dict, shop: dict) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=f"{doc_data.get('invoice_number', '')}", topMargin=14 * mm)
    styles = _styles()
    shop_name = (shop or {}).get("name", "Krushi Kendra")
    shop_city = f"{(shop or {}).get('city', '')}, {(shop or {}).get('state', '')}".strip(", ")
    story = [
        Paragraph("KrushiMitra", styles["KTitle"]),
        Paragraph(f"{shop_name} - {shop_city}".strip(" -"), styles["KSub"]),
        Paragraph(f"{kind}: {doc_data.get('invoice_number', '')}", styles["KH"]),
        Spacer(1, 4),
        Paragraph(f"Date: {str(doc_data.get('sale_date') or doc_data.get('purchase_date') or '')[:19]}", styles["KSub"]),
    ]
    party = doc_data.get("customer_name") or doc_data.get("supplier_name")
    if party:
        label = "Customer" if kind == "Sales Invoice" else "Supplier"
        mobile = doc_data.get("customer_mobile", "")
        story.append(Paragraph(f"{label}: {party} {('- ' + mobile) if mobile else ''}", styles["KSub"]))
    story.append(Spacer(1, 8))
    headers = ["#", "Product", "Qty", "Unit Price", "Total"]
    rows = []
    for index, item in enumerate(doc_data.get("items", []), start=1):
        rows.append([
            str(index),
            str(item.get("name", "")),
            str(item.get("quantity", "")),
            f"{item.get('unit_price', 0):.2f}",
            f"{item.get('total', 0):.2f}",
        ])
    story.append(_table(headers, rows, widths=[12 * mm, 70 * mm, 18 * mm, 32 * mm, 32 * mm]))
    story.append(Spacer(1, 10))
    if kind == "Sales Invoice":
        lines = [
            f"Subtotal: {doc_data.get('subtotal', 0):.2f}",
            f"Discount: {doc_data.get('discount', 0):.2f}",
            f"Tax ({doc_data.get('tax_rate', 0)}%): {doc_data.get('tax_amount', 0):.2f}",
            f"Grand Total: {doc_data.get('total_amount', 0):.2f}",
            f"Payment Method: {doc_data.get('payment_method', 'cash')}",
        ]
    else:
        lines = [f"Total Amount: {doc_data.get('total_amount', 0):.2f}", f"Notes: {doc_data.get('notes', '')}"]
    for line in lines:
        story.append(Paragraph(line, styles["KH"]))
    doc.build(story)
    return buffer.getvalue()
