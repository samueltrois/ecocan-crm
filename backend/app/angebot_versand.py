"""Angebotsversand aus Vorlage [A-07] [A-08] [A-03] [R-02] [T-06] (Architektur 12.12, Vertrag „Versand, Vorlagen, Nachfass“).

* Voraussetzungen: Status entwurf/freigegeben (aus versendet nur mit erneut=true), mindestens eine Pflichtposition,
  gueltig_bis gesetzt und nicht vor heute, Marge ok (gültige Freigabe), Empfänger = Beschäftigung bei der Firma des
  Angebots mit E-Mail und nicht anonymisiert.
* Ablauf in EINER Transaktion: annahme_token (wenn leer), status versendet, Nachfass-Plan (nur beim ersten Versand),
  email_nachricht (angebot_id, textvorlage_id, tracking_token), Verlaufseintrag (Art email, Firma und Projekt),
  dann der Versand über den Mail-Adapter. Scheitert er, wird alles zurückgerollt (503).
* Mail mit Text- und HTML-Teil; das Öffnungspixel (GET /t/{token}.gif, app/routers/oeffentlich.py) steht im
  HTML-Teil, wenn angebot_oeffnung_verfolgen = true. Reply-To = E-Mail des Erstellers.
* Kein PDF aus dem CRM (Frage 27): optional hängen Dokumente des Angebots an (z. B. Kategorie angebot_pdf).
"""

import html
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.angebot_dienst import annahme_link, einstellung, flush, heute, kalkulation_roh, marge_pruefen
from app.auswahl import wert_id
from app.config import einstellungen
from app.fehler import ApiFehler
from app.integrationen.mailversand import Nachricht, absender, mail_adapter
from app.mailing_dienst import PLATZHALTER, person_werte, platzhalter_ersetzen, platzhalter_pruefen
from app.modelle import (
    Angebot,
    Benutzer,
    Beschaeftigung,
    Dokument,
    EmailNachricht,
    Firma,
    Person,
    Projekt,
    Textvorlage,
    Verlaufseintrag,
)
from app.rechte import Angemeldet

LINK_PLATZHALTER = "angebot.annahme_link"
LINK_VORSCHAU = "[Link zur Annahmeseite – wird beim ersten Versand erzeugt]"


def datum_text(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def betrag_text(wert) -> str:
    """1548 -> '1.548,00 €' (12.12)."""
    d = Decimal(wert or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    ganz, _, rest = f"{d:,.2f}".partition(".")
    return f"{ganz.replace(',', '.')},{rest} €"


@dataclass
class Empfaenger:
    beschaeftigung: Beschaeftigung
    person: Person
    firma: Firma

    @property
    def email(self) -> str:
        return (self.beschaeftigung.email or "").strip()


@dataclass
class Entwurf:
    an: str
    an_name: str
    betreff: str
    text: str
    html: str
    textvorlage_id: int | None
    empfaenger: Empfaenger
    anhaenge: list[Dokument] = field(default_factory=list)


def empfaenger_holen(sitzung: Session, a: Angebot, beschaeftigung_id: int | None) -> Empfaenger:
    """[A-07] [R-02] Empfänger = Beschäftigung bei der Firma des Angebots (sonst 422), mit E-Mail, nicht anonymisiert."""
    bid = beschaeftigung_id if beschaeftigung_id is not None else a.ansprechpartner_id
    if bid is None:
        raise ApiFehler(422, "empfaenger_fehlt", "Bitte einen Empfänger wählen (das Angebot hat keinen Ansprechpartner).",
                        {"feld": "an_beschaeftigung_id"})
    b = sitzung.get(Beschaeftigung, bid)
    if b is None or b.firma_id != a.firma_id:
        raise ApiFehler(422, "ansprechpartner_falsche_firma", "Der Empfänger gehört nicht zur Firma des Angebots.",
                        {"feld": "an_beschaeftigung_id", "beschaeftigung_id": bid})
    p = sitzung.get(Person, b.person_id)
    if p is None or p.anonymisiert_am is not None or not (b.email or "").strip():
        raise ApiFehler(422, "empfaenger_fehlt", "Der Empfänger hat keine E-Mail-Adresse.",
                        {"feld": "an_beschaeftigung_id", "beschaeftigung_id": bid})
    return Empfaenger(b, p, sitzung.get(Firma, a.firma_id))


def vorlage_holen(sitzung: Session, textvorlage_id: int | None, art: str = "email", sprache: str = "de") -> Textvorlage | None:
    """Gewählte Vorlage (404, wenn unbekannt oder inaktiv) oder die Standardvorlage der art (None, wenn keine)."""
    if textvorlage_id is not None:
        t = sitzung.get(Textvorlage, textvorlage_id)
        if t is None or not t.aktiv or t.art not in ("email", "nachfass"):
            raise ApiFehler(404, "nicht_gefunden", "Die Textvorlage wurde nicht gefunden.", {"textvorlage_id": textvorlage_id})
        return t
    return sitzung.scalars(select(Textvorlage).where(Textvorlage.art == art, Textvorlage.sprache == sprache,
                                                     Textvorlage.ist_standard.is_(True), Textvorlage.aktiv.is_(True))).first()


def angebot_werte(sitzung: Session, a: Angebot, e: Empfaenger, link: str | None) -> dict[str, str]:
    """[A-07] Werte aller Platzhalter der Verwendung „angebot“ (Datum TT.MM.JJJJ, Betrag 1.548,00 €)."""
    ersteller = sitzung.get(Benutzer, a.ersteller_id)
    projekt = sitzung.get(Projekt, a.projekt_id) if a.projekt_id else None
    k = kalkulation_roh(sitzung, a.id)
    return {
        **person_werte(e.person, e.beschaeftigung, e.firma),
        "angebot.nummer": a.nummer,
        "angebot.lexware_nummer": a.lexware_nummer or "",
        "angebot.datum": datum_text(a.datum),
        "angebot.gueltig_bis": datum_text(a.gueltig_bis),
        "angebot.summe_netto": betrag_text(k.get("vk_netto")),
        "angebot.annahme_link": link or LINK_VORSCHAU,
        "projekt.name": projekt.name if projekt else "",
        "verkaeufer.name": ersteller.name if ersteller else "",
        "verkaeufer.email": (ersteller.email or "") if ersteller else "",
    }


def html_aus_text(text: str, link: str | None, pixel_url: str | None) -> str:
    """HTML-Teil aus dem (escapeten) Text; der Annahme-Link wird klickbar, das Pixel steht am Ende."""
    teil = html.escape(text)
    if link:
        e = html.escape(link)
        teil = teil.replace(e, f'<a href="{e}">{e}</a>')
    teil = teil.replace("\n", "<br>\n")
    pixel = f'<img src="{html.escape(pixel_url)}" width="1" height="1" alt="">' if pixel_url else ""
    return f'<!DOCTYPE html>\n<html><body style="font-family: sans-serif">\n{teil}\n{pixel}</body></html>\n'


def pixel_url(tracking_token: str) -> str:
    return f"{einstellungen().oeffentliche_url.rstrip('/')}/api/v1/t/{tracking_token}.gif"


def mail_entwerfen(sitzung: Session, a: Angebot, *, textvorlage_id: int | None, betreff: str | None, inhalt: str | None,
                   an_beschaeftigung_id: int | None, link: str | None, tracking_token: str | None, art: str = "email") -> Entwurf:
    """Betreff und Text aus Vorlage bzw. Eingabe; Platzhalter streng (Verwendung angebot), Link anhängen, wenn er fehlt.
    `art`: Standardvorlage, wenn keine textvorlage_id kommt (email beim Versand, nachfass im Nachfass-Job)."""
    e = empfaenger_holen(sitzung, a, an_beschaeftigung_id)
    t = vorlage_holen(sitzung, textvorlage_id, art)
    aus_vorlage = t is not None and (betreff is None or inhalt is None)   # textvorlage_id nur, wenn Text aus der Vorlage stammt
    betreff = betreff if betreff is not None else (t.betreff if t else None)
    inhalt = inhalt if inhalt is not None else (t.inhalt if t else None)
    if not (betreff or "").strip() or not (inhalt or "").strip():
        raise ApiFehler(422, "validierung", "Bitte Betreff und Text angeben (oder eine Vorlage wählen).",
                        [{"feld": "inhalt", "fehler": "pflicht", "hinweis": f"Keine Standardvorlage art={art} vorhanden."}])
    platzhalter_pruefen(betreff, inhalt, verwendung="angebot")
    werte = angebot_werte(sitzung, a, e, link)
    b = platzhalter_ersetzen(betreff, werte).strip()
    text = platzhalter_ersetzen(inhalt, werte)
    if LINK_PLATZHALTER not in PLATZHALTER.findall(inhalt):
        text = text.rstrip() + f"\n\nIhr Angebot online ansehen und annehmen: {werte[LINK_PLATZHALTER]}\n"
    verfolgen = einstellung(sitzung, "angebot_oeffnung_verfolgen") is True
    h = html_aus_text(text, link, pixel_url(tracking_token) if (tracking_token and verfolgen) else None)
    from app.ausgabe import personenname

    return Entwurf(an=e.email, an_name=personenname((e.person.titel, e.person.vorname, e.person.nachname)), betreff=b, text=text,
                   html=h, textvorlage_id=t.id if aus_vorlage else None, empfaenger=e)


def anhaenge_holen(sitzung: Session, a: Angebot, ids: list[int]) -> list[Dokument]:
    """Nur Dokumente DIESES Angebots (sonst 422 anhang_unbekannt), Datei muss in der Ablage liegen."""
    if not ids:
        return []
    docs = {d.id: d for d in sitzung.scalars(select(Dokument).where(Dokument.id.in_(ids), Dokument.angebot_id == a.id))}
    fehlt = [i for i in dict.fromkeys(ids) if i not in docs]
    if fehlt:
        raise ApiFehler(422, "anhang_unbekannt", "Diese Dokumente gehören nicht zu diesem Angebot.", {"dokument_ids": fehlt})
    return [docs[i] for i in dict.fromkeys(ids)]


def _datei(d: Dokument) -> bytes:
    from app.routers.dokumente import ablage

    basis = ablage().resolve()
    pfad = (basis / d.speicherpfad).resolve()
    if basis not in pfad.parents or not pfad.is_file():
        raise ApiFehler(422, "anhang_unbekannt", "Die Datei des Anhangs fehlt in der Ablage.", {"dokument_ids": [d.id]})
    return pfad.read_bytes()


def vorpruefen(sitzung: Session, angemeldet: Angemeldet, a: Angebot, erneut: bool) -> None:
    """[A-03] [A-07] [A-08] Voraussetzungen des Versands (Reihenfolge wie im Vertrag)."""
    if a.status == "versendet":
        if not erneut:
            raise ApiFehler(409, "bereits_versendet", "Das Angebot wurde schon versendet. Für einen zweiten Versand erneut=true senden.",
                            {"status": a.status})
    elif a.status not in ("entwurf", "freigegeben"):
        raise ApiFehler(409, "angebot_status", "In diesem Status lässt sich das Angebot nicht versenden.", {"status": a.status})
    if int(kalkulation_roh(sitzung, a.id).get("anzahl_pflicht") or 0) == 0:
        raise ApiFehler(422, "keine_positionen", "Das Angebot hat keine Pflichtposition.", None)
    if a.gueltig_bis is None:
        raise ApiFehler(422, "validierung", "Ohne „Gültig bis“ lässt sich das Angebot nicht versenden.",
                        [{"feld": "gueltig_bis", "fehler": "pflicht", "hinweis": "Bitte ein Datum eintragen."}])
    if a.gueltig_bis < heute(sitzung):
        raise ApiFehler(409, "abgelaufen", "Das Angebot ist nicht mehr gültig. Bitte „Gültig bis“ anpassen.",
                        {"gueltig_bis": a.gueltig_bis.isoformat()})
    marge_pruefen(sitzung, angemeldet, a)


def versenden(sitzung: Session, angemeldet: Angemeldet, a: Angebot, e: Any) -> None:
    """[A-07] [A-08] POST /angebote/{id}/versenden. `e`: textvorlage_id, betreff, inhalt, an_beschaeftigung_id, anhaenge, erneut."""
    adapter = mail_adapter()   # 503 mailversand_nicht_konfiguriert vor jeder Änderung
    vorpruefen(sitzung, angemeldet, a, e.erneut)
    erster_versand = a.status != "versendet"
    # Empfänger, Platzhalter und Anhänge vor jeder Änderung prüfen
    mail_entwerfen(sitzung, a, textvorlage_id=e.textvorlage_id, betreff=e.betreff, inhalt=e.inhalt,
                   an_beschaeftigung_id=e.an_beschaeftigung_id, link=None, tracking_token=None)
    docs = anhaenge_holen(sitzung, a, e.anhaenge)
    anhaenge = [(d.dateiname, d.mime_typ, _datei(d)) for d in docs]

    if a.annahme_token is None:
        a.annahme_token = str(uuid.uuid4())
    if erster_versand:
        a.status = "versendet"
        stufen = einstellung(sitzung, "nachfass_tage") or []
        a.nachfass_stufe = 0
        a.naechstes_nachfassen_am = heute(sitzung) + timedelta(days=int(stufen[0])) if stufen else None
    flush(sitzung)   # Trigger: Mindestmarge, Statusübergang, CHECK Token/gültig bis -> Fehlercode, nie 500

    tracking = str(uuid.uuid4())
    m = mail_entwerfen(sitzung, a, textvorlage_id=e.textvorlage_id, betreff=e.betreff, inhalt=e.inhalt,
                       an_beschaeftigung_id=e.an_beschaeftigung_id, link=annahme_link(a), tracking_token=tracking)
    ersteller = sitzung.get(Benutzer, a.ersteller_id)
    domain = absender().rsplit("@", 1)[-1] or "ecocan.example"
    n = Nachricht(an=m.an, an_name=m.an_name, betreff=m.betreff, text=m.text, html=m.html, anhaenge=anhaenge,
                  message_id=f"<angebot-{a.id}-{uuid.uuid4().hex[:12]}@{domain}>",
                  antwort_an=(ersteller.email if ersteller and ersteller.email else None))
    jetzt = datetime.now(UTC)
    mail = EmailNachricht(
        internet_message_id=n.message_id, postfach_benutzer_id=angemeldet.benutzer.id, richtung="ausgehend", herkunft="crm",
        absender=absender(), empfaenger=[m.an], betreff=m.betreff, inhalt_text=m.text, gesendet_am=jetzt,
        angebot_id=a.id, textvorlage_id=m.textvorlage_id, tracking_token=tracking, oeffnungen=0,
    )
    sitzung.add(mail)
    flush(sitzung)
    sitzung.add(Verlaufseintrag(
        firma_id=a.firma_id, projekt_id=a.projekt_id, person_id=m.empfaenger.person.id,
        art_id=wert_id(sitzung, "verlaufsart", "email", "art"), zeitpunkt=jetzt,
        betreff=f"Angebot {a.nummer} versendet: {m.betreff}", quelle="manuell", email_nachricht_id=mail.id,
        erfasst_von=angemeldet.benutzer.id,
    ))
    flush(sitzung)
    try:
        adapter.senden(n)
    except Exception as fehler:  # noqa: BLE001 – jeder Fehler des Adapters: alles zurück (12.12)
        sitzung.rollback()
        raise ApiFehler(503, "mailversand_fehlgeschlagen", "Die E-Mail konnte nicht versendet werden. Es wurde nichts gespeichert.",
                        {"adapter": getattr(adapter, "name", None)}) from fehler


def vorschau(sitzung: Session, a: Angebot, textvorlage_id: int | None, an_beschaeftigung_id: int | None) -> dict[str, str]:
    """[A-07] GET /angebote/{id}/versand-vorschau: Mail wie beim Versand, ohne Pixel und ohne Änderung."""
    m = mail_entwerfen(sitzung, a, textvorlage_id=textvorlage_id, betreff=None, inhalt=None, an_beschaeftigung_id=an_beschaeftigung_id,
                       link=annahme_link(a), tracking_token=None)
    return {"an": m.an, "betreff": m.betreff, "text": m.text, "html": m.html}


# ---------------------------------------------------------------- POST /emails [A-07] (12.12)


def einzelmail_senden(sitzung: Session, angemeldet: Angemeldet, e: Any) -> EmailNachricht:
    """[A-07] Allgemeine Mail aus Vorlage an eine Beschäftigung. Platzhalter: mit angebot_id die der Verwendung
    „angebot“, sonst nur briefanrede, person.* und firma.*. Pixel nur mit angebot_id (und Einstellung an).
    Es entstehen email_nachricht und Verlaufseintrag; scheitert der Adapter, wird nichts gespeichert (503)."""
    from app.angebot_dienst import angebot_holen
    from app.ausgabe import personenname
    from app.sichtbarkeit import firma_holen

    adapter = mail_adapter()
    b = sitzung.get(Beschaeftigung, e.beschaeftigung_id)
    if b is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Empfänger wurde nicht gefunden.", {"beschaeftigung_id": e.beschaeftigung_id})
    firma = firma_holen(sitzung, angemeldet, b.firma_id)   # R-02: 404, wenn die Firma nicht sichtbar ist
    a = None
    if e.angebot_id is not None:
        a = angebot_holen(sitzung, angemeldet, e.angebot_id)
        if a.firma_id != b.firma_id:
            raise ApiFehler(422, "ansprechpartner_falsche_firma", "Der Empfänger gehört nicht zur Firma des Angebots.",
                            {"feld": "beschaeftigung_id"})
    p = sitzung.get(Person, b.person_id)
    if p is None or p.anonymisiert_am is not None or not (b.email or "").strip():
        raise ApiFehler(422, "empfaenger_fehlt", "Der Empfänger hat keine E-Mail-Adresse.", {"feld": "beschaeftigung_id"})
    t = vorlage_holen(sitzung, e.textvorlage_id) if e.textvorlage_id is not None else None
    aus_vorlage = t is not None and (e.betreff is None or e.inhalt is None)
    betreff = e.betreff if e.betreff is not None else (t.betreff if t else None)
    inhalt = e.inhalt if e.inhalt is not None else (t.inhalt if t else None)
    if not (betreff or "").strip() or not (inhalt or "").strip():
        raise ApiFehler(422, "validierung", "Bitte Betreff und Text angeben (oder eine Vorlage wählen).",
                        [{"feld": "inhalt", "fehler": "pflicht"}])
    platzhalter_pruefen(betreff, inhalt, verwendung="angebot" if a else "allgemein")
    empf = Empfaenger(b, p, firma)
    tracking = None
    if a is not None:
        link = annahme_link(a)
        if link is None and LINK_PLATZHALTER in PLATZHALTER.findall(betreff + inhalt):
            raise ApiFehler(409, "angebot_status", "Den Link zur Annahmeseite gibt es erst nach dem ersten Versand des Angebots.",
                            {"status": a.status})
        werte = angebot_werte(sitzung, a, empf, link)
        tracking = str(uuid.uuid4())
    else:
        link, werte = None, person_werte(p, b, firma)
    text = platzhalter_ersetzen(inhalt, werte)
    b_text = platzhalter_ersetzen(betreff, werte).strip()
    verfolgen = a is not None and einstellung(sitzung, "angebot_oeffnung_verfolgen") is True
    domain = absender().rsplit("@", 1)[-1] or "ecocan.example"
    n = Nachricht(an=empf.email, an_name=personenname((p.titel, p.vorname, p.nachname)), betreff=b_text, text=text,
                  html=html_aus_text(text, link, pixel_url(tracking) if (tracking and verfolgen) else None),
                  message_id=f"<mail-{uuid.uuid4().hex[:16]}@{domain}>", antwort_an=angemeldet.benutzer.email or None)
    jetzt = datetime.now(UTC)
    mail = EmailNachricht(
        internet_message_id=n.message_id, postfach_benutzer_id=angemeldet.benutzer.id, richtung="ausgehend", herkunft="crm",
        absender=absender(), empfaenger=[empf.email], betreff=b_text, inhalt_text=text, gesendet_am=jetzt,
        angebot_id=a.id if a else None, textvorlage_id=t.id if aus_vorlage else None, tracking_token=tracking, oeffnungen=0,
    )
    sitzung.add(mail)
    flush(sitzung)
    sitzung.add(Verlaufseintrag(
        firma_id=firma.id, projekt_id=a.projekt_id if a else None, person_id=p.id,
        art_id=wert_id(sitzung, "verlaufsart", "email", "art"), zeitpunkt=jetzt, betreff=b_text, quelle="manuell",
        email_nachricht_id=mail.id, erfasst_von=angemeldet.benutzer.id,
    ))
    flush(sitzung)
    try:
        adapter.senden(n)
    except Exception as fehler:  # noqa: BLE001
        sitzung.rollback()
        raise ApiFehler(503, "mailversand_fehlgeschlagen", "Die E-Mail konnte nicht versendet werden. Es wurde nichts gespeichert.",
                        {"adapter": getattr(adapter, "name", None)}) from fehler
    return mail
