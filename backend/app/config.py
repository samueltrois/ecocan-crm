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
    # Schutz gegen Passwort-Raten [T-02] (Art. 32 DSGVO): Grenze je Login und je IP im gleitenden Fenster
    anmeldung_max_versuche: int = 5
    anmeldung_sperre_minuten: int = 15
    anmeldung_vertraute_proxies: str = ""   # kommagetrennt; nur von dort wird X-Forwarded-For genutzt

    # Worker / Backup [T-06]
    backup_skript: str = str(PROJEKT_DIR / "scripts" / "backup.sh")
    backup_verzeichnis: str = str(PROJEKT_DIR / "backups")
    zeitzone: str = "Europe/Vienna"

    # Firmen [K-03]: Mindest-Ähnlichkeit (0–1, pg_trgm) für "ähnliche Firmen"
    aehnlichkeit_schwelle: float = 0.4

    # Dokumente [K-13]: Ablage unter <dateien_verzeichnis>/dokumente (Docker: Volume dateien = /daten)
    dateien_verzeichnis: str = str(PROJEKT_DIR / "uploads")
    dokument_max_bytes: int = 25 * 1024 * 1024

    # KI-Dienst und Transkription [K-21] [K-15] (docs/architektur.md, Abschnitt 2)
    ki_adapter: str = "test"                # test | ollama | anthropic (Alias: claude)
    ki_url: str | None = None               # z. B. http://ollama:11434 (Phase 6)
    ki_modell: str | None = None
    ki_api_key: str | None = None
    ki_dokumente_extern: bool = False       # [A-06] Lieferanten-PDFs nur mit true an einen externen KI-Dienst (12.8)
    transkription_adapter: str = "test"     # test | whisper_lokal
    audio_max_bytes: int = 25 * 1024 * 1024  # Sprachnotiz: Audio wird nie gespeichert

    # Öffentliche Adresse der Weboberfläche (Abmelde-Links in Mailings, K-19)
    oeffentliche_url: str = "http://localhost:8080"

    # E-Mail aus Outlook / Microsoft 365 [K-14] (docs/architektur.md, Abschnitt 2)
    m365_adapter: str = "test"              # test | graph (Phase 6)
    m365_tenant_id: str | None = None
    m365_client_id: str | None = None
    m365_client_secret: str | None = None
    m365_test_datei: str | None = None      # optional: JSON-Postfach für den Test-Adapter
    m365_test_kalender: str | None = None   # JSON-Kalender des Test-Adapters [P-15]; Standard <dateien_verzeichnis>/m365_test_kalender.json
    email_ablage: str = "nur_crm"           # nur_crm | alle (offene Frage K-14)
    eigene_domains: str = ""                # Komma-getrennt; eigene Domains werden nie einer Firma zugeordnet

    # E-Mail-Versand [K-19] (Mailings)
    mail_adapter: str = "test"              # test | smtp (z. B. Mailpit) | graph (Phase 6)
    smtp_host: str | None = None
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_passwort: str | None = None
    smtp_starttls: bool = False
    smtp_absender: str = "crm@ecocan.example"

    # Telefonie [K-17]
    telefon_adapter: str = "test"           # test | tel_link | <Anlage> (Phase 6)
    telefon_url: str | None = None
    telefon_token: str | None = None        # Zugang der API zur Telefonanlage (ausgehend, Phase 6)
    telefon_ereignis_geheimnis: str | None = None  # gemeinsames Geheimnis für POST /integrationen/telefon/ereignis
    telefon_landesvorwahl: str = "43"

    # Website-Anfragen [K-20]
    website_secret: str | None = None       # HMAC-SHA256-Schlüssel der Website
    website_feldzuordnung: str | None = None  # JSON {"firmenname": "firma", ...}

    # UID-Prüfung und Firmenrecherche [K-16]
    vies_adapter: str = "test"              # test | vies (Phase 6)
    vies_url: str | None = None
    recherche_adapter: str = "test"         # test | web (Phase 6)

    # Karte, Geocoding, Routing [K-18]
    geo_adapter: str = "test"               # test | nominatim (Phase 6)
    geo_url: str | None = None
    routing_adapter: str = "test"           # test (Luftlinie) | osrm (Phase 6)
    routing_url: str | None = None
    karte_kachel_url: str = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

    # MCP-Server [T-08]
    api_basis_url: str = "http://localhost:8000/api/v1"
    mcp_port: int = 8001


@lru_cache
def einstellungen() -> Einstellungen:
    return Einstellungen()
