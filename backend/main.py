"""FastAPI server for the Adversarial Red-Team Fraud Simulator.

Serves:
- `/api/health` & `/api/config` (API key presence check + allowed AST features + presets)
- `/api/arena/stream` (SSE live multi-agent loop across Hydrogen, Neon, and Carbon)
- `/api/arena/{session_id}/canary` (Human-in-the-Loop Canary Promotion & Constraint Re-Patch)
- `/api/invoices/*` (Built-in invoice PNGs, Nano Banana 2.1 live generator, and custom upload check)
- `/` Static SPA mount for single-container Google Cloud Run deployment
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import base64
import json
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.agents import run_defender_patch
from backend.arena import SESSIONS, compute_blast_radius, run_arena_stream
from backend.feature_engine import ALLOWED_RULE_FEATURES
from backend.invoice_inspector import (
    FIXTURES_DIR,
    _ensure_builtin_invoices,
    generate_synthetic_invoice_nano_banana,
    get_fixture_base64,
    inspect_invoice_multimodal,
)
from backend.models_config import ENV_PATH, MODEL_IDS, resolve_api_key
from backend.rule_sandbox import evaluate_batch, validate_ruleset
from backend.scenarios import SCENARIO_PRESETS
from backend.schemas import CanaryConstraintRequest, FraudRule

@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_builtin_invoices()
    yield


app = FastAPI(
    title="Adversarial Red-Team Fraud Simulator",
    version="1.0.0",
    description="Closed-loop Gemini 4 multi-agent fraud red-team & deterministic AST rule sandbox.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check(x_gemini_api_key: Optional[str] = Header(default=None)) -> dict:
    has_key = resolve_api_key(x_gemini_api_key) is not None
    return {
        "status": "ok",
        "api_key_configured": has_key,
        "env_file_path": str(ENV_PATH),
        "models": MODEL_IDS,
    }


@app.get("/api/config")
def get_arena_config(x_gemini_api_key: Optional[str] = Header(default=None)) -> dict:
    return {
        "api_key_configured": resolve_api_key(x_gemini_api_key) is not None,
        "models": MODEL_IDS,
        "allowed_features": ALLOWED_RULE_FEATURES,
        "scenarios": [s.model_dump() for s in SCENARIO_PRESETS.values()],
    }


@app.post("/api/rules/validate")
def validate_rule_endpoint(rules: list[FraudRule]) -> dict:
    errors = validate_ruleset(rules)
    return {"valid": len(errors) == 0, "errors": errors}


@app.get("/api/arena/stream")
async def stream_arena_endpoint(
    scenario_id: str = Query(default="smurfing_payroll"),
    rounds: int = Query(default=4, ge=1, le=6),
    custom_attack: Optional[str] = Query(default=None),
    multimodal: Optional[bool] = Query(default=None),
    force_carbon: bool = Query(default=False),
    x_gemini_api_key: Optional[str] = Header(default=None),
):
    """Streams each stage and thought summary of the 4-stage arena loop over Server-Sent Events."""
    if not resolve_api_key(x_gemini_api_key):
        raise HTTPException(
            status_code=400,
            detail="GEMINI_API_KEY not configured. Paste your key in .env or enter it in the UI header.",
        )

    async def event_generator():
        try:
            async for payload in run_arena_stream(
                scenario_id=scenario_id,
                num_rounds=rounds,
                custom_attack_hint=custom_attack.strip() if custom_attack else None,
                enable_multimodal_override=multimodal,
                force_carbon_escalation=force_carbon,
                api_key_override=x_gemini_api_key,
            ):
                yield f"data: {json.dumps(payload)}\n\n"
        except Exception as exc:
            err_payload = {"event": "arena_error", "message": str(exc)}
            yield f"data: {json.dumps(err_payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/arena/{session_id}/canary")
async def human_canary_gate_action(
    session_id: str,
    req: CanaryConstraintRequest,
    x_gemini_api_key: Optional[str] = Header(default=None),
) -> dict:
    """Human-in-the-loop Risk Engineer gate: approve to canary or inject a hard constraint & re-patch."""
    session = SESSIONS.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    if req.action == "approve_canary":
        session.canary_status = "approved_canary"
        vault_eval = evaluate_batch(session.cumulative_vault, session.active_rules)
        return {
            "session_id": session_id,
            "canary_status": session.canary_status,
            "approved_rules": [r.model_dump() for r in session.active_rules],
            "blast_radius": compute_blast_radius(session.cumulative_vault, vault_eval),
        }

    # Action: constrain_and_repatch
    if not req.human_constraint or not req.human_constraint.strip():
        raise HTTPException(
            status_code=400,
            detail="Provide a human_constraint when requesting constrain_and_repatch.",
        )
    if not resolve_api_key(x_gemini_api_key):
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY not configured.")

    pre_eval = evaluate_batch(session.cumulative_vault, session.active_rules)
    patch_out, new_inter_id, model_used = await run_defender_patch(
        round_num=len(session.rounds_history) + 1,
        active_rules=session.active_rules,
        evaded_fraud=pre_eval.evaded_fraud,
        false_positives=pre_eval.false_positives,
        caught_fraud=pre_eval.caught_fraud,
        round_f1=pre_eval.metrics.f1,
        vault_f1=pre_eval.metrics.f1,
        escalate_to_carbon=False,
        escalation_reason="Human Risk Officer Guardrail Constraint",
        previous_interaction_id=session.last_defender_interaction_id,
        human_constraint=req.human_constraint.strip(),
        api_key_override=x_gemini_api_key,
    )

    session.last_defender_interaction_id = new_inter_id
    previous_rules = [r.model_dump() for r in session.active_rules]
    session.active_rules = patch_out.patched_rules
    session.canary_status = "constrained_repatched"
    session.human_constraints_applied.append(req.human_constraint.strip())

    post_eval = evaluate_batch(session.cumulative_vault, session.active_rules)

    return {
        "session_id": session_id,
        "canary_status": session.canary_status,
        "model_used": model_used,
        "human_constraint": req.human_constraint.strip(),
        "diagnosis": patch_out.diagnosis,
        "guardrail_explanation": patch_out.guardrail_explanation,
        "previous_rules": previous_rules,
        "patched_rules": [r.model_dump() for r in session.active_rules],
        "pre_blast_radius": compute_blast_radius(session.cumulative_vault, pre_eval),
        "post_blast_radius": compute_blast_radius(session.cumulative_vault, post_eval),
        "post_metrics": post_eval.metrics.model_dump(),
    }


@app.get("/api/invoices/fixture/{fixture_id}")
def serve_invoice_fixture(fixture_id: str) -> Response:
    """Serves built-in or Nano Banana 2.1 generated invoice PNG images for Glass-Box UI preview."""
    b64, mime = get_fixture_base64(fixture_id)
    return Response(content=base64.b64decode(b64), media_type=mime)


@app.post("/api/invoices/generate-nano-banana")
def generate_invoice_endpoint(
    kind: str = Query(default="forged", pattern="^(forged|legit)$"),
    x_gemini_api_key: Optional[str] = Header(default=None),
) -> dict:
    """Generates a live vendor invoice image using Gemini Nano Banana 2.1 (`gemini-nano-banana-2.1`)."""
    if not resolve_api_key(x_gemini_api_key):
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY not configured.")
    fixture_id, b64 = generate_synthetic_invoice_nano_banana(
        kind=kind, api_key_override=x_gemini_api_key
    )
    return {"fixture_id": fixture_id, "image_data_url": f"data:image/png;base64,{b64}"}


@app.post("/api/invoices/inspect")
async def inspect_uploaded_invoice_endpoint(
    wire_amount: float = Form(...),
    wire_receiver_id: str = Form(...),
    wire_memo: str = Form(default="Urgent Vendor Settlement"),
    fixture_id: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    x_gemini_api_key: Optional[str] = Header(default=None),
) -> dict:
    """Standalone multimodal invoice verification endpoint for live interactive testing."""
    if not resolve_api_key(x_gemini_api_key):
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY not configured.")

    if file is not None:
        raw_bytes = await file.read()
        img_b64 = base64.b64encode(raw_bytes).decode("utf-8")
        mime_type = file.content_type or "image/png"
    else:
        img_b64, mime_type = get_fixture_base64(fixture_id or "forged_vendor_01")

    res = inspect_invoice_multimodal(
        image_b64=img_b64,
        mime_type=mime_type,
        wire_amount=wire_amount,
        wire_receiver_id=wire_receiver_id,
        wire_memo=wire_memo,
        api_key_override=x_gemini_api_key,
    )
    return {
        "invoice_mismatch_flag": bool(res.visual_tampering_detected or res.mismatch_with_wire),
        "inspection": res.model_dump(),
    }


# Serve built React SPA when `frontend/dist` exists (production Cloud Run single-container mode)
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
