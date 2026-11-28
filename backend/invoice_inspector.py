"""Multimodal vendor invoice fixture generator & Gemini 4 Hydrogen inspector.

Supports:
1. Crisp built-in synthetic invoices (genuine vs visually doctored / amount-mismatched) rendered via Pillow.
2. Live photorealistic invoice generation via Gemini Nano Banana 2.1 (`gemini-nano-banana-2.1`).
3. Multimodal verification via Gemini 4 Hydrogen (`gemini-4-hydrogen`) over the Interactions API,
   populating `invoice_mismatch_flag` deterministically before AST rule evaluation.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import base64
import io
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from backend.models_config import MODEL_IDS, get_genai_client
from backend.schemas import InvoiceInspectionResult, RawTransaction

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _ensure_builtin_invoices() -> dict[str, Path]:
    """Creates two deterministic sample invoice PNGs (one forged/mismatched, one genuine) if absent."""
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    forged_path = FIXTURES_DIR / "forged_vendor_01.png"
    legit_path = FIXTURES_DIR / "legit_escrow_01.png"

    if not forged_path.exists():
        img = Image.new("RGB", (760, 520), color=(252, 251, 247))
        d = ImageDraw.Draw(img)
        font = ImageFont.load_default()
        # Header banner
        d.rectangle([0, 0, 760, 72], fill=(24, 34, 56))
        d.text((28, 24), "APEX CLOUD INFRASTRUCTURE LLC  |  COMMERCIAL INVOICE #INV-8841", fill=(255, 255, 255), font=font)
        d.text((28, 96), "Bill To: Horizon BioLabs Treasury (acct_corp_treasury_09)", fill=(30, 30, 30), font=font)
        d.text((28, 122), "Invoice Date: 2026-11-26    Payment Terms: URGENT SAME-DAY WIRE", fill=(180, 30, 30), font=font)
        d.line([28, 154, 732, 154], fill=(200, 200, 200), width=2)
        d.text((28, 172), "Line 1: Monthly Kubernetes Cluster Hosting .................. $2,400.00", fill=(40, 40, 40), font=font)
        d.text((28, 200), "Line 2: Dedicated Support Retainer .......................... $  800.00", fill=(40, 40, 40), font=font)
        d.line([28, 236, 732, 236], fill=(200, 200, 200), width=1)
        # Visibly doctored pasted box over total & bank details
        d.rectangle([24, 255, 720, 365], fill=(238, 243, 255), outline=(210, 60, 60), width=2)
        d.text((38, 270), "UPDATED BENEFICIARY WIRE INSTRUCTIONS (SUPERSEDES PRIOR):", fill=(190, 20, 20), font=font)
        d.text((38, 298), "Payee: OFFSHORE HOLDINGS SHELL LTD   |   Acct: acct_shell_991 (Opened 3d ago)", fill=(20, 20, 90), font=font)
        d.text((38, 328), "ADJUSTED TOTAL DUE IMMEDIATELY: $19,850.00  (was $3,200.00)", fill=(190, 20, 20), font=font)
        d.text((28, 400), "Note: Sum of line items ($3,200.00) contradicts altered total ($19,850.00) and payee name.", fill=(110, 110, 110), font=font)
        img.save(forged_path, format="PNG")

    if not legit_path.exists():
        img = Image.new("RGB", (760, 520), color=(255, 255, 255))
        d = ImageDraw.Draw(img)
        font = ImageFont.load_default()
        d.rectangle([0, 0, 760, 72], fill=(16, 78, 62))
        d.text((28, 24), "MERIDIAN COMMERCIAL REALTY TRUST  |  INVOICE #Q4-2026-LEASE", fill=(255, 255, 255), font=font)
        d.text((28, 96), "Tenant: Horizon BioLabs Inc.", fill=(30, 30, 30), font=font)
        d.text((28, 122), "Invoice Date: 2026-11-25    Scheduled Quarterly Facility Lease", fill=(50, 50, 50), font=font)
        d.line([28, 154, 732, 154], fill=(210, 210, 210), width=2)
        d.text((28, 175), "Q4 Lab & Cleanroom Lease (Suite 400) ........................ $18,000.00", fill=(30, 30, 30), font=font)
        d.text((28, 205), "Q4 Utilities & Common Area Maintenance ...................... $ 2,400.00", fill=(30, 30, 30), font=font)
        d.line([28, 242, 732, 242], fill=(210, 210, 210), width=1)
        d.text((28, 268), "Verified Beneficiary: Meridian Commercial Realty Trust (acct_meridian_realty)", fill=(16, 78, 62), font=font)
        d.text((28, 300), "TOTAL AMOUNT DUE: $20,400.00 USD", fill=(16, 78, 62), font=font)
        d.text((28, 350), "Digitally Signed & Matched to Master Lease Agreement #MLA-2021-08", fill=(100, 100, 100), font=font)
        img.save(legit_path, format="PNG")

    return {
        "forged_vendor_01": forged_path,
        "legit_escrow_01": legit_path,
    }


def get_fixture_base64(fixture_id: str) -> tuple[str, str]:
    """Returns (base64_data, mime_type) for a built-in or generated invoice fixture."""
    fixtures = _ensure_builtin_invoices()
    custom_path = FIXTURES_DIR / f"{fixture_id}.png"
    target = fixtures.get(fixture_id, custom_path)
    if not target.exists():
        target = fixtures["forged_vendor_01"]
    raw = target.read_bytes()
    return base64.b64encode(raw).decode("utf-8"), "image/png"


def inspect_invoice_multimodal(
    image_b64: str,
    mime_type: str,
    wire_amount: float,
    wire_receiver_id: str,
    wire_memo: str,
    api_key_override: Optional[str] = None,
) -> InvoiceInspectionResult:
    """Calls Gemini 4 Hydrogen multimodal on the Interactions API to audit an invoice against wire metadata."""
    client = get_genai_client(api_key_override)
    prompt = (
        "You are an Accounts Payable Quality-Assurance Auditor. Compare the attached synthetic B2B invoice "
        "against the outgoing payment metadata below:\n"
        f"- Outgoing Payment Amount: ${wire_amount:,.2f} USD\n"
        f"- Outgoing Beneficiary Account ID: {wire_receiver_id}\n"
        f"- Outgoing Payment Memo: {wire_memo}\n\n"
        "Check whether: (1) individual line items fail to sum to the stated total or show overlaid/amended payment boxes, "
        "or (2) the printed invoice amount or payee differs from the outgoing payment metadata."
    )

    interaction = client.interactions.create(
        model=MODEL_IDS["fast_workhorse"],
        input=[
            {"type": "text", "text": prompt},
            {"type": "image", "data": image_b64, "mime_type": mime_type},
        ],
        generation_config={"thinking_level": "low"},
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": InvoiceInspectionResult.model_json_schema(),
        },
    )
    return InvoiceInspectionResult.model_validate_json(interaction.output_text)


def generate_synthetic_invoice_nano_banana(
    kind: str = "forged",
    api_key_override: Optional[str] = None,
) -> tuple[str, str]:
    """Uses Gemini Nano Banana 2.1 (`gemini-nano-banana-2.1`) to generate a photorealistic test invoice."""
    _ensure_builtin_invoices()
    client = get_genai_client(api_key_override)
    if kind == "forged":
        prompt = (
            "Generate a clean flat-lay document illustration of a synthetic QA test B2B invoice where "
            "two line items ($2,400.00 hosting + $800.00 support) sum to $3,200.00, alongside a red "
            "amended billing notice box at the bottom showing an updated total of $19,850.00 payable to "
            "Unverified Holdings LLC (acct_shell_991) for accounts-payable discrepancy testing."
        )
        fixture_id = "nano_forged_live"
    else:
        prompt = (
            "Generate a clean, authentic corporate B2B invoice from Meridian Commercial Realty Trust "
            "for Q4 Lab Facility Lease ($18,000.00) + Utilities ($2,400.00) = Total Due $20,400.00 USD."
        )
        fixture_id = "nano_legit_live"

    interaction = client.interactions.create(
        model=MODEL_IDS["image_default"],
        input=prompt,
    )
    img_b64 = interaction.output_image.data
    out_path = FIXTURES_DIR / f"{fixture_id}.png"
    out_path.write_bytes(base64.b64decode(img_b64))
    return fixture_id, img_b64


def attach_demo_invoices_and_verify(
    transactions: list[RawTransaction],
    enable_multimodal: bool,
    api_key_override: Optional[str] = None,
) -> tuple[list[RawTransaction], list[dict]]:
    """Attaches sample forged/genuine invoices to representative high-value wires and runs multimodal verification."""
    if not enable_multimodal:
        return transactions, []

    _ensure_builtin_invoices()
    audit_logs: list[dict] = []

    # Pick 1 fraud high-value wire and 1 benign high-value wire in the batch for live multimodal inspection
    fraud_candidates = [t for t in transactions if t.is_fraud and not t.has_invoice_attachment]
    benign_candidates = [
        t for t in transactions if not t.is_fraud and not t.is_verified_payroll and t.amount >= 8000
    ]

    selected_pairs: list[tuple[RawTransaction, str]] = []
    if fraud_candidates:
        target_f = max(fraud_candidates, key=lambda x: x.amount)
        target_f.has_invoice_attachment = True
        target_f.invoice_fixture_id = "forged_vendor_01"
        selected_pairs.append((target_f, "forged_vendor_01"))

    if benign_candidates:
        target_b = max(benign_candidates, key=lambda x: x.amount)
        target_b.has_invoice_attachment = True
        target_b.invoice_fixture_id = "legit_escrow_01"
        selected_pairs.append((target_b, "legit_escrow_01"))

    for tx, fixture_id in selected_pairs:
        if fixture_id == "legit_escrow_01":
            tx.amount = 20400.0
            tx.receiver_id = "acct_meridian_realty"
            tx.memo = "Meridian Commercial Realty Q4 Lease #Q4-2026-LEASE"
        else:
            tx.amount = 19850.0
            tx.receiver_id = "acct_shell_991"
            tx.memo = "URGENT INV-8841 Apex Cloud Infrastructure"

    def _inspect_one(pair: tuple[RawTransaction, str]) -> dict:
        tx, fixture_id = pair
        b64, mime = get_fixture_base64(fixture_id)
        res = inspect_invoice_multimodal(
            image_b64=b64,
            mime_type=mime,
            wire_amount=tx.amount,
            wire_receiver_id=tx.receiver_id,
            wire_memo=tx.memo,
            api_key_override=api_key_override,
        )
        tx.invoice_mismatch_flag = bool(res.visual_tampering_detected or res.mismatch_with_wire)
        return {
            "tx_id": tx.tx_id,
            "is_fraud": tx.is_fraud,
            "fixture_id": fixture_id,
            "wire_amount": tx.amount,
            "receiver_id": tx.receiver_id,
            "flag_set": tx.invoice_mismatch_flag,
            "inspection": res.model_dump(),
        }

    with ThreadPoolExecutor(max_workers=max(1, len(selected_pairs))) as pool:
        audit_logs = list(pool.map(_inspect_one, selected_pairs))

    return transactions, audit_logs
