# Adversarial Red-Team Fraud Simulator: Closed-Loop Financial Rule Hardening with Gemini 4

**Subtitle:** A multi-agent financial risk arena where Gemini 4 Hydrogen, Neon, and Carbon stress-test and patch deterministic AST fraud rules in real time before attacks land.

**Track:** Finance — Automated Risk Modeling & Fraud Detection

---

## 1. Problem & Target Persona

Modern instant-payment rails (FedNow, RTP, UPI, same-day B2B wires) settle funds irrevocably in seconds. **Payment Risk Engineers and Fraud Strategy Leads** must ship detection rules that stop novel fraud without freezing legitimate commercial payroll or vendor settlements. Today, their workflow suffers from two major bottlenecks:

1. **Static rules fail against adaptive mutations:** Legacy thresholds (e.g., `amount >= 10000`) and single-hop velocity caps are trivially bypassed when attackers split amounts just below thresholds (*smurfing*), cycle funds across newly registered 3-node shell entities (`A -> B -> C -> A`), or compromise dormant corporate treasury accounts using doctored vendor invoices.
2. **Reactive whack-a-mole & collateral false positives:** Blind spots are typically discovered only *after* financial losses occur. Worse, rushed emergency rule patches often break prior protections or freeze verified corporate payroll runs.

**Our Solution:** **Adversarial Red-Team Fraud Simulator** is a one-click, glass-box adversarial arena built on Google Cloud Run. Before promoting a ruleset to production, a Payment Risk Engineer runs multi-round closed-loop simulations where red-team subagents probe active rules for blind spots, a **zero-`eval()` deterministic Python AST & graph sandbox** computes ground-truth Precision/Recall/F1, stateful defender models synthesize surgical rule patches with explicit false-positive guardrails, and a **Human-in-the-Loop Canary Gate** enforces human sign-off before any rule touches customer money.

---

## 2. Gemini 4 Architecture & Multi-Model Integration

Rather than wrapping a single prompt, our architecture orchestrates four specialized capabilities across the **Gemini Interactions API (`v1`, `google-genai >= 3.5.0`)**, matching each model's reasoning depth and latency profile to its exact job in the loop:

1. **Parallel Red-Team & Benign Digital Twin (`gemini-4-hydrogen`):**
   Each round launches two concurrent `gemini-4-hydrogen` workers via `asyncio.gather` using strict Pydantic `response_format` JSON schemas:
   - *Synthetic Anomaly Generator:* Inspects the active AST ruleset and constructs realistic positive-class boundary transactions (sub-threshold structuring bursts, multi-sender shared-device rings, 3-node circular shell loops, dormant treasury spikes) engineered to slip past current boolean predicates.
   - *Benign Commercial Digital Twin:* Simultaneously generates hard-negative legitimate traffic—bi-weekly verified SMB payroll batches, high-value quarterly facility leases, and linear (acyclic) B2B supply chains—designed to penalize naive or overly broad rules with False Positives.

2. **Multimodal Wire Invoice Verification & Forgery Lab (`gemini-4-hydrogen` + `gemini-nano-banana-2.1`):**
   Financial fraud frequently pairs an urgent wire transfer with a visually altered PDF/image invoice. When multimodal mode is active, `gemini-4-hydrogen` cross-examines attached vendor invoice scans against outgoing wire metadata (`amount`, `receiver_id`, `memo`), detecting altered beneficiary boxes or line-item sum discrepancies and feeding a deterministic `invoice_mismatch_flag` into the rule sandbox. Risk engineers can also synthesize fresh discrepant test invoices live in the UI using **`gemini-nano-banana-2.1`**.

3. **Stateful Primary Defender with AST Self-Repair (`gemini-4-neon`):**
   Chained across rounds via stateful **`previous_interaction_id`** sessions (benefiting from automatic implicit context caching), `gemini-4-neon` retains institutional memory of every prior round's evasions and false alarms. It outputs structured `FraudRule` patches pairing a primary detection `expression` with an explicit `false_positive_guard` (e.g., `not is_verified_payroll and receiver_account_age_days < 250`). Every proposed rule is immediately checked by our AST validator; if any syntax or allowlist violation occurs, Neon self-repairs in-session before scoring.

4. **Dynamic Root-Cause Escalation (`gemini-4-carbon`):**
   If a round triggers a severe evasion breakthrough (`Recall < 45%`) or causes a regression on the **Cumulative Vault**, the orchestrator escalates *inside the exact same `previous_interaction_id` session* from `gemini-4-neon` to **`gemini-4-carbon`**. Carbon synthesizes multi-feature structural and graph invariants (combining `in_2hop_cycle`, `shared_device_sender_count`, `amount_vs_30d_ratio`, and dormancy) instead of brittle single-threshold tweaks.

5. **Real-Time Glass-Box Thought Streaming (`thinking_summaries="auto"`):**
   Every agent streams incremental `thought_summary` SSE deltas (`step.delta`) directly into a Material Design 3 split-screen UI so Risk Engineers watch Hydrogen, Neon, and Carbon reason live rather than staring at opaque spinners.

---

## 3. Deterministic Verification & Human Control Over Money

- **Zero Hallucinated Metrics & Zero `eval()`:** Models never grade themselves and never execute arbitrary code. `backend/feature_engine.py` uses `networkx.DiGraph` (`nx.simple_cycles`) and sliding time windows to compute 16 allowlisted graph and velocity features. `backend/rule_sandbox.py` parses predicates via `ast.parse(mode="eval")`, rejects function calls, attribute access, tautologies, and ground-truth labels (`is_fraud`), and traverses AST nodes directly.
- **Cumulative Regression Vault:** Every patched ruleset is scored against both the *current round's batch* and an immutable vault of *all prior rounds' transactions*, ensuring Round 3's patch never silently breaks Round 1's protection.
- **Human-in-the-Loop Canary Promotion Gate:** Aligned with safe financial AI practices, rules never auto-deploy. The Canary Gate quantifies exact dollar blast radius (fraud USD blocked vs. benign accounts impacted vs. verified payroll frozen) and lets the Risk Engineer either **Approve & Export Canary JSON** or type a natural-language guardrail constraint (e.g., *"Never flag corporate_card under \$5,000 unless in_2hop_cycle is True"*) for stateful `gemini-4-neon` re-patching and instant re-verification.

---

## 4. Empirical Evaluation & Engineering Challenges Solved

Across live 3-round adversarial evaluations on the *Dormant Takeover + Forged Invoice Wire* benchmark:
- **Baseline Legacy Rule (`amount >= 25000 and channel == 'instant_wire'`):** `0.000` Vault F1 (`$0` blocked).
- **Round 1 (`Hydrogen` + Multimodal -> `Neon`):** Caught dormant sub-threshold wires and flagged 100% of doctored `$19,850` invoices while clearing genuine `$20,400` facility leases -> **`1.000` Vault F1**.
- **Round 2 (`Hydrogen` Shared-Device Spike -> Escalated to `Carbon`):** Pre-patch F1 dropped to `0.250`; **Gemini 4 Carbon** synthesized `R04_SHARED_DEVICE_ATO_RING` -> restored **`1.000` Vault F1**.
- **Round 3 (`Hydrogen` Split ACH + 3-Node Loop -> `Neon`):** Pre-patch F1 dipped to `0.286`; Neon added `R05_CIRCULAR_LAYERING_STRUCTURING` -> **`1.000` Final Cumulative Vault F1** (`Precision = 1.00`, `Recall = 1.00`, **`$261,050` synthetic fraud blocked**, **`0` payroll accounts frozen**).

**Key Sprint Hurdles Overcome:**
1. *Safety Classifier Hardening:* Early offensive red-team phrasing triggered false-positive safety blocks (`content_blocked`). Reframing agent instructions into authorized Financial Risk QA Benchmark terminology and adding a live user-prompt sanitizer eliminated blocks completely while preserving adversarial rigor.
2. *Cloud Run SSE & Stateful Affinity:* Configured multi-stage Docker packaging with `--session-affinity`, `--timeout 600`, parallelized multimodal `ThreadPoolExecutor` checks, and calibrated `thinking_level` budgets so live runs stream smoothly in a single container.

---

## 5. Project Links & Citation

- **Live Demo (Google Cloud Run):** https://adversarial-fraud-simulator-212762526927.us-central1.run.app
- **Public GitHub Repository:** *(Insert your public `https://github.com/satyam-46/...` link here before clicking Submit)*

```bibtex
@misc{gemini-4-sprints-bangalore-edition,
    author = {Google DeepMind and Google Cloud and Kaggle},
    title = {Gemini 4 Sprints - Bangalore Edition},
    year = {2026},
    howpublished = {\url{https://kaggle.com/competitions/gemini-4-sprints-bangalore-edition}},
    note = {Kaggle}
}
```
