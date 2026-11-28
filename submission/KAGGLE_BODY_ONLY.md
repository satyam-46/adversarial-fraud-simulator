## 1. Overview: Problem, Target Persona & Solution

- **Who It Is For:** **Payment Risk Engineers and Fraud Strategy Leads** at banks, fintechs, and payment processors operating instant-settlement rails (FedNow, RTP, UPI, same-day B2B wires).
- **The Problem:** Once an instant wire settles, funds are irrevocable. Yet static fraud rules (e.g., `amount >= 10000` or simple single-hop velocity caps) fail whenever attackers split transfers just under reporting thresholds (*smurfing*), route funds around newly opened 3-node shell cycles (`A -> B -> C -> A`), or pair hijacked dormant corporate accounts with doctored vendor invoices. Worse, teams only discover blind spots *after* losses occur, and rushed manual rule patches routinely freeze legitimate corporate payroll or B2B escrow settlements.
- **What Our Solution Does:** **Adversarial Red-Team Fraud Simulator** is a live, glass-box adversarial arena hosted on Google Cloud Run. Before shipping rules to production, a Risk Engineer clicks a scenario (or injects a custom evasion tactic) to run a multi-round battle: parallel **Gemini 4 Hydrogen** subagents invent evasive fraud mutations + realistic benign cover traffic, a **zero-`eval()` deterministic Python AST & graph sandbox** computes exact Precision/Recall/F1, stateful **Gemini 4 Neon & Carbon** defenders author targeted rule patches with explicit false-positive guardrails, and a **Human-in-the-Loop Canary Gate** keeps humans in control before any rule touches customer money.

---

## 2. Demo Video & How Judges Can Test Live (No Login Required)

- **Watch 2m30s Narrated Demo Video:** https://youtu.be/VW1R29m5zdQ
- **Try the Live App on Google Cloud Run:** https://adversarial-fraud-simulator-212762526927.us-central1.run.app *(zero login or API key entry needed—hosted on our sprint Cloud Run credits).*

**60-Second Judge Test Steps:**
1. Open the Cloud Run URL above and click **Run** on any preset (*Sub-Threshold Smurfing vs. Payroll*, *2-Hop & 3-Hop Shell Mule Ring*, or *Dormant Takeover + Forged Invoice Wire*).
2. Watch live **Gemini 4 Thought Summaries** stream on the left while the right pane updates each round's **Attacker vs. Defender diagnosis**, **Safe AST Rule Diffs**, and **Transaction Graph Signals** (`in_2hop_cycle`, `shared_device_sender_count`, `invoice_mismatch_flag`).
3. Click the **Canary Gate & Invoice Lab** tab to inspect cumulative dollar blast radius, apply a custom Risk Officer guardrail constraint (re-solved live by stateful Neon), verify vendor invoices with multimodal Hydrogen, or synthesize a test invoice live with **Nano Banana 2.1**.

---

## 3. Technical Breakdown & Gemini 4 Multi-Model Architecture

*(See the Architecture Diagram and Full-HD Live Run Screenshots in the Media Gallery above.)*

```text
[React Material 3 Glass-Box UI]  <==== Live SSE (thought_summary deltas, metrics, rule diffs) ====
        |                                                                                         |
  (1-Click Preset / Custom Tactic)                                                                |
        v                                                                                         |
[01 Parallel Gemini 4 Hydrogen Swarm]  --(Synthetic Fraud + Benign Twin + Multimodal Invoice)-->  |
        v                                                                                         |
[02 Deterministic Python AST + networkx Sandbox] <---> [Cumulative Regression Vault (Rounds 1..N)]|
        | (Evaded Fraud + False Positives)                                                        |
        v                                                                                         |
[03 Stateful Gemini 4 Neon Defender] --(Auto-Escalates via previous_interaction_id)--> [Gemini 4 Carbon]
        |                                                                                         |
        +-----(AST-Validated Rule Patch + false_positive_guard)---> [05 Human Canary Sign-Off Gate]
```

Every model in our **Google GenAI SDK (`google-genai >= 3.5.0`, Interactions API `v1`)** pipeline serves a distinct architectural role:

1. **Parallel Red-Team & Benign Digital Twin (`gemini-4-hydrogen`):**
   Each round executes two concurrent `gemini-4-hydrogen` calls (`asyncio.gather`) constrained by strict Pydantic `response_format` JSON schemas. One worker synthesizes positive-class boundary anomalies targeting blind spots in active rules; the second generates hard-negative commercial traffic (verified SMB payroll bursts, quarterly facility leases, linear supply chains) to penalize over-broad rules.
2. **Multimodal Wire Invoice Verification (`gemini-4-hydrogen` + `gemini-nano-banana-2.1`):**
   When invoice attachments are present, `gemini-4-hydrogen` inspects the invoice image alongside wire transfer metadata (`amount`, `receiver_id`, `memo`) to detect overlaid payment boxes or line-item sum mismatches, setting `invoice_mismatch_flag` deterministically. `gemini-nano-banana-2.1` powers on-demand synthetic invoice generation in the Invoice Lab.
3. **Stateful Primary Defender (`gemini-4-neon`):**
   Chained across rounds with **`previous_interaction_id`**, Neon retains cross-round context automatically and authors concise AST predicates + `false_positive_guard` clauses. An automatic in-session AST self-repair loop guarantees 100% syntactic and allowlist validity.
4. **Root-Cause Invariant Escalation (`gemini-4-carbon`):**
   When Cumulative Vault F1 dips or recall drops below 45%, the orchestrator escalates *within the same `previous_interaction_id` session* to **`gemini-4-carbon`** to synthesize multi-signal graph and velocity invariants.
5. **Zero-`eval()` Deterministic Verification (`backend/feature_engine.py` & `backend/rule_sandbox.py`):**
   Models never score themselves. Pure Python + `networkx.simple_cycles` computes 16 graph/velocity features, and `ast.parse(mode="eval")` traverses allowlisted AST nodes directly (zero `eval()`/`exec()`), tracking true `Precision`, `Recall`, and `F1` across a growing **Cumulative Regression Vault**.

---

## 4. Empirical Results & Sprint Engineering Learnings

Across live 3-round adversarial evaluations (*Shell Mule Ring* & *Dormant Takeover + Forged Invoice Wire*):
- **Baseline Static Rules:** `0.000` Vault F1 (`$0` blocked).
- **Round 1 (`Hydrogen` -> `Neon`):** Caught multi-hop shell cycles and flagged 100% of doctored `$19,850` invoices while sparing `$20,400` facility leases -> **`1.000` Vault F1**.
- **Round 2 (`Hydrogen` Shared-Device Fan-In -> Escalated to `Carbon`):** Pre-patch F1 dropped; **Gemini 4 Carbon** synthesized `R03_MULE_HUB_SYBIL_GRAPH` -> restored **`1.000` Vault F1**.
- **Round 3 (`Hydrogen` Multi-Signal Convergence -> `Neon`):** Added a 5th orthogonal rule with zero regression across the Cumulative Vault -> **`1.000` Final Vault F1** (`100%` Precision, `100%` Recall, **`0` corporate payroll accounts frozen**).

---

## 5. Project Links & Citation

- **Live Deployed App (Google Cloud Run):** https://adversarial-fraud-simulator-212762526927.us-central1.run.app
- **Public GitHub Repository:** https://github.com/satyam-46/adversarial-fraud-simulator
- **Demo Video (YouTube):** https://youtu.be/VW1R29m5zdQ

```bibtex
@misc{gemini-4-sprints-bangalore-edition,
    author = {Google DeepMind and Google Cloud and Kaggle},
    title = {Gemini 4 Sprints - Bangalore Edition},
    year = {2026},
    howpublished = {\url{https://kaggle.com/competitions/gemini-4-sprints-bangalore-edition}},
    note = {Kaggle}
}
```
