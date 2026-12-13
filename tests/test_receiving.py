"""Offline tests: no API key or network needed.  Run with:  python -m pytest"""
import pytest

from receiving import PurchaseOrder, receiving_pdf_bytes, record_identifier, with_us_foods_po
from receiving.extract import ExtractionError, clean_api_key, extract_order


def sample_order(n_items=3, **overrides):
    items = [
        {"quantity": 2, "description": f"Item {i}", "unit": "CS", "item_code": f"{1000+i}",
         "unit_price": 10.0, "amount": 20.0, "is_non_order_guide": i == 0, "note": None}
        for i in range(n_items)
    ]
    data = {
        "vendor": "US Foods", "vendor_account_number": "123", "vendor_order_number": "ORD-1",
        "order_date": "2026-12-10", "expected_delivery_date": "2026-12-15",
        "order_contact_name": None, "order_contact_phone": None, "order_contact_email": None,
        "customer_name": "Warren's Seafood & More", "delivery_address": "11 Water St, Kittery, ME",
        "expected_units": 2 * n_items, "subtotal": 20.0 * n_items, "total": 20.0 * n_items,
        "final_prices_note": None, "source_document": "test.pdf", "items": items,
    }
    data.update(overrides)
    return PurchaseOrder.model_validate(data)


def test_clean_order_has_no_warnings():
    assert sample_order().validation_warnings() == []


def test_mismatch_is_flagged():
    assert sample_order(expected_units=99).validation_warnings()


def test_us_foods_po():
    assert with_us_foods_po(sample_order()).purchase_order_number == "US-61215"


@pytest.mark.parametrize("n", [3, 40, 120])
def test_pdf_builds(n):
    pdf = receiving_pdf_bytes(with_us_foods_po(sample_order(n)))
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000


def test_identifier_is_filename_safe():
    assert record_identifier(sample_order(vendor="Sysco", vendor_order_number="A/B 7")) == "A_B_7"


def test_clean_api_key():
    assert clean_api_key('  "sk-abc"\r\nsk-abc\n') == "sk-abc"


def test_rejects_non_pdf():
    with pytest.raises(ExtractionError):
        extract_order(b"hello", "x.pdf", api_key="k", model="m")
