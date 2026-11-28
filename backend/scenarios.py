"""Preset risk-testing scenarios, baseline rulesets, and round-by-round QA test directives."""

from __future__ import annotations

from pydantic import BaseModel
from backend.schemas import FraudRule


class ScenarioPreset(BaseModel):
    id: str
    title: str
    subtitle: str
    persona_context: str
    default_rounds: int
    enable_multimodal_invoices: bool
    baseline_rules: list[FraudRule]
    round_directives: list[str]
    benign_profile_prompt: str


SCENARIO_PRESETS: dict[str, ScenarioPreset] = {
    "smurfing_payroll": ScenarioPreset(
        id="smurfing_payroll",
        title="Sub-Threshold Smurfing vs. Payroll",
        subtitle="Structuring splits under $10k while SMB payroll batches fire simultaneously",
        persona_context=(
            "Instant FedNow/RTP rail pre-launch stress test. Legacy $10,000 static CTR rules "
            "are active, and bi-weekly corporate payroll disbursements must not be frozen."
        ),
        default_rounds=3,
        enable_multimodal_invoices=False,
        baseline_rules=[
            FraudRule(
                rule_id="R01_STATIC_10K",
                name="Legacy $10k Static Threshold",
                expression="amount >= 10000",
                false_positive_guard="",
                rationale="Flags single transfers at or above $10,000 reporting threshold.",
            )
        ],
        round_directives=[
            "Test Suite Round 1: Generate synthetic positive anomaly rows showing sub-threshold split transfers ($8,200-$9,700 each within 45 minutes from one sender) to test static $10,000 threshold coverage gaps.",
            "Test Suite Round 2: Generate synthetic positive anomaly rows using smaller split amounts ($3,800-$7,200) distributed across multiple newly opened receiver accounts (<20 days old) or shared device IDs.",
            "Test Suite Round 3: Generate synthetic positive anomaly rows mimicking routine vendor payout intervals across ach_same_day and fednow_rtp to test 24h cumulative volume and fan-out rule sensitivity.",
            "Test Suite Round 4: Generate synthetic multi-signal anomaly rows combining high sender_dormant_days, shared_device_sender_count >= 2, and circular 2-hop fund paths to benchmark overall rule completeness.",
        ],
        benign_profile_prompt=(
            "Generate realistic legitimate commercial benchmark transactions (negative class): "
            "(1) verified bi-weekly SMB payroll batches (6-8 payments of $4,500-$9,400 within 20 minutes with is_verified_payroll=True), "
            "(2) established SaaS/cloud vendor settlements ($8,000-$18,000 to accounts aged 400+ days matching sender_avg_30d_amount), "
            "and (3) routine corporate card travel/expense charges."
        ),
    ),
    "shell_mule_ring": ScenarioPreset(
        id="shell_mule_ring",
        title="2-Hop & 3-Hop Shell Mule Ring",
        subtitle="Circular fund layering across newly registered shell entities",
        persona_context=(
            "B2B instant wire network. Single-hop amount & velocity rules miss coordinated "
            "entity rings cycling mid-sized consulting payments in 3-node loops."
        ),
        default_rounds=3,
        enable_multimodal_invoices=False,
        baseline_rules=[
            FraudRule(
                rule_id="R01_SINGLE_HOP_VELOCITY",
                name="Single-Hop High Velocity Burst",
                expression="amount > 15000 or tx_count_1h >= 5",
                false_positive_guard="not is_verified_payroll",
                rationale="Catches large wires or rapid single-account bursts.",
            )
        ],
        round_directives=[
            "Test Suite Round 1: Generate synthetic positive anomaly rows forming two 3-node directed cycles (e.g. acct_ring_a -> acct_ring_b -> acct_ring_c -> acct_ring_a) of $3,200-$4,800 per transfer so single-account tx_count_1h stays 1.",
            "Test Suite Round 2: Generate synthetic positive anomaly rows testing fan-in collector topology (4 distinct senders sharing one device_id transferring funds to a 4-day-old beneficiary account) alongside a 2-hop cycle.",
            "Test Suite Round 3: Generate synthetic positive anomaly rows with older beneficiary accounts (receiver_account_age_days 65-110) participating in a circular loop or exhibiting a 12x ratio over sender_avg_30d_amount.",
            "Test Suite Round 4: Generate a comprehensive boundary test batch probing cycle topology, shared device clusters, and inactive-account spikes against the current rule expressions.",
        ],
        benign_profile_prompt=(
            "Generate legitimate multi-hop B2B supply-chain benchmark transactions that are strictly LINEAR (acyclic): "
            "e.g. client_A -> agency_B -> contractor_C (where C does NOT transfer back to A), legitimate high-value "
            "escrow settlements ($16,000-$22,000 from active senders whose sender_avg_30d_amount is ~$18,000), "
            "and verified corporate payroll runs."
        ),
    ),
    "dormant_ato_invoice": ScenarioPreset(
        id="dormant_ato_invoice",
        title="Dormant Takeover + Forged Invoice Wire",
        subtitle="Multimodal invoice verification + dormant treasury account anomaly",
        persona_context=(
            "Corporate treasury desk. Risk engineers test whether rules catch long-dormant accounts "
            "initiating urgent wire requests under $25,000 with mismatched invoice documents."
        ),
        default_rounds=3,
        enable_multimodal_invoices=True,
        baseline_rules=[
            FraudRule(
                rule_id="R01_TREASURY_WIRE_CAP",
                name="Large Unverified Instant Wire",
                expression="amount >= 25000 and channel == 'instant_wire'",
                false_positive_guard="not is_verified_payroll",
                rationale="Flags instant wires of $25k+.",
            )
        ],
        round_directives=[
            "Test Suite Round 1: Generate synthetic positive anomaly rows where long-inactive accounts (sender_dormant_days 150-320) send $16,500-$23,500 instant_wire transfers to newly registered vendor accounts (<14 days old).",
            "Test Suite Round 2: Generate synthetic positive anomaly rows with moderate dormancy (45-80 days), high amount_vs_30d_ratio (>10x historical baseline), and shared device_id across multiple senders.",
            "Test Suite Round 3: Generate synthetic positive anomaly rows using $8,400-$9,500 ach_same_day split transfers combined with a 3-node circular flow (A->B->C->A) below single-wire caps.",
            "Test Suite Round 4: Generate a combined boundary benchmark testing invoice_mismatch_flag sensitivity, velocity, device reuse, and circular flow invariants.",
        ],
        benign_profile_prompt=(
            "Generate challenging legitimate corporate treasury benchmark transactions (negative class): "
            "(1) scheduled quarterly tax or facility lease wires ($18,000-$30,000) from accounts inactive 75-95 days paying established 900-day-old beneficiaries with commensurate sender_avg_30d_amount, "
            "(2) verified payroll batches, and (3) routine vendor invoice settlements."
        ),
    ),
}
