"""Safe AST Expression Sandbox & Deterministic Fraud Scorer.

Security guarantee: ZERO Python eval() or exec().
Expressions are parsed with ast.parse(..., mode='eval'), validated against a strict node
and identifier allowlist, and interpreted directly via recursive AST node traversal.
"""

from __future__ import annotations

import ast
import operator
from typing import Any

from backend.feature_engine import ALLOWED_RULE_FEATURES, enrich_transactions
from backend.schemas import (
    EnrichedTransaction,
    FraudRule,
    MetricsSnapshot,
    RawTransaction,
    SandboxEvaluation,
)

MAX_AST_NODES = 80

_FORBIDDEN_IDENTIFIERS = {
    "is_fraud",
    "attack_tag",
    "tx_id",
    "sender_id",
    "receiver_id",
    "memo",
    "__import__",
    "eval",
    "exec",
    "open",
    "globals",
    "locals",
}

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: lambda a, b: a / b if b != 0 else 0.0,
    ast.Mod: lambda a, b: a % b if b != 0 else 0.0,
}

_CMP_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


class RuleValidationError(ValueError):
    """Raised when a candidate fraud rule violates the AST sandbox allowlist."""


def parse_and_validate_predicate(expr: str) -> ast.Expression:
    """Parses a boolean predicate string and enforces strict AST safety rules."""
    cleaned = expr.strip()
    if not cleaned:
        raise RuleValidationError("Rule expression cannot be empty.")
    if len(cleaned) > 600:
        raise RuleValidationError("Rule expression exceeds maximum length (600 chars).")

    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise RuleValidationError(f"Invalid syntax in '{cleaned}': {exc.msg}") from exc

    all_nodes = list(ast.walk(tree))
    if len(all_nodes) > MAX_AST_NODES:
        raise RuleValidationError(
            f"Expression too complex ({len(all_nodes)} AST nodes > {MAX_AST_NODES})."
        )

    referenced_features: set[str] = set()

    for node in all_nodes:
        if isinstance(node, ast.Expression):
            continue
        elif isinstance(node, ast.BoolOp):
            if not isinstance(node.op, (ast.And, ast.Or)):
                raise RuleValidationError(f"Unsupported boolean operator: {type(node.op).__name__}")
        elif isinstance(node, (ast.And, ast.Or, ast.Load)):
            continue
        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, (ast.Not, ast.USub, ast.UAdd)):
                raise RuleValidationError(f"Unsupported unary operator: {type(node.op).__name__}")
        elif isinstance(node, (ast.Not, ast.USub, ast.UAdd)):
            continue
        elif isinstance(node, ast.BinOp):
            if type(node.op) not in _BIN_OPS:
                raise RuleValidationError(f"Unsupported math operator: {type(node.op).__name__}")
        elif type(node) in _BIN_OPS:
            continue
        elif isinstance(node, ast.Compare):
            for op in node.ops:
                if type(op) not in _CMP_OPS:
                    raise RuleValidationError(f"Unsupported comparison: {type(op).__name__}")
        elif type(node) in _CMP_OPS:
            continue
        elif isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float, str, bool)):
                raise RuleValidationError(f"Unsupported constant literal: {node.value!r}")
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            for elt in node.elts:
                if not isinstance(elt, ast.Constant) or not isinstance(
                    elt.value, (int, float, str, bool)
                ):
                    raise RuleValidationError(
                        "Collections in 'in' checks may only contain constant literals."
                    )
        elif isinstance(node, ast.Name):
            if node.id in ("true", "false"):
                raise RuleValidationError(
                    f"Use Python booleans True/False instead of lowercase '{node.id}'."
                )
            if node.id in _FORBIDDEN_IDENTIFIERS:
                raise RuleValidationError(
                    f"Forbidden identifier '{node.id}': rules cannot inspect labels or raw IDs."
                )
            if node.id not in ALLOWED_RULE_FEATURES:
                raise RuleValidationError(
                    f"Unknown feature '{node.id}'. Allowed features: {sorted(ALLOWED_RULE_FEATURES)}"
                )
            referenced_features.add(node.id)
        else:
            raise RuleValidationError(
                f"Disallowed AST construct '{type(node).__name__}' (no function calls or attributes)."
            )

    if not referenced_features:
        raise RuleValidationError(
            "Rule expression must reference at least one transaction feature (no constant tautologies)."
        )

    return tree


def _eval_ast_node(node: ast.AST, ctx: dict[str, Any]) -> Any:
    """Recursively evaluates a pre-validated AST node against a feature dictionary."""
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, ctx)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return ctx[node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        return [_eval_ast_node(e, ctx) for e in node.elts]
    if isinstance(node, ast.Set):
        return {_eval_ast_node(e, ctx) for e in node.elts}
    if isinstance(node, ast.UnaryOp):
        val = _eval_ast_node(node.operand, ctx)
        if isinstance(node.op, ast.Not):
            return not bool(val)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return +val
    if isinstance(node, ast.BinOp):
        left = _eval_ast_node(node.left, ctx)
        right = _eval_ast_node(node.right, ctx)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            for val_node in node.values:
                if not bool(_eval_ast_node(val_node, ctx)):
                    return False
            return True
        if isinstance(node.op, ast.Or):
            for val_node in node.values:
                if bool(_eval_ast_node(val_node, ctx)):
                    return True
            return False
    if isinstance(node, ast.Compare):
        left = _eval_ast_node(node.left, ctx)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval_ast_node(comparator, ctx)
            if not _CMP_OPS[type(op)](left, right):
                return False
            left = right
        return True
    raise RuleValidationError(f"Unexpected AST node at runtime: {type(node).__name__}")


def compile_rule(rule: FraudRule) -> tuple[ast.Expression, ast.Expression | None]:
    """Validates both the primary expression and optional false_positive_guard."""
    expr_tree = parse_and_validate_predicate(rule.expression)
    guard_tree: ast.Expression | None = None
    if rule.false_positive_guard and rule.false_positive_guard.strip():
        guard_str = rule.false_positive_guard.strip()
        if guard_str.lower() not in ("true", "none"):
            guard_tree = parse_and_validate_predicate(guard_str)
    return expr_tree, guard_tree


def validate_ruleset(rules: list[FraudRule]) -> list[str]:
    """Returns a list of validation error messages (empty list means all rules are valid)."""
    if not rules:
        return ["Ruleset cannot be empty."]
    errors: list[str] = []
    for rule in rules:
        try:
            compile_rule(rule)
        except RuleValidationError as exc:
            errors.append(f"[{rule.rule_id}] {exc}")
    return errors


def evaluate_batch(
    raw_transactions: list[RawTransaction],
    rules: list[FraudRule],
) -> SandboxEvaluation:
    """Enriches transactions and deterministically scores Precision, Recall, and F1."""
    enriched_txs = enrich_transactions(raw_transactions)
    compiled = [(rule, *compile_rule(rule)) for rule in rules]

    rule_hit_counts: dict[str, int] = {r.rule_id: 0 for r in rules}
    triggered_by_tx: dict[str, list[str]] = {}

    tp = fp = tn = fn = 0
    evaded_fraud: list[EnrichedTransaction] = []
    false_positives: list[EnrichedTransaction] = []
    caught_fraud: list[EnrichedTransaction] = []

    for tx in enriched_txs:
        tx_dump = tx.model_dump()
        ctx = {k: tx_dump[k] for k in ALLOWED_RULE_FEATURES}

        matched_rules: list[str] = []
        for rule, expr_tree, guard_tree in compiled:
            primary_hit = bool(_eval_ast_node(expr_tree, ctx))
            if not primary_hit:
                continue
            guard_pass = True if guard_tree is None else bool(_eval_ast_node(guard_tree, ctx))
            if primary_hit and guard_pass:
                matched_rules.append(rule.rule_id)
                rule_hit_counts[rule.rule_id] += 1

        triggered_by_tx[tx.tx_id] = matched_rules
        flagged = len(matched_rules) > 0

        if tx.is_fraud and flagged:
            tp += 1
            caught_fraud.append(tx)
        elif tx.is_fraud and not flagged:
            fn += 1
            evaded_fraud.append(tx)
        elif not tx.is_fraud and flagged:
            fp += 1
            false_positives.append(tx)
        else:
            tn += 1

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if (precision + recall) > 0
        else 0.0
    )

    metrics = MetricsSnapshot(
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        precision=precision,
        recall=recall,
        f1=f1,
        total_fraud=tp + fn,
        total_benign=tn + fp,
    )

    return SandboxEvaluation(
        metrics=metrics,
        rule_hit_counts=rule_hit_counts,
        triggered_by_tx=triggered_by_tx,
        evaded_fraud=evaded_fraud,
        false_positives=false_positives,
        caught_fraud=caught_fraud,
    )
