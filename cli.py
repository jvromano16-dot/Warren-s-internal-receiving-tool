"""Command-line version: turn one or more order PDFs into receiving records.

    python cli.py path/to/order.pdf [more.pdf ...] [--out output_folder] [--scanned]

Reads OPENROUTER_API_KEY (and optional OPENROUTER_MODEL) from the environment
or from a .env file in this folder.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from receiving import ExtractionError, create_receiving_pdf, extract_order, record_identifier, with_us_foods_po


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--scanned", action="store_true", help="use OCR for scanned/photo PDFs")
    parser.add_argument("--model", default=os.environ.get("OPENROUTER_MODEL", "openai/gpt-5.6-luna"))
    parser.add_argument("--no-us-foods-po", action="store_true")
    args = parser.parse_args()

    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        print("Set OPENROUTER_API_KEY in your environment or a .env file.", file=sys.stderr)
        return 2

    failures = 0
    for pdf in args.pdfs:
        try:
            order, diag = extract_order(
                pdf.read_bytes(), pdf.name, api_key=api_key, model=args.model,
                pdf_engine="mistral-ocr" if args.scanned else "pdf-text",
            )
        except (OSError, ExtractionError) as exc:
            print(f"[FAILED] {pdf.name}: {exc}", file=sys.stderr)
            failures += 1
            continue
        if not args.no_us_foods_po:
            order = with_us_foods_po(order)
        ident = record_identifier(order)
        out_pdf = create_receiving_pdf(order, args.out / f"Warrens_Receiving_Record_{ident}.pdf")
        (args.out / f"Extracted_Order_{ident}.json").write_text(order.model_dump_json(indent=2), encoding="utf-8")
        print(f"[OK] {pdf.name} -> {out_pdf.name}  ({len(order.items)} items, ${order.total:,.2f})")
        for warning in order.validation_warnings():
            print(f"     review: {warning}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
