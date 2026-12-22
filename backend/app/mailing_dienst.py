"""Mailings und Serien-E-Mails an Zielgruppen [K-19] [K-14] [T-06].

* Zielgruppe = gespeicherter Filter (mailing.zielgruppe) über Firmen und aktuelle Beschäftigungen.
* Empfänger = Ansprechpartner mit E-Mail-Adresse (aus beschaeftigung, nicht kopiert), je Person genau
  einmal (Hauptkontakt zuerst). Ohne Werbeeinwilligung (person.werbung_erlaubt) oder nach Widerspruch
  (person.werbung_widerspruch_am) -> `ausgeschlossen`.
* Platzhalter {{…}} in Betreff und Text; jede Mail enthält den Abmelde-Link (GET /abmelden/{token}).
* Versand je Empfänger: eine email_nachricht (herkunft crm), mailing_empfaenger.status gesendet und ein
  Verlaufseintrag (Art email) bei der Firma. Bereits gesendete Empfänger werden nie ein zweites Mal beschickt.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.ausgabe import personenname
from app.auswahl import wert_id, werte_ids
from app.config import einstellungen
from app.fehler import ApiFehler
from app.integrationen.mailversand import Nachricht, absender, mail_adapter
from app.modelle import (
    Beschaeftigung,
    Benutzer,
    EmailNachricht,
    Firma,
    FirmaTyp,
    Mailing,
    MailingEmpfaenger,
    Person,
    Verlaufseintrag,
)
from app.rechte import Angemeldet, wirksame_rechte
from app.sichtbarkeit import firma_sichtbar

PLATZHALTER = re.compile(r"\{\{\s*([a-z_.]+)\s*\}\}")
ERLAUBTE_PLATZHALTER = {
    "briefanrede": "Sehr geehrter Herr Dr. Beispiel / Sehr geehrte Frau Beispiel / Sehr geehrte Damen und Herren",
    "person.anrede": "Herr / Frau",
    "person.titel": "Dr.",
    "person.vorname": "Anna",
    "person.nachname": "Beispiel",
    "person.name": "Dr. Anna Beispiel",
    "person.funktion": "Einkaufsleiterin",
    "firma.name": "Beispiel GmbH",
    "firma.ort": "Wien",
    "abmelde_link": "Link zum Abmelden (wird sonst automatisch angehängt)",
}
# [A-07] [A-08] (12.12) Platzhalter der Verwendung "angebot" (Versand, Nachfass, Textbaustein, Einleitung/Schlusstext)
ANGEBOT_PLATZHALTER = {
    **{k: v for k, v in ERLAUBTE_PLATZHALTER.items() if k != "abmelde_link"},
    "angebot.nummer": "A-2627-001",
    "angebot.lexware_nummer": "AG3459",
    "angebot.datum": "22.12.2026",
    "angebot.gueltig_bis": "21.01.2027",
    "angebot.summe_netto": "1.548,00 €",
    "angebot.annahme_link": "Link zur Annahmeseite (wird sonst automatisch angehängt)",
    "projekt.name": "Halle Beispiel",
    "verkaeufer.name": "Vera Verkauf",
    "verkaeufer.email": "verkauf@ecocan.example",
}
# [A-07] POST /emails ohne Angebot: nur Anrede, Person und Firma
ALLGEMEIN_PLATZHALTER = {k: v for k, v in ERLAUBTE_PLATZHALTER.items() if k != "abmelde_link"}
PLATZHALTER_JE_VERWENDUNG = {
    "mailing": ERLAUBTE_PLATZHALTER,
    "angebot": ANGEBOT_PLATZHALTER,
    "allgemein": ALLGEMEIN_PLATZHALTER,
    "vorlage_email": {**ERLAUBTE_PLATZHALTER, **ANGEBOT_PLATZHALTER},   # Speichern einer E-Mail-Vorlage: Vereinigung
}


class Zielgruppe(BaseModel):
    """[K-19] Gespeicherter Filter. Leere Listen = keine Einschränkung."""

    model_config = ConfigDict(extra="forbid")
    firmentypen: list[str] = Field(default_factory=list, description="Codes der Liste firmentyp")
    status: list[str] = Field(default_factory=list, description="Codes der Liste kundenstatus")
    klassifizierung: list[str] = Field(default_factory=list, description="a, b, c")
    plz_beginnt_mit: list[str] = Field(default_factory=list, description="z. B. ['1', '80'] = Wien und Graz")
    laender: list[str] = Field(default_factory=list, description="ISO-Codes, z. B. AT, DE")
    betreuer_ids: list[int] = Field(default_factory=list)
    firma_ids: list[int] = Field(default_factory=list)
    funktion_enthaelt: str | None = Field(default=None, description="Teil der Funktion, z. B. Einkauf")
    nur_hauptkontakt: bool = False
    nur_aktive_firmen: bool = True


def zielgruppe_pruefen(sitzung: Session, z: Zielgruppe) -> None:
    werte_ids(sitzung, "firmentyp", z.firmentypen, "zielgruppe.firmentypen")
    werte_ids(sitzung, "kundenstatus", z.status, "zielgruppe.status")
    werte_ids(sitzung, "klassifizierung", z.klassifizierung, "zielgruppe.klassifizierung")


def platzhalter_pruefen(*texte: str | None, verwendung: str = "mailing") -> None:
    """[K-19] [A-07] Unbekannte Platzhalter -> 422 platzhalter_unbekannt. `verwendung` (12.12): mailing (Standard),
    angebot, allgemein, vorlage_email (Vereinigung beim Speichern einer E-Mail-Vorlage). Beim Verwenden wird streng
    je Verwendung geprüft, damit ein Platzhalter nie leer bleibt."""
    erlaubt = PLATZHALTER_JE_VERWENDUNG[verwendung]
    unbekannt = sorted({p for t in texte if t for p in PLATZHALTER.findall(t)} - set(erlaubt))
    if unbekannt:
        raise ApiFehler(
            422, "platzhalter_unbekannt", "Die Vorlage enthält unbekannte Platzhalter.",
            {"platzhalter": unbekannt, "erlaubt": sorted(erlaubt), "verwendung": verwendung},
        )


def platzhalter_ersetzen(text: str, werte: dict[str, str]) -> str:
    """[K-19] [A-07] {{name}} durch Werte ersetzen; doppelte Leerzeichen aus leeren Werten entfernen."""
    return re.sub(r"[ \t]{2,}", " ", PLATZHALTER.sub(lambda m: werte.get(m.group(1), ""), text))


def person_werte(p: Person, b: Beschaeftigung, f: Firma) -> dict[str, str]:
    """[K-19] [A-07] Werte für briefanrede, person.* und firma.*."""
    return {
        "briefanrede": briefanrede(p),
        "person.anrede": p.anrede or "",
        "person.titel": p.titel or "",
        "person.vorname": p.vorname or "",
        "person.nachname": p.nachname,
        "person.name": personenname((p.titel, p.vorname, p.nachname)),
        "person.funktion": b.funktion or "",
        "firma.name": f.name,
        "firma.ort": f.ort or "",
    }


# ---------------------------------------------------------------- Empfänger


@dataclass
class Kandidat:
    person: Person
    beschaeftigung: Beschaeftigung
    firma: Firma
    grund: str | None  # None = wird beschickt; sonst kein_einverstaendnis | widerspruch

    @property
    def email(self) -> str:
        return self.beschaeftigung.email.strip()


def ausschlussgrund(p: Person) -> str | None:
    if p.werbung_widerspruch_am is not None:
        return "widerspruch"
    if not p.werbung_erlaubt:
        return "kein_einverstaendnis"
    return None


def kandidaten(sitzung: Session, angemeldet: Angemeldet, zielgruppe: dict) -> list[Kandidat]:
    z = Zielgruppe.model_validate(zielgruppe)
    q = (
        select(Person, Beschaeftigung, Firma)
        .join(Beschaeftigung, Beschaeftigung.person_id == Person.id)
        .join(Firma, Firma.id == Beschaeftigung.firma_id)
        .where(
            Beschaeftigung.bis.is_(None),
            Beschaeftigung.email.is_not(None),
            func.btrim(Beschaeftigung.email) != "",
            Person.anonymisiert_am.is_(None),
            firma_sichtbar(angemeldet),
        )
    )
    if z.nur_aktive_firmen:
        q = q.where(Firma.aktiv.is_(True))
    if z.firmentypen:
        ids = werte_ids(sitzung, "firmentyp", z.firmentypen, "zielgruppe.firmentypen")
        q = q.where(exists(select(FirmaTyp.firma_id).where(FirmaTyp.firma_id == Firma.id, FirmaTyp.typ_id.in_(ids))))
    if z.status:
        q = q.where(Firma.status_id.in_(werte_ids(sitzung, "kundenstatus", z.status, "zielgruppe.status")))
    if z.klassifizierung:
        q = q.where(Firma.klassifizierung_id.in_(werte_ids(sitzung, "klassifizierung", z.klassifizierung, "zielgruppe.klassifizierung")))
    if z.plz_beginnt_mit:
        q = q.where(or_(*[Firma.plz.startswith(p.strip()) for p in z.plz_beginnt_mit if p.strip()]))
    if z.laender:
        q = q.where(Firma.land.in_([x.upper() for x in z.laender]))
    if z.betreuer_ids:
        q = q.where(Firma.betreuer_id.in_(z.betreuer_ids))
    if z.firma_ids:
        q = q.where(Firma.id.in_(z.firma_ids))
    if z.funktion_enthaelt and z.funktion_enthaelt.strip():
        q = q.where(Beschaeftigung.funktion.ilike(f"%{z.funktion_enthaelt.strip()}%"))
    if z.nur_hauptkontakt:
        q = q.where(Beschaeftigung.ist_hauptkontakt.is_(True))
    q = q.order_by(Person.id, Beschaeftigung.ist_hauptkontakt.desc(), Beschaeftigung.id)
    aus: dict[int, Kandidat] = {}
    for p, b, f in sitzung.execute(q).all():
        if p.id not in aus:  # je Person genau einmal (UNIQUE mailing_id, person_id)
            aus[p.id] = Kandidat(p, b, f, ausschlussgrund(p))
    return sorted(aus.values(), key=lambda k: (k.firma.name.lower(), k.person.nachname.lower(), k.person.id))


# ---------------------------------------------------------------- Platzhalter


def abmelde_link(p: Person) -> str:
    return f"{einstellungen().oeffentliche_url.rstrip('/')}/api/v1/abmelden/{p.abmelde_token}"


def briefanrede(p: Person) -> str:
    name = " ".join(x for x in (p.titel, p.nachname) if x)
    if (p.anrede or "").lower().startswith("herr"):
        return f"Sehr geehrter Herr {name}"
    if (p.anrede or "").lower().startswith("frau"):
        return f"Sehr geehrte Frau {name}"
    return "Sehr geehrte Damen und Herren"


def ersetzen(text: str, k: Kandidat) -> str:
    werte = {**person_werte(k.person, k.beschaeftigung, k.firma), "abmelde_link": abmelde_link(k.person)}
    return platzhalter_ersetzen(text, werte)


def nachricht_bauen(m: Mailing, k: Kandidat) -> tuple[str, str]:
    betreff = ersetzen(m.betreff, k).strip()
    text = ersetzen(m.inhalt, k)
    if "abmelde_link" not in {x for x in PLATZHALTER.findall(m.inhalt)}:
        text = text.rstrip() + f"\n\n--\nSie möchten keine Informationen mehr von uns erhalten? Hier abmelden: {abmelde_link(k.person)}\n"
    return betreff, text


# ---------------------------------------------------------------- Versand


def angemeldet_fuer(sitzung: Session, benutzer_id: int) -> Angemeldet:
    """Rechte der Person, die das Mailing angelegt hat (für den Versand durch den Worker)."""
    b = sitzung.get(Benutzer, benutzer_id)
    return Angemeldet(benutzer=b, rechte=set(wirksame_rechte(sitzung, b.id)), kanal="job")


def zaehler(sitzung: Session, mailing_id: int) -> dict[str, int]:
    z = {"offen": 0, "gesendet": 0, "fehler": 0, "ausgeschlossen": 0}
    for status, n in sitzung.execute(
        select(MailingEmpfaenger.status, func.count()).where(MailingEmpfaenger.mailing_id == mailing_id).group_by(MailingEmpfaenger.status)
    ):
        z[status] = n
    return z


def versenden(sitzung: Session, m: Mailing, angemeldet: Angemeldet) -> dict[str, int]:
    """Empfänger festschreiben und an alle offenen senden. Jeder Empfänger wird einzeln gespeichert
    (commit), damit nach einem Abbruch niemand doppelt beschickt wird."""
    adapter = mail_adapter()  # 503, falls nicht konfiguriert – vor jeder Änderung
    if m.status not in ("entwurf", "geplant"):
        raise ApiFehler(409, "mailing_nicht_offen", "Dieses Mailing wurde bereits versendet oder abgebrochen.", {"status": m.status})
    vorhanden = {e.person_id: e for e in sitzung.scalars(select(MailingEmpfaenger).where(MailingEmpfaenger.mailing_id == m.id))}
    liste = kandidaten(sitzung, angemeldet, m.zielgruppe)
    for k in liste:
        e = vorhanden.get(k.person.id)
        if e is None:
            e = MailingEmpfaenger(mailing_id=m.id, person_id=k.person.id, beschaeftigung_id=k.beschaeftigung.id,
                                  status="ausgeschlossen" if k.grund else "offen")
            sitzung.add(e)
            vorhanden[k.person.id] = e
        elif e.status in ("offen", "fehler", "ausgeschlossen"):
            e.beschaeftigung_id = k.beschaeftigung.id
            e.status = "ausgeschlossen" if k.grund else "offen"
    sitzung.commit()
    art_email = wert_id(sitzung, "verlaufsart", "email", "art")
    domain = absender().rsplit("@", 1)[-1] or "ecocan.example"
    for k in liste:
        # Gleichzeitiger Versand (Doppelklick, Worker): Die Sperre auf dem Mailing endet mit dem commit oben.
        # Deshalb wird jeder Empfänger bis zum commit nach dem Senden gesperrt und frisch gelesen; ein zweiter
        # Lauf wartet hier und sieht danach "gesendet" -> niemand bekommt die Mail doppelt.
        e = sitzung.scalars(
            select(MailingEmpfaenger)
            .where(MailingEmpfaenger.id == vorhanden[k.person.id].id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one()
        if e.status != "offen":
            sitzung.commit()
            continue
        betreff, text = nachricht_bauen(m, k)
        n = Nachricht(
            an=k.email, an_name=personenname((k.person.titel, k.person.vorname, k.person.nachname)), betreff=betreff, text=text,
            message_id=f"<mailing-{m.id}-{k.person.id}-{uuid.uuid4().hex[:12]}@{domain}>",
            kopfzeilen={"List-Unsubscribe": f"<{abmelde_link(k.person)}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
        )
        try:
            adapter.senden(n)
        except Exception:  # noqa: BLE001 – ein Fehler je Empfänger hält den Versand nicht auf
            e.status = "fehler"
            sitzung.commit()
            continue
        mail = EmailNachricht(
            internet_message_id=n.message_id, postfach_benutzer_id=m.erstellt_von, richtung="ausgehend", herkunft="crm",
            absender=absender(), empfaenger=[k.email], betreff=betreff, inhalt_text=text, gesendet_am=datetime.now(UTC),
            textvorlage_id=m.textvorlage_id, oeffnungen=0,
        )
        sitzung.add(mail)
        sitzung.flush()
        e.status, e.email_nachricht_id = "gesendet", mail.id
        sitzung.add(
            Verlaufseintrag(
                firma_id=k.firma.id, person_id=k.person.id, art_id=art_email, zeitpunkt=mail.gesendet_am,
                betreff=f"Mailing: {m.name}", quelle="manuell", email_nachricht_id=mail.id, erfasst_von=m.erstellt_von,
            )
        )
        sitzung.commit()
    sitzung.refresh(m)
    if m.status in ("entwurf", "geplant"):
        m.status = "versendet"
        m.versendet_am = datetime.now(UTC)
    sitzung.commit()
    return zaehler(sitzung, m.id)


def faellige_versenden(sitzung: Session) -> int:
    """Worker [K-19]: geplante Mailings, deren Zeitpunkt erreicht ist."""
    n = 0
    for m in sitzung.scalars(
        select(Mailing).where(and_(Mailing.status == "geplant", Mailing.geplant_fuer <= func.now())).order_by(Mailing.geplant_fuer, Mailing.id)
    ).all():
        versenden(sitzung, m, angemeldet_fuer(sitzung, m.erstellt_von))
        n += 1
    return n
