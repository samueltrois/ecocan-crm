"""MCP-Server-Gerüst: Start und Gesundheitsprüfung [T-08]."""

import httpx
import pytest
from starlette.testclient import TestClient

from mcp_server import server as mcp_modul
from mcp_server.server import app_erzeugen

pytestmark = pytest.mark.anforderung("T-08")


def test_T08_mcp_gesundheit_und_initialize():
    from app.main import app

    mcp_modul.transport_setzen(httpx.ASGITransport(app=app))  # API in-process, nie den laufenden Server
    with TestClient(app_erzeugen(), base_url="http://localhost") as c:
        r = c.get("/gesundheit")
        assert r.status_code == 200 and r.json() == {"status": "ok", "api": "ok"}
        r = c.post(
            "/mcp",
            headers={"accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
            },
        )
        assert r.status_code == 200
        assert "ecocan-crm" in r.text
    mcp_modul.transport_setzen(None)
