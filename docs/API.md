# API method index

Methods on `Figranium` return immediately. Methods on `AsyncFigranium` are awaited. Stream methods return a synchronous or asynchronous iterator respectively. Every request accepts `options={"headers": ..., "timeout": ...}`.

## Top level

- `run_task(task_id, input=None)`
- `scrape(input)`
- `agent(input)`
- `headful(input)`
- `close()`

Saved Task execution requires an API key with `tasks:run` and access to its Task ID. Direct `scrape`, `agent`, and `headful` require an authenticated workspace session.

Classified execution outcomes (`success`, `error`, `stopped`, `crashed`, and `anti_bot`) are completed responses. Inspect `result["outcome"]` rather than relying only on HTTP status.

## Tasks

- `tasks.list()`
- `tasks.list_summaries()`
- `tasks.save(task, create_version=False)`
- `tasks.touch(task_id)`
- `tasks.update(task_id, patch)`
- `tasks.delete(task_id)`
- `tasks.versions(task_id)`
- `tasks.version(task_id, version_id)`
- `tasks.delete_version(task_id, version_id)` — requires an authenticated workspace session
- `tasks.clear_versions(task_id)`
- `tasks.rollback(task_id, version_id)`
- `tasks.run(task_id, input=None)`

The retired AI-based `tasks.generate_selector()` and `tasks.generate_script()` methods are not exposed by the SDK; the corresponding core routes are absent in v0.20.0 and v0.21.x.

For selector-based `if`/`while` conditions, use `conditionVarType: "selector"`, `selector: "{$target}"` (or a literal CSS selector), and `conditionOp: "exists"` or `"not_exists"`. Core evaluates `action.selector`; `conditionVar` alone is ignored for selector conditions and yields false when `selector` is missing.

## Executions

- `executions.list(api_key_route=None)` — automatically selects the workspace-session route or the API-key route; pass `True` or `False` to override
- `executions.get(execution_id)`
- `executions.get_full_result(execution_id)` — returns `{ "result": ... }` when a complete result was retained; API keys require `tasks:run` and access to the execution's Task
- `executions.delete(execution_id)`
- `executions.clear()`
- `executions.stop(run_id)`
- `executions.stream(run_id)` — stream events for a run via `/api/executions/stream?runId=...`; requires workspace-session authentication (not an API key). Available on both sync and async clients.

## Schedules (workspace session only)

- `schedules.list()`
- `schedules.set(task_id, schedule)`
- `schedules.delete(task_id)`
- `schedules.status(task_id)`
- `schedules.describe(task_id, schedule)`
- `schedules.overall_status()`

## Captures

- `captures.list(run_id=None)`
- `captures.screenshots()`
- `captures.delete(name)`
- `captures.clear()`

## Cabinets

- `cabinets.list()`
- `cabinets.create(name)`
- `cabinets.rename(cabinet_id, name)`
- `cabinets.delete(cabinet_id, target_cabinet_id=None, migrate=False)`
- `cabinets.list_items(cabinet_id)`
- `cabinets.clear(cabinet_id)`
- `cabinets.set_item_status(cabinet_id, item_ids, status)`
- `cabinets.remove_items(cabinet_id, item_ids)`
- `cabinets.zip_items(cabinet_id, item_ids, name=None)`
- `cabinets.unzip_item(cabinet_id, item_id)`
- `cabinets.get_item_download_url(cabinet_id, item_id)`

## Named cookie states (workspace session only)

- `cookie_states.list()`
- `cookie_states.get(state_id)`
- `cookie_states.create(name, state)`
- `cookie_states.rename(state_id, name)`
- `cookie_states.update(state_id, state)`
- `cookie_states.delete(state_id)`

Use `Figranium(session=True, http_client=...)` with an authenticated `httpx.Client` containing the workspace session cookie, or `AsyncFigranium` with an authenticated `httpx.AsyncClient`. The SDK does not log in or obtain a session cookie. It adds the server's CSRF hint to session-authenticated mutations without an explicit Origin/Referer.

Scoped API keys are intended for permitted automation operations; they cannot administer other keys, named cookie states, 1Password credentials, connections, Baserow credentials, import/export, or Cloud authentication. Manage the latter resources in the workspace UI.

## Scoped API keys (workspace session only)

- `api_keys.list()` — returns `keys`, `permissions`, and possibly a sensitive legacy `legacySecret`
- `api_keys.create(permissions, name=None, task_ids=None)` — returns `key` and a one-time plaintext `secret`
- `api_keys.rename(key_id, name)`
- `api_keys.revoke(key_id)`

Permissions: `tasks:read`, `tasks:run`, `tasks:manage`. An omitted or empty `task_ids` allowlist permits all Tasks. These methods reject API-key authentication locally, require `session=True` with an authenticated workspace cookie, and use the normal CSRF hint on mutations. Both sync and async clients expose them.

## Templates (workspace session only)

- `templates.list()`
- `templates.search(limit=12, offset=0, sort="popular", category="all", search="")`
- `templates.get(template_id)`
- `templates.record_import(template_id)` — call after successfully saving an imported Task.

## Health

- `health.check()`

## Helpers

- `variable(name)` creates a `{$name}` template token.
- `action(input)` adds an action ID to a valid action mapping.
- `actions` provides navigation, interaction, extraction, control-flow, HTTP, upload, and CAPTCHA helpers.
- `FigraniumError` normalizes HTTP, timeout, and transport failures.

