"""Startet den MCP-Server: python -m mcp_server [T-08]."""

import uvicorn

from app.config import einstellungen
from mcp_server.server import app_erzeugen


def main() -> None:
    uvicorn.run(app_erzeugen(), host="0.0.0.0", port=einstellungen().mcp_port)


if __name__ == "__main__":
    main()
