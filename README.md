# Adversarial Red-Team Fraud Simulator

**Closed-loop financial fraud stress-testing & deterministic Python AST rule remediation powered by Gemini 4 (`Hydrogen`, `Neon`, `Carbon`, and `Nano Banana 2.1`).**

- **Live Demo (Google Cloud Run)**: https://adversarial-fraud-simulator-212762526927.us-central1.run.app
- **Demo Video (2m30s Walkthrough)**: https://youtu.be/VW1R29m5zdQ
- **Public Repository**: https://github.com/satyam-46/adversarial-fraud-simulator
- **Track**: Finance — Automated Risk Modeling & Fraud Detection (*Gemini 4 Sprints – Bangalore Edition*)
- **License**: Apache 2.0

---

## Why This Exists

Payment Risk Engineers launching instant-settlement rails (FedNow, RTP, UPI, instant wires) face two structural problems:
1. **Static rules miss novel mutations**: Fixed dollar caps (`amount >= 10000`) and single-hop velocity checks fail as soon as adversaries split transfers under reporting thresholds, cycle funds through 3-node shell entities (`A -> B -> C -> A`), or hijack dormant corporate accounts with doctored vendor invoices.
2. **Remediation is reactive and fragile**: Teams discover blind spots only *after* losses occur, and hasty manual patches frequently freeze legitimate corporate payroll or B2B escrow traffic.

**Adversarial Red-Team Fraud Simulator** pre-flights detection rules *before* attacks land by pitting parallel **Gemini 4 Hydrogen** red-team and benign digital-twin subagents against stateful **Gemini 4 Neon & Carbon** defenders—scored exclusively by a **zero-`eval()` deterministic Python AST & `networkx` graph sandbox** and gated by a **Human-in-the-Loop Canary Sign-Off**.

---

## Architecture & Gemini 4 Multi-Model Orchestration

```mermaid
flowchart LR
    subgraph UI["Material 3 Glass-Box UI (React + Vite)"]
        Presets["One-Click Presets & Custom Red-Team Prompt"]
        Thoughts["Live Gemini 4 Thought Summaries Stream"]
        Diff["AST Rule Diff + Graph Forensics"]
        Canary["Human Canary Gate & Multimodal Invoice Lab"]
    end

    subgraph Arena["FastAPI SSE Orchestrator (Google Cloud Run)"]
        H1["gemini-4-hydrogen (Red-Team Anomaly Gen)"]
        H2["gemini-4-hydrogen (Benign Traffic Digital Twin)"]
        H3["gemini-4-hydrogen + Nano Banana 2.1 (Invoice Check)"]
        Sandbox["Zero-eval() Python AST + networkx Sandbox"]
        Vault["Cumulative Regression Vault (Rounds 1..N)"]
        Neon["gemini-4-neon (Stateful Defender via previous_interaction_id)"]
        Carbon["gemini-4-carbon (In-Session Escalation on Regression)"]
    end

    Presets --> H1 & H2
    H1 & H2 --> H3 --> Sandbox
    Sandbox <--> Vault
    Sandbox -->|"Evaded Fraud + False Positives"| Neon
    Neon -.->|"Vault F1 dip / breakthrough"| Carbon
    Neon & Carbon -->|"AST-Validated Rules + Guardrails"| Sandbox
    Arena ==>|"Live SSE (thoughts, metrics, diffs)"| Thoughts & Diff & Canary
```

### How Each Gemini 4 Model Earns Its Place (`Interactions API v1`)

| Arena Component | Model Identifier | Key Capabilities Used |
| :--- | :--- | :--- |
| **Parallel Red-Team + Benign Digital Twin** | `gemini-4-hydrogen` | Concurrent `asyncio` structured outputs (`Pydantic` JSON schema) + live `thinking_summaries="auto"` streaming |
| **Multimodal Wire Invoice Auditor** | `gemini-4-hydrogen` | Cross-checks attached B2B vendor invoice images against wire amount/beneficiary/memo to set `invoice_mismatch_flag` |
| **Stateful Primary Defender** | `gemini-4-neon` | Multi-turn session memory via `previous_interaction_id`, authoring safe AST predicates + `false_positive_guard` with automatic AST self-repair |
| **Deep Invariant Escalation** | `gemini-4-carbon` | Chained onto Neon's `previous_interaction_id` when Cumulative Vault F1 dips or recall drops below threshold, synthesizing multi-signal graph/velocity invariants |
| **Synthetic Forged Invoice Lab** | `gemini-nano-banana-2.1` | On-demand generation of test B2B invoices with discrepant/amended wire boxes for interactive multimodal stress-testing |

---

## Deterministic Zero-`eval()` Sandbox & Feature Engine

Metrics are **never** estimated by an LLM, and rule expressions **never** invoke Python `eval()` or `exec()`.
- [`backend/feature_engine.py`](backend/feature_engine.py) deterministically computes 16 allowlisted velocity, structuring, device-reuse, dormancy, multimodal, and `networkx.simple_cycles` 2-hop/3-hop directed ring features (`tx_count_1h`, `sum_amount_24h`, `near_threshold_count_24h`, `in_2hop_cycle`, `shared_device_sender_count`, `amount_vs_30d_ratio`, `invoice_mismatch_flag`, etc.).
- [`backend/rule_sandbox.py`](backend/rule_sandbox.py) parses candidate rules via `ast.parse(..., mode="eval")`, enforces a strict AST node & variable allowlist (blocking function calls, attributes, tautologies, and ground-truth labels), and evaluates AST nodes directly to compute exact `Precision`, `Recall`, and `F1` across both the current round and the **Cumulative Regression Vault**.

### Verified End-to-End Dry Run (`Dormant Takeover + Forged Invoice Wire`)

| Stage | Attack Vector | Pre-Patch Round F1 | Defender Model | Post-Patch Cumulative Vault F1 |
| :--- | :--- | :---: | :--- | :---: |
| **Baseline** | Legacy `$25k` static wire cap | `0.000` | — | `0.000` (`$0` blocked) |
| **Round 1** | Dormant Sub-Threshold Wire + Doctored Invoice | `0.000` | `gemini-4-neon` | **`1.000`** (`P=1.00, R=1.00`) |
| **Round 2** | Mid-Dormancy Multi-Sender Shared-Device Spike | `0.250` | **`gemini-4-carbon`** *(escalated)* | **`1.000`** (`P=1.00, R=1.00`) |
| **Round 3** | Sub-Threshold ACH Split + 3-Node Circular Loop | `0.286` | `gemini-4-neon` | **`1.000`** (`P=1.00, R=1.00`) |
| **Canary Gate** | Human Guardrail Constraint Re-Patch | — | `gemini-4-neon` *(stateful)* | **`1.000`** (`$261,050` blocked, `0` payroll frozen) |

---

## Quickstart (Local & Cloud Run)

### 1. Run Locally
```bash
# 1. Configure your API key
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=...

# 2. Install Python & Frontend dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm --prefix frontend install && npm --prefix frontend run build

# 3. Run unit & API smoke tests
.venv/bin/python -m pytest -v

# 4. Launch single-port server at http://127.0.0.1:8000
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 2. Deploy to Google Cloud Run (One Command)
```bash
./deploy_cloud_run.sh
```
*(Configures `--cpu 2 --memory 1Gi --timeout 600 --session-affinity --cpu-boost` for smooth SSE streaming and stateful Canary sign-off. Tear down anytime with `./teardown_cloud_run.sh`.)*

---

## Citation

```bibtex
@misc{gemini-4-sprints-bangalore-edition,
    author = {Google DeepMind and Google Cloud and Kaggle},
    title = {Gemini 4 Sprints - Bangalore Edition},
    year = {2026},
    howpublished = {\url{https://kaggle.com/competitions/gemini-4-sprints-bangalore-edition}},
    note = {Kaggle}
}
```
