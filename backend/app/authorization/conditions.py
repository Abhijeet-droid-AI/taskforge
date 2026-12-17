"""Condition operators and evaluation. No ``eval`` is used anywhere.

A condition reads fact paths (for example ``project.owner_id``) and compares
them with a literal value or with another fact path. Missing facts never
grant access: unknown operators and missing values fail closed.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

MISSING = object()

UNARY_OPERATORS = frozenset({"exists", "is_null"})
BINARY_OPERATORS = frozenset({"eq", "ne", "in"})
ALL_OPERATORS = UNARY_OPERATORS | BINARY_OPERATORS


def resolve_path(roots: Mapping[str, Mapping[str, Any]], path: str) -> Any:
    """Walk a dotted path through nested mappings. Returns MISSING if absent."""
    current: Any = roots
    for part in path.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        else:
            return MISSING
    return current


def _strict_equals(left: Any, right: Any) -> bool:
    if left is MISSING or right is MISSING:
        return False
    # Avoid Python treating True == 1 or False == 0 as equal.
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    return left == right


def _op_eq(left: Any, right: Any) -> bool:
    return _strict_equals(left, right)


def _op_ne(left: Any, right: Any) -> bool:
    if left is MISSING or right is MISSING:
        return False
    return not _strict_equals(left, right)


def _op_in(left: Any, right: Any) -> bool:
    if left is MISSING or right is MISSING:
        return False
    if not isinstance(right, (list, tuple)):
        return False
    return any(_strict_equals(left, item) for item in right)


def _op_exists(left: Any) -> bool:
    return left is not MISSING and left is not None


def _op_is_null(left: Any) -> bool:
    # A missing fact is not "null": missing facts fail closed.
    return left is None


_UNARY_FUNCS = {
    "exists": _op_exists,
    "is_null": _op_is_null,
}
_BINARY_FUNCS = {
    "eq": _op_eq,
    "ne": _op_ne,
    "in": _op_in,
}


def evaluate_condition(condition: Any, roots: Mapping[str, Mapping[str, Any]]) -> bool:
    """Evaluate one leaf condition. Unknown operators return False (fail closed)."""
    operator = condition.operator
    left = resolve_path(roots, condition.left)

    if operator in _UNARY_FUNCS:
        return _UNARY_FUNCS[operator](left)

    func = _BINARY_FUNCS.get(operator)
    if func is None:
        return False

    if getattr(condition, "right", None) is not None:
        operand = resolve_path(roots, condition.right)
    else:
        operand = condition.value
    return func(left, operand)


def evaluate_node(node: Any, roots: Mapping[str, Mapping[str, Any]]) -> bool:
    """Evaluate a condition group tree (all / any / not)."""
    if hasattr(node, "left") and hasattr(node, "operator"):
        return evaluate_condition(node, roots)
    if node.all:
        return all(evaluate_node(child, roots) for child in node.all)
    if node.any:
        return any(evaluate_node(child, roots) for child in node.any)
    if node.not_ is not None:
        return not evaluate_node(node.not_, roots)
    # A validated policy always has one combinator. Anything else fails closed.
    return False
