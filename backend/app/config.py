"""Konfiguration aus Umgebungsvariablen bzw. .env [T-02] [T-03].

Alle Werte kommen aus der Umgebung (Vorlage: .env.example im Projektwurzelordner).
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJEKT_DIR = BACKEND_DIR.parent


class Einstellungen(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    # Datenbank (SQLAlchemy-URL mit Treiber psycopg 3)
    database_url: str = "postgresql+psycopg://ecocan@localhost:54329/ecocan"

    # Start-Admin [R-01]: wird angelegt, wenn es noch keinen Benutzer gibt
    admin_login: str | None = None          # E-Mail oder Kürzel
    admin_passwort: str | None = None
    admin_name: str = "Admin Geschäftsführung"
    admin_kuerzel: str = "ADMIN"            # ^[A-Z]{1,6}$ (benutzer.kuerzel)

    # Anmeldung [R-01] [T-05] [T-08]
    sitzung_cookie_name: str = "ecocan_sitzung"
    sitzung_stunden: int = 12
    sitzung_cookie_secure: bool = False     # hinter HTTPS (Caddy in der Cloud) auf true setzen
    token_tage_standard: int = 90

    # Worker / Backup [T-06]
    backup_skript: str = str(PROJEKT_DIR / "scripts" / "backup.sh")
    backup_verzeichnis: str = str(PROJEKT_DIR / "backups")
    zeitzone: str = "Europe/Vienna"

    # Firmen [K-03]: Mindest-Ähnlichkeit (0–1, pg_trgm) für "ähnliche Firmen"
    aehnlichkeit_schwelle: float = 0.4

    # Dokumente [K-13]: Ablage unter <dateien_verzeichnis>/dokumente (Docker: Volume dateien = /daten)
    dateien_verzeichnis: str = str(PROJEKT_DIR / "uploads")
    dokument_max_bytes: int = 25 * 1024 * 1024

    # MCP-Server [T-08]
    api_basis_url: str = "http://localhost:8000/api/v1"
    mcp_port: int = 8001


@lru_cache
def einstellungen() -> Einstellungen:
    return Einstellungen()
