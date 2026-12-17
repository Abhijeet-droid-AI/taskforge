"""Error handling tests: request ID propagation on unexpected errors."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_unhandled_exception_keeps_request_id_in_body_header_and_logs(
    caplog,
) -> None:
    def boom() -> None:
        raise RuntimeError("boom")

    app.add_api_route("/__boom", boom, methods=["GET"])
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/__boom", headers={"X-Request-ID": "req-500-check"})
    finally:
        app.router.routes.pop()

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert body["request_id"] == "req-500-check"
    assert response.headers.get("X-Request-ID") == "req-500-check"
    error_logs = [r for r in caplog.records if r.getMessage() == "Unhandled exception"]
    assert error_logs
    assert error_logs[0].request_id == "req-500-check"
