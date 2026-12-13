"""Printable landscape receiving record (same layout as the Colab version)."""
from __future__ import annotations

import io
import math
import re
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import BinaryIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from .models import PurchaseOrder, as_decimal

NAVY = colors.HexColor("#173B57")
TEAL = colors.HexColor("#2B7A78")
PALE_TEAL = colors.HexColor("#E7F2F1")
PALE_BLUE = colors.HexColor("#EEF4F7")
INK = colors.HexColor("#1D2933")
MID = colors.HexColor("#5B6975")
GRID = colors.HexColor("#BBC8CF")
ALERT = colors.HexColor("#F4E6C6")


SMALL = ParagraphStyle(
    "small", fontName="Helvetica", fontSize=6.7, leading=7.4, textColor=INK
)
SMALL_BOLD = ParagraphStyle("small_bold", parent=SMALL, fontName="Helvetica-Bold")
SMALL_CENTER = ParagraphStyle("small_center", parent=SMALL, alignment=TA_CENTER)
SMALL_RIGHT = ParagraphStyle("small_right", parent=SMALL, alignment=TA_RIGHT)
LABEL = ParagraphStyle(
    "label", fontName="Helvetica-Bold", fontSize=6.4, leading=7.4, textColor=MID
)
VALUE = ParagraphStyle(
    "value", fontName="Helvetica-Bold", fontSize=8, leading=9, textColor=INK
)
FOOT = ParagraphStyle(
    "foot", fontName="Helvetica", fontSize=6.3, leading=7.4, textColor=MID
)


def p(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def rich(text: str, style: ParagraphStyle) -> Paragraph:
    """Paragraph helper for trusted markup authored in this file."""
    return Paragraph(text, style)


def money(value: float | int | str | Decimal) -> str:
    return f"${as_decimal(value):,.2f}"


def quantity(value: float) -> str:
    number = as_decimal(value)
    return str(int(number)) if number == number.to_integral_value() else format(number, "f")


def internal_record_number(order: PurchaseOrder) -> str:
    if order.purchase_order_number:
        return order.purchase_order_number
    vendor_order = re.sub(r"[^A-Za-z0-9]+", "", order.vendor_order_number.upper())
    return f"WR-{order.expected_delivery_date:%Y-%m%d}-{vendor_order}"


def display_date(value) -> str:
    months = [
        "Jan.", "Feb.", "Mar.", "Apr.", "May", "June",
        "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.",
    ]
    return f"{value.strftime('%a.')}, {months[value.month - 1]} {value.day}, {value.year}"


def _draw_page(canvas, doc):
    width, height = landscape(letter)
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, height - 0.16 * inch, width, 0.16 * inch, fill=1, stroke=0)
    canvas.setStrokeColor(GRID)
    canvas.setLineWidth(0.45)
    canvas.line(0.38 * inch, 0.31 * inch, width - 0.38 * inch, 0.31 * inch)
    canvas.setFillColor(MID)
    canvas.setFont("Helvetica", 6.5)
    canvas.drawString(
        0.38 * inch,
        0.16 * inch,
        "INTERNAL RECEIVING RECORD - NOT A VENDOR-ISSUED PURCHASE ORDER",
    )
    canvas.drawRightString(
        width - 0.38 * inch,
        0.16 * inch,
        f"Order {doc.vendor_order_number}  |  PO {doc.purchase_order_number}  |  Page {doc.page}"
        if doc.purchase_order_number else
        f"Order {doc.vendor_order_number}  |  Page {doc.page}",
    )
    canvas.restoreState()


def _first_page_header(order: PurchaseOrder) -> list:
    brand = Table(
        [[
            rich(
                "WARREN'S SEAFOOD &amp; MORE",
                ParagraphStyle(
                    "brand",
                    fontName="Helvetica-Bold",
                    fontSize=16,
                    leading=17,
                    textColor=NAVY,
                ),
            ),
            rich(
                "INTERNAL PURCHASE / RECEIVING RECORD",
                ParagraphStyle(
                    "doc_title",
                    fontName="Helvetica-Bold",
                    fontSize=12,
                    leading=13,
                    alignment=TA_RIGHT,
                    textColor=TEAL,
                ),
            ),
        ]],
        colWidths=[5.6 * inch, 4.65 * inch],
    )
    brand.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LINEBELOW", (0, 0), (-1, -1), 1.2, TEAL),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    vendor = order.vendor
    if order.vendor_account_number:
        vendor += f" (Acct. {order.vendor_account_number})"
    contact = order.order_contact_name or "Not listed"
    if order.order_contact_phone:
        contact += f" | {order.order_contact_phone}"
    meta = [
        [p("VENDOR", LABEL), p(vendor, VALUE), p("VENDOR ORDER #", LABEL), p(order.vendor_order_number, VALUE), p("WARREN'S PO #" if order.purchase_order_number else "INTERNAL RECORD #", LABEL), p(internal_record_number(order), VALUE)],
        [p("DELIVERY TO", LABEL), p(order.customer_name, VALUE), p("EXPECTED DELIVERY", LABEL), p(display_date(order.expected_delivery_date), VALUE), p("ORDER CONTACT", LABEL), p(contact, VALUE)],
        [p("ADDRESS", LABEL), p(order.delivery_address, VALUE), p("EXPECTED UNITS", LABEL), p(quantity(order.expected_units), VALUE), p("EXPECTED TOTAL", LABEL), p(money(order.total), VALUE)],
    ]
    meta_table = Table(
        meta,
        colWidths=[0.83*inch, 2.25*inch, 0.98*inch, 1.75*inch, 0.95*inch, 3.49*inch],
        rowHeights=[0.25*inch] * 3,
    )
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE_BLUE),
        ("BOX", (0, 0), (-1, -1), 0.6, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))

    instruction = Table([[
        rich(
            "<b>RECEIVER:</b> Enter the actual quantity received, mark OK if quantity and "
            "condition match, and describe shortages, overages, damage, substitutions, or "
            "rejected items in Issue / Notes.",
            ParagraphStyle(
                "instruction", fontName="Helvetica", fontSize=7.2, leading=8.5, textColor=INK
            ),
        )
    ]], colWidths=[10.25*inch])
    instruction.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE_TEAL),
        ("BOX", (0, 0), (-1, -1), 0.7, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return [
        brand,
        Spacer(1, 0.08*inch),
        meta_table,
        Spacer(1, 0.08*inch),
        instruction,
        Spacer(1, 0.08*inch),
    ]


def _continuation_header() -> list:
    table = Table([[
        rich(
            "WARREN'S SEAFOOD &amp; MORE",
            ParagraphStyle("brand2", fontName="Helvetica-Bold", fontSize=11, textColor=NAVY),
        ),
        p(
            "RECEIVING DETAIL - CONTINUED",
            ParagraphStyle(
                "cont", fontName="Helvetica-Bold", fontSize=9, alignment=TA_RIGHT, textColor=TEAL
            ),
        ),
    ]], colWidths=[5.1*inch, 5.15*inch])
    table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 1, TEAL),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return [table, Spacer(1, 0.06*inch)]


def _items_table(items, start_number: int) -> Table:
    headers = [
        "#", "Ordered", "Received", "Item description", "Item code", "Unit",
        "Expected price", "Expected total", "OK", "Issue / Notes",
    ]
    data = [[
        p(
            heading,
            ParagraphStyle(
                f"th{i}", fontName="Helvetica-Bold", fontSize=6.1, leading=6.8,
                alignment=TA_CENTER, textColor=colors.white,
            ),
        )
        for i, heading in enumerate(headers)
    ]]
    for row_number, item in enumerate(items, start_number):
        description = escape(item.description) + (" *" if item.is_non_order_guide else "")
        special_notes = []
        if item.note and item.note != "Non-order guide":
            special_notes = [
                part.strip() for part in item.note.split("|")
                if part.strip().startswith("Ordered ") or "Price shown" in part
            ]
        if special_notes:
            description += (
                '<br/><font color="#5B6975" size="5.6">'
                f'{escape(" | ".join(special_notes))}</font>'
            )
        data.append([
            p(row_number, SMALL_CENTER),
            p(quantity(item.quantity), SMALL_CENTER),
            "",
            rich(description, SMALL_BOLD),
            p(item.item_code, SMALL_CENTER),
            p(item.unit, SMALL_CENTER),
            p(money(item.unit_price), SMALL_RIGHT),
            p(money(item.amount), SMALL_RIGHT),
            "",
            "",
        ])
    widths = [0.24, 0.43, 0.48, 2.68, 0.60, 0.43, 0.78, 0.80, 0.33, 2.36]
    table = Table(
        data,
        colWidths=[width*inch for width in widths],
        rowHeights=[0.24*inch] + [
            (0.25 if item.note and item.note != "Non-order guide" else 0.165) * inch
            for item in items
        ],
        repeatRows=1,
    )
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("BACKGROUND", (2, 1), (2, -1), colors.white),
        ("BACKGROUND", (8, 1), (9, -1), colors.white),
    ]
    for row in range(1, len(data)):
        if row % 2 == 0:
            style.extend([
                ("BACKGROUND", (0, row), (1, row), PALE_BLUE),
                ("BACKGROUND", (3, row), (7, row), PALE_BLUE),
            ])
    table.setStyle(TableStyle(style))
    return table


def _signoff(order: PurchaseOrder) -> KeepTogether:
    summary = Table([[
        p("EXPECTED SUMMARY", SMALL_BOLD),
        p(f"{len(order.items)} line items", SMALL_CENTER),
        p(f"{quantity(order.expected_units)} units", SMALL_CENTER),
        p(money(order.total), SMALL_RIGHT),
        p(order.final_prices_note or "Compare expected prices with the final supplier invoice.", FOOT),
    ]], colWidths=[1.25*inch, 1.05*inch, 0.8*inch, 1.05*inch, 6.1*inch], rowHeights=[0.25*inch])
    summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ALERT),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#C5A45D")),
        ("INNERGRID", (0, 0), (3, 0), 0.35, colors.HexColor("#C5A45D")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    fields = [
        [p("Receiver name", LABEL), "", p("Arrival time", LABEL), "", p("Delivery ticket / invoice #", LABEL), ""],
        [p("Temperature / condition issues", LABEL), "", "", "", p("Items rejected / returned", LABEL), ""],
        [p("Receiver signature", LABEL), "", p("Date", LABEL), "", p("Manager review", LABEL), p("[ ] No     [ ] Yes", SMALL)],
    ]
    form = Table(
        fields,
        colWidths=[w*inch for w in [0.88, 2.10, 0.72, 1.10, 1.20, 4.25]],
        rowHeights=[0.25*inch, 0.30*inch, 0.25*inch],
    )
    form.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("SPAN", (1, 1), (3, 1)),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("BACKGROUND", (0, 0), (0, -1), PALE_BLUE),
        ("BACKGROUND", (2, 0), (2, 0), PALE_BLUE),
        ("BACKGROUND", (4, 0), (4, -1), PALE_BLUE),
    ]))
    prefix = "* Non-order-guide item. " if any(item.is_non_order_guide for item in order.items) else ""
    source_note = (
        prefix + "Expected prices came from the order confirmation and should "
        f"be compared with the final supplier invoice. Source: {order.source_document}"
    )
    return KeepTogether([
        summary,
        Spacer(1, 0.06*inch),
        form,
        Spacer(1, 0.04*inch),
        p(source_note, FOOT),
    ])


def _page_chunks(order: PurchaseOrder) -> list[list]:
    items = order.items
    if len(items) <= 28:
        return [items]

    page_count = max(2, 1 + math.ceil((len(items) - 33) / 35))
    base, extra = divmod(len(items), page_count)
    counts = [base + (1 if i < extra else 0) for i in range(page_count)]
    if counts[0] > 33:
        overflow = counts[0] - 33
        counts[0] = 33
        for i in range(1, len(counts)):
            room = 35 - counts[i]
            moved = min(room, overflow)
            counts[i] += moved
            overflow -= moved
            if not overflow:
                break

    chunks, start = [], 0
    for count in counts:
        chunks.append(items[start:start+count])
        start += count
    return chunks


def create_receiving_pdf(order: PurchaseOrder, output: str | Path | BinaryIO):
    """Write the receiving record to a file path or a writable binary stream."""
    if isinstance(output, (str, Path)):
        output = Path(output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        target = str(output)
    else:
        target = output
    doc = BaseDocTemplate(
        target,
        pagesize=landscape(letter),
        leftMargin=0.38*inch,
        rightMargin=0.38*inch,
        topMargin=0.27*inch,
        bottomMargin=0.40*inch,
        title=(
            "Warren's Seafood & More - Receiving Record "
            f"{order.purchase_order_number or order.vendor_order_number}"
        ),
        author="Warren's Seafood & More",
        subject="Internal receiving record generated from a supplier order confirmation",
    )
    doc.vendor_order_number = order.vendor_order_number
    doc.purchase_order_number = order.purchase_order_number
    frame = Frame(
        doc.leftMargin, doc.bottomMargin, doc.width, doc.height,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    doc.addPageTemplates([PageTemplate(id="Receiving", frames=[frame], onPage=_draw_page)])

    chunks = _page_chunks(order)
    story = []
    row_number = 1
    for page_index, chunk in enumerate(chunks):
        if page_index:
            story.append(PageBreak())
            story.extend(_continuation_header())
        else:
            story.extend(_first_page_header(order))
        story.append(_items_table(chunk, row_number))
        row_number += len(chunk)
        if page_index == len(chunks) - 1:
            story.append(Spacer(1, 0.05*inch))
            story.append(_signoff(order))
    doc.build(story)
    return output


def receiving_pdf_bytes(order: PurchaseOrder) -> bytes:
    """Build the receiving record in memory and return the PDF bytes."""
    buffer = io.BytesIO()
    create_receiving_pdf(order, buffer)
    return buffer.getvalue()


def record_identifier(order: PurchaseOrder) -> str:
    """Filesystem-safe identifier used in download file names."""
    identifier = order.purchase_order_number or order.vendor_order_number
    return re.sub(r"[^A-Za-z0-9._-]+", "_", identifier).strip("._") or "order"
