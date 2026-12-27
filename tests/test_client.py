import json
import re
from typing import Dict, Optional

import httpx
import pytest

from figranium import Cabinet, Figranium, FigraniumError, Task, action, actions, variable


def response(
    request: httpx.Request,
    body: object,
    status: int = 200,
    headers: Optional[Dict[str, str]] = None,
) -> httpx.Response:
    return httpx.Response(status, json=body, headers=headers, request=request)


def test_normalizes_urls_and_sends_bearer_authentication() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"tasks": []})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as http_client:
        client = Figranium(base_url="https://figranium.example///", api_key="secret", http_client=http_client)
        client.tasks.list_summaries()

    assert str(requests[0].url) == "https://figranium.example/api/tasks/list"
    assert requests[0].headers["authorization"] == "Bearer secret"



def test_task_summaries_choose_session_or_api_key_route() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/tasks":
            return response(request, [
                {"id": 123, "name": "Example", "description": "A task"},
                {"id": "456", "name": "", "description": ""},
            ])
        return response(request, {"tasks": [{"id": "api-1", "name": "API task"}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        session = Figranium(session=True, http_client=http_client)
        assert session.tasks.list_summaries() == {"tasks": [
            {"id": "123", "name": "Example", "description": "A task"},
            {"id": "456", "name": "456"},
        ]}
        api_key = Figranium(api_key="secret", http_client=http_client)
        assert api_key.tasks.list_summaries() == {"tasks": [{"id": "api-1", "name": "API task"}]}
        assert not hasattr(api_key.tasks, "generate_selector")
        assert not hasattr(api_key.tasks, "generate_script")

    assert [request.url.path for request in requests] == ["/api/tasks", "/api/tasks/list"]


def test_execution_routes_match_auth_mode_and_return_full_results() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/result"):
            return response(request, {"result": {"rows": [{"id": 7}]}})
        return response(request, {"executions": [{"id": "run-1", "status": 200}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        session_client = Figranium(session=True, http_client=http_client)
        assert session_client.executions.list()["executions"][0]["status"] == 200
        session_client.executions.list(api_key_route=True)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        api_client = Figranium(api_key="secret", http_client=http_client)
        api_client.executions.list()
        api_client.executions.list(api_key_route=False)
        full = api_client.executions.get_full_result("run/a ?")

    assert [r.url.raw_path for r in requests] == [
        b"/api/executions",
        b"/api/executions/list",
        b"/api/executions/list",
        b"/api/executions",
        b"/api/executions/run%2Fa%20%3F/result",
    ]
    assert full == {"result": {"rows": [{"id": 7}]}}
    assert requests[-1].headers["authorization"] == "Bearer secret"


def test_supports_x_api_key_authentication() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"status": "ok"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        Figranium(api_key="secret", api_key_header="x-api-key", http_client=http_client).health.check()

    assert requests[0].headers["x-api-key"] == "secret"


def test_serializes_execution_input_and_encodes_path_parameters() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"success": True, "outcome": "anti_bot", "data": [1]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(api_key="secret", http_client=http_client)
        result = client.run_task("task/a", {"variables": {"query": "books"}, "runId": "run-1"})

    assert requests[0].url.raw_path == b"/api/tasks/task%2Fa/api"
    assert json.loads(requests[0].content) == {"variables": {"query": "books"}, "runId": "run-1"}
    assert result["data"] == [1]
    assert result["outcome"] == "anti_bot"


def test_preserves_server_diagnostics() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response(
            request,
            {"error": "TASK_NOT_FOUND", "message": "No such task", "details": {"id": "x"}},
            status=404,
            headers={"x-request-id": "req-1"},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(api_key="secret", http_client=http_client)
        with pytest.raises(FigraniumError) as captured:
            client.run_task("x")

    error = captured.value
    assert error.status == 404
    assert error.code == "TASK_NOT_FOUND"
    assert error.request_id == "req-1"
    assert error.details == {"id": "x"}


def test_normalizes_timeout_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(api_key="secret", http_client=http_client)
        with pytest.raises(FigraniumError, match="aborted") as captured:
            client.health.check()

    assert captured.value.code == "REQUEST_ABORTED"


def test_parses_json_sse_multiline_text_and_metadata() -> None:
    body = 'id: one\nevent: execution\ndata: {"status":"running"}\n\ndata: hello\ndata: world\nretry: 2500\n\n'
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"}, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        events = list(Figranium(session=True, http_client=http_client).executions.stream("run/1? x"))

    assert requests[0].url.path == "/api/executions/stream"
    assert requests[0].url.params["runId"] == "run/1? x"

    assert events == [
        {"data": {"status": "running"}, "raw": '{"status":"running"}', "event": "execution", "id": "one"},
        {"data": "hello\nworld", "raw": "hello\nworld", "retry": 2500},
    ]


def test_routes_representative_resource_calls() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"success": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(api_key="secret", http_client=http_client)
        client.tasks.update("task 1", {"name": "Updated"})
        client.executions.stop("run-1")
        client.schedules.delete("task 1")
        client.captures.delete("recording.webm")

    assert [(request.method, str(request.url)) for request in requests] == [
        ("PATCH", "http://localhost:11345/api/tasks/task%201"),
        ("POST", "http://localhost:11345/api/executions/stop"),
        ("DELETE", "http://localhost:11345/api/schedules/task%201"),
        ("DELETE", "http://localhost:11345/api/data/captures/recording.webm"),
    ]


def test_action_helpers() -> None:
    step = actions.type("#query", variable("search.query"))
    assert step["type"] == "type"
    assert step["selector"] == "#query"
    assert step["value"] == "{$search.query}"
    assert step["typeMode"] == "replace"
    assert re.match(r"^act_type_", step["id"])
    assert actions.click("#submit", base={"id": "submit"})["id"] == "submit"
    assert actions.wait_for_captcha(
        captcha_type="turnstile",
        selector="#challenge",
        timeout=120_000,
        var_name="captchaReady",
        base={"id": "wait-captcha"},
    ) == {
        "id": "wait-captcha",
        "type": "wait_captcha",
        "captchaType": "turnstile",
        "selector": "#challenge",
        "timeout": 120_000,
        "varName": "captchaReady",
    }
    assert action({"type": "click", "selector": "body"})["id"].startswith("act_click_")


def test_validates_configuration_and_variables() -> None:
    with pytest.raises(ValueError, match="http or https"):
        Figranium(base_url="file:///tmp/server")
    with pytest.raises(ValueError, match="mutually exclusive"):
        Figranium(api_key="secret", session=True)
    with pytest.raises(ValueError, match="must not be empty"):
        variable("   ")


def test_v021_task_cookie_state_and_baserow_output() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"id": "task_1"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(api_key="secret", http_client=http_client)
        client.tasks.save({"name": "Task", "url": "https://example.com", "mode": "agent", "cookieStateId": "state_login", "output": {"provider": "baserow", "credentialId": "cred_1", "databaseId": "12", "tableId": "34", "dedicated": True, "onError": "fail"}})
        client.tasks.update("task_1", {"cookieStateId": None})

    assert json.loads(requests[0].content)["cookieStateId"] == "state_login"
    assert json.loads(requests[0].content)["output"]["dedicated"] is True
    assert json.loads(requests[1].content)["cookieStateId"] is None


def test_v021_cookie_states_and_session_csrf_headers() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"ok": True})

    state = {"cookies": [], "origins": []}
    with httpx.Client(transport=httpx.MockTransport(handler), cookies={"session": "example"}) as http_client:
        client = Figranium(session=True, http_client=http_client)
        client.cookie_states.list()
        client.cookie_states.get("state/1")
        client.cookie_states.create("login", state)
        client.cookie_states.rename("state/1", "renamed")
        client.cookie_states.update("state/1", state)
        client.cookie_states.delete("state/1")

    assert [(r.method, r.url.raw_path) for r in requests] == [
        ("GET", b"/api/cookie-states"),
        ("GET", b"/api/cookie-states/state%2F1"),
        ("POST", b"/api/cookie-states"),
        ("PATCH", b"/api/cookie-states/state%2F1"),
        ("PATCH", b"/api/cookie-states/state%2F1"),
        ("DELETE", b"/api/cookie-states/state%2F1"),
    ]
    assert "x-requested-with" not in requests[0].headers
    assert all(r.headers.get("x-requested-with") == "XMLHttpRequest" for r in requests[2:])
    assert all("session=example" in r.headers.get("cookie", "") for r in requests)
    assert json.loads(requests[2].content) == {"name": "login", "state": state}
    assert json.loads(requests[4].content) == {"state": state}


def test_session_csrf_respects_origin_and_api_key_mode() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        Figranium(session=True, headers={"Origin": "https://example.test"}, http_client=http_client).tasks.update("1", {"name": "x"})
        Figranium(api_key="key", http_client=http_client).tasks.update("1", {"name": "x"})

    assert requests[0].headers["origin"] == "https://example.test"
    assert "x-requested-with" not in requests[0].headers
    assert "x-requested-with" not in requests[1].headers


def test_core_selector_variables_and_cabinet_counts() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/cabinets":
            return response(request, {
                "defaultCabinetId": "cab_basic",
                "cabinets": [{"id": "cab_basic", "name": "Basic", "itemCount": 3, "unuploadedCount": 2}],
            })
        return response(request, {"id": "task_selector"})

    task: Task = {
        "name": "Selector task", "url": "https://example.com", "mode": "agent",
        "variables": {"target": {"type": "selector", "value": ".submit"}},
        "actions": [{"type": "if", "selector": "{$target}", "conditionVarType": "selector", "conditionOp": "exists"}],
    }
    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(api_key="secret", http_client=http_client)
        client.tasks.save(task)
        result = client.cabinets.list()

    sent = json.loads(requests[0].content)
    assert sent["variables"]["target"]["type"] == "selector"
    assert sent["actions"][0] == {"type": "if", "selector": "{$target}", "conditionVarType": "selector", "conditionOp": "exists"}
    cabinet: Cabinet = result["cabinets"][0]
    assert cabinet["unuploadedCount"] == 2


def test_delete_task_version_matches_v021_session_endpoint() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response(request, {"success": True, "versionId": "version/1"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = Figranium(session=True, http_client=http_client)
        result = client.tasks.delete_version("task/1", "version/1")

    assert result == {"success": True, "versionId": "version/1"}
    assert requests[0].method == "DELETE"
    assert requests[0].url.raw_path == b"/api/tasks/task%2F1/versions/version%2F1"
    assert requests[0].headers.get("x-requested-with") == "XMLHttpRequest"


def test_v021_scoped_api_key_administration_requires_session() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return response(request, {"keys": [], "legacySecret": None, "permissions": ["tasks:read", "tasks:run", "tasks:manage"]})
        if request.method == "POST":
            return response(request, {"key": {"id": "key/a", "permissions": ["tasks:run"], "taskIds": ["task-1"]}, "secret": "one-time-secret"}, status=201)
        if request.method == "PATCH":
            return response(request, {"key": {"id": "key/a", "name": "Updated"}})
        return response(request, {"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler), cookies={"session": "authenticated"}) as http_client:
        client = Figranium(session=True, http_client=http_client)
        assert client.api_keys.list()["permissions"] == ["tasks:read", "tasks:run", "tasks:manage"]
        created = client.api_keys.create(["tasks:run"], name="Runner", task_ids=["task-1"])
        assert created["secret"] == "one-time-secret"
        assert client.api_keys.rename("key/a", "Updated")["key"]["name"] == "Updated"
        assert client.api_keys.revoke("key/a") == {"ok": True}

    assert [(r.method, r.url.raw_path) for r in requests] == [
        ("GET", b"/api/api-keys"),
        ("POST", b"/api/api-keys"),
        ("PATCH", b"/api/api-keys/key%2Fa"),
        ("DELETE", b"/api/api-keys/key%2Fa"),
    ]
    assert json.loads(requests[1].content) == {
        "name": "Runner", "permissions": ["tasks:run"], "taskIds": ["task-1"],
    }
    assert json.loads(requests[2].content) == {"name": "Updated"}
    assert all("session=authenticated" in r.headers.get("cookie", "") for r in requests)
    assert "x-requested-with" not in requests[0].headers
    assert all(r.headers.get("x-requested-with") == "XMLHttpRequest" for r in requests[1:])

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        api_client = Figranium(api_key="secret", http_client=http_client)
        with pytest.raises(ValueError, match="workspace session"):
            api_client.api_keys.list()
        with pytest.raises(ValueError, match="workspace session"):
            api_client.api_keys.create(["tasks:manage"])
        with pytest.raises(ValueError, match="workspace session"):
            api_client.api_keys.rename("key", "Updated")
        with pytest.raises(ValueError, match="workspace session"):
            api_client.api_keys.revoke("key")
    assert len(requests) == 4
