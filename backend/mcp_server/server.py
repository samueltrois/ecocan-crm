"""MCP-Server-Gerüst: Streamable HTTP unter /mcp, Gesundheitsprüfung unter /gesundheit [T-08].

Start: python -m mcp_server   (Port MCP_PORT, Standard 8001)
"""

import httpx
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import einstellungen

server = MCPServer(
    name="ecocan-crm",
    title="EcoCan CRM",
    version="0.1.0",
    instructions=(
        "Zugriff auf das EcoCan CRM. Lesende Werkzeuge liefern sofort Daten. Schreibende Werkzeuge "
        "legen nur einen Entwurf an; gespeichert wird erst nach Bestätigung durch den Nutzer "
        "(entwurf_bestaetigen). Werkzeuge folgen in Phase 4."
    ),
)

# TODO [T-08] [K-21] Phase 4: Werkzeuge firma_suchen, verlauf_lesen, faellige_kunden,
#   notiz_anlegen, ansprechpartner_vorschlagen, lead_anlegen, naechsten_kontakt_setzen,
#   besuch_erfassen, entwurf_bestaetigen/verwerfen/korrigieren (docs/architektur.md 5.1)
# TODO [T-08] OAuth 2.1 (Authorization Code + PKCE) für die Claude-Apps


async def api_erreichbar() -> str:
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{einstellungen().api_basis_url}/gesundheit")
        return "ok" if r.status_code == 200 else "fehler"
    except httpx.HTTPError:
        return "fehler"


@server.custom_route("/gesundheit", methods=["GET"])
async def gesundheit(_: Request) -> JSONResponse:
    """[T-08] Gesundheitsprüfung des MCP-Servers inkl. Erreichbarkeit der API."""
    api = await api_erreichbar()
    return JSONResponse({"status": "ok", "api": api}, status_code=200)


def app_erzeugen():
    return server.streamable_http_app(streamable_http_path="/mcp", host="0.0.0.0", stateless_http=True)
