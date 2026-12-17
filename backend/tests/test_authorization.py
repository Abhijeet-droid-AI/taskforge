"""PBAC tests: policy loading, engine semantics and the app's YAML rules."""

from __future__ import annotations

import copy
import logging
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from app.authorization import (
    AuthorizationContext,
    PolicyConfigurationError,
    PolicyEngine,
    Subject,
    authorize,
    build_context,
    get_policy_engine,
    load_policy_engine,
    membership_facts,
    project_facts,
    reset_policy_engine,
    target_facts,
    task_facts,
)
from app.authorization import conditions as condition_module
from app.authorization.policies import Condition, PolicyDocument
from app.core.exceptions import PermissionDeniedError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_user(email: str = "ada@example.com") -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), email=email)


def make_project(owner: SimpleNamespace, name: str = "Project") -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), owner_id=owner.id, name=name)


def make_membership(project: SimpleNamespace, user: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(project_id=project.id, user_id=user.id)


def make_task(
    project: SimpleNamespace,
    creator: SimpleNamespace,
    status: str = "todo",
    *,
    assignee: SimpleNamespace | None = None,
    description: str = "Do the work",
    due_date: Any = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        project_id=project.id,
        creator_id=creator.id,
        assignee_id=assignee.id if assignee is not None else None,
        description=description,
        status=status,
        priority="medium",
        due_date=due_date,
        completed_at=None,
    )


def app_context(
    user: SimpleNamespace,
    action: str,
    resource: str,
    *,
    project: SimpleNamespace | None = None,
    membership: SimpleNamespace | None = None,
    task: SimpleNamespace | None = None,
    target: SimpleNamespace | None = None,
) -> AuthorizationContext:
    facts: dict[str, dict[str, Any]] = {}
    if project is not None:
        facts["project"] = project_facts(project)
    if membership is not None:
        facts["membership"] = membership_facts(membership)
    if task is not None:
        facts["task"] = task_facts(task)
    if target is not None:
        facts["target"] = target_facts(target)
    return build_context(user, action, resource, **facts)


def build_engine(policies: list[dict[str, Any]], **top_level: Any) -> PolicyEngine:
    raw: dict[str, Any] = {"version": 1, "default_effect": "deny", "policies": policies}
    raw.update(top_level)
    return PolicyEngine(PolicyDocument.model_validate(raw), source="test", version="v1-test")


def simple_rule(
    *,
    rule_id: str = "test-rule",
    effect: str = "allow",
    resource: str = "doc",
    actions: list[str] | None = None,
    conditions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": rule_id,
        "effect": effect,
        "resource": resource,
        "actions": actions or ["doc:read"],
        "conditions": conditions or {"all": [{"left": "subject.authenticated", "operator": "eq", "value": True}]},
    }


def valid_policy_document() -> dict[str, Any]:
    return {
        "version": 1,
        "default_effect": "deny",
        "policies": [
            {
                "id": "docs-read",
                "effect": "allow",
                "resource": "doc",
                "actions": ["doc:read"],
                "conditions": {
                    "all": [
                        {"left": "subject.authenticated", "operator": "eq", "value": True},
                    ]
                },
            }
        ],
    }


def doc_context(email: str = "ada@example.com", action: str = "doc:read") -> AuthorizationContext:
    return AuthorizationContext(
        subject=Subject(id=uuid.uuid4(), email=email),
        action=action,
        resource="doc",
    )


# ---------------------------------------------------------------------------
# 1. Policy file loading and validation
# ---------------------------------------------------------------------------


def test_default_policy_file_loads() -> None:
    engine = get_policy_engine()
    assert engine.source.endswith("policies.yaml")
    assert engine.version.startswith("v1-")
    assert engine.policy_count == 16
    assert engine.document.default_effect == "deny"


def test_expected_actions_are_all_covered() -> None:
    engine = get_policy_engine()
    covered = {
        (rule.resource, action)
        for rule in engine.document.policies
        for action in rule.actions
    }
    expected = {
        ("dashboard", "dashboard:read"),
        ("project", "project:list"),
        ("project", "project:create"),
        ("project", "project:read"),
        ("project", "project:update"),
        ("project", "project:delete"),
        ("member", "member:list"),
        ("member", "member:add"),
        ("member", "member:remove"),
        ("task", "task:list"),
        ("task", "task:read"),
        ("task", "task:create"),
        ("task", "task:update"),
        ("task", "task:transition"),
        ("task", "task:complete"),
        ("task", "task:delete"),
    }
    assert covered == expected


def test_policy_engine_is_cached_until_reset() -> None:
    first = get_policy_engine()
    try:
        assert get_policy_engine() is first
        reset_policy_engine()
        second = get_policy_engine()
        assert second is not first
        assert second.version == first.version
    finally:
        reset_policy_engine()


def _mutate(mutator) -> dict[str, Any]:
    document = copy.deepcopy(valid_policy_document())
    mutator(document)
    return document


@pytest.mark.parametrize(
    ("mutator", "message_part"),
    [
        (lambda d: d["policies"][0].update({"actions": ["doc:read"], "resource": "doc", "conditions": {"all": [{"left": "subject.email", "operator": "matches", "value": "*"}]}}), "Unknown operator"),
        (lambda d: d["policies"].append(copy.deepcopy(d["policies"][0])), "Duplicate policy ids"),
        (lambda d: d.update({"default_effect": "allow"}), "deny"),
        (lambda d: d.update({"version": 2}), "version"),
        (lambda d: d["policies"][0].pop("conditions"), "conditions"),
        (lambda d: d.update({"extra_key": True}), "extra_key"),
        (lambda d: d["policies"][0].update({"unknown": 1}), "unknown"),
        (lambda d: d["policies"][0].update({"actions": ["DocRead"]}), "Invalid action"),
        (lambda d: d["policies"][0].update({"actions": ["doc:read", "doc:read"]}), "same action twice"),
        (lambda d: d["policies"][0].update({"resource": "Doc"}), "resource"),
        (lambda d: d["policies"][0].update({"id": "Bad_ID"}), "id"),
        (lambda d: d["policies"].clear(), "policies"),
        (lambda d: d["policies"][0].update({"effect": "maybe"}), "effect"),
        (
            lambda d: d["policies"][0]["conditions"].update(
                {"all": [{"left": "subject.authenticated", "operator": "eq", "value": True, "right": "subject.email"}]}
            ),
            "exactly one",
        ),
        (
            lambda d: d["policies"][0]["conditions"].update(
                {"all": [{"left": "subject.authenticated", "operator": "eq"}]}
            ),
            "exactly one",
        ),
        (
            lambda d: d["policies"][0]["conditions"].update(
                {"all": [{"left": "subject.authenticated", "operator": "exists", "value": True}]}
            ),
            "does not take",
        ),
        (lambda d: d["policies"][0].update({"conditions": {}}), "exactly one"),
        (
            lambda d: d["policies"][0].update(
                {
                    "conditions": {
                        "all": [{"left": "subject.authenticated", "operator": "eq", "value": True}],
                        "any": [{"left": "subject.authenticated", "operator": "eq", "value": True}],
                    }
                }
            ),
            "exactly one",
        ),
        (
            lambda d: d["policies"][0]["conditions"].update(
                {"all": [{"left": "subject..id", "operator": "eq", "value": "x"}]}
            ),
            "Invalid fact path",
        ),
        (
            lambda d: d["policies"][0]["conditions"].update(
                {"all": [{"left": "subject.authenticated", "operator": "in", "value": "yes"}]}
            ),
            None,
        ),
    ],
)
def test_invalid_policy_documents_are_rejected(
    mutator, message_part: str | None
) -> None:
    document = _mutate(mutator)
    if message_part is None:
        # Valid at load time: 'in' with a non-list is rejected at evaluation time.
        PolicyDocument.model_validate(document)
        return
    with pytest.raises(PolicyConfigurationError):
        # Validate through the same path the loader uses.
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "policies.yaml"
            path.write_text(yaml.safe_dump(document), encoding="utf-8")
            try:
                load_policy_engine(path)
            except PolicyConfigurationError as exc:
                if message_part.lower() in str(exc).lower():
                    raise
                raise AssertionError(f"Expected '{message_part}' in: {exc}") from exc


def test_missing_policy_file_raises(tmp_path: Path) -> None:
    with pytest.raises(PolicyConfigurationError):
        load_policy_engine(tmp_path / "missing.yaml")


def test_invalid_yaml_raises(tmp_path: Path) -> None:
    path = tmp_path / "policies.yaml"
    path.write_text("version: [1\npolicies: [", encoding="utf-8")
    with pytest.raises(PolicyConfigurationError):
        load_policy_engine(path)


def test_non_mapping_yaml_raises(tmp_path: Path) -> None:
    path = tmp_path / "policies.yaml"
    path.write_text("- one\n- two\n", encoding="utf-8")
    with pytest.raises(PolicyConfigurationError):
        load_policy_engine(path)


def test_loading_custom_yaml_changes_decisions(tmp_path: Path) -> None:
    path = tmp_path / "policies.yaml"
    document = {
        "version": 1,
        "default_effect": "deny",
        "policies": [
            {
                "id": "deny-all-doc-reads",
                "effect": "deny",
                "resource": "doc",
                "actions": ["doc:read"],
                "conditions": {
                    "all": [{"left": "subject.authenticated", "operator": "eq", "value": True}]
                },
            }
        ],
    }
    path.write_text(yaml.safe_dump(document), encoding="utf-8")

    engine = load_policy_engine(path)

    decision = engine.evaluate(doc_context())
    assert decision.allowed is False
    assert decision.policy_id == "deny-all-doc-reads"


def test_policy_version_changes_with_file_content(tmp_path: Path) -> None:
    first = tmp_path / "a.yaml"
    second = tmp_path / "b.yaml"
    first.write_text(yaml.safe_dump(valid_policy_document()), encoding="utf-8")
    changed = valid_policy_document()
    changed["policies"][0]["description"] = "changed"
    second.write_text(yaml.safe_dump(changed), encoding="utf-8")

    assert load_policy_engine(first).version != load_policy_engine(second).version


# ---------------------------------------------------------------------------
# 2. Engine semantics
# ---------------------------------------------------------------------------


def test_matching_allow_grants_access() -> None:
    engine = build_engine([simple_rule(rule_id="allow-read")])
    decision = engine.evaluate(doc_context())
    assert decision.allowed is True
    assert decision.policy_id == "allow-read"
    assert engine.authorize(doc_context()).allowed is True


def test_unknown_action_or_resource_is_denied() -> None:
    engine = build_engine([simple_rule()])

    unknown_action = engine.evaluate(doc_context(action="doc:delete"))
    assert unknown_action.allowed is False
    assert unknown_action.policy_id is None
    assert "No policy covers" in unknown_action.reason

    unknown_resource = engine.evaluate(
        AuthorizationContext(subject=Subject(id=uuid.uuid4()), action="doc:read", resource="invoice")
    )
    assert unknown_resource.allowed is False


def test_default_deny_when_no_condition_matches() -> None:
    rule = simple_rule(
        conditions={"all": [{"left": "subject.email", "operator": "eq", "value": "boss@example.com"}]}
    )
    engine = build_engine([rule])

    decision = engine.evaluate(doc_context(email="ada@example.com"))
    assert decision.allowed is False
    assert decision.policy_id is None
    assert "default deny" in decision.reason.lower()


@pytest.mark.parametrize("deny_first", [False, True])
def test_explicit_deny_overrides_allow(deny_first: bool) -> None:
    allow = simple_rule(rule_id="allow-all")
    deny = simple_rule(
        rule_id="deny-blocked",
        effect="deny",
        conditions={"all": [{"left": "subject.email", "operator": "eq", "value": "blocked@example.com"}]},
    )
    engine = build_engine([deny, allow] if deny_first else [allow, deny])

    blocked = engine.evaluate(doc_context(email="blocked@example.com"))
    assert blocked.allowed is False
    assert blocked.policy_id == "deny-blocked"

    allowed = engine.evaluate(doc_context(email="ada@example.com"))
    assert allowed.allowed is True
    assert allowed.policy_id == "allow-all"


def test_nested_any_not_and_all_groups() -> None:
    rule = simple_rule(
        conditions={
            "all": [
                {"left": "subject.authenticated", "operator": "eq", "value": True},
                {
                    "any": [
                        {"left": "subject.email", "operator": "in", "value": ["a@example.com", "b@example.com"]},
                        {"left": "subject.email", "operator": "eq", "value": "c@example.com"},
                    ]
                },
                {"not": {"left": "subject.email", "operator": "eq", "value": "b@example.com"}},
            ]
        }
    )
    engine = build_engine([rule])

    assert engine.is_allowed(doc_context(email="a@example.com")) is True
    assert engine.is_allowed(doc_context(email="c@example.com")) is True
    assert engine.is_allowed(doc_context(email="b@example.com")) is False
    assert engine.is_allowed(doc_context(email="d@example.com")) is False


# ---------------------------------------------------------------------------
# 3. Condition operators (fail closed)
# ---------------------------------------------------------------------------


def cond(left: str, operator: str, *, right: str | None = None, value: Any = None) -> Any:
    return SimpleNamespace(left=left, operator=operator, right=right, value=value)


ROOTS: dict[str, dict[str, Any]] = {
    "subject": {"id": "u-1", "email": "ada@example.com", "authenticated": True},
    "project": {"id": "p-1", "owner_id": "u-1", "name": "Alpha"},
    "membership": {"user_id": "u-1", "project_id": "p-1"},
    "task": {"creator_id": "u-2", "assignee_id": None, "status": "todo", "flag": 1},
}


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (cond("subject.id", "eq", right="project.owner_id"), True),
        (cond("subject.id", "eq", value="u-1"), True),
        (cond("subject.id", "eq", value="u-2"), False),
        (cond("subject.id", "eq", value=True), False),
        (cond("task.flag", "eq", value=True), False),
        (cond("task.flag", "eq", value=1), True),
        (cond("missing.path", "eq", value="x"), False),
        (cond("subject.id", "eq", right="missing.path"), False),
        (cond("subject.id", "eq", right="subject.missing"), False),
        (cond("subject.id", "ne", value="u-2"), True),
        (cond("subject.id", "ne", value="u-1"), False),
        (cond("missing.path", "ne", value="u-1"), False),
        (cond("subject.id", "ne", right="missing.path"), False),
        (cond("task.assignee_id", "ne", value="u-2"), True),
        (cond("subject.id", "in", value=["u-1", "u-2"]), True),
        (cond("subject.id", "in", value=["u-3"]), False),
        (cond("subject.id", "in", value="u-1"), False),
        (cond("missing.path", "in", value=["u-1"]), False),
        (cond("subject.id", "in", right="missing.path"), False),
        (cond("subject.id", "in", value=[True]), False),
        (cond("membership.user_id", "exists"), True),
        (cond("task.assignee_id", "exists"), False),
        (cond("missing.path", "exists"), False),
        (cond("task.assignee_id", "is_null"), True),
        (cond("missing.path", "is_null"), False),
        (cond("subject.id", "is_null"), False),
        (cond("subject.id", "starts_with", value="u-"), False),
    ],
)
def test_condition_operators(condition: Any, expected: bool) -> None:
    assert condition_module.evaluate_condition(condition, ROOTS) is expected


def test_condition_validator_rejects_bad_path() -> None:
    with pytest.raises(ValueError):
        Condition.model_validate({"left": "project..id", "operator": "eq", "value": "x"})


def test_condition_validator_accepts_null_literal() -> None:
    condition = Condition.model_validate({"left": "task.assignee_id", "operator": "eq", "value": None})
    assert condition_module.evaluate_condition(condition, ROOTS) is True


# ---------------------------------------------------------------------------
# 4. Fail-closed behaviour and logging
# ---------------------------------------------------------------------------


def test_evaluation_exception_denies_access(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(left: Any, right: Any) -> bool:
        raise RuntimeError("condition exploded")

    monkeypatch.setitem(condition_module._BINARY_FUNCS, "eq", boom)
    engine = build_engine([simple_rule()])

    with caplog.at_level(logging.ERROR, logger="taskforge.authorization"):
        decision = engine.evaluate(doc_context())

    assert decision.allowed is False
    assert decision.policy_id is None
    assert any("condition evaluation failed" in record.getMessage().lower() for record in caplog.records)


def test_authorize_raises_403_with_generic_message_and_logs_reason(
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine = get_policy_engine()
    owner = make_user("owner@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)
    context = app_context(outsider, "project:read", "project", project=project)

    with caplog.at_level(logging.WARNING, logger="taskforge.authorization"):
        with pytest.raises(PermissionDeniedError) as exc_info:
            authorize(context)

    error = exc_info.value
    assert error.status_code == 403
    assert error.code == "permission_denied"
    assert error.message == "You are not allowed to perform this action."
    assert error.details is None

    records = [r for r in caplog.records if r.name == "taskforge.authorization"]
    assert len(records) == 1
    record = records[0]
    assert record.getMessage() == "Authorization denied"
    assert record.user_id == str(outsider.id)
    assert record.action == "project:read"
    assert record.resource == "project"
    assert record.policy_id is None
    assert "default deny" in record.reason.lower()
    assert record.policy_version == engine.version


# ---------------------------------------------------------------------------
# 5. Application policies (policies.yaml) through projected facts
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine() -> PolicyEngine:
    return get_policy_engine()


def test_dashboard_and_project_creation_rules(engine: PolicyEngine) -> None:
    user = make_user()

    assert engine.is_allowed(build_context(user, "dashboard:read", "dashboard")) is True
    assert engine.is_allowed(build_context(user, "project:list", "project")) is True
    assert engine.is_allowed(build_context(user, "project:create", "project")) is True

    anonymous = AuthorizationContext(
        subject=Subject(id=uuid.uuid4(), email="", authenticated=False),
        action="dashboard:read",
        resource="dashboard",
    )
    assert engine.is_allowed(anonymous) is False
    anonymous_create = AuthorizationContext(
        subject=Subject(id=uuid.uuid4(), email="", authenticated=False),
        action="project:create",
        resource="project",
    )
    assert engine.is_allowed(anonymous_create) is False


def test_project_read_requires_membership_of_that_project(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)
    other_project = make_project(owner, "Other")

    owner_ctx = app_context(owner, "project:read", "project", project=project, membership=make_membership(project, owner))
    member_ctx = app_context(member, "project:read", "project", project=project, membership=make_membership(project, member))
    outsider_ctx = app_context(outsider, "project:read", "project", project=project)
    wrong_project_ctx = app_context(
        member, "project:read", "project", project=project, membership=make_membership(other_project, member)
    )

    assert engine.evaluate(owner_ctx).allowed is True
    assert engine.evaluate(member_ctx).allowed is True
    assert engine.evaluate(member_ctx).policy_id == "project-read-member"
    assert engine.evaluate(outsider_ctx).allowed is False
    # Membership in a different project must not grant access.
    assert engine.evaluate(wrong_project_ctx).allowed is False


def test_project_update_and_delete_require_owner(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    project = make_project(owner)

    for action, policy_id in [
        ("project:update", "project-update-owner"),
        ("project:delete", "project-delete-owner"),
    ]:
        owner_decision = engine.evaluate(
            app_context(owner, action, "project", project=project, membership=make_membership(project, owner))
        )
        member_decision = engine.evaluate(
            app_context(member, action, "project", project=project, membership=make_membership(project, member))
        )
        non_member_decision = engine.evaluate(app_context(member, action, "project", project=project))

        assert owner_decision.allowed is True
        assert owner_decision.policy_id == policy_id
        assert member_decision.allowed is False
        assert non_member_decision.allowed is False


def test_member_list_rules(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)

    assert engine.is_allowed(
        app_context(owner, "member:list", "member", project=project, membership=make_membership(project, owner))
    ) is True
    assert engine.is_allowed(
        app_context(member, "member:list", "member", project=project, membership=make_membership(project, member))
    ) is True
    assert engine.is_allowed(app_context(outsider, "member:list", "member", project=project)) is False


def test_member_add_requires_owner(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    target = make_user("new@example.com")
    project = make_project(owner)

    owner_decision = engine.evaluate(
        app_context(
            owner,
            "member:add",
            "member",
            project=project,
            membership=make_membership(project, owner),
            target=target,
        )
    )
    member_decision = engine.evaluate(
        app_context(
            member,
            "member:add",
            "member",
            project=project,
            membership=make_membership(project, member),
            target=target,
        )
    )
    outsider_decision = engine.evaluate(
        app_context(member, "member:add", "member", project=project, target=target)
    )

    assert owner_decision.allowed is True
    assert owner_decision.policy_id == "member-add-owner"
    assert member_decision.allowed is False
    assert outsider_decision.allowed is False


def test_member_remove_owner_only_and_never_the_owner(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    other_member = make_user("other@example.com")
    project = make_project(owner)
    owner_membership = make_membership(project, owner)
    member_membership = make_membership(project, member)

    # Owner removes a member: allowed.
    allowed = engine.evaluate(
        app_context(
            owner,
            "member:remove",
            "member",
            project=project,
            membership=owner_membership,
            target=member,
        )
    )
    # Owner tries to remove themselves: denied.
    remove_self = engine.evaluate(
        app_context(
            owner,
            "member:remove",
            "member",
            project=project,
            membership=owner_membership,
            target=owner,
        )
    )
    # A member tries to remove someone else: denied.
    member_removes = engine.evaluate(
        app_context(
            member,
            "member:remove",
            "member",
            project=project,
            membership=member_membership,
            target=other_member,
        )
    )
    # Missing target fact: denied.
    no_target = engine.evaluate(
        app_context(member, "member:remove", "member", project=project, membership=member_membership)
    )
    # Outsider: denied.
    outsider = make_user("outsider@example.com")
    outsider_attempt = engine.evaluate(
        app_context(outsider, "member:remove", "member", project=project, target=member)
    )

    assert allowed.allowed is True
    assert allowed.policy_id == "member-remove-owner"
    assert remove_self.allowed is False
    assert member_removes.allowed is False
    assert no_target.allowed is False
    assert outsider_attempt.allowed is False


def test_task_rules_for_members_and_outsiders(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)
    task = make_task(project, owner)

    member_facts = {
        "project": project_facts(project),
        "membership": membership_facts(make_membership(project, member)),
        "task": task_facts(task),
    }
    outsider_facts = {"project": project_facts(project), "task": task_facts(task)}
    for action in ["task:list", "task:read", "task:create", "task:transition"]:
        member_decision = engine.evaluate(build_context(member, action, "task", **member_facts))
        outsider_decision = engine.evaluate(build_context(outsider, action, "task", **outsider_facts))
        assert member_decision.allowed is True, action
        assert member_decision.policy_id is not None
        assert outsider_decision.allowed is False, action

    # task:list and task:create need no task fact.
    no_task_facts = {
        "project": project_facts(project),
        "membership": membership_facts(make_membership(project, member)),
    }
    assert engine.is_allowed(build_context(member, "task:list", "task", **no_task_facts)) is True
    assert engine.is_allowed(build_context(member, "task:create", "task", **no_task_facts)) is True
    assert engine.is_allowed(build_context(outsider, "task:list", "task", project=project_facts(project))) is False
    assert engine.is_allowed(build_context(outsider, "task:create", "task", project=project_facts(project))) is False


def test_task_update_creator_or_assignee_only(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    creator = make_user("creator@example.com")
    assignee = make_user("assignee@example.com")
    other_member = make_user("other@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)
    task = make_task(project, creator, assignee=assignee)

    def update(user: SimpleNamespace, *, member: bool = True) -> Any:
        facts: dict[str, Any] = {"project": project_facts(project), "task": task_facts(task)}
        if member:
            facts["membership"] = membership_facts(make_membership(project, user))
        return engine.evaluate(build_context(user, "task:update", "task", **facts))

    creator_decision = update(creator)
    assignee_decision = update(assignee)
    other_decision = update(other_member)
    owner_not_creator_or_assignee = update(owner)
    creator_without_membership = update(creator, member=False)
    assignee_without_membership = update(assignee, member=False)
    outsider_decision = update(outsider, member=False)

    assert creator_decision.allowed is True
    assert creator_decision.policy_id == "task-update-creator-or-assignee"
    assert assignee_decision.allowed is True
    assert assignee_decision.policy_id == "task-update-creator-or-assignee"
    assert other_decision.allowed is False
    # The owner can edit only when they created the task or are assigned to it.
    assert owner_not_creator_or_assignee.allowed is False
    assert creator_without_membership.allowed is False
    assert assignee_without_membership.allowed is False
    assert outsider_decision.allowed is False


def test_task_complete_requires_assignee_description_and_due_date(
    engine: PolicyEngine,
) -> None:
    owner = make_user("owner@example.com")
    member = make_user("member@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)
    membership = make_membership(project, member)

    def complete(user: SimpleNamespace, task: SimpleNamespace, *, is_member: bool = True) -> Any:
        facts: dict[str, Any] = {"project": project_facts(project), "task": task_facts(task)}
        if is_member:
            facts["membership"] = membership_facts(membership)
        return engine.evaluate(build_context(user, "task:complete", "task", **facts))

    complete_task = make_task(
        project, owner, status="in_progress", assignee=member, description="Done soon", due_date="2026-12-31"
    )
    allowed = complete(member, complete_task)
    assert allowed.allowed is True
    assert allowed.policy_id == "task-complete-requirements"

    assert complete(member, make_task(project, owner, assignee=None, due_date="2026-12-31")).allowed is False
    assert complete(member, make_task(project, owner, assignee=member, description="", due_date="2026-12-31")).allowed is False
    assert complete(member, make_task(project, owner, assignee=member, due_date=None)).allowed is False
    assert complete(outsider, complete_task, is_member=False).allowed is False


def test_task_delete_owner_only_and_todo_only(engine: PolicyEngine) -> None:
    owner = make_user("owner@example.com")
    creator = make_user("creator@example.com")
    other_member = make_user("other@example.com")
    outsider = make_user("outsider@example.com")
    project = make_project(owner)
    todo_task = make_task(project, creator, status="todo")
    in_progress_task = make_task(project, creator, status="in_progress")
    completed_task = make_task(project, creator, status="completed")

    def remove(user: SimpleNamespace, task: SimpleNamespace, *, member: bool = True) -> Any:
        facts: dict[str, Any] = {"project": project_facts(project), "task": task_facts(task)}
        if member:
            facts["membership"] = membership_facts(make_membership(project, user))
        return engine.evaluate(build_context(user, "task:delete", "task", **facts))

    owner_decision = remove(owner, todo_task)
    creator_decision = remove(creator, todo_task)
    other_member_decision = remove(other_member, todo_task)
    owner_in_progress = remove(owner, in_progress_task)
    owner_completed = remove(owner, completed_task)
    owner_without_membership = remove(owner, todo_task, member=False)
    outsider_decision = remove(outsider, todo_task, member=False)

    assert owner_decision.allowed is True
    assert owner_decision.policy_id == "task-delete-owner-todo"
    # The creator cannot delete unless they are the project owner.
    assert creator_decision.allowed is False
    assert other_member_decision.allowed is False
    # The owner can delete only Todo tasks.
    assert owner_in_progress.allowed is False
    assert owner_completed.allowed is False
    assert owner_without_membership.allowed is False
    assert outsider_decision.allowed is False
