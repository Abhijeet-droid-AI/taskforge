"""Load and validate the YAML policy file."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import ValidationError

from app.authorization.engine import PolicyEngine
from app.authorization.policies import PolicyDocument
from app.core.config import get_settings

DEFAULT_POLICY_PATH = Path(__file__).with_name("policies.yaml")


class PolicyConfigurationError(RuntimeError):
    """The policy file is missing or invalid. The app must not start."""


def load_policy_engine(path: str | Path | None = None) -> PolicyEngine:
    policy_path = Path(path) if path is not None else DEFAULT_POLICY_PATH
    try:
        text = policy_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PolicyConfigurationError(
            f"Cannot read authorization policy file: {policy_path}"
        ) from exc

    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PolicyConfigurationError(
            f"Invalid YAML in authorization policy file: {policy_path}"
        ) from exc

    if not isinstance(raw, dict):
        raise PolicyConfigurationError(
            f"Authorization policy file must contain a mapping: {policy_path}"
        )

    try:
        document = PolicyDocument.model_validate(raw)
    except ValidationError as exc:
        raise PolicyConfigurationError(
            f"Invalid authorization policies in {policy_path}: {exc}"
        ) from exc

    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return PolicyEngine(
        document=document,
        source=str(policy_path),
        version=f"v{document.version}-{digest}",
    )


@lru_cache(maxsize=1)
def get_policy_engine() -> PolicyEngine:
    """Load the active policy file once per process."""
    configured = get_settings().authorization_policy_path
    return load_policy_engine(configured or None)


def reset_policy_engine() -> None:
    """Clear the cached engine (used by tests and after config changes)."""
    get_policy_engine.cache_clear()
