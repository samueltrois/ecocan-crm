"""E-Mail-Versand [K-19] (später auch A-07, A-08, W-05, P-08).

Auswahl per MAIL_ADAPTER:
* `test` (Standard): versendet nicht, merkt sich die Nachrichten (GESENDET) – für Tests und Vorführung.
* `smtp`: SMTP-Server (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORT, SMTP_STARTTLS), z. B. das lokale
  Test-Postfach Mailpit (Compose-Profil `mailpit`, Port 1025).
* `graph`: Versand über Microsoft 365 (Phase 6) – bis dahin 503.
"""

import logging
from collections import deque
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr, format_datetime
from datetime import UTC, datetime

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert

log = logging.getLogger("ecocan.mailversand")


@dataclass
class Nachricht:
    an: str
    betreff: str
    text: str
    message_id: str            # <…@…>, wird internet_message_id
    an_name: str | None = None
    kopfzeilen: dict[str, str] = field(default_factory=dict)
    html: str | None = None    # [A-07] [A-08] HTML-Teil (multipart/alternative), nötig für das Öffnungspixel (12.12)
    anhaenge: list[tuple[str, str, bytes]] = field(default_factory=list)   # (dateiname, mime, inhalt) -> multipart/mixed
    antwort_an: str | None = None   # Reply-To, z. B. Ersteller des Angebots (12.12)


def absender() -> str:
    return einstellungen().smtp_absender


def als_email(n: Nachricht) -> EmailMessage:
    m = EmailMessage()
    m["From"] = absender()
    m["To"] = formataddr((n.an_name or "", n.an))
    m["Subject"] = n.betreff
    m["Message-ID"] = n.message_id
    m["Date"] = format_datetime(datetime.now(UTC))
    if n.antwort_an:
        m["Reply-To"] = n.antwort_an
    for k, v in n.kopfzeilen.items():
        m[k] = v
    m.set_content(n.text)
    if n.html is not None:
        m.add_alternative(n.html, subtype="html")
    for dateiname, mime, inhalt in n.anhaenge:
        haupt, _, unter = (mime or "application/octet-stream").partition("/")
        m.add_attachment(inhalt, maintype=haupt or "application", subtype=unter or "octet-stream", filename=dateiname)
    return m


class TestVersand:
    name = "test"
    GESENDET: deque[Nachricht] = deque(maxlen=1000)  # begrenzt, läuft im API-Prozess dauerhaft

    def senden(self, n: Nachricht) -> str:
        als_email(n)  # Aufbau prüfen wie beim echten Versand
        self.GESENDET.append(n)
        log.info("Test-Versand an %s: %s", n.an, n.betreff)
        return n.message_id


class SmtpVersand:
    name = "smtp"

    def __init__(self):
        e = einstellungen()
        if not e.smtp_host:
            raise AdapterNichtKonfiguriert("mailversand", "smtp", "Der E-Mail-Versand über SMTP ist nicht konfiguriert (SMTP_HOST fehlt).")
        self.e = e

    def senden(self, n: Nachricht) -> str:
        e = self.e
        with smtplib.SMTP(e.smtp_host, e.smtp_port, timeout=30) as s:
            if e.smtp_starttls:
                s.starttls()
            if e.smtp_user:
                s.login(e.smtp_user, e.smtp_passwort or "")
            s.send_message(als_email(n))
        return n.message_id


def mail_adapter():
    wahl = (einstellungen().mail_adapter or "test").strip().lower()
    if wahl == "test":
        return TestVersand()
    if wahl == "smtp":
        return SmtpVersand()
    if wahl == "graph":
        raise AdapterNichtKonfiguriert(
            "mailversand", "graph",
            "Der E-Mail-Versand über Microsoft 365 ist nicht konfiguriert. Die Anbindung folgt in Phase 6. "
            "Bis dahin MAIL_ADAPTER=test oder smtp verwenden.",
        )
    raise AdapterNichtKonfiguriert("mailversand", wahl, f"Unbekannter Mail-Adapter „{wahl}“ (erlaubt: test, smtp, graph).")
