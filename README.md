<div align="center">
  <img src="https://raw.githubusercontent.com/figranium/figranium-py/main/banner.png" alt="Figranium Banner">

  <h1>Figranium Python SDK</h1>

  <a href="https://pypi.org/project/figranium-sdk/" target="_blank"><img src="https://img.shields.io/pypi/v/figranium-sdk.svg?style=for-the-badge&label=PyPI&logo=pypi&logoColor=white" alt="PyPI version"></a>

  <p><strong>Official Python SDK for Figranium, the self-hosted browser automation and web scraping platform.</strong></p>

  <p><a href="https://figranium.dev/docs/sdk/python" target="_blank"><strong>Documentation</strong></a></p>
</div>

- Synchronous and asynchronous clients
- Type hints and a `py.typed` marker
- API-key and persistent browser-session authentication
- Configurable timeouts, custom `httpx` clients, structured errors, and SSE streams
- Python 3.9+

## Install

```bash
pip install figranium-sdk
```

Authenticated HTTP requests and SSE streams always reject redirects, even when a caller supplies an `httpx.Client` or `httpx.AsyncClient` configured with `follow_redirects=True`. This prevents custom `x-api-key` headers and session cookies from being forwarded to another origin. Configure the final Figranium server URL directly; 3xx responses raise `FigraniumError` with code `REDIRECT_NOT_ALLOWED`.

## Quick start

```python
import os

from figranium import Figranium

with Figranium(
    base_url="http://localhost:11345",
    api_key=os.environ["FIGRANIUM_API_KEY"],
) as figranium:
    tasks = figranium.tasks.list_summaries()["tasks"]
    result = figranium.run_task(
        tasks[0]["id"],
        {
            "variables": {"query": "Python SDK"},
        },
    )

Saved Task execution uses `POST /api/tasks/{id}/api` with an API key authorized for `tasks:run`. The old path is retired in Browsers v1.

print(result.get("data"))
print(result.get("outcome"))  # success | error | stopped | crashed | anti_bot
```

`base_url` defaults to `http://localhost:11345`. API keys use `Authorization: Bearer` by default. Set `api_key_header="x-api-key"` if your deployment expects that header.

`tasks.list_summaries()` uses `/api/tasks/list` for API keys and `/api/tasks` for authenticated workspace sessions. Task creation and updates use the supported Task endpoints; legacy AI selector/script generation endpoints have been removed from Figranium and are not part of this SDK.

## Create a typed task

```python
from figranium import Figranium, Task, actions, variable

task: Task = {
    "name": "Search and extract",
    "description": "Runs a search and captures visible results",
    "url": "https://example.com",
    "mode": "agent",
    "variables": {"query": {"type": "string", "value": "figranium"}},
    "actions": [
        actions.wait_for("#search"),
        actions.type("#search", variable("query")),
        actions.press("Enter", "#search"),
        actions.wait_for(".results"),
        actions.get_content(".results", "resultText"),
    ],
}

with Figranium(api_key="...") as client:
    saved = client.tasks.save(task)
    result = client.run_task(
        saved["id"],
        {
            "variables": {"query": "browser automation"},
        },
    )
```

`variable("query")` produces Figranium's required `{$query}` syntax. Action helpers generate unique IDs and accept `base={...}` for common fields or a caller-supplied ID. Plain action dictionaries remain supported when every specification field is needed.

CAPTCHA-aware tasks can wait for a challenge and solve it separately:

```python
actions.wait_for_captcha(
    captcha_type="turnstile",
    selector="#challenge",
    timeout=120_000,
    var_name="captchaReady",
)
actions.solve_captcha(captcha_type="turnstile", timeout=120_000)
```

## Async client

Every resource is available through `AsyncFigranium` with the same method names:

```python
from figranium import AsyncFigranium

async with AsyncFigranium(api_key="...") as client:
    result = await client.run_task("task-id", {"variables": {"query": "async Python"}})
```

## Stream executions

The `/api/executions/stream` endpoint requires a workspace session and a `runId` query parameter. An API key alone cannot access it; supply authenticated session cookies through your `httpx` client. Streams are scoped to one run.

Synchronous streams are ordinary iterators:

```python
with Figranium(session=True) as client:
    for event in client.executions.stream("run-id"):
        print(event.get("event"), event["data"])
```

Asynchronous streams are async iterators:

```python
async with AsyncFigranium(session=True) as client:
    async for event in client.executions.stream("run-id"):
        print(event.get("event"), event["data"])
```

Streams remain open unless the server closes them, iteration stops, or an optional stream timeout is supplied with `options={"timeout": 60}`.

## Error handling

```python
from figranium import FigraniumError

try:
    result = client.run_task("missing-task")
except FigraniumError as error:
    print(error.status)  # HTTP status, or 0 for transport failures
    print(error.code)  # e.g. TASK_NOT_FOUND
    print(error.details)  # server-provided diagnostics
    print(error.request_id)  # supplied by the server or proxy, when available
```

Every request accepts an `options` keyword containing `headers` and `timeout`. The client-wide timeout defaults to 30 seconds.

## Modern version compatibility

Tasks may specify `cookieStateId` to reuse an existing named browser state. Use `None` to request a fresh state, or omit the field to use the instance default. The legacy `statelessExecution` field is deprecated. Baserow output configuration supports optional `databaseId` and `dedicated` fields.

Named cookie states are also accessible with a workspace session (not an API key). Pass an authenticated `httpx.Client` with the session cookie and enable `session=True`:

```python
import httpx
from figranium import Figranium

with httpx.Client(cookies={"<cookie-name>": "<workspace-session-cookie>"}) as http_client:
    with Figranium(session=True, http_client=http_client) as client:
        states = client.cookie_states.list()
        client.cookie_states.create("login", {"cookies": [], "origins": []})
```

The SDK does not perform interactive login or obtain session cookies. For session mutations, it supplies the CSRF hint unless Origin or Referer is explicitly set. The async client exposes the same `cookie_states` methods.

Scoped API key administration is available only with a workspace session, using the same authenticated client. API keys cannot create, rename, list, or revoke other keys:

```python
with Figranium(session=True, http_client=http_client) as client:
    keys = client.api_keys.list()
    created = client.api_keys.create(["tasks:run"], name="Runner", task_ids=["task-1"])
    print(created["secret"])  # Shown once; store it securely.
    client.api_keys.rename(created["key"]["id"], "Production runner")
    client.api_keys.revoke(created["key"]["id"])
```

Valid permissions are `tasks:read`, `tasks:run`, and `tasks:manage`. An omitted or empty `task_ids` allowlist means **all Tasks**, not zero Tasks. `list()` may also return a legacy plaintext `legacySecret`; treat it as sensitive. The async client exposes the same `api_keys` methods.

1Password credentials, connections, Baserow credential administration, settings, imports/exports, and Cloud sign-in still belong in the Figranium workspace UI.

## Custom HTTP clients

Supply an `httpx.Client` or `httpx.AsyncClient` to integrate custom transports, proxies, tracing, or test doubles. The SDK does not close a client supplied by the caller.

```python
import httpx

http_client = httpx.Client(proxy="http://proxy.example:8080")
client = Figranium(api_key="...", http_client=http_client)
```

See [docs/API.md](docs/API.md) for the full method index and [examples](examples/) for complete sync and async examples.

## License

Apache-2.0
