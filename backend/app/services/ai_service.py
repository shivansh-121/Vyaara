"""Confidence-gated AI automation assistant.

Strict compliance boundaries:
- Never invents freight rates, customs requirements, booking confirmations, or BL numbers.
- Never modifies financial or regulatory records automatically.
- Outputs structured fields + missing information + warnings + confidence score.
- Low-confidence or unconfigured provider runs require human review (REVIEW_REQUIRED).
"""

import io
import json
import re
from decimal import Decimal
from pathlib import Path

import httpx
from pypdf import PdfReader

from app.core.config import get_settings

_HS_RE = re.compile(r"\b(\d{6,8})\b")
_WEIGHT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:kgs?|kilograms?)", re.IGNORECASE)
_CBM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:cbm|m3)", re.IGNORECASE)
_INCOTERM_RE = re.compile(r"\b(EXW|FCA|FOB|CFR|CIF|DAP|DDP)\b", re.IGNORECASE)
_CONT_RE = re.compile(r"\b(20GP|40GP|40HC|20RF|40RF)\b", re.IGNORECASE)


def triage_enquiry_text(raw_text: str) -> dict:
    """Extract enquiry metadata and missing information with strict confidence gating."""
    settings = get_settings()

    if settings.ai_provider == "openai_compatible" and settings.ai_api_key and settings.ai_base_url:
        try:
            resp = httpx.post(
                f"{settings.ai_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                json={
                    "model": settings.ai_model or "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Extract only explicitly stated freight enquiry fields as JSON with keys: "
                                "extracted_fields, missing_fields, warnings, confidence_score (0..1). "
                                "NEVER invent rates, HS codes, weights, BL numbers, or customs clearances."
                            ),
                        },
                        {"role": "user", "content": raw_text},
                    ],
                    "temperature": 0,
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
            return {
                "model_name": settings.ai_model or "openai_compatible",
                "confidence_score": Decimal(str(parsed.get("confidence_score", "0.5000"))).quantize(Decimal("0.0001")),
                "extracted_fields": parsed.get("extracted_fields", {}),
                "missing_fields": parsed.get("missing_fields", []),
                "warnings": parsed.get("warnings", []),
            }
        except Exception as exc:
            # Fail safely to deterministic parser while flagging AI fallback
            fallback = _deterministic_extract(raw_text)
            fallback["warnings"].append(f"External AI provider call failed ({exc}); deterministic parser used.")
            return fallback

    return _deterministic_extract(raw_text)


def _deterministic_extract(raw_text: str) -> dict:
    extracted: dict[str, object] = {}
    missing: list[str] = []
    warnings: list[str] = [
        "External AI provider not configured (AI_PROVIDER=disabled); deterministic field scan applied. Human verification required."
    ]

    hs = _HS_RE.search(raw_text)
    if hs:
        extracted["hs_code"] = hs.group(1)
    else:
        missing.append("hs_code")

    wt = _WEIGHT_RE.search(raw_text)
    if wt:
        extracted["gross_weight_kg"] = wt.group(1)
    else:
        missing.append("gross_weight_kg")

    cbm = _CBM_RE.search(raw_text)
    if cbm:
        extracted["volume_cbm"] = cbm.group(1)

    inc = _INCOTERM_RE.search(raw_text)
    if inc:
        extracted["incoterm"] = inc.group(1).upper()
    else:
        missing.append("incoterm")

    cont = _CONT_RE.search(raw_text)
    if cont:
        extracted["container_type"] = cont.group(1).upper()
    else:
        missing.append("container_type")

    if "dg" in raw_text.lower() or "hazard" in raw_text.lower() or "imdg" in raw_text.lower():
        extracted["possible_dangerous_goods"] = True
        warnings.append("Potential Dangerous Goods keyword detected; obtain MSDS & UN/IMDG class.")

    return {
        "model_name": "deterministic_assistant_no_llm_key",
        "confidence_score": Decimal("0.6500"),
        "extracted_fields": extracted,
        "missing_fields": missing,
        "warnings": warnings,
    }


def extract_text_from_document_bytes(content: bytes, filename: str) -> tuple[str, list[str]]:
    """Extract embedded text from PDF/plain-text enquiry documents without fabricating missing text."""
    ext = Path(filename or "").suffix.lower()
    warnings: list[str] = []
    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(content))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n".join(p for p in pages if p.strip()).strip()
            if not text:
                warnings.append(
                    "Uploaded PDF contains no embedded text layer (scanned image PDF); configure vision OCR provider or enter manually."
                )
            return text, warnings
        except Exception as exc:
            return "", [f"PDF text extraction failed ({exc}); manual review required."]
    if ext in {".txt", ".csv"}:
        return content.decode("utf-8", errors="replace").strip(), warnings
    return "", [f"Unsupported attachment type '{ext}' for automated text extraction; manual review required."]


def draft_shipment_update_text(*, shipment_reference: str, status: str, vessel: str | None, eta: str | None) -> dict:
    """Draft customer status communication strictly from persisted facts (never invent tracking events)."""
    facts = [f"Shipment Reference: {shipment_reference}", f"Current Verified Status: {status}"]
    if vessel:
        facts.append(f"Vessel: {vessel}")
    if eta:
        facts.append(f"Estimated Arrival (ETA): {eta}")
    draft = (
        f"Dear Customer,\n\n"
        f"Here is the verified operational status update for your export shipment {shipment_reference}:\n"
        + "\n".join(f"- {f}" for f in facts)
        + "\n\nPlease review in your Vyaara Customer App for full milestone details and issued documents.\n"
        "Note: Draft generated from persisted shipment data; review before sending."
    )
    return {
        "model_name": "deterministic_fact_template",
        "confidence_score": Decimal("0.9500"),
        "extracted_fields": {"draft_message": draft},
        "missing_fields": [] if (vessel and eta) else ["vessel_or_eta_not_yet_confirmed"],
        "warnings": ["Human review required before transmitting to customer."],
    }
