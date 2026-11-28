"""Unit tests for the deterministic feature engine and zero-eval AST rule sandbox."""

import pytest

from backend.rule_sandbox import (
    RuleValidationError,
    evaluate_batch,
    parse_and_validate_predicate,
    validate_ruleset,
)
from backend.schemas import FraudRule, RawTransaction


def _make_tx(**overrides) -> RawTransaction:
    defaults = dict(
        tx_id="tx_1",
        timestamp_min=100,
        sender_id="acct_a",
        receiver_id="acct_b",
        amount=5000.0,
        channel="instant_wire",
        sender_dormant_days=2,
        sender_avg_30d_amount=4000.0,
        receiver_account_age_days=365,
        device_id="dev_1",
        is_verified_payroll=False,
        memo="Invoice #104",
        attack_tag="benign_vendor",
        is_fraud=False,
    )
    defaults.update(overrides)
    return RawTransaction(**defaults)


def test_ast_blocks_unsafe_constructs_and_labels():
    # Function calls blocked
    with pytest.raises(RuleValidationError, match="Disallowed AST construct"):
        parse_and_validate_predicate("__import__('os').system('ls')")

    # Attribute access blocked
    with pytest.raises(RuleValidationError, match="Disallowed AST construct"):
        parse_and_validate_predicate("channel.__class__ == 'str'")

    # Ground-truth label cheating blocked
    with pytest.raises(RuleValidationError, match="Forbidden identifier"):
        parse_and_validate_predicate("is_fraud == True")

    # Constant tautology blocked
    with pytest.raises(RuleValidationError, match="at least one transaction feature"):
        parse_and_validate_predicate("1 == 1")

    # Unknown feature blocked
    with pytest.raises(RuleValidationError, match="Unknown feature"):
        parse_and_validate_predicate("magic_score > 0.9")


def test_structuring_velocity_and_payroll_guard():
    # 3 structured smurfing splits from fraudster vs 3 verified payroll splits from SMB
    txs = [
        _make_tx(tx_id="f1", sender_id="smurf_1", receiver_id="mule_1", amount=9400, timestamp_min=10, is_fraud=True),
        _make_tx(tx_id="f2", sender_id="smurf_1", receiver_id="mule_2", amount=9500, timestamp_min=25, is_fraud=True),
        _make_tx(tx_id="f3", sender_id="smurf_1", receiver_id="mule_3", amount=9600, timestamp_min=40, is_fraud=True),
        _make_tx(tx_id="b1", sender_id="smb_pay", receiver_id="emp_1", amount=9200, timestamp_min=10, is_verified_payroll=True, is_fraud=False),
        _make_tx(tx_id="b2", sender_id="smb_pay", receiver_id="emp_2", amount=9300, timestamp_min=15, is_verified_payroll=True, is_fraud=False),
        _make_tx(tx_id="b3", sender_id="smb_pay", receiver_id="emp_3", amount=9100, timestamp_min=20, is_verified_payroll=True, is_fraud=False),
    ]

    # Naive static rule misses all sub-$10k splits
    static_rule = [
        FraudRule(
            rule_id="R01",
            name="Static 10k Threshold",
            expression="amount >= 10000",
            false_positive_guard="",
            rationale="Legacy CTR threshold",
        )
    ]
    res_static = evaluate_batch(txs, static_rule)
    assert res_static.metrics.recall == 0.0
    assert len(res_static.evaded_fraud) == 3

    # Patched velocity rule WITH false_positive_guard catches smurf_1 (tx f2, f3 or all if sum/count) and spares payroll
    patched_rule = [
        FraudRule(
            rule_id="R02",
            name="Sub-Threshold Smurfing Burst",
            expression="near_threshold_count_24h >= 2 or (amount >= 7500 and amount < 10000 and tx_count_1h >= 1 and receiver_account_age_days < 400)",
            false_positive_guard="not is_verified_payroll",
            rationale="Catches structured splits while exempting verified payroll",
        )
    ]
    assert validate_ruleset(patched_rule) == []
    res_patched = evaluate_batch(txs, patched_rule)
    assert res_patched.metrics.tp == 3
    assert res_patched.metrics.fp == 0
    assert res_patched.metrics.f1 == 1.0


def test_2hop_and_3hop_shell_cycle_detection():
    # A -> B -> C -> A circular shell mule ring vs normal linear chain X -> Y -> Z
    txs = [
        _make_tx(tx_id="c1", sender_id="ring_a", receiver_id="ring_b", amount=3200, receiver_account_age_days=5, is_fraud=True),
        _make_tx(tx_id="c2", sender_id="ring_b", receiver_id="ring_c", amount=3150, receiver_account_age_days=4, is_fraud=True),
        _make_tx(tx_id="c3", sender_id="ring_c", receiver_id="ring_a", amount=3100, receiver_account_age_days=5, is_fraud=True),
        _make_tx(tx_id="n1", sender_id="cust_x", receiver_id="vendor_y", amount=3200, receiver_account_age_days=400, is_fraud=False),
        _make_tx(tx_id="n2", sender_id="vendor_y", receiver_id="supplier_z", amount=1800, receiver_account_age_days=900, is_fraud=False),
    ]

    cycle_rule = [
        FraudRule(
            rule_id="R03",
            name="Circular Shell Ring",
            expression="in_2hop_cycle and receiver_account_age_days < 30",
            false_positive_guard="not is_verified_payroll",
            rationale="Detects rapid circular fund layering across newly created shell entities",
        )
    ]
    res = evaluate_batch(txs, cycle_rule)
    assert res.metrics.tp == 3
    assert res.metrics.fp == 0
    assert res.metrics.f1 == 1.0
