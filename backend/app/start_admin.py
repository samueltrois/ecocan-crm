"""Start-Admin anlegen, wenn es noch keinen Benutzer gibt [R-01].

Werte aus ADMIN_LOGIN, ADMIN_PASSWORT, ADMIN_NAME (und ADMIN_KUERZEL), Rolle Geschäftsführung.
Läuft nur in der API (lifespan), nicht im Worker, damit es keine Doppelanlage gibt.
"""

import logging
import re

from sqlalchemy import func, select, text

from app.config import einstellungen
from app.db import neue_sitzung
from app.modelle import Benutzer, Rollenvorlage
from app.sicherheit import passwort_hashen

log = logging.getLogger("ecocan.start_admin")
KUERZEL_RE = re.compile(r"^[A-Z]{1,6}$")


def name_teilen(name: str) -> tuple[str, str]:
    teile = (name or "").split()
    if not teile:
        return "Admin", "Admin"
    if len(teile) == 1:
        return teile[0], teile[0]
    return " ".join(teile[:-1]), teile[-1]


def start_admin_anlegen() -> Benutzer | None:
    e = einstellungen()
    if not e.admin_login or not e.admin_passwort:
        log.info("ADMIN_LOGIN/ADMIN_PASSWORT nicht gesetzt – kein Start-Admin.")
        return None
    with neue_sitzung(kanal="job") as sitzung:
        # Sperre gegen parallele Starts mehrerer API-Prozesse
        sitzung.execute(text("SELECT pg_advisory_xact_lock(4711001)"))
        if sitzung.scalar(select(func.count()).select_from(Benutzer)):
            return None
        login = e.admin_login.strip()
        if "@" in login:
            email, kuerzel = login.lower(), e.admin_kuerzel.strip().upper()
        else:
            email, kuerzel = None, login.upper()
        if not KUERZEL_RE.match(kuerzel):
            raise ValueError(
                f"Kürzel '{kuerzel}' ungültig: 1–6 Großbuchstaben A–Z (ADMIN_LOGIN bzw. ADMIN_KUERZEL prüfen)."
            )
        vorlage = sitzung.scalars(select(Rollenvorlage).where(Rollenvorlage.code == "geschaeftsfuehrung")).one()
        vorname, nachname = name_teilen(e.admin_name)
        admin = Benutzer(
            kuerzel=kuerzel,
            vorname=vorname,
            nachname=nachname,
            email=email,
            passwort_hash=passwort_hashen(e.admin_passwort),
            rollenvorlage_id=vorlage.id,
            ist_verkaeufer=False,
            aktiv=True,
        )
        sitzung.add(admin)
        sitzung.commit()
        log.info("Start-Admin %s angelegt.", kuerzel)
        return admin
