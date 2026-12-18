# PBAC Reference

TaskForge uses a custom, centralized Policy-Based Access Control (PBAC) layer.
There are no roles. Every protected action is checked against rules in
`backend/app/authorization/policies.yaml`.

All authorization code lives in `backend/app/authorization/`. Routers and
services never check ownership or membership directly. Services load facts,
build a context, and call `authorize(context)`.

## Decision rules

1. Only rules for the requested `(resource, action)` are considered.
2. A matching `deny` rule always wins, even when an `allow` rule also matches.
3. One matching `allow` rule grants access.
4. No matching rule, unknown action, missing fact, or evaluation error means
   deny (fail closed).
5. On deny, the client gets `403` with a generic message. The policy id and
   reason are logged with a `policy_version`.

## Policy file format

```yaml
version: 1
default_effect: deny

policies:
  - id: task-delete-owner-todo
    description: Only the project owner can delete a task while it is todo.
    effect: allow              # allow or deny
    resource: task             # project, member, task, dashboard
    actions:
      - task:delete            # resource:verb
    conditions:
      all:                     # all | any | not
        - left: project.owner_id
          operator: eq
          right: subject.id
        - left: task.status
          operator: eq
          value: todo
```

- `left` and `right` are fact paths such as `subject.id` or `task.status`.
- `value` is a literal (`todo`, `true`, `""`, a number, or a list).
- A condition node has either a list of children under `all`/`any`, a single
  child under `not`, or a single leaf with `left`, `operator`, and one of
  `value`/`right`.
- Only `version: 1` is accepted. `default_effect` must be `deny`.

The file is loaded and validated when the engine is created (at startup, and
per test). An invalid file raises `PolicyConfigurationError` and stops the
server. To use another file, set `AUTHORIZATION_POLICY_PATH`. No Python code
changes are needed to change access rules.

## Facts

Services pass only the facts that exist for the request. Passing no
`membership` means the user is not a member, and member-based rules fail.

| Root | Fields | Source |
| --- | --- | --- |
| `subject` | `id`, `email`, `authenticated` | Signed-in user |
| `project` | `id`, `owner_id`, `name` | Project row |
| `membership` | `project_id`, `user_id` | Member row for the signed-in user |
| `task` | `id`, `project_id`, `creator_id`, `assignee_id`, `description`, `status`, `priority`, `due_date`, `completed` | Task row |
| `target` | `user_id` | Target user of `member:remove` |

Values are normalized before evaluation: UUIDs become strings and enums
become their string values.

## Operators

| Operator | Meaning |
| --- | --- |
| `eq` | Equal |
| `ne` | Not equal |
| `in` | Left value is in a list (literal list or fact list) |
| `exists` | Fact path is present and not `None` |
| `is_null` | Fact path is present and `None` |

Missing fact paths never satisfy a leaf. Unknown operators raise at load time.

## Covered actions

| Resource | Actions |
| --- | --- |
| `dashboard` | `dashboard:read` |
| `project` | `project:list`, `project:create`, `project:read`, `project:update`, `project:delete` |
| `member` | `member:list`, `member:add`, `member:remove` |
| `task` | `task:list`, `task:read`, `task:create`, `task:update`, `task:transition`, `task:complete`, `task:delete` |

## Bundled policies (16)

| Policy id | Effect | Rule |
| --- | --- | --- |
| `dashboard-read-authenticated` | allow | Any signed-in user. Data is limited to their projects. |
| `project-list-authenticated` | allow | Any signed-in user. The query returns only member projects. |
| `project-create-authenticated` | allow | Any signed-in user. The creator becomes owner and a member. |
| `project-read-member` | allow | Member of the project. |
| `project-update-owner` | allow | Member and project owner. |
| `project-delete-owner` | allow | Member and project owner. |
| `member-list-member` | allow | Member of the project. |
| `member-add-owner` | allow | Member and project owner. |
| `member-remove-owner` | allow | Member and owner, and the target is not the owner. |
| `task-list-member` | allow | Member of the task's project. |
| `task-read-member` | allow | Member of the task's project. |
| `task-create-member` | allow | Member of the project. |
| `task-update-creator-or-assignee` | allow | Member, same project, and creator or assignee. |
| `task-transition-member` | allow | Member of the task's project. |
| `task-complete-requirements` | allow | Member of the project, with assignee, non-empty description, and due date. |
| `task-delete-owner-todo` | allow | Member, project owner, and status is `todo`. |

## Adding or changing a rule

1. Edit `backend/app/authorization/policies.yaml` (or a file set with
   `AUTHORIZATION_POLICY_PATH`).
2. Restart the backend. Startup validation fails fast on a bad file.
3. Run the backend tests. `tests/test_authorization.py` checks the engine
   rules; `tests/test_projects.py` and `tests/test_tasks.py` check behavior
   through the API.

Example: allow a task's creator to delete it while it is `todo`. Add a new
rule with `id: task-delete-creator-todo`, `resource: task`,
`actions: [task:delete]`, and conditions for membership, same project, and
`task.creator_id eq subject.id`, `task.status eq todo`.

A matching `deny` rule overrides any allow rule. Add a `deny` rule when a
specific case must stay blocked even if an allow rule matches.

## Testing policy changes

Authorization tests use the same engine and app as production. To test a
custom policy in isolation, call `load_policy_engine(path)` with a temporary
YAML file. To test through HTTP, use `AUTHORIZATION_POLICY_PATH` and
`reset_policy_engine()` before requests.
