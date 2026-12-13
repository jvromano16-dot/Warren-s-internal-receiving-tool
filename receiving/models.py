"""Data model for a supplier order confirmation, plus review checks."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


def as_decimal(value: float | int | str) -> Decimal:
    """Convert API numbers to Decimal without inheriting binary-float noise."""
    return Decimal(str(value))


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: float = Field(ge=0, description="Quantity exactly as shown in the document")
    description: str
    unit: str
    item_code: str
    unit_price: float = Field(ge=0)
    amount: float = Field(ge=0, description="Printed extended amount; do not recalculate")
    is_non_order_guide: bool
    note: Optional[str]


class PurchaseOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor: str
    vendor_account_number: Optional[str]
    vendor_order_number: str
    purchase_order_number: Optional[str] = None
    order_date: Optional[date]
    expected_delivery_date: date
    order_contact_name: Optional[str]
    order_contact_phone: Optional[str]
    order_contact_email: Optional[str]
    customer_name: str
    delivery_address: str
    expected_units: float
    subtotal: Optional[float] = None
    total: float
    final_prices_note: Optional[str]
    source_document: str
    items: list[OrderItem] = Field(min_length=1)

    def validation_warnings(self) -> list[str]:
        """Return review warnings without silently changing supplier data."""
        warnings: list[str] = []
        quantity_sum = sum(as_decimal(item.quantity) for item in self.items)
        printed_units = as_decimal(self.expected_units)
        if abs(quantity_sum - printed_units) > Decimal("0.001"):
            warnings.append(
                f"Line quantities total {quantity_sum}, but the document reports "
                f"{printed_units} expected units."
            )

        if self.subtotal is not None:
            amount_sum = sum(as_decimal(item.amount) for item in self.items)
            printed_subtotal = as_decimal(self.subtotal)
            if abs(amount_sum - printed_subtotal) > Decimal("0.02"):
                warnings.append(
                    f"Line amounts total ${amount_sum:,.2f}, but the recorded subtotal is "
                    f"${printed_subtotal:,.2f}."
                )

        prices_are_estimates = bool(
            self.final_prices_note and "estimate" in self.final_prices_note.lower()
        )
        if not prices_are_estimates:
            for item in self.items:
                calculated = as_decimal(item.quantity) * as_decimal(item.unit_price)
                printed = as_decimal(item.amount)
                if abs(calculated - printed) > Decimal("0.10"):
                    warnings.append(
                        f"Item {item.item_code} ({item.description}) has a printed amount of "
                        f"${printed:,.2f}, versus ${calculated:,.2f} from displayed quantity x price."
                    )
        return warnings


def with_us_foods_po(order: PurchaseOrder) -> PurchaseOrder:
    """If a US Foods order has no PO number, create US-YMMDD from the delivery date."""
    if order.purchase_order_number or "us foods" not in order.vendor.lower():
        return order
    d = order.expected_delivery_date
    return order.model_copy(
        update={"purchase_order_number": f"US-{str(d.year)[-1]}{d.month:02d}{d.day:02d}"}
    )
