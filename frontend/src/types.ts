export interface FraudRule {
  rule_id: string;
  name: string;
  expression: string;
  false_positive_guard: string;
  rationale: string;
}

export interface ScenarioPreset {
  id: string;
  title: string;
  subtitle: string;
  persona_context: string;
  default_rounds: number;
  enable_multimodal_invoices: boolean;
  baseline_rules: FraudRule[];
  round_directives: string[];
}

export interface MetricsSnapshot {
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  precision: number;
  recall: number;
  f1: number;
  total_fraud: number;
  total_benign: number;
}

export interface EnrichedTransaction {
  tx_id: string;
  timestamp_min: number;
  sender_id: string;
  receiver_id: string;
  amount: number;
  channel: string;
  sender_dormant_days: number;
  sender_avg_30d_amount: number;
  receiver_account_age_days: number;
  device_id: string;
  is_verified_payroll: boolean;
  memo: string;
  attack_tag: string;
  is_fraud: boolean;
  round_num: number;
  has_invoice_attachment: boolean;
  invoice_fixture_id?: string | null;
  invoice_mismatch_flag: boolean;
  tx_count_1h: number;
  sum_amount_24h: number;
  near_threshold_count_24h: number;
  unique_receivers_1h: number;
  in_2hop_cycle: boolean;
  fan_out_degree: number;
  fan_in_degree: number;
  shared_device_sender_count: number;
  amount_vs_30d_ratio: number;
}

export interface InvoiceAudit {
  tx_id: string;
  is_fraud: boolean;
  fixture_id: string;
  wire_amount: number;
  receiver_id: string;
  flag_set: boolean;
  inspection: {
    vendor_name_extracted: string;
    invoice_amount_extracted: number;
    iban_or_account_extracted: string;
    visual_tampering_detected: boolean;
    mismatch_with_wire: boolean;
    risk_summary: string;
  };
}

export interface RoundRecord {
  round: number;
  duration_sec: number;
  tactic_name: string;
  evasion_hypothesis: string;
  targeted_blind_spot: string;
  benign_profile: string;
  defender_model: string;
  escalated_to_carbon: boolean;
  escalation_reason: string;
  defender_diagnosis: string;
  evasion_root_cause: string;
  guardrail_explanation: string;
  previous_rules: FraudRule[];
  patched_rules: FraudRule[];
  pre_patch_round_metrics: MetricsSnapshot;
  post_patch_round_metrics: MetricsSnapshot;
  pre_patch_vault_metrics: MetricsSnapshot;
  post_patch_vault_metrics: MetricsSnapshot;
  rule_hit_counts: Record<string, number>;
  initial_evaded_fraud: EnrichedTransaction[];
  remaining_evaded_fraud: EnrichedTransaction[];
  false_positives: EnrichedTransaction[];
  invoice_audits: InvoiceAudit[];
}

export interface BlastRadius {
  total_transactions_tested: number;
  fraud_blocked_usd: number;
  fraud_missed_usd: number;
  false_positive_volume_usd: number;
  benign_accounts_impacted: number;
  benign_account_ids: string[];
  verified_payroll_blocked: number;
  precision: number;
  recall: number;
  f1: number;
  recommended_gate: string;
}

export interface ThoughtEntry {
  id: string;
  round: number;
  agent: string;
  model: string;
  text: string;
}
