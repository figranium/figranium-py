"""Synchronous API resources."""

from typing import Any, Dict, Iterator, Mapping, Optional, Sequence, Union

from ._http import HttpClient, path_id
from .types import AiModels, AiProvider, ApiKeyPermission, CabinetItemStatus, RequestOptions, Schedule, StreamEvent, Theme


def _defined(**values: Any) -> Dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


class Resource:
    def __init__(self, http: HttpClient) -> None:
        self._http = http



class ApiKeysResource(Resource):
    """Manage scoped API keys with an authenticated workspace session."""

    def _require_session(self) -> None:
        if not self._http.session:
            raise ValueError("API key administration requires a workspace session")

    def list(self, *, options: Optional[RequestOptions] = None) -> Any:
        self._require_session()
        return self._http.request("GET", "/api/api-keys", options=options)

    def create(
        self,
        permissions: Sequence[ApiKeyPermission],
        *,
        name: Optional[str] = None,
        task_ids: Optional[Sequence[str]] = None,
        options: Optional[RequestOptions] = None,
    ) -> Any:
        self._require_session()
        body: Dict[str, Any] = {"permissions": list(permissions)}
        if name is not None:
            body["name"] = name
        if task_ids is not None:
            body["taskIds"] = list(task_ids)
        return self._http.request("POST", "/api/api-keys", body=body, options=options)

    def rename(self, key_id: str, name: str, *, options: Optional[RequestOptions] = None) -> Any:
        self._require_session()
        return self._http.request("PATCH", f"/api/api-keys/{path_id(key_id)}", body={"name": name}, options=options)

    def revoke(self, key_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        self._require_session()
        return self._http.request("DELETE", f"/api/api-keys/{path_id(key_id)}", options=options)


class CookieStatesResource(Resource):
    """Named browser cookie/storage states (workspace session required)."""

    def list(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/cookie-states", options=options)

    def get(self, state_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", f"/api/cookie-states/{path_id(state_id)}", options=options)

    def create(
        self, name: str, state: Mapping[str, Any], *, options: Optional[RequestOptions] = None
    ) -> Any:
        return self._http.request(
            "POST", "/api/cookie-states", body={"name": name, "state": dict(state)}, options=options
        )

    def rename(self, state_id: str, name: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request(
            "PATCH", f"/api/cookie-states/{path_id(state_id)}", body={"name": name}, options=options
        )

    def update(
        self, state_id: str, state: Mapping[str, Any], *, options: Optional[RequestOptions] = None
    ) -> Any:
        return self._http.request(
            "PATCH", f"/api/cookie-states/{path_id(state_id)}", body={"state": dict(state)}, options=options
        )

    def delete(self, state_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("DELETE", f"/api/cookie-states/{path_id(state_id)}", options=options)


class TasksResource(Resource):
    def list(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/tasks", options=options)

    def list_summaries(self, *, options: Optional[RequestOptions] = None) -> Any:
        """Return Task summaries through the endpoint supported by the auth mode."""
        if self._http.session:
            tasks = self._http.request("GET", "/api/tasks", options=options)
            return {"tasks": [
                {"id": str(task["id"]), "name": task.get("name") or str(task["id"]),
                 **({"description": task["description"]} if task.get("description") else {})}
                for task in tasks
            ]}
        return self._http.request("GET", "/api/tasks/list", options=options)

    def save(
        self, task: Mapping[str, Any], *, create_version: bool = False, options: Optional[RequestOptions] = None
    ) -> Any:
        return self._http.request(
            "POST",
            "/api/tasks",
            query={"version": "true" if create_version else None},
            body=dict(task),
            options=options,
        )

    def touch(self, task_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", f"/api/tasks/{path_id(task_id)}/touch", options=options)

    def update(self, task_id: str, patch: Mapping[str, Any], *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("PATCH", f"/api/tasks/{path_id(task_id)}", body=dict(patch), options=options)

    def delete(self, task_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("DELETE", f"/api/tasks/{path_id(task_id)}", options=options)

    def versions(self, task_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", f"/api/tasks/{path_id(task_id)}/versions", options=options)

    def version(self, task_id: str, version_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request(
            "GET", f"/api/tasks/{path_id(task_id)}/versions/{path_id(version_id)}", options=options
        )

    def delete_version(
        self, task_id: str, version_id: str, *, options: Optional[RequestOptions] = None
    ) -> Any:
        """Delete a saved Task version (workspace-session authentication required)."""
        return self._http.request(
            "DELETE", f"/api/tasks/{path_id(task_id)}/versions/{path_id(version_id)}", options=options
        )

    def clear_versions(self, task_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", f"/api/tasks/{path_id(task_id)}/versions/clear", options=options)

    def rollback(self, task_id: str, version_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request(
            "POST", f"/api/tasks/{path_id(task_id)}/rollback", body={"versionId": version_id}, options=options
        )

    def run(
        self, task_id: str, input: Optional[Mapping[str, Any]] = None, *, options: Optional[RequestOptions] = None
    ) -> Any:
        return self._http.request("POST", f"/api/tasks/{path_id(task_id)}/api", body=dict(input or {}), options=options)


class ExecutionsResource(Resource):
    def list(self, *, api_key_route: Optional[bool] = None, options: Optional[RequestOptions] = None) -> Any:
        """Choose the session route for session clients and the scoped route for API keys."""
        use_api_key_route = not self._http.session if api_key_route is None else api_key_route
        path = "/api/executions/list" if use_api_key_route else "/api/executions"
        return self._http.request("GET", path, options=options)

    def get(self, execution_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", f"/api/executions/{path_id(execution_id)}", options=options)

    def get_full_result(self, execution_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        """Fetch the retained full result; API keys require results:read and Task access."""
        return self._http.request("GET", f"/api/executions/{path_id(execution_id)}/result", options=options)

    def delete(self, execution_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("DELETE", f"/api/executions/{path_id(execution_id)}", options=options)

    def clear(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/api/executions/clear", options=options)

    def stop(self, run_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/api/executions/stop", body={"runId": run_id}, options=options)

    def stream(self, run_id: str, *, options: Optional[RequestOptions] = None) -> Iterator[StreamEvent]:
        """Stream events for a run. Requires a workspace session, not an API key."""
        return self._http.stream(f"/api/executions/stream?runId={path_id(run_id)}", options=options)


class SchedulesResource(Resource):
    def list(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/schedules", options=options)

    def set(self, task_id: str, schedule: Schedule, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", f"/api/schedules/{path_id(task_id)}", body=schedule, options=options)

    def delete(self, task_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("DELETE", f"/api/schedules/{path_id(task_id)}", options=options)

    def status(self, task_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", f"/api/schedules/{path_id(task_id)}/status", options=options)

    def describe(self, task_id: str, schedule: Schedule, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", f"/api/schedules/{path_id(task_id)}/describe", body=schedule, options=options)

    def overall_status(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/schedules/status/all", options=options)


class CapturesResource(Resource):
    def list(self, *, run_id: Optional[str] = None, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/data/captures", query={"runId": run_id}, options=options)

    def screenshots(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/data/screenshots", options=options)

    def delete(self, name: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("DELETE", f"/api/data/captures/{path_id(name)}", options=options)

    def clear(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/api/data/clear-screenshots", options=options)


class CabinetsResource(Resource):
    def list(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/cabinets", options=options)

    def create(self, name: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/api/cabinets", body={"name": name}, options=options)

    def rename(self, cabinet_id: str, name: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("PATCH", f"/api/cabinets/{path_id(cabinet_id)}", body={"name": name}, options=options)

    def delete(
        self,
        cabinet_id: str,
        *,
        target_cabinet_id: Optional[str] = None,
        migrate: bool = False,
        options: Optional[RequestOptions] = None,
    ) -> Any:
        body = _defined(targetCabinetId=target_cabinet_id, mode="migrate" if migrate else None)
        return self._http.request("DELETE", f"/api/cabinets/{path_id(cabinet_id)}", body=body, options=options)

    def list_items(self, cabinet_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", f"/api/cabinets/{path_id(cabinet_id)}/items", options=options)

    def clear(self, cabinet_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", f"/api/cabinets/{path_id(cabinet_id)}/clear", options=options)

    def set_item_status(
        self,
        cabinet_id: str,
        item_ids: Sequence[str],
        status: CabinetItemStatus,
        *,
        options: Optional[RequestOptions] = None,
    ) -> Any:
        return self._http.request(
            "PATCH",
            f"/api/cabinets/{path_id(cabinet_id)}/items/status",
            body={"itemIds": list(item_ids), "status": status},
            options=options,
        )

    def remove_items(
        self, cabinet_id: str, item_ids: Sequence[str], *, options: Optional[RequestOptions] = None
    ) -> Any:
        return self._http.request(
            "DELETE", f"/api/cabinets/{path_id(cabinet_id)}/items", body={"itemIds": list(item_ids)}, options=options
        )

    def zip_items(
        self,
        cabinet_id: str,
        item_ids: Sequence[str],
        name: Optional[str] = None,
        *,
        options: Optional[RequestOptions] = None,
    ) -> Any:
        body = {"itemIds": list(item_ids), **_defined(name=name)}
        return self._http.request("POST", f"/api/cabinets/{path_id(cabinet_id)}/zip", body=body, options=options)

    def unzip_item(self, cabinet_id: str, item_id: str, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request(
            "POST", f"/api/cabinets/{path_id(cabinet_id)}/items/{path_id(item_id)}/unzip", options=options
        )

    def get_item_download_url(self, cabinet_id: str, item_id: str) -> str:
        return f"{self._http.base_url}/api/cabinets/{path_id(cabinet_id)}/items/{path_id(item_id)}/download"




class ExecutionResource(Resource):
    def scrape(self, input: Mapping[str, Any], *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/scrape", body=dict(input), options=options)

    def agent(self, input: Mapping[str, Any], *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/agent", body=dict(input), options=options)

    def headful(self, input: Mapping[str, Any], *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("POST", "/headful", body=dict(input), options=options)


class HealthResource(Resource):
    def check(self, *, options: Optional[RequestOptions] = None) -> Any:
        return self._http.request("GET", "/api/health", options=options)
