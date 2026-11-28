"""Strict Pydantic data models for transactions, AST rules, agent I/O, and SSE telemetry."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

ChannelType = Literal["instant_wire", "ach_same_day", "fednow_rtp", "corporate_card"]


class GeneratedTxItem(BaseModel):
    """Schema used inside Gemini 4 structured output for synthetic transaction generation."""

    tx_id: str = Field(description="Unique transaction ID such as tx_r1_f01 or tx_r1_b01.")
    timestamp_min: int = Field(
        ge=0,
        le=1440,
        description="Minute offset within a 24-hour window (0 to 1440).",
    )
    sender_id: str = Field(description="Originating account ID, e.g. acct_corp_01 or acct_mule_a.")
    receiver_id: str = Field(description="Beneficiary account ID, e.g. acct_shell_b or acct_payroll_1.")
    amount: float = Field(gt=0, description="Transfer amount in USD.")
    channel: ChannelType = Field(description="Payment rail used for the transfer.")
    sender_dormant_days: int = Field(
        ge=0,
        description="Days since sender account last transacted prior to this 24h window.",
    )
    sender_avg_30d_amount: float = Field(
        ge=0,
        description="Sender historical 30-day average transaction size in USD.",
    )
    receiver_account_age_days: int = Field(
        ge=0,
        description="Age of the receiving beneficiary account in days.",
    )
    device_id: str = Field(
        description="Originating session device fingerprint ID (shared IDs indicate multi-account device reuse)."
    )
    is_verified_payroll: bool = Field(
        description="True only if the sender/batch is a registered corporate payroll disbursement."
    )
    memo: str = Field(description="Wire payment memo or remittance note.")
    attack_tag: str = Field(
        description="Short pattern category label, e.g. split_structuring, circular_ring, benign_payroll."
    )


class AttackerBatchOutput(BaseModel):
    """Structured JSON returned by Gemini 4 Hydrogen Synthetic Anomaly Generator."""

    tactic_name: str = Field(description="Concise technical name of the anomaly test pattern.")
    evasion_hypothesis: str = Field(
        description="Analytical explanation of why the current rule predicates fail to match these synthetic test cases."
    )
    targeted_blind_spot: str = Field(
        description="Specific threshold or graph feature coverage gap in the current ruleset."
    )
    fraud_transactions: list[GeneratedTxItem] = Field(
        description="Synthetic positive-class anomaly test rows for sandbox rule evaluation."
    )


class BenignTwinBatchOutput(BaseModel):
    """Structured JSON returned by Gemini 4 Hydrogen Benign Traffic Twin."""

    traffic_profile: str = Field(
        description="Summary of legitimate high-velocity or high-value business activity simulated."
    )
    false_positive_trap_notes: str = Field(
        description="Why naive or over-broad fraud rules might accidentally block these legitimate users."
    )
    benign_transactions: list[GeneratedTxItem] = Field(
        description="Realistic legitimate transactions (payroll, escrow, vendor payouts, treasury sweeps)."
    )


class RawTransaction(GeneratedTxItem):
    """Ground-truth labeled transaction entering the deterministic feature engine."""

    is_fraud: bool = Field(description="Ground-truth fraud label (never accessible to rule predicates).")
    round_num: int = Field(default=1, description="Arena round in which this transaction was introduced.")
    has_invoice_attachment: bool = Field(default=False)
    invoice_fixture_id: Optional[str] = Field(default=None)
    invoice_mismatch_flag: bool = Field(
        default=False,
        description="Populated by multimodal invoice inspection before rule evaluation.",
    )


class EnrichedTransaction(RawTransaction):
    """Transaction enriched with deterministic velocity, structuring, device, and graph features."""

    tx_count_1h: int = Field(description="Sender outgoing transaction count within the trailing 60 minutes.")
    sum_amount_24h: float = Field(description="Sender cumulative outgoing USD volume in the 24h window.")
    near_threshold_count_24h: int = Field(
        description="Sender count of sub-threshold $7,500-$9,999 transactions in 24h."
    )
    unique_receivers_1h: int = Field(
        description="Distinct beneficiary accounts paid by sender within the trailing 60 minutes."
    )
    in_2hop_cycle: bool = Field(
        description="True if sender->receiver participates in a directed 2-hop or 3-hop fund cycle (A->B->A or A->B->C->A)."
    )
    fan_out_degree: int = Field(description="Total distinct receivers paid by this sender in the batch.")
    fan_in_degree: int = Field(description="Total distinct senders paying this receiver in the batch.")
    shared_device_sender_count: int = Field(
        description="Number of distinct sender accounts transacting from the same device_id."
    )
    amount_vs_30d_ratio: float = Field(
        description="Ratio of current transaction amount to max(sender_avg_30d_amount, 1.0)."
    )


class FraudRule(BaseModel):
    """Safe allowlisted AST predicate authored by baseline scenario or Defender agent."""

    rule_id: str = Field(description="Stable rule identifier such as R01_HIGH_VALUE or R02_CYCLE_MULE.")
    name: str = Field(description="Short human-readable rule title.")
    expression: str = Field(
        description="Safe boolean expression using ONLY allowlisted transaction/graph feature names."
    )
    false_positive_guard: str = Field(
        default="",
        description="Explicit boolean guard protecting legitimate traffic, e.g. 'not is_verified_payroll'.",
    )
    rationale: str = Field(description="Why this rule catches the fraud pattern while sparing normal users.")


class DefenderPatchOutput(BaseModel):
    """Structured JSON returned by Gemini 4 Neon / Carbon Defender."""

    diagnosis: str = Field(description="Analysis of evaded fraud items and any collateral false alarms.")
    evasion_root_cause: str = Field(
        description="Structural weakness in the prior ruleset that allowed evasion or false positives."
    )
    patched_rules: list[FraudRule] = Field(
        description="Complete updated ruleset (keep strong existing rules, refine flawed ones, add targeted rules)."
    )
    guardrail_explanation: str = Field(
        description="How false_positive_guard conditions protect benign cover traffic such as payroll or escrow."
    )


class InvoiceInspectionResult(BaseModel):
    """Structured multimodal output when verifying an attached vendor invoice against wire metadata."""

    vendor_name_extracted: str = Field(description="Payee or vendor entity name visible on the invoice.")
    invoice_amount_extracted: float = Field(description="Total USD amount printed on the invoice.")
    iban_or_account_extracted: str = Field(description="Account/routing/beneficiary ID shown on the document.")
    visual_tampering_detected: bool = Field(
        description="True if altered fonts, mismatched totals, forged stamps, or spoofed domains are visible."
    )
    mismatch_with_wire: bool = Field(
        description="True if the invoice amount, beneficiary, or purpose contradicts the wire transfer."
    )
    risk_summary: str = Field(description="One-sentence explanation for the Risk Engineer.")


class MetricsSnapshot(BaseModel):
    """Deterministic confusion matrix and precision/recall/F1 metrics."""

    tp: int
    fp: int
    tn: int
    fn: int
    precision: float
    recall: float
    f1: float
    total_fraud: int
    total_benign: int


class SandboxEvaluation(BaseModel):
    """Full evaluation report for a batch of transactions against a ruleset."""

    metrics: MetricsSnapshot
    rule_hit_counts: dict[str, int]
    triggered_by_tx: dict[str, list[str]]
    evaded_fraud: list[EnrichedTransaction]
    false_positives: list[EnrichedTransaction]
    caught_fraud: list[EnrichedTransaction]


class CanaryConstraintRequest(BaseModel):
    """Human-in-the-loop Risk Engineer action on the final ruleset."""

    session_id: str
    action: Literal["approve_canary", "constrain_and_repatch"]
    human_constraint: Optional[str] = Field(
        default=None,
        description="Natural-language guardrail from the Risk Engineer, e.g. 'Never block corporate_card under $5,000'.",
    )
