"""Pydantic schema for the YAML policy document.

The loader validates every rule at startup. Unknown operators, missing fields
and ambiguous condition groups are rejected before the app serves a request.
"""

from __future__ import annotations

import re
from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.authorization.conditions import ALL_OPERATORS, UNARY_OPERATORS

_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,79}$"
_ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*:[a-z][a-z0-9_-]*$")
_RESOURCE_PATTERN = r"^[a-z][a-z0-9_-]*$"
_PATH_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*(\.[a-zA-Z_][a-zA-Z0-9_]*)*$")


class Condition(BaseModel):
    """One comparison: ``left <operator> value`` or ``left <operator> right``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    left: str = Field(min_length=1, max_length=200)
    operator: str
    right: str | None = Field(default=None, min_length=1, max_length=200)
    value: Any = None

    @field_validator("operator")
    @classmethod
    def _known_operator(cls, value: str) -> str:
        if value not in ALL_OPERATORS:
            raise ValueError(
                f"Unknown operator '{value}'. Allowed operators: {sorted(ALL_OPERATORS)}."
            )
        return value

    @field_validator("left")
    @classmethod
    def _valid_left_path(cls, value: str) -> str:
        if not _PATH_PATTERN.match(value):
            raise ValueError(f"Invalid fact path '{value}'.")
        return value

    @field_validator("right")
    @classmethod
    def _valid_right_path(cls, value: str | None) -> str | None:
        if value is not None and not _PATH_PATTERN.match(value):
            raise ValueError(f"Invalid fact path '{value}'.")
        return value

    @model_validator(mode="after")
    def _check_operands(self) -> "Condition":
        has_value = "value" in self.model_fields_set
        has_right = self.right is not None
        if self.operator in UNARY_OPERATORS:
            if has_value or has_right:
                raise ValueError(f"Operator '{self.operator}' does not take 'right' or 'value'.")
        elif has_right == has_value:
            raise ValueError(
                f"Operator '{self.operator}' needs exactly one of 'right' or 'value'."
            )
        return self


ConditionNode = Union[Condition, "ConditionGroup"]


class ConditionGroup(BaseModel):
    """Boolean group: exactly one of ``all``, ``any`` or ``not``."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    all: tuple[ConditionNode, ...] = ()
    any: tuple[ConditionNode, ...] = ()
    not_: ConditionNode | None = Field(default=None, alias="not")

    @model_validator(mode="after")
    def _exactly_one_combinator(self) -> "ConditionGroup":
        used = int(bool(self.all)) + int(bool(self.any)) + int(self.not_ is not None)
        if used != 1:
            raise ValueError("A condition group must define exactly one of 'all', 'any' or 'not'.")
        return self


ConditionGroup.model_rebuild()


class PolicyRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=_ID_PATTERN)
    description: str = ""
    effect: Literal["allow", "deny"]
    resource: str = Field(pattern=_RESOURCE_PATTERN, max_length=80)
    actions: tuple[str, ...] = Field(min_length=1)
    conditions: ConditionGroup

    @field_validator("description", mode="before")
    @classmethod
    def _empty_description(cls, value: Any) -> Any:
        return "" if value is None else value

    @field_validator("actions")
    @classmethod
    def _valid_actions(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for action in value:
            if not _ACTION_PATTERN.match(action) or len(action) > 100:
                raise ValueError(
                    f"Invalid action '{action}'. Use 'resource:verb' in lowercase, e.g. 'task:update'."
                )
        if len(set(value)) != len(value):
            raise ValueError("A policy must not list the same action twice.")
        return value


class PolicyDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    default_effect: Literal["deny"] = "deny"
    policies: tuple[PolicyRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_policy_ids(self) -> "PolicyDocument":
        ids = [rule.id for rule in self.policies]
        duplicates = sorted({policy_id for policy_id in ids if ids.count(policy_id) > 1})
        if duplicates:
            raise ValueError(f"Duplicate policy ids: {', '.join(duplicates)}")
        return self
