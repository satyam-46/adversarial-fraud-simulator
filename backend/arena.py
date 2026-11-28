"""Closed-loop Adversarial Arena Orchestrator & Session State Manager.

Streams real-time SSE telemetry across 4 stages per round:
01 Parallel Hydrogen Attackers (Fraud + Benign Twin) + Optional Multimodal Invoice Check
02 Deterministic Rule Sandbox Evaluation (Before Patch — Exposing Blind Spots)
03 Stateful Defender Remediation (Neon -> Automatic Carbon Escalation on Regression/Final Hardening)
04 Post-Patch Verification on Round Batch + Cumulative Regression Vault
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import AsyncGenerator, Optional

from backend.agents import generate_round_traffic_parallel, run_defender_patch
from backend.invoice_inspector import attach_demo_invoices_and_verify
from backend.rule_sandbox import evaluate_batch
from backend.scenarios import SCENARIO_PRESETS, ScenarioPreset
from backend.schemas import FraudRule, RawTransaction, SandboxEvaluation


@dataclass
class ArenaSession:
    session_id: str
    scenario_id: str
    scenario_title: str
    created_at: float
    active_rules: list[FraudRule]
    baseline_rules: list[FraudRule]
    cumulative_vault: list[RawTransaction] = field(default_factory=list)
    rounds_history: list[dict] = field(default_factory=list)
    last_defender_interaction_id: Optional[str] = None
    canary_status: str = "pending_review"  # pending_review | approved_canary | constrained_repatched
    human_constraints_applied: list[str] = field(default_factory=list)


SESSIONS: dict[str, ArenaSession] = {}


def compute_blast_radius(vault: list[RawTransaction], eval_res: SandboxEvaluation) -> dict:
    """Computes concrete financial & customer impact metrics for the Human Canary Promotion Gate."""
    caught_usd = round(sum(t.amount for t in eval_res.caught_fraud), 2)
    missed_usd = round(sum(t.amount for t in eval_res.evaded_fraud), 2)
    fp_usd = round(sum(t.amount for t in eval_res.false_positives), 2)
    fp_accounts = sorted({t.sender_id for t in eval_res.false_positives})
    payroll_impacted = sum(1 for t in eval_res.false_positives if t.is_verified_payroll)

    return {
        "total_transactions_tested": len(vault),
        "fraud_blocked_usd": caught_usd,
        "fraud_missed_usd": missed_usd,
        "false_positive_volume_usd": fp_usd,
        "benign_accounts_impacted": len(fp_accounts),
        "benign_account_ids": fp_accounts[:6],
        "verified_payroll_blocked": payroll_impacted,
        "precision": eval_res.metrics.precision,
        "recall": eval_res.metrics.recall,
        "f1": eval_res.metrics.f1,
        "recommended_gate": (
            "READY_FOR_CANARY"
            if eval_res.metrics.f1 >= 0.82 and payroll_impacted == 0
            else "REQUIRES_GUARDRAIL_REVIEW"
        ),
    }


async def run_arena_stream(
    *,
    scenario_id: str,
    num_rounds: Optional[int] = None,
    custom_attack_hint: Optional[str] = None,
    enable_multimodal_override: Optional[bool] = None,
    force_carbon_escalation: bool = False,
    api_key_override: Optional[str] = None,
) -> AsyncGenerator[dict, None]:
    """Async generator yielding structured SSE events for the Glass-Box UI."""
    preset: ScenarioPreset = SCENARIO_PRESETS.get(
        scenario_id, SCENARIO_PRESETS["smurfing_payroll"]
    )
    total_rounds = max(1, min(num_rounds or preset.default_rounds, 6))
    use_multimodal = (
        enable_multimodal_override
        if enable_multimodal_override is not None
        else preset.enable_multimodal_invoices
    )

    session_id = f"arena_{uuid.uuid4().hex[:10]}"
    session = ArenaSession(
        session_id=session_id,
        scenario_id=preset.id,
        scenario_title=preset.title,
        created_at=time.time(),
        active_rules=[r.model_copy(deep=True) for r in preset.baseline_rules],
        baseline_rules=[r.model_copy(deep=True) for r in preset.baseline_rules],
    )
    SESSIONS[session_id] = session

    yield {
        "event": "session_init",
        "session_id": session_id,
        "scenario": preset.model_dump(),
        "total_rounds": total_rounds,
        "enable_multimodal": use_multimodal,
        "active_rules": [r.model_dump() for r in session.active_rules],
    }

    loop = asyncio.get_running_loop()
    prior_feedback = "Initial round — probe baseline static rules for blind spots."
    best_vault_f1 = 0.0
    carbon_escalated_once = False

    for round_num in range(1, total_rounds + 1):
        round_t0 = time.time()
        directive = preset.round_directives[
            min(round_num - 1, len(preset.round_directives) - 1)
        ]

        yield {
            "event": "round_start",
            "round": round_num,
            "total_rounds": total_rounds,
            "directive": directive,
            "active_rules": [r.model_dump() for r in session.active_rules],
        }

        # Queue to bridge background thread thought deltas into live async SSE yields
        thought_queue: asyncio.Queue[Optional[dict]] = asyncio.Queue()

        def on_thought(agent_label: str, model_name: str, delta_text: str) -> None:
            loop.call_soon_threadsafe(
                thought_queue.put_nowait,
                {
                    "event": "agent_thought",
                    "round": round_num,
                    "agent": agent_label,
                    "model": model_name,
                    "text": delta_text,
                },
            )

        # --- STAGE 1: Parallel Hydrogen Attacker + Benign Traffic Twin ---
        yield {
            "event": "stage_change",
            "round": round_num,
            "stage": "attacker_generation",
            "models": ["gemini-4-hydrogen"],
            "message": "Parallel Hydrogen subagents synthesizing fraud mutations & benign cover traffic...",
        }

        gen_future = asyncio.create_task(
            generate_round_traffic_parallel(
                round_num=round_num,
                active_rules=session.active_rules,
                round_directive=directive,
                benign_profile_prompt=preset.benign_profile_prompt,
                prior_evasion_feedback=prior_feedback,
                custom_attack_hint=custom_attack_hint,
                api_key_override=api_key_override,
                on_thought=on_thought,
            )
        )

        while not gen_future.done():
            try:
                ev = await asyncio.wait_for(thought_queue.get(), timeout=0.15)
                if ev:
                    yield ev
            except asyncio.TimeoutError:
                continue
        while not thought_queue.empty():
            ev = thought_queue.get_nowait()
            if ev:
                yield ev

        attacker_out, benign_out = await gen_future

        raw_batch: list[RawTransaction] = []
        for f_item in attacker_out.fraud_transactions:
            raw_batch.append(
                RawTransaction(**f_item.model_dump(), is_fraud=True, round_num=round_num)
            )
        for b_item in benign_out.benign_transactions:
            raw_batch.append(
                RawTransaction(**b_item.model_dump(), is_fraud=False, round_num=round_num)
            )

        # Optional Multimodal Invoice Verification via Gemini 4 Hydrogen
        invoice_audits: list[dict] = []
        if use_multimodal:
            yield {
                "event": "stage_change",
                "round": round_num,
                "stage": "multimodal_invoice_check",
                "models": ["gemini-4-hydrogen"],
                "message": "Inspecting attached vendor invoice scans against wire transfer metadata...",
            }
            raw_batch, invoice_audits = await asyncio.to_thread(
                attach_demo_invoices_and_verify,
                raw_batch,
                True,
                api_key_override,
            )

        session.cumulative_vault.extend(raw_batch)

        # --- STAGE 2: Pre-Patch Deterministic Rule Sandbox Scoring ---
        yield {
            "event": "stage_change",
            "round": round_num,
            "stage": "sandbox_pre_eval",
            "models": ["deterministic-ast-sandbox"],
            "message": "Computing 2-hop cycles & velocity features; scoring active rules...",
        }

        pre_round_eval = evaluate_batch(raw_batch, session.active_rules)
        pre_vault_eval = evaluate_batch(session.cumulative_vault, session.active_rules)

        yield {
            "event": "attack_evaluated",
            "round": round_num,
            "tactic_name": attacker_out.tactic_name,
            "evasion_hypothesis": attacker_out.evasion_hypothesis,
            "targeted_blind_spot": attacker_out.targeted_blind_spot,
            "benign_profile": benign_out.traffic_profile,
            "invoice_audits": invoice_audits,
            "pre_patch_round_metrics": pre_round_eval.metrics.model_dump(),
            "pre_patch_vault_metrics": pre_vault_eval.metrics.model_dump(),
            "evaded_fraud": [t.model_dump() for t in pre_round_eval.evaded_fraud],
            "false_positives": [t.model_dump() for t in pre_round_eval.false_positives],
        }

        # Decide whether to run Neon or escalate to Carbon (cap automatic Carbon escalation to once per run for <2m latency)
        escalate_carbon = False
        escalation_reason = ""
        if force_carbon_escalation:
            escalate_carbon = True
            escalation_reason = "User requested deep Carbon invariant audit"
        elif not carbon_escalated_once and round_num > 1 and pre_vault_eval.metrics.f1 < (best_vault_f1 - 0.04):
            escalate_carbon = True
            carbon_escalated_once = True
            escalation_reason = (
                f"Cumulative Vault F1 dipped ({pre_vault_eval.metrics.f1:.2f} vs prior {best_vault_f1:.2f})"
            )
        elif not carbon_escalated_once and round_num == total_rounds and (
            len(pre_round_eval.evaded_fraud) > 0 or len(pre_round_eval.false_positives) > 0
        ):
            escalate_carbon = True
            carbon_escalated_once = True
            escalation_reason = "Final round multi-vector convergence & structural invariant synthesis"
        elif not carbon_escalated_once and round_num >= 2 and pre_round_eval.metrics.recall < 0.45:
            escalate_carbon = True
            carbon_escalated_once = True
            escalation_reason = f"Severe evasion breakthrough (Recall={pre_round_eval.metrics.recall:.0%})"

        previous_rules_snapshot = [r.model_copy(deep=True) for r in session.active_rules]

        # If rules already achieved 100% F1 on both round and vault, skip redundant patch or still let Defender confirm
        if len(pre_round_eval.evaded_fraud) == 0 and len(pre_round_eval.false_positives) == 0:
            defender_model_used = "deterministic-hold (1.00 F1)"
            defender_diagnosis = "Zero fraud evasions and zero false alarms; retaining hardened ruleset."
            defender_root_cause = "No blind spots exploited in this batch."
            guardrail_explanation = "Existing false-positive guards protected all benign traffic."
            post_round_eval = pre_round_eval
            post_vault_eval = pre_vault_eval
        else:
            # --- STAGE 3: Stateful Defender Patch (Neon or Carbon Escalation) ---
            target_def_model = (
                "gemini-4-carbon" if escalate_carbon else "gemini-4-neon"
            )
            yield {
                "event": "stage_change",
                "round": round_num,
                "stage": "defender_patching",
                "models": [target_def_model],
                "escalated": escalate_carbon,
                "escalation_reason": escalation_reason,
                "message": (
                    f"Escalating to Gemini 4 Carbon ({escalation_reason})..."
                    if escalate_carbon
                    else "Gemini 4 Neon inspecting evasions & authoring safe AST patch..."
                ),
            }

            def_future = asyncio.create_task(
                run_defender_patch(
                    round_num=round_num,
                    active_rules=session.active_rules,
                    evaded_fraud=pre_round_eval.evaded_fraud,
                    false_positives=pre_round_eval.false_positives,
                    caught_fraud=pre_round_eval.caught_fraud,
                    round_f1=pre_round_eval.metrics.f1,
                    vault_f1=pre_vault_eval.metrics.f1,
                    escalate_to_carbon=escalate_carbon,
                    escalation_reason=escalation_reason,
                    previous_interaction_id=session.last_defender_interaction_id,
                    api_key_override=api_key_override,
                    on_thought=on_thought,
                )
            )

            while not def_future.done():
                try:
                    ev = await asyncio.wait_for(thought_queue.get(), timeout=0.15)
                    if ev:
                        yield ev
                except asyncio.TimeoutError:
                    continue
            while not thought_queue.empty():
                ev = thought_queue.get_nowait()
                if ev:
                    yield ev

            patch_out, new_inter_id, defender_model_used = await def_future
            session.last_defender_interaction_id = new_inter_id

            # --- STAGE 4: Post-Patch Deterministic Verification & Regression Guard ---
            candidate_round_eval = evaluate_batch(raw_batch, patch_out.patched_rules)
            candidate_vault_eval = evaluate_batch(
                session.cumulative_vault, patch_out.patched_rules
            )

            # Accept patch unless it strictly worsened vault F1 by > 0.10 without improving round F1
            if (
                candidate_vault_eval.metrics.f1 >= pre_vault_eval.metrics.f1 - 0.08
                or candidate_round_eval.metrics.f1 > pre_round_eval.metrics.f1
            ):
                session.active_rules = patch_out.patched_rules
                post_round_eval = candidate_round_eval
                post_vault_eval = candidate_vault_eval
            else:
                # Keep prior ruleset if candidate severely regressed vault
                post_round_eval = pre_round_eval
                post_vault_eval = pre_vault_eval

            defender_diagnosis = patch_out.diagnosis
            defender_root_cause = patch_out.evasion_root_cause
            guardrail_explanation = patch_out.guardrail_explanation

        best_vault_f1 = max(best_vault_f1, post_vault_eval.metrics.f1)
        prior_feedback = (
            f"In Round {round_num}, test pattern '{attacker_out.tactic_name}' had "
            f"{len(pre_round_eval.evaded_fraud)}/{pre_round_eval.metrics.total_fraud} unmatched positive rows initially, "
            f"after which Defender ({defender_model_used}) updated rules to achieve "
            f"Round F1={post_round_eval.metrics.f1:.2f} (Recall={post_round_eval.metrics.recall:.0%}, "
            f"Precision={post_round_eval.metrics.precision:.0%}). Evaluate a DIFFERENT coverage gap next round."
        )

        round_record = {
            "round": round_num,
            "duration_sec": round(time.time() - round_t0, 2),
            "tactic_name": attacker_out.tactic_name,
            "evasion_hypothesis": attacker_out.evasion_hypothesis,
            "targeted_blind_spot": attacker_out.targeted_blind_spot,
            "benign_profile": benign_out.traffic_profile,
            "defender_model": defender_model_used,
            "escalated_to_carbon": escalate_carbon,
            "escalation_reason": escalation_reason,
            "defender_diagnosis": defender_diagnosis,
            "evasion_root_cause": defender_root_cause,
            "guardrail_explanation": guardrail_explanation,
            "previous_rules": [r.model_dump() for r in previous_rules_snapshot],
            "patched_rules": [r.model_dump() for r in session.active_rules],
            "pre_patch_round_metrics": pre_round_eval.metrics.model_dump(),
            "post_patch_round_metrics": post_round_eval.metrics.model_dump(),
            "pre_patch_vault_metrics": pre_vault_eval.metrics.model_dump(),
            "post_patch_vault_metrics": post_vault_eval.metrics.model_dump(),
            "rule_hit_counts": post_vault_eval.rule_hit_counts,
            "initial_evaded_fraud": [t.model_dump() for t in pre_round_eval.evaded_fraud],
            "remaining_evaded_fraud": [t.model_dump() for t in post_round_eval.evaded_fraud],
            "false_positives": [t.model_dump() for t in post_round_eval.false_positives],
            "invoice_audits": invoice_audits,
        }
        session.rounds_history.append(round_record)

        yield {
            "event": "round_complete",
            **round_record,
        }

    final_vault_eval = evaluate_batch(session.cumulative_vault, session.active_rules)
    baseline_vault_eval = evaluate_batch(session.cumulative_vault, session.baseline_rules)
    blast_radius = compute_blast_radius(session.cumulative_vault, final_vault_eval)
    baseline_blast = compute_blast_radius(session.cumulative_vault, baseline_vault_eval)

    yield {
        "event": "arena_complete",
        "session_id": session_id,
        "final_rules": [r.model_dump() for r in session.active_rules],
        "baseline_rules": [r.model_dump() for r in session.baseline_rules],
        "final_vault_metrics": final_vault_eval.metrics.model_dump(),
        "baseline_vault_metrics": baseline_vault_eval.metrics.model_dump(),
        "blast_radius": blast_radius,
        "baseline_blast_radius": baseline_blast,
    }
