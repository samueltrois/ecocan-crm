"""E-Mails aus Outlook den Firmen zuordnen und im Verlauf ablegen [K-14] [K-07] [T-06].

* Jede Mail genau einmal (email_nachricht.internet_message_id ist eindeutig). Betrifft sie mehrere Firmen,
  gibt es je Firma einen Verlaufseintrag (Art email, Quelle outlook), die auf dieselbe Mail verweisen.
* Gegenseite: bei empfangenen Mails der Absender, bei gesendeten die Empfänger. Zuordnung über
  app/email_zuordnung.py (Ansprechpartner, Firmenadresse, eindeutige Domain).
* Mails ohne passende Firma werden nicht gespeichert (Datenschutz).
* Schalter EMAIL_ABLAGE (offene Frage K-14):
  - `nur_crm` (Standard): nur Mails, die zu einer aus dem CRM gesendeten Mail gehören (Antwort darauf:
    In-Reply-To/References verweist auf eine email_nachricht mit herkunft crm, oder die Mail selbst wurde
    aus dem CRM gesendet).
  - `alle`: alle gesendeten und empfangenen Mails mit bekannten Firmen/Ansprechpartnern.
"""

import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auswahl import wert_id
from app.config import einstellungen
from app.email_zuordnung import adresse_normalisieren, zuordnen
from app.integrationen.m365 import Mail, m365_adapter
from app.modelle import BenutzerVerbindung, EmailNachricht, Verlaufseintrag

log = logging.getLogger("ecocan.email")
DIENST = "microsoft365"


def ablage_modus() -> str:
    wert = (einstellungen().email_ablage or "nur_crm").strip().lower()
    return "alle" if wert == "alle" else "nur_crm"


@dataclass
class Ergebnis:
    neu: int = 0
    doppelt: int = 0
    nicht_zugeordnet: int = 0
    nicht_aus_crm: int = 0
    verlauf_ids: list[int] = field(default_factory=list)

    def als_dict(self) -> dict:
        return {"neu": self.neu, "doppelt": self.doppelt, "nicht_zugeordnet": self.nicht_zugeordnet,
                "nicht_aus_crm": self.nicht_aus_crm, "verlaufseintraege": len(self.verlauf_ids)}


def _gehoert_zu_crm(sitzung: Session, m: Mail) -> bool:
    ids = [i for i in [m.in_reply_to, *m.references] if i]
    if not ids:
        return False
    return sitzung.scalar(
        select(EmailNachricht.id).where(EmailNachricht.internet_message_id.in_(ids), EmailNachricht.herkunft == "crm").limit(1)
    ) is not None


def ablegen(sitzung: Session, m: Mail, benutzer_id: int | None, e: Ergebnis) -> None:
    """Eine Mail zuordnen und ablegen (ohne commit)."""
    if sitzung.scalar(select(EmailNachricht.id).where(EmailNachricht.internet_message_id == m.internet_message_id)) is not None:
        e.doppelt += 1
        return
    gegenseite = [m.absender] if m.richtung == "eingehend" else list(m.empfaenger)
    firmen: dict[int, int | None] = {}
    for adresse in gegenseite:
        for z in zuordnen(sitzung, adresse):
            if z.firma_id not in firmen or (firmen[z.firma_id] is None and z.person_id):
                firmen[z.firma_id] = z.person_id
    if not firmen:
        e.nicht_zugeordnet += 1
        return
    if ablage_modus() == "nur_crm" and not _gehoert_zu_crm(sitzung, m):
        e.nicht_aus_crm += 1
        return
    mail = EmailNachricht(
        internet_message_id=m.internet_message_id, graph_id=m.graph_id, postfach_benutzer_id=benutzer_id,
        richtung=m.richtung, herkunft="outlook_sync", absender=adresse_normalisieren(m.absender) or m.absender,
        empfaenger=[adresse_normalisieren(x) or x for x in m.empfaenger], betreff=m.betreff, inhalt_text=m.text,
        gesendet_am=m.gesendet_am, oeffnungen=0,
    )
    sitzung.add(mail)
    sitzung.flush()
    art = wert_id(sitzung, "verlaufsart", "email", "art")
    for firma_id, person_id in sorted(firmen.items()):
        v = Verlaufseintrag(
            firma_id=firma_id, person_id=person_id, art_id=art, zeitpunkt=m.gesendet_am,
            betreff=m.betreff or "(ohne Betreff)", quelle="outlook", email_nachricht_id=mail.id, erfasst_von=benutzer_id,
        )
        sitzung.add(v)
        sitzung.flush()
        e.verlauf_ids.append(v.id)
    e.neu += 1


def abgleichen(sitzung: Session, verbindung: BenutzerVerbindung) -> Ergebnis:
    """[K-14] Neue Mails eines Postfachs seit dem letzten Delta-Stand holen und ablegen."""
    mails, delta = m365_adapter().mails_abgleichen(verbindung.konto, verbindung.delta_mail)
    e = Ergebnis()
    for m in mails:
        ablegen(sitzung, m, verbindung.benutzer_id, e)
    verbindung.delta_mail = delta
    sitzung.commit()
    log.info("Outlook-Abgleich %s: %s", verbindung.konto, e.als_dict())
    return e


def alle_abgleichen(sitzung: Session) -> list[dict]:
    """Worker: alle verbundenen Postfächer. Ein Fehler in einem Postfach hält die anderen nicht auf."""
    aus = []
    for v in sitzung.scalars(select(BenutzerVerbindung).where(BenutzerVerbindung.dienst == DIENST)).all():
        try:
            aus.append({"benutzer_id": v.benutzer_id, **abgleichen(sitzung, v).als_dict()})
        except Exception:  # noqa: BLE001
            sitzung.rollback()
            log.exception("Outlook-Abgleich fehlgeschlagen für Benutzer %s", v.benutzer_id)
    return aus
