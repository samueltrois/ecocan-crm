"""Job-Definitionen des Workers [T-06] [P-08] [P-12] [P-17] [P-18] [K-14] [P-15] [A-08] [K-19] [P-19] [W-05] [T-08] [K-18]."""

import logging
import os
import subprocess
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

from sqlalchemy import text

from app.config import einstellungen
from app.db import neue_sitzung

log = logging.getLogger("ecocan.worker")


# --------------------------------------------------------------------------- Backup [T-06]


def backup_aufbewahrung_tage() -> int | None:
    """einstellung.backup_aufbewahrung_tage (NULL = nicht festgelegt -> nichts löschen)."""
    try:
        with neue_sitzung(kanal="job") as s:
            wert = s.execute(
                text("SELECT wert FROM einstellung WHERE schluessel = 'backup_aufbewahrung_tage'")
            ).scalar()
    except Exception:  # Datenbank nicht erreichbar: Backup schlägt ohnehin fehl, Aufbewahrung egal
        log.exception("Aufbewahrung konnte nicht gelesen werden")
        return None
    if wert is None:
        return None
    try:
        tage = int(wert)
    except (TypeError, ValueError):
        log.warning("backup_aufbewahrung_tage ungültig: %r", wert)
        return None
    return tage if tage > 0 else None


def backup_ausfuehren() -> subprocess.CompletedProcess:
    """[T-06] Ruft scripts/backup.sh auf (pg_dump + Archiv des Volumes dateien)."""
    e = einstellungen()
    umgebung = dict(os.environ)
    umgebung["DATABASE_URL"] = e.database_url
    umgebung["BACKUP_VERZEICHNIS"] = e.backup_verzeichnis
    tage = backup_aufbewahrung_tage()
    umgebung["BACKUP_AUFBEWAHRUNG_TAGE"] = "" if tage is None else str(tage)
    ergebnis = subprocess.run(
        ["bash", e.backup_skript], env=umgebung, capture_output=True, text=True, timeout=3600
    )
    if ergebnis.returncode != 0:
        log.error("Backup fehlgeschlagen (%s): %s", ergebnis.returncode, ergebnis.stderr.strip())
        raise RuntimeError(f"Backup fehlgeschlagen: {ergebnis.stderr.strip()}")
    log.info("Backup erfolgreich: %s", ergebnis.stdout.strip())
    return ergebnis


# --------------------------------------------------------------------------- Wiedervorlagen [P-08]


def wiedervorlagen_benachrichtigen(stichtag: date | None = None) -> dict:
    """[P-08] Benachrichtigung je Verkäufer über fällige Wiedervorlagen; Warnung an alle mit
    bericht.empfangen bei Überfälligkeit > einstellung.wiedervorlage_warnung_tage (je Projekt,
    Wiedervorlage-Datum und Empfänger nur einmal)."""
    from app.fristen_dienst import wiedervorlagen_pruefen

    with neue_sitzung(kanal="job") as s:
        ergebnis = wiedervorlagen_pruefen(s, stichtag)
        s.commit()
    log.info("Wiedervorlagen: %s", ergebnis)
    return ergebnis


# --------------------------------------------------------------------------- Fristen [P-12]


def fristen_erinnern(stichtag: date | None = None) -> dict:
    """[P-12] [P-17] [P-18] Erinnerung an Abgabefristen von Ausschreibungen, an Fristen der Förderungen
    (Antrag/Nachweis) und an den Garantieablauf je Lieferung (idempotent). Garantie: vorbereitet,
    Lieferungen entstehen erst mit Block B."""
    from app.fristen_dienst import ausschreibungen_pruefen, foerderungen_pruefen, garantie_pruefen

    with neue_sitzung(kanal="job") as s:
        ergebnis = {
            "ausschreibungen": ausschreibungen_pruefen(s, stichtag),
            "foerderungen": foerderungen_pruefen(s, stichtag),
            "garantie": garantie_pruefen(s, stichtag),
        }
        s.commit()
    log.info("Fristen: %s", ergebnis)
    return ergebnis


# --------------------------------------------------------------------------- Mailings [K-19]


def mailings_versenden() -> int:
    """[K-19] Geplante Mailings, deren Zeitpunkt erreicht ist, mit den Rechten der anlegenden Person versenden."""
    from app.mailing_dienst import faellige_versenden

    with neue_sitzung(kanal="job") as s:
        n = faellige_versenden(s)
    if n:
        log.info("Mailings versendet: %s", n)
    return n


# --------------------------------------------------------------------------- Nachfass [A-08]


def nachfass_versenden(stichtag: date | None = None) -> dict:
    """[A-08] Nachfass-Mails zu fälligen Angeboten (Standardvorlage art=nachfass, je Stufe genau eine Mail)."""
    from app.nachfass_dienst import nachfass_ausfuehren

    return nachfass_ausfuehren(stichtag)


# --------------------------------------------------------------------------- Outlook [K-14]


def outlook_abgleichen() -> dict:
    """[K-14] [P-15] Alle verbundenen Konten abgleichen: Mails zuordnen (Verlauf) und Kalender in beiden
    Richtungen (Aufgaben und Termine des CRM, jüngere Änderung gewinnt, Löschungen nachholen)."""
    from app.email_dienst import alle_abgleichen as mails_abgleichen
    from app.kalender_dienst import alle_abgleichen as kalender_abgleichen

    with neue_sitzung(kanal="job") as s:
        mail = mails_abgleichen(s)
    with neue_sitzung(kanal="job") as s:
        kalender = kalender_abgleichen(s)
    return {"mail": mail, "kalender": kalender}


# --------------------------------------------------------------------------- Geocoding [K-18]


def geocoding_ausfuehren(grenze: int = 500) -> dict:
    """[K-18] Fehlende Koordinaten (geo_breite/geo_laenge) neuer Adressen über den Geo-Adapter ergänzen."""
    from sqlalchemy import select

    from app.karte_dienst import geocodieren_fehlende
    from app.modelle import Firma

    with neue_sitzung(kanal="job") as s:
        firmen = list(s.scalars(select(Firma).where(Firma.geo_breite.is_(None), Firma.plz.is_not(None)).order_by(Firma.id).limit(grenze)))
        n, fehlt = geocodieren_fehlende(s, firmen)
        s.commit()
    if n or fehlt:
        log.info("Geocoding: %s ergänzt, %s nicht gefunden", n, len(fehlt))
    return {"ergaenzt": n, "nicht_gefunden": fehlt}


# --------------------------------------------------------------------------- KI-Abschlusschance [P-19]


def ki_abschlusschance_bewerten() -> dict:
    """[P-19] Nachts: Pipeline-Projekte, die nie bewertet oder seitdem geändert wurden, mit dem KI-Adapter
    bewerten (abschaltbar über einstellung.ki_bewertung_nachts). Die Schätzung des Verkäufers bleibt."""
    from app.ki_bewertung import nachts_bewerten

    with neue_sitzung(kanal="job") as s:
        ergebnis = nachts_bewerten(s)
    log.info("KI-Abschlusschance: %s", ergebnis)
    return ergebnis


# --------------------------------------------------------------------------- Löschfristen [T-06], Entwürfe [T-08]


def loeschfristen_entwuerfe() -> dict:
    """[T-06] Löschfristen anwenden (nur aktive Regeln mit Frist; Frist leer -> nichts) und [T-08] abgelaufene
    Entwürfe schließen (status entwurf, ablauf_am vorbei -> abgelaufen, wie beim Bestätigen).
    [T-06] Dazu Kunden- und Verkäufernamen aus älteren Monatsberichten entfernen (15.13, idempotent)."""
    from app.bericht_dienst import altberichte_ohne_namen
    from app.dsgvo_dienst import loeschfristen_anwenden

    with neue_sitzung(kanal="job") as s:
        geschlossen = s.execute(
            text("UPDATE erfassung_entwurf SET status = 'abgelaufen' WHERE status = 'entwurf' AND ablauf_am <= now()")
        ).rowcount
        s.commit()
    with neue_sitzung(kanal="job") as s:
        bereinigt = altberichte_ohne_namen(s)
        s.commit()
    ergebnis = {"loeschfristen": loeschfristen_anwenden(neue_sitzung), "entwuerfe_abgelaufen": geschlossen or 0, "berichte_ohne_namen": bereinigt}
    log.info("Löschfristen und Entwürfe: %s", ergebnis)
    return ergebnis


# --------------------------------------------------------------------------- Monatsbericht [W-05]


def monatsbericht_erstellen(stichtag: date | None = None) -> dict:
    """[W-05] Bericht des Vormonats, falls er fehlt, erstellen und einmal versenden; sonst nichts tun (15.13)."""
    from app.bericht_dienst import monatslauf

    with neue_sitzung(kanal="job") as s:
        ergebnis = monatslauf(s, stichtag)
    log.info("Monatsbericht: %s", ergebnis)
    return ergebnis


# --------------------------------------------------------------------------- Jobliste


@dataclass(frozen=True)
class JobDefinition:
    id: str
    funktion: Callable[[], Any]
    ausloeser: str            # "cron" oder "interval"
    parameter: dict
    kennungen: str
    beschreibung: str
    platzhalter: bool


JOBS: list[JobDefinition] = [
    JobDefinition("backup", backup_ausfuehren, "cron", {"hour": 2, "minute": 0}, "T-06",
                  "Backup (pg_dump + Volume dateien), alte Backups aufräumen", False),
    JobDefinition("wiedervorlagen", wiedervorlagen_benachrichtigen,
                  "cron", {"hour": 6, "minute": 0}, "P-08", "Wiedervorlagen je Verkäufer, Überfälligkeitswarnung", False),
    JobDefinition("fristen", fristen_erinnern,
                  "cron", {"hour": 6, "minute": 5}, "P-12, P-17, P-18",
                  "Fristerinnerungen: Ausschreibungen (P-12), Förderungen (P-17), Garantieablauf (P-18 vorbereitet, Lieferungen offen bis Block B)", False),
    JobDefinition("outlook_abgleich", outlook_abgleichen,
                  "interval", {"minutes": 10}, "K-14, P-15", "Outlook-Abgleich Mail und Kalender", False),
    JobDefinition("nachfass", nachfass_versenden,
                  "cron", {"hour": 8, "minute": 0}, "A-08", "Nachfass-Mails zu versendeten Angeboten (täglich 08:00)", False),
    JobDefinition("mailing_versand", mailings_versenden,
                  "interval", {"minutes": 5}, "K-19", "Mailing-Versand (geplante Mailings)", False),
    JobDefinition("ki_abschlusschance", ki_abschlusschance_bewerten,
                  "cron", {"hour": 3, "minute": 0}, "P-19", "KI-Bewertung der Abschlusschance nachts (nur geänderte Pipeline-Projekte)", False),
    JobDefinition("monatsbericht", monatsbericht_erstellen,
                  "cron", {"day": "1-7", "hour": 6, "minute": 30}, "W-05", "Monatsbericht mit KI-Hinweisen am 1. des Monats (Nachholen bis zum 7.)", False),
    JobDefinition("loeschfristen_entwuerfe", loeschfristen_entwuerfe,
                  "cron", {"hour": 4, "minute": 0}, "T-06, T-08", "Löschfristen (nur mit Frist), abgelaufene Entwürfe, Namen aus alten Berichten", False),
    JobDefinition("geocoding", geocoding_ausfuehren,
                  "interval", {"hours": 1}, "K-18", "Geocoding stündlich", False),
]


def jobs_registrieren(planer) -> None:
    for j in JOBS:
        planer.add_job(
            j.funktion, j.ausloeser, id=j.id, name=f"[{j.kennungen}] {j.beschreibung}",
            replace_existing=True, coalesce=True, max_instances=1, misfire_grace_time=3600, **j.parameter,
        )
