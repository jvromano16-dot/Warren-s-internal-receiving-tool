"""Send an order PDF to OpenRouter and get back a validated PurchaseOrder.

Works on raw PDF bytes, so it runs the same in the web app, the command line,
or anywhere else. The API key is passed in by the caller; nothing here reads
or stores it.
"""
from __future__ import annotations

import base64
import json
import re

import requests
from pydantic import ValidationError

from .models import PurchaseOrder

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

SYSTEM_PROMPT = """You extract restaurant supplier order confirmations into structured data.
Accuracy is more important than inference. Extract only information explicitly present in the
document. Preserve vendor wording, item order, item codes, quantities, units, displayed unit
prices, and displayed extended amounts. Do not correct arithmetic or replace displayed amounts
with your own calculations. Include every line item exactly once. Use null for information that
is not present. Mark a line as non-order-guide only when the document labels it that way.
Dates must use ISO format YYYY-MM-DD. Return one JSON object only, with no Markdown fences or
commentary, matching the schema supplied in the user message."""


class ExtractionError(RuntimeError):
    """Raised with a message that is safe to show to the user (never contains the key)."""


def clean_api_key(raw: str | None) -> str:
    """Strip whitespace, quotes and accidental duplicate pasted lines from a key."""
    if not raw:
        return ""
    lines = [ln.strip().strip('"').strip("'") for ln in raw.replace("\r", "\n").split("\n")]
    lines = [ln for ln in lines if ln]
    return lines[0] if lines else ""


def _message_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content if isinstance(part, dict))
    raise ExtractionError("OpenRouter returned an unsupported message format.")


def strict_output_schema() -> dict:
    """Build a conservative strict-output schema for the optional strict mode."""
    schema = PurchaseOrder.model_json_schema()
    unsupported = {
        "default", "format", "minimum", "maximum", "exclusiveMinimum",
        "exclusiveMaximum", "multipleOf", "minItems", "maxItems",
        "uniqueItems", "minLength", "maxLength", "pattern",
    }

    def clean(value):
        if isinstance(value, dict):
            for key in list(value):
                if key in unsupported:
                    value.pop(key, None)
            properties = value.get("properties")
            if isinstance(properties, dict):
                value["required"] = list(properties)
                value["additionalProperties"] = False
            for child in value.values():
                clean(child)
        elif isinstance(value, list):
            for child in value:
                clean(child)

    clean(schema)
    return schema


def _error_message(response: requests.Response) -> str:
    try:
        error = response.json().get("error", {})
        detail = error.get("message") or json.dumps(error)
    except ValueError:
        detail = response.text
    detail = str(detail).strip()[:3000]
    hints = {
        401: "Check that the OpenRouter key in the app's secrets is correct.",
        402: "Check the OpenRouter account credit/billing balance.",
        403: "The key or account is not allowed to use this model.",
        404: (
            "No compatible endpoint was found. Leave strict schema off, confirm the "
            "model name, or try openai/gpt-4o-mini."
        ),
        429: "The account or model is rate-limited; wait briefly and retry.",
    }
    hint = hints.get(response.status_code, "See the OpenRouter message above for details.")
    return f"OpenRouter HTTP {response.status_code}: {detail}\n\nSuggested check: {hint}"


def extract_order(
    pdf_bytes: bytes,
    filename: str,
    api_key: str,
    model: str,
    pdf_engine: str = "pdf-text",
    use_strict_schema: bool = False,
    timeout_seconds: int = 300,
) -> tuple[PurchaseOrder, dict]:
    """Extract one order PDF. Returns (order, diagnostics)."""
    if not pdf_bytes.startswith(b"%PDF"):
        raise ExtractionError(f"{filename} does not look like a PDF file.")
    key = clean_api_key(api_key)
    if not key:
        raise ExtractionError("No OpenRouter API key is configured.")

    schema = PurchaseOrder.model_json_schema()
    prompt = (
        f"Extract the attached supplier order. Set source_document to {filename!r}.\n\n"
        "Required JSON schema:\n" + json.dumps(schema, indent=2)
    )
    data_url = "data:application/pdf;base64," + base64.b64encode(pdf_bytes).decode("ascii")
    payload = {
        "model": model.strip(),
        "temperature": 0,
        "max_tokens": 12000,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "file", "file": {"filename": filename, "file_data": data_url}},
                ],
            },
        ],
        "plugins": [
            {"id": "file-parser", "pdf": {"engine": pdf_engine}},
            {"id": "response-healing"},
        ],
    }
    if use_strict_schema:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "restaurant_purchase_order",
                "strict": True,
                "schema": strict_output_schema(),
            },
        }
    else:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "X-OpenRouter-Title": "Warren's Receiving Record",
    }
    try:
        response = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=timeout_seconds)
    except requests.RequestException as exc:
        # str(exc) never includes request headers, so the key is not exposed.
        raise ExtractionError(f"Could not reach OpenRouter: {exc}") from exc
    if not response.ok:
        raise ExtractionError(_error_message(response))

    try:
        body = response.json()
        raw = _message_text(body["choices"][0]["message"]["content"]).strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I | re.S)
        order = PurchaseOrder.model_validate(json.loads(raw))
        order = order.model_copy(update={"source_document": filename})
    except (KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
        raise ExtractionError(
            f"OpenRouter answered, but its order JSON did not validate. Details: {exc}"
        ) from exc

    diagnostics = {
        "request_id": body.get("id"),
        "model_used": body.get("model", model),
        "usage": body.get("usage", {}),
    }
    return order, diagnostics
