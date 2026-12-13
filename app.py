"""Warren's Receiving Record - web app.

Run locally:   streamlit run app.py
Settings come from environment variables or .streamlit/secrets.toml:
    OPENROUTER_API_KEY  (required)  your OpenRouter key - never put it in the code
    APP_PASSWORD        (recommended) staff password so strangers can't spend your credit
    OPENROUTER_MODEL    (optional)  defaults to openai/gpt-5.6-luna
"""
from __future__ import annotations

import hmac
import math
import os

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from receiving import (
    ExtractionError,
    PurchaseOrder,
    extract_order,
    receiving_pdf_bytes,
    record_identifier,
    with_us_foods_po,
)

DEFAULT_MODEL = "openai/gpt-5.6-luna"
MAX_UPLOAD_MB = 20

st.set_page_config(page_title="Warren's Receiving Record", page_icon="🦞", layout="wide")


def setting(name: str, default: str | None = None) -> str | None:
    """Read a setting from the environment first, then Streamlit secrets."""
    value = os.environ.get(name)
    if value:
        return value
    try:
        return st.secrets.get(name, default)
    except Exception:  # no secrets file present
        return default


# ---------------------------------------------------------------- password gate
def require_password() -> None:
    password = setting("APP_PASSWORD")
    if not password or st.session_state.get("authenticated"):
        return
    st.title("Warren's Receiving Record")
    entered = st.text_input("Staff password", type="password")
    if entered:
        if hmac.compare_digest(entered.encode(), str(password).encode()):
            st.session_state["authenticated"] = True
            st.rerun()
        st.error("Incorrect password.")
    st.stop()


require_password()

api_key = setting("OPENROUTER_API_KEY")
model = setting("OPENROUTER_MODEL", DEFAULT_MODEL)

# ---------------------------------------------------------------- header
st.title("Warren's Receiving Record")
st.caption(
    "Upload a supplier order confirmation PDF. Review what was read, fix anything that "
    "doesn't match the PDF, then download the printable receiving record."
)
if not api_key:
    st.error(
        "The OpenRouter API key isn't set up. Add OPENROUTER_API_KEY to the app's "
        "secrets (see README)."
    )
    st.stop()

with st.sidebar:
    st.subheader("Settings")
    scanned = st.toggle(
        "Scanned or photo PDF",
        value=False,
        help="Leave off for PDFs saved from email (free text reader). Turn on for "
        "scans or phone photos (uses OCR, small extra charge).",
    )
    use_strict = st.toggle("Strict schema", value=False, help="Leave off unless told otherwise.")
    auto_us_foods = st.toggle(
        "Auto PO for US Foods", value=True, help="Creates US-YMMDD from the delivery date if missing."
    )
    st.caption(f"Model: `{model}`")

# ---------------------------------------------------------------- step 1: upload
uploaded = st.file_uploader("Order confirmation PDF", type=["pdf"])
if uploaded is None:
    st.session_state.pop("order", None)
    st.stop()

if uploaded.size > MAX_UPLOAD_MB * 1024 * 1024:
    st.error(f"That file is over {MAX_UPLOAD_MB} MB. Please upload a smaller PDF.")
    st.stop()

file_key = f"{uploaded.name}:{uploaded.size}"
if st.session_state.get("file_key") != file_key:
    st.session_state["file_key"] = file_key
    st.session_state.pop("order", None)

if "order" not in st.session_state:
    if st.button("Read order", type="primary"):
        with st.spinner("Reading the order… this can take up to a minute."):
            try:
                order, diagnostics = extract_order(
                    uploaded.getvalue(),
                    uploaded.name,
                    api_key=api_key,
                    model=model,
                    pdf_engine="mistral-ocr" if scanned else "pdf-text",
                    use_strict_schema=use_strict,
                )
            except ExtractionError as exc:
                st.error(str(exc))
                st.stop()
        if auto_us_foods:
            order = with_us_foods_po(order)
        st.session_state["order"] = order.model_dump(mode="json")
        st.session_state["diagnostics"] = diagnostics
        st.rerun()
    st.stop()

# ---------------------------------------------------------------- step 2: review
data = st.session_state["order"]
st.subheader("Check the order against the PDF")

c1, c2, c3 = st.columns(3)
vendor = c1.text_input("Vendor", data["vendor"])
vendor_order_number = c2.text_input("Vendor order #", data["vendor_order_number"])
po_number = c3.text_input("Warren's PO # (optional)", data.get("purchase_order_number") or "")
c4, c5, c6 = st.columns(3)
delivery_date = c4.date_input("Expected delivery", pd.to_datetime(data["expected_delivery_date"]).date())
expected_units = c5.number_input("Expected units", value=float(data["expected_units"]), min_value=0.0)
total = c6.number_input("Expected total ($)", value=float(data["total"]), min_value=0.0, format="%.2f")

items_df = st.data_editor(
    pd.DataFrame(data["items"]),
    num_rows="dynamic",
    width="stretch",
    column_config={
        "quantity": st.column_config.NumberColumn("Qty", min_value=0),
        "description": st.column_config.TextColumn("Description", width="large"),
        "unit": "Unit",
        "item_code": "Code",
        "unit_price": st.column_config.NumberColumn("Unit price", format="$%.2f", min_value=0),
        "amount": st.column_config.NumberColumn("Amount", format="$%.2f", min_value=0),
        "is_non_order_guide": st.column_config.CheckboxColumn("Non-order guide"),
        "note": "Note",
    },
    key=f"items_{file_key}",
)


def _clean(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return value


items = []
for row in items_df.to_dict("records"):
    row = {k: _clean(v) for k, v in row.items()}
    if not row.get("description"):
        continue  # skip blank rows added in the editor
    row["is_non_order_guide"] = bool(row.get("is_non_order_guide"))
    row["note"] = row.get("note") or None
    for text_field in ("unit", "item_code"):
        row[text_field] = str(row.get(text_field) or "")
    items.append(row)

try:
    order = PurchaseOrder.model_validate({
        **data,
        "vendor": vendor,
        "vendor_order_number": vendor_order_number,
        "purchase_order_number": po_number.strip() or None,
        "expected_delivery_date": delivery_date,
        "expected_units": expected_units,
        "total": total,
        "items": items,
    })
except ValidationError as exc:
    st.error(f"Some values aren't valid yet: {exc.errors()[0]['msg']}")
    st.stop()

warnings = order.validation_warnings()
if warnings:
    st.warning("**Review before printing:**\n\n" + "\n".join(f"- {w}" for w in warnings))
else:
    st.success("Line quantities and amounts reconcile.")

# ---------------------------------------------------------------- step 3: download
ident = record_identifier(order)
d1, d2, d3 = st.columns([2, 2, 1])
d1.download_button(
    "Download receiving record (PDF)",
    data=receiving_pdf_bytes(order),
    file_name=f"Warrens_Receiving_Record_{ident}.pdf",
    mime="application/pdf",
    type="primary",
)
d2.download_button(
    "Download extracted data (JSON)",
    data=order.model_dump_json(indent=2),
    file_name=f"Extracted_Order_{ident}.json",
    mime="application/json",
)
if d3.button("Start over"):
    for key in ("order", "diagnostics", "file_key"):
        st.session_state.pop(key, None)
    st.rerun()

with st.expander("Details"):
    st.json(st.session_state.get("diagnostics", {}))
