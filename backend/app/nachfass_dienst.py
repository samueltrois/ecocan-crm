"""Automatischer Nachfass zu Angeboten [A-08] [A-07] [T-06] (Architektur 12.12, Vertrag „Versand, Vorlagen, Nachfass“).

* Worker-Job `nachfass` (täglich 08:00): fällig sind Angebote mit status = versendet und
  naechstes_nachfassen_am <= heute.
* Je Angebot eine eigene Transaktion mit FOR UPDATE SKIP LOCKED. Ein Fehler (Mail-Adapter, Daten) bricht
  den Lauf für die anderen Angebote nicht ab.
* Je Nachfass-Mail genau ein Verlaufseintrag (Art email, Quelle system) an Firma und Projekt, damit sie im
  Firmenverlauf und in GET /emails?firma_id= steht [K-14] (12.16).
* Je Stufe genau eine Mail: internet_message_id <angebot-{id}-nachfass-{stufe}@{domain}> ist eindeutig, die
  Zeile wird vor dem Versand in derselben Transaktion angelegt. Läuft der Job zweimal, entsteht keine zweite Mail.
* Nächster Termin = erster Versandtag + nachfass_tage[stufe], frühestens morgen (nie zwei Stufen am selben Tag);
  nach der letzten Stufe NULL und Benachrichtigung angebot_nachfass_ende.
* Stopp: angenommen, abgelehnt, storniert (Trigger), nach gueltig_bis (angebot_abgelaufen) und von Hand.
* Ohne Empfänger mit E-Mail, bei anonymisierter Person oder ohne Standardvorlage `nachfass`: kein Versand,
  angebot_nachfass_fehler an den Ersteller, naechstes_nachfassen_am = NULL.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.angebot_annahme import benachrichtigen
from app.angebot_dienst import annahme_link, einstellung, heute
from app.auswahl import wert_id
from app.config import einstellungen
from app.db import neue_sitzung
from app.fehler import ApiFehler
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.mailversand import Nachricht, absender, mail_adapter
from app.modelle import Angebot, Benutzer, EmailNachricht, Verlaufseintrag
from app.rechte import Angemeldet

log = logging.getLogger("ecocan.nachfass")


def nachfass_stufen(sitzung: Session) -> list[int]:
    stufen = einstellung(sitzung, "nachfass_tage")
    if not isinstance(stufen, list):
        return []
    return sorted(int(x) for x in stufen if isinstance(x, int) and not isinstance(x, bool))


def erster_versandtag(sitzung: Session, angebot_id: int) -> date | None:
    """Versanddatum = min(gesendet_am) der ausgehenden Mails des Angebots (Kalendertag in Europe/Vienna)."""
    erster = sitzung.scalar(select(func.min(EmailNachricht.gesendet_am)).where(
        EmailNachricht.angebot_id == angebot_id, EmailNachricht.richtung == "ausgehend"))
    if erster is None:
        return None
    return erster.astimezone(ZoneInfo(einstellungen().zeitzone)).date()


def _naechster_termin(sitzung: Session, a: Angebot, stufen: list[int], gesendete_stufen: int, tag: date) -> date | None:
    """Termin der nächsten Stufe nach `gesendete_stufen` gesendeten Nachfass-Mails; None nach der letzten Stufe."""
    if gesendete_stufen >= len(stufen):
        return None
    basis = erster_versandtag(sitzung, a.id) or tag
    return max(basis + timedelta(days=stufen[gesendete_stufen]), tag + timedelta(days=1))


def _fehler_melden(sitzung: Session, a: Angebot, stufe: int, grund: str) -> None:
    a.naechstes_nachfassen_am = None
    benachrichtigen(sitzung, a.ersteller_id, "angebot_nachfass_fehler", f"Nachfass zu Angebot {a.nummer} nicht möglich",
                    f"Die Nachfass-Mail (Stufe {stufe}) wurde nicht versendet: {grund} Der automatische Nachfass ist gestoppt.",
                    a.id, f"angebot_nachfass_fehler:{a.id}:{stufe}")


def ein_angebot_nachfassen(sitzung: Session, angebot_id: int, tag: date, adapter) -> str:
    """Ein fälliges Angebot bearbeiten (eigene Transaktion). Ergebnis: gesendet, abgelaufen, fehler_empfaenger,
    ende, uebersprungen. Scheitert der Mail-Adapter, wird zurückgerollt und der Fehler weitergegeben."""
    from app.angebot_versand import mail_entwerfen

    a = sitzung.scalars(select(Angebot).where(Angebot.id == angebot_id).with_for_update(skip_locked=True)).first()
    if a is None or a.status != "versendet" or a.naechstes_nachfassen_am is None or a.naechstes_nachfassen_am > tag:
        sitzung.rollback()
        return "uebersprungen"
    if a.gueltig_bis is None or a.gueltig_bis < tag:
        a.naechstes_nachfassen_am = None
        benachrichtigen(sitzung, a.ersteller_id, "angebot_abgelaufen", f"Angebot {a.nummer} abgelaufen",
                        "Das Angebot ist nicht mehr gültig. Es gibt keinen weiteren Nachfass.", a.id, f"angebot_abgelaufen:{a.id}")
        sitzung.commit()
        return "abgelaufen"
    stufen = nachfass_stufen(sitzung)
    stufe = a.nachfass_stufe + 1
    if a.nachfass_stufe >= len(stufen):
        a.naechstes_nachfassen_am = None
        sitzung.commit()
        return "ende"
    tracking = str(uuid.uuid4())
    try:
        m = mail_entwerfen(sitzung, a, textvorlage_id=None, betreff=None, inhalt=None, an_beschaeftigung_id=None,
                           link=annahme_link(a), tracking_token=tracking, art="nachfass")
    except ApiFehler as f:
        _fehler_melden(sitzung, a, stufe, f.meldung)
        sitzung.commit()
        return "fehler_empfaenger"
    ersteller = sitzung.get(Benutzer, a.ersteller_id)
    domain = absender().rsplit("@", 1)[-1] or "ecocan.example"
    n = Nachricht(an=m.an, an_name=m.an_name, betreff=m.betreff, text=m.text, html=m.html,
                  message_id=f"<angebot-{a.id}-nachfass-{stufe}@{domain}>",
                  antwort_an=(ersteller.email if ersteller and ersteller.email else None))
    jetzt = datetime.now(UTC)
    mail = EmailNachricht(
        internet_message_id=n.message_id, postfach_benutzer_id=a.ersteller_id, richtung="ausgehend", herkunft="crm",
        absender=absender(), empfaenger=[m.an], betreff=m.betreff, inhalt_text=m.text, gesendet_am=jetzt,
        angebot_id=a.id, textvorlage_id=m.textvorlage_id, tracking_token=tracking, oeffnungen=0,
    )
    sitzung.add(mail)
    try:
        sitzung.flush()   # UNIQUE internet_message_id: dieselbe Stufe nie zweimal
    except IntegrityError:
        sitzung.rollback()
        log.info("Nachfass Stufe %s zu Angebot %s gab es schon", stufe, angebot_id)
        return "uebersprungen"
    # [K-14] [A-08] (12.16, Befund B-A2) Zuordnung zur Firma über den Verlauf, wie beim Erstversand. Quelle system:
    # vom Job erzeugt; im Namen des Erstellers (die Mail geht in seinem Namen hinaus). Gleiche Transaktion wie Mail
    # und Versand: scheitert der Versand, gibt es weder Mail noch Eintrag.
    sitzung.add(Verlaufseintrag(
        firma_id=a.firma_id, projekt_id=a.projekt_id, person_id=m.empfaenger.person.id,
        art_id=wert_id(sitzung, "verlaufsart", "email", "art"), zeitpunkt=jetzt,
        betreff=f"Angebot {a.nummer} Nachfass (Stufe {stufe}): {m.betreff}", quelle="system", email_nachricht_id=mail.id,
        erfasst_von=a.ersteller_id,
    ))
    sitzung.flush()
    a.nachfass_stufe = stufe
    a.naechstes_nachfassen_am = _naechster_termin(sitzung, a, stufen, stufe, tag)
    if a.naechstes_nachfassen_am is None:
        benachrichtigen(sitzung, a.ersteller_id, "angebot_nachfass_ende", f"Angebot {a.nummer}: keine Reaktion",
                        f"Alle {len(stufen)} Nachfass-Mails sind versendet, ohne Annahme. Bitte anrufen.",
                        a.id, f"angebot_nachfass_ende:{a.id}")
    sitzung.flush()
    try:
        adapter.senden(n)
    except Exception:
        sitzung.rollback()
        raise
    sitzung.commit()
    return "gesendet"


def nachfass_ausfuehren(stichtag: date | None = None) -> dict[str, Any]:
    """[A-08] Worker-Job: alle fälligen Angebote nachfassen. Rückgabe: Zähler je Ergebnis."""
    ergebnis: dict[str, Any] = {"gesendet": 0, "abgelaufen": 0, "fehler_empfaenger": 0, "ende": 0, "uebersprungen": 0,
                                "fehler": 0}
    with neue_sitzung(kanal="job") as s:
        tag = stichtag or heute(s)
        ids = list(s.scalars(select(Angebot.id).where(Angebot.status == "versendet", Angebot.naechstes_nachfassen_am <= tag)
                             .order_by(Angebot.naechstes_nachfassen_am, Angebot.id)))
    if not ids:
        return ergebnis
    try:
        adapter = mail_adapter()
    except AdapterNichtKonfiguriert:
        log.error("Nachfass: Mailversand nicht konfiguriert, %s Angebote warten", len(ids))
        ergebnis["fehler"] = len(ids)
        return ergebnis
    for angebot_id in ids:
        with neue_sitzung(kanal="job") as s:
            try:
                ergebnis[ein_angebot_nachfassen(s, angebot_id, tag, adapter)] += 1
            except Exception:  # noqa: BLE001 – ein Angebot darf den Lauf nicht abbrechen
                s.rollback()
                log.exception("Nachfass zu Angebot %s fehlgeschlagen; nächster Versuch beim nächsten Lauf", angebot_id)
                ergebnis["fehler"] += 1
    log.info("Nachfass: %s", ergebnis)
    return ergebnis


# ---------------------------------------------------------------- Warum läuft kein Nachfass? [A-08]

GRUND_STATUS = {"angenommen": "angenommen", "abgelehnt": "abgelehnt", "storniert": "storniert"}


def hand_stopp_betreff(a: Angebot) -> str:
    return f"Nachfass zu Angebot {a.nummer} von Hand gestoppt"


def gestoppt_grund(sitzung: Session, a: Angebot, stufen: list[int] | None = None) -> str | None:
    """Abgeleitet (keine eigene Spalte): angenommen | abgelehnt | storniert | alle_stufen | abgelaufen | von_hand |
    keine_email; None, solange ein Nachfass geplant ist oder das Angebot noch nicht versendet wurde.
    Bei versendet ohne Termin gewinnt das jüngste Ereignis (Benachrichtigung bzw. Verlaufseintrag)."""
    if a.status in GRUND_STATUS:
        return GRUND_STATUS[a.status]
    if a.status != "versendet" or a.naechstes_nachfassen_am is not None:
        return None
    stufen = nachfass_stufen(sitzung) if stufen is None else stufen
    if a.nachfass_stufe >= len(stufen):
        return "alle_stufen"
    from app.modelle import Benachrichtigung

    ereignisse: list[tuple[datetime, str]] = []
    for art, grund in (("angebot_nachfass_fehler", "keine_email"), ("angebot_abgelaufen", "abgelaufen")):
        t = sitzung.scalar(select(func.max(Benachrichtigung.erstellt_am)).where(
            Benachrichtigung.art == art, Benachrichtigung.bezug_tabelle == "angebot", Benachrichtigung.bezug_id == a.id))
        if t is not None:
            ereignisse.append((t, grund))
    t = sitzung.scalar(select(func.max(Verlaufseintrag.erstellt_am)).where(
        Verlaufseintrag.firma_id == a.firma_id, Verlaufseintrag.betreff == hand_stopp_betreff(a)))
    if t is not None:
        ereignisse.append((t, "von_hand"))
    if ereignisse:
        return max(ereignisse)[1]
    if a.gueltig_bis is not None and a.gueltig_bis < heute(sitzung):
        return "abgelaufen"
    return "von_hand"


# ---------------------------------------------------------------- Von Hand stoppen und fortsetzen [A-08]


def _verlauf(sitzung: Session, angemeldet: Angemeldet, a: Angebot, betreff: str) -> None:
    sitzung.add(Verlaufseintrag(
        firma_id=a.firma_id, projekt_id=a.projekt_id, art_id=wert_id(sitzung, "verlaufsart", "notiz", "art"),
        zeitpunkt=datetime.now(UTC), betreff=betreff, quelle="manuell", erfasst_von=angemeldet.benutzer.id,
    ))


def _nur_versendet(a: Angebot) -> None:
    if a.status != "versendet":
        raise ApiFehler(409, "angebot_status", "Nachfass gibt es nur für versendete Angebote.", {"status": a.status})


def nachfass_stoppen(sitzung: Session, angemeldet: Angemeldet, a: Angebot) -> None:
    """POST /angebote/{id}/nachfass-stoppen: kein weiterer Nachfass (NULL), ein Verlaufseintrag hält es fest."""
    _nur_versendet(a)
    if a.naechstes_nachfassen_am is None:
        return
    a.naechstes_nachfassen_am = None
    _verlauf(sitzung, angemeldet, a, hand_stopp_betreff(a))


def nachfass_fortsetzen(sitzung: Session, angemeldet: Angemeldet, a: Angebot) -> None:
    """POST /angebote/{id}/nachfass-fortsetzen: nächste offene Stufe ab heute + (Abstand zur vorigen Stufe).
    Sind alle Stufen gesendet: 409 nachfass_ende. Abgelaufen: 409 abgelaufen."""
    _nur_versendet(a)
    stufen = nachfass_stufen(sitzung)
    if a.nachfass_stufe >= len(stufen):
        raise ApiFehler(409, "nachfass_ende", "Alle Nachfass-Stufen sind schon versendet.",
                        {"nachfass_stufe": a.nachfass_stufe, "stufen_gesamt": len(stufen)})
    tag = heute(sitzung)
    if a.gueltig_bis is None or a.gueltig_bis < tag:
        raise ApiFehler(409, "abgelaufen", "Das Angebot ist nicht mehr gültig. Bitte „Gültig bis“ anpassen.",
                        {"gueltig_bis": a.gueltig_bis.isoformat() if a.gueltig_bis else None})
    s = a.nachfass_stufe
    abstand = stufen[s] - (stufen[s - 1] if s > 0 else 0)
    war_aus = a.naechstes_nachfassen_am is None
    a.naechstes_nachfassen_am = tag + timedelta(days=abstand)
    if war_aus:
        _verlauf(sitzung, angemeldet, a, f"Nachfass zu Angebot {a.nummer} fortgesetzt (Stufe {s + 1} am "
                                         f"{a.naechstes_nachfassen_am.strftime('%d.%m.%Y')})")
