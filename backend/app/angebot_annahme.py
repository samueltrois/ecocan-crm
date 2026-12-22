"""Öffentliche Seiten zum Angebot: Öffnungspixel und digitale Annahme [A-08] [T-06] [R-02] (Architektur 12.12).

Beide Routen funktionieren ohne Anmeldung. Schutz gegen Raten: Die Tokens sind UUIDs mit 122 Zufallsbits
(§12.12). Ein Token, das keine UUID ist, wird ohne Datenbankabfrage abgewiesen. Das Pixel antwortet immer
gleich, die Annahmeseite mit 404 für jedes unbekannte Token. Eine Ablehnung über die Seite gibt es nicht.

Datenschutz: Gespeichert werden nur Zeitpunkt und Zähler der Öffnung bzw. Name und Bemerkung der Annahme,
keine IP-Adresse und kein User-Agent. Das Zugriffslog der API lässt diese Pfade aus (app.main).
Protokoll: Kanal `kunde`. Die Öffnungsspalten sind im Änderungsprotokoll ausgeblendet (10.1).
"""

import logging
import uuid
from datetime import date
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.angebot_dienst import einstellung, heute, kalkulation_roh, zahl
from app.auswahl import wert_id
from app.db import kontext_setzen
from app.fehler import ApiFehler
from app.mailing_dienst import person_werte, platzhalter_ersetzen
from app.modelle import Angebot, AngebotPosition, Benutzer, Beschaeftigung, Firma, Person, Projekt, Verlaufseintrag

log = logging.getLogger("ecocan.annahme")

# 1×1 transparentes GIF (43 Bytes), immer dieselbe Antwort [A-08]
PIXEL_GIF = bytes.fromhex(
    "47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b"
)
HINWEIS_PREISE = "Alle Preise netto zuzüglich USt."

BENACHRICHTIGEN = text(
    "INSERT INTO benachrichtigung (benutzer_id, art, titel, text, bezug_tabelle, bezug_id, schluessel) "
    "VALUES (:benutzer_id, :art, :titel, :text, 'angebot', :bezug_id, :schluessel) "
    "ON CONFLICT (schluessel) DO NOTHING"
)


def benachrichtigen(sitzung: Session, benutzer_id: int | None, art: str, titel: str, text_: str, angebot_id: int, schluessel: str) -> None:
    """Benachrichtigung genau einmal je Schlüssel (idempotent)."""
    if benutzer_id is None:
        return
    sitzung.execute(BENACHRICHTIGEN, {"benutzer_id": benutzer_id, "art": art, "titel": titel, "text": text_,
                                      "bezug_id": angebot_id, "schluessel": schluessel})


def uuid_oder_none(token: str) -> str | None:
    try:
        return str(uuid.UUID(token))
    except (ValueError, AttributeError, TypeError):
        return None


# ---------------------------------------------------------------- Öffnung [A-08]


def oeffnung_zaehlen(sitzung: Session, token: str) -> None:
    """GET /t/{token}.gif: Zähler + 1 und erste Öffnung, nur wenn angebot_oeffnung_verfolgen an ist.
    Beim ersten Öffnen bekommt der Ersteller angebot_geoeffnet (einmal je Mail)."""
    t = uuid_oder_none(token)
    if t is None:
        return
    if einstellung(sitzung, "angebot_oeffnung_verfolgen") is not True:
        return
    kontext_setzen(sitzung, None, "kunde")
    z = sitzung.execute(
        text("UPDATE email_nachricht SET oeffnungen = oeffnungen + 1, erste_oeffnung_am = coalesce(erste_oeffnung_am, now()) "
             "WHERE tracking_token = CAST(:t AS uuid) RETURNING id, oeffnungen, angebot_id"),
        {"t": t},
    ).first()
    if z is not None and z.oeffnungen == 1 and z.angebot_id is not None:
        a = sitzung.get(Angebot, z.angebot_id)
        if a is not None:
            benachrichtigen(sitzung, a.ersteller_id, "angebot_geoeffnet", f"Angebot {a.nummer} geöffnet (ungefähr)",
                            "Die Mail zum Angebot wurde zum ersten Mal geöffnet. Mailprogramme laden Bilder teils vor oder "
                            "blockieren sie, die Angabe ist daher ungefähr.", a.id, f"angebot_geoeffnet:{z.id}")
    sitzung.commit()


# ---------------------------------------------------------------- Annahmeseite [A-08]


def _angebot_zum_token(sitzung: Session, token: str, sperren: bool = False) -> Angebot:
    t = uuid_oder_none(token)
    a = None
    if t is not None:
        q = select(Angebot).where(Angebot.annahme_token == t)
        if sperren:
            q = q.with_for_update()
        a = sitzung.scalars(q).first()
    if a is None:
        raise ApiFehler(404, "nicht_gefunden", "Dieser Link ist ungültig.", None)
    return a


def _seiten_status(a: Angebot, tag: date) -> str:
    if a.status == "angenommen":
        return "angenommen"
    if a.status == "versendet":
        return "abgelaufen" if (a.gueltig_bis is None or a.gueltig_bis < tag) else "offen"
    return "nicht_mehr_gueltig"


def _texte_werte(sitzung: Session, a: Angebot) -> dict[str, str]:
    """Platzhalter der Verwendung „angebot“ für Einleitung und Schlusstext, mit aktuellen Werten.
    Ohne (oder mit anonymisiertem) Ansprechpartner: neutrale Anrede, Personenfelder leer."""
    from app.angebot_versand import Empfaenger, angebot_werte

    firma = sitzung.get(Firma, a.firma_id)
    b = sitzung.get(Beschaeftigung, a.ansprechpartner_id) if a.ansprechpartner_id else None
    p = sitzung.get(Person, b.person_id) if b else None
    from app.angebot_dienst import annahme_link

    if b is not None and p is not None and p.anonymisiert_am is None:
        return angebot_werte(sitzung, a, Empfaenger(b, p, firma), annahme_link(a))
    leer = Person(nachname="")
    werte = angebot_werte(sitzung, a, Empfaenger(Beschaeftigung(funktion=None), leer, firma), annahme_link(a))
    werte.update({k: "" for k in person_werte(leer, Beschaeftigung(funktion=None), firma) if k.startswith("person.")})
    werte["briefanrede"] = "Sehr geehrte Damen und Herren"
    return werte


def annahme_seite(sitzung: Session, a: Angebot) -> dict[str, Any]:
    """AnnahmeSeite – NIE EK, Faktor, Marge, Artikel-Ids, interne Notizen oder Projektdaten (12.12)."""
    firma = sitzung.get(Firma, a.firma_id)
    ersteller = sitzung.get(Benutzer, a.ersteller_id)
    werte = _texte_werte(sitzung, a)
    positionen = sitzung.scalars(select(AngebotPosition).where(AngebotPosition.angebot_id == a.id).order_by(AngebotPosition.pos_nr))
    k = kalkulation_roh(sitzung, a.id)
    return {
        "firma": {"name": firma.name if firma else ""},
        "angebot": {"nummer": a.nummer, "lexware_nummer": a.lexware_nummer, "datum": a.datum, "gueltig_bis": a.gueltig_bis},
        "einleitung": platzhalter_ersetzen(a.einleitung, werte) if a.einleitung else a.einleitung,
        "schlusstext": platzhalter_ersetzen(a.schlusstext, werte) if a.schlusstext else a.schlusstext,
        "positionen": [{"pos_nr": p.pos_nr, "text": p.text, "menge": zahl(p.menge), "einheit": p.einheit,
                        "vk_einzel": zahl(p.vk_einzel), "rabatt_pct": zahl(p.rabatt_pct), "vk_gesamt": zahl(p.vk_gesamt),
                        "ist_optional": p.ist_optional} for p in positionen],
        "summe_netto": zahl(k.get("vk_netto")) or 0.0,
        "hinweis_preise": HINWEIS_PREISE,
        "kontakt": {"name": ersteller.name if ersteller else "", "email": (ersteller.email if ersteller else None)},
        "status": _seiten_status(a, heute(sitzung)),
        "angenommen_am": a.angenommen_am,
        "angenommen_name": a.angenommen_name,
    }


def seite_holen(sitzung: Session, token: str) -> dict[str, Any]:
    return annahme_seite(sitzung, _angebot_zum_token(sitzung, token))


def annehmen(sitzung: Session, token: str, name: str, bemerkung: str | None) -> dict[str, Any]:
    """POST /annahme/{token}: nur einmal, nur aus versendet, nur bis einschließlich gueltig_bis (Europe/Vienna).
    Bedingtes UPDATE (12.12); der Trigger prüft zusätzlich. Die Projektphase bleibt (Frage 32)."""
    t = uuid_oder_none(token)
    if t is None:
        raise ApiFehler(404, "nicht_gefunden", "Dieser Link ist ungültig.", None)
    kontext_setzen(sitzung, None, "kunde")   # [T-06] Änderung durch den Kunden
    angenommen = sitzung.execute(
        text("UPDATE angebot SET status = 'angenommen', angenommen_am = now(), angenommen_name = :n, annahme_bemerkung = :b "
             "WHERE annahme_token = CAST(:t AS uuid) AND status = 'versendet' AND gueltig_bis >= current_date RETURNING id"),
        {"t": t, "n": name, "b": bemerkung},
    ).scalar()
    if angenommen is None:
        sitzung.rollback()
        a = _angebot_zum_token(sitzung, token)
        if a.status == "angenommen":
            raise ApiFehler(409, "bereits_angenommen", "Dieses Angebot wurde bereits angenommen.",
                            {"angenommen_am": a.angenommen_am.isoformat() if a.angenommen_am else None})
        if a.status == "versendet":
            raise ApiFehler(409, "abgelaufen", "Dieses Angebot ist nicht mehr gültig. Bitte wenden Sie sich an uns.",
                            {"gueltig_bis": a.gueltig_bis.isoformat() if a.gueltig_bis else None})
        raise ApiFehler(409, "nicht_annehmbar", "Dieses Angebot kann nicht mehr angenommen werden. Bitte wenden Sie sich an uns.", None)
    a = sitzung.get(Angebot, angenommen)
    sitzung.refresh(a)
    sitzung.add(Verlaufseintrag(
        firma_id=a.firma_id, projekt_id=a.projekt_id,
        person_id=(sitzung.scalar(select(Beschaeftigung.person_id).where(Beschaeftigung.id == a.ansprechpartner_id))
                   if a.ansprechpartner_id else None),
        art_id=wert_id(sitzung, "verlaufsart", "notiz", "art"), zeitpunkt=a.angenommen_am,
        betreff=f"Angebot {a.nummer} digital angenommen",
        text=f"Angenommen von {name}." + (f"\nBemerkung: {bemerkung}" if bemerkung else ""),
        quelle="kunde", erfasst_von=None,
    ))
    projekt = sitzung.get(Projekt, a.projekt_id) if a.projekt_id else None
    empfaenger = [a.ersteller_id] + ([projekt.verantwortlich_id] if projekt and projekt.verantwortlich_id else [])
    for bid in dict.fromkeys(empfaenger):
        benachrichtigen(
            sitzung, bid, "angebot_angenommen", f"Angebot {a.nummer} digital angenommen",
            f"{name} hat das Angebot angenommen." + (f" Bemerkung: {bemerkung}" if bemerkung else "")
            + (" Projekt auf Auftrag setzen?" if projekt else ""),
            a.id, f"angebot_angenommen:{a.id}:{bid}",
        )
    sitzung.commit()
    sitzung.refresh(a)
    log.info("Angebot %s digital angenommen", a.nummer)
    return annahme_seite(sitzung, a)
