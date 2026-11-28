"""Deterministic graph & velocity feature computation engine.

Computes 1-hour / 24-hour velocity, structuring near-threshold counts,
device-fingerprint sharing, and directed 2-hop / 3-hop fund cycles via networkx.
"""

from __future__ import annotations

from collections import defaultdict
import networkx as nx

from backend.schemas import EnrichedTransaction, RawTransaction

# Exact allowlisted variables exposed to AST rule expressions (ground-truth labels excluded!)
ALLOWED_RULE_FEATURES: dict[str, str] = {
    "amount": "float — Transaction USD amount",
    "channel": "str — One of: 'instant_wire', 'ach_same_day', 'fednow_rtp', 'corporate_card'",
    "sender_dormant_days": "int — Days sender account was inactive prior to today",
    "sender_avg_30d_amount": "float — Sender historical 30-day average USD transfer size",
    "receiver_account_age_days": "int — Beneficiary account age in days (low = newly opened shell/mule)",
    "is_verified_payroll": "bool — True if registered corporate payroll batch",
    "tx_count_1h": "int — Sender outgoing tx count in trailing 60 minutes",
    "sum_amount_24h": "float — Sender cumulative outgoing USD volume in 24h window",
    "near_threshold_count_24h": "int — Sender tx count in $7,500-$9,999 structuring band in 24h",
    "unique_receivers_1h": "int — Distinct receivers paid by sender in trailing 60 minutes",
    "in_2hop_cycle": "bool — True if sender->receiver is part of a 2-hop or 3-hop circular fund loop (A->B->A or A->B->C->A)",
    "fan_out_degree": "int — Total distinct receivers paid by sender in batch",
    "fan_in_degree": "int — Total distinct senders paying receiver in batch (mule collector hub)",
    "shared_device_sender_count": "int — Distinct sender accounts sharing the same device_id",
    "amount_vs_30d_ratio": "float — Ratio: amount / max(sender_avg_30d_amount, 1.0)",
    "invoice_mismatch_flag": "bool — True if multimodal check flagged a forged or mismatched invoice attachment",
}


def compute_cycle_edges(transactions: list[RawTransaction]) -> set[tuple[str, str]]:
    """Finds all directed edges participating in 2-hop or 3-hop circular fund flows."""
    graph = nx.DiGraph()
    for tx in transactions:
        if tx.sender_id != tx.receiver_id:
            graph.add_edge(tx.sender_id, tx.receiver_id)

    cycle_edges: set[tuple[str, str]] = set()
    # length_bound=3 captures 2-node loops (A->B->A) and 3-node shell rings (A->B->C->A)
    for cycle in nx.simple_cycles(graph, length_bound=3):
        if len(cycle) >= 2:
            for idx in range(len(cycle)):
                u = cycle[idx]
                v = cycle[(idx + 1) % len(cycle)]
                cycle_edges.add((u, v))
    return cycle_edges


def enrich_transactions(transactions: list[RawTransaction]) -> list[EnrichedTransaction]:
    """Deterministically enriches a batch of RawTransactions with graph and velocity features."""
    if not transactions:
        return []

    cycle_edges = compute_cycle_edges(transactions)

    by_sender: dict[str, list[RawTransaction]] = defaultdict(list)
    fan_out_sets: dict[str, set[str]] = defaultdict(set)
    fan_in_sets: dict[str, set[str]] = defaultdict(set)
    device_senders: dict[str, set[str]] = defaultdict(set)

    for tx in transactions:
        by_sender[tx.sender_id].append(tx)
        fan_out_sets[tx.sender_id].add(tx.receiver_id)
        fan_in_sets[tx.receiver_id].add(tx.sender_id)
        device_senders[tx.device_id].add(tx.sender_id)

    enriched: list[EnrichedTransaction] = []
    for tx in transactions:
        sender_txs = by_sender[tx.sender_id]
        t_now = tx.timestamp_min

        # Trailing 60-minute window [t_now - 60, t_now]
        window_1h = [
            other for other in sender_txs if (t_now - 60) <= other.timestamp_min <= t_now
        ]
        # Trailing 24-hour window [t_now - 1440, t_now]
        window_24h = [
            other for other in sender_txs if (t_now - 1440) <= other.timestamp_min <= t_now
        ]

        tx_count_1h = len(window_1h)
        unique_receivers_1h = len({other.receiver_id for other in window_1h})
        sum_amount_24h = round(sum(other.amount for other in window_24h), 2)
        near_threshold_count_24h = sum(
            1 for other in window_24h if 7500.0 <= other.amount < 10000.0
        )

        baseline = max(tx.sender_avg_30d_amount, 1.0)
        amount_vs_30d_ratio = round(tx.amount / baseline, 2)

        enriched.append(
            EnrichedTransaction(
                **tx.model_dump(),
                tx_count_1h=tx_count_1h,
                sum_amount_24h=sum_amount_24h,
                near_threshold_count_24h=near_threshold_count_24h,
                unique_receivers_1h=unique_receivers_1h,
                in_2hop_cycle=(tx.sender_id, tx.receiver_id) in cycle_edges,
                fan_out_degree=len(fan_out_sets[tx.sender_id]),
                fan_in_degree=len(fan_in_sets[tx.receiver_id]),
                shared_device_sender_count=len(device_senders[tx.device_id]),
                amount_vs_30d_ratio=amount_vs_30d_ratio,
            )
        )

    return enriched
