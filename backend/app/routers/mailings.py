"""Mailings und Serien-E-Mails an Zielgruppen, Abmeldung [K-19] [R-01] [T-06].

Alle Mailing-Endpunkte verlangen das Recht mailing.versenden (Rollenvorlagen Geschäftsführung und
Innendienst). GET/POST /abmelden/{token} funktioniert ohne Login (Link in jeder Mail).
"""

import uuid
from datetime import UTC, datetime
from string import Template
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz, personenname
from app.db import db_sitzung, kontext_setzen
from app.fehler import ApiFehler
from app.mailing_dienst import (
    ERLAUBTE_PLATZHALTER,
    Zielgruppe,
    kandidaten,
    nachricht_bauen,
    platzhalter_pruefen,
    versenden,
    zaehler,
    zielgruppe_pruefen,
)
from app.modelle import Beschaeftigung, Firma, Mailing, MailingEmpfaenger, Person, Textvorlage
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.schemas_personen import FirmaKurz, PersonKurz

router = APIRouter(tags=["Mailings"])
versenden_recht = recht_erforderlich("mailing.versenden")
FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "Recht mailing.versenden fehlt"},
}


# ---------------------------------------------------------------- Schemas


class MailingNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    textvorlage_id: int | None = Field(default=None, description="Betreff/Text aus der Vorlage, wenn nicht angegeben")
    betreff: str | None = None
    inhalt: str | None = Field(default=None, description="Text mit Platzhaltern {{briefanrede}}, {{firma.name}} …")
    zielgruppe: Zielgruppe
    geplant_fuer: datetime | None = Field(default=None, description="gesetzt = Status geplant, der Worker versendet")


class MailingAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1)
    betreff: str | None = Field(default=None, min_length=1)
    inhalt: str | None = Field(default=None, min_length=1)
    zielgruppe: Zielgruppe | None = None
    geplant_fuer: datetime | None = None


class MailingAusgabe(BaseModel):
    id: int
    name: str
    textvorlage_id: int | None
    betreff: str
    inhalt: str
    zielgruppe: dict
    status: str
    geplant_fuer: datetime | None
    versendet_am: datetime | None
    erstellt_von: BenutzerKurz | None
    erstellt_am: datetime
    geaendert_am: datetime
    zaehler: dict[str, int] = Field(description="Empfänger je Status (nach dem Versand): offen, gesendet, fehler, ausgeschlossen")


class EmpfaengerZeile(BaseModel):
    person: PersonKurz
    firma: FirmaKurz
    email: str
    status: Literal["offen", "gesendet", "fehler", "ausgeschlossen"]
    grund: str | None = Field(description="bei ausgeschlossen: kein_einverstaendnis | widerspruch")


class Beispiel(BaseModel):
    an: str
    betreff: str
    text: str


class Vorschau(BaseModel):
    gesamt: int
    anzahl_empfaenger: int
    anzahl_ausgeschlossen: int
    empfaenger: list[EmpfaengerZeile]
    beispiel: Beispiel | None


class TextvorlageNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    art: Literal["email", "textbaustein", "nachfass"] = "email"
    name: str = Field(min_length=1)
    betreff: str | None = None
    inhalt: str = Field(min_length=1)
    sprache: Literal["de", "it"] = "de"


class TextvorlageAusgabe(BaseModel):
    id: int
    art: str
    name: str
    betreff: str | None
    inhalt: str
    sprache: str
    aktiv: bool


# ---------------------------------------------------------------- Hilfen


def _aus(sitzung: Session, m: Mailing) -> MailingAusgabe:
    return MailingAusgabe(
        id=m.id, name=m.name, textvorlage_id=m.textvorlage_id, betreff=m.betreff, inhalt=m.inhalt, zielgruppe=m.zielgruppe,
        status=m.status, geplant_fuer=m.geplant_fuer, versendet_am=m.versendet_am, erstellt_von=benutzer_kurz(sitzung, m.erstellt_von),
        erstellt_am=m.erstellt_am, geaendert_am=m.geaendert_am, zaehler=zaehler(sitzung, m.id),
    )


def _vorlage_aus(t: Textvorlage) -> TextvorlageAusgabe:
    return TextvorlageAusgabe(id=t.id, art=t.art, name=t.name, betreff=t.betreff, inhalt=t.inhalt, sprache=t.sprache, aktiv=t.aktiv)


def _holen(sitzung: Session, mailing_id: int, sperren: bool = False) -> Mailing:
    q = select(Mailing).where(Mailing.id == mailing_id)
    if sperren:
        q = q.with_for_update()
    m = sitzung.scalars(q).first()
    if m is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Mailing wurde nicht gefunden.", {"mailing_id": mailing_id})
    return m


def _bearbeitbar(m: Mailing) -> None:
    if m.status not in ("entwurf", "geplant"):
        raise ApiFehler(409, "mailing_nicht_offen", "Dieses Mailing wurde bereits versendet oder abgebrochen.", {"status": m.status})


# ---------------------------------------------------------------- Textvorlagen


@router.get("/textvorlagen", response_model=list[TextvorlageAusgabe], summary="Textvorlagen", responses=FEHLER)
def get_textvorlagen(art: str | None = None, _: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Vorlagen für Mailings (Platzhalter siehe /mailings/platzhalter)."""
    q = select(Textvorlage).where(Textvorlage.aktiv.is_(True)).order_by(Textvorlage.art, Textvorlage.name)
    if art:
        q = q.where(Textvorlage.art == art)
    return [_vorlage_aus(t) for t in sitzung.scalars(q)]


@router.post("/textvorlagen", response_model=TextvorlageAusgabe, status_code=status.HTTP_201_CREATED, summary="Textvorlage anlegen",
             responses={**FEHLER, 409: {"model": Fehler}, 422: {"model": Fehler, "description": "platzhalter_unbekannt"}})
def post_textvorlage(eingabe: TextvorlageNeu, _: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Name je Art und Sprache eindeutig."""
    platzhalter_pruefen(eingabe.betreff, eingabe.inhalt)
    t = Textvorlage(**eingabe.model_dump(), aktiv=True)
    sitzung.add(t)
    sitzung.commit()
    return _vorlage_aus(t)


# ---------------------------------------------------------------- Mailings


@router.get("/mailings/platzhalter", response_model=dict[str, str], summary="Erlaubte Platzhalter", responses=FEHLER)
def get_platzhalter(_: Angemeldet = Depends(versenden_recht)):
    """[K-19] Platzhalter für Betreff und Text, jeweils als `{{name}}`."""
    return ERLAUBTE_PLATZHALTER


@router.get("/mailings", response_model=Seite[MailingAusgabe], summary="Mailings", responses=FEHLER)
def get_mailings(
    status_: Literal["entwurf", "geplant", "versendet", "abgebrochen"] | None = Query(default=None, alias="status"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    _: Angemeldet = Depends(versenden_recht),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-19] Neueste zuerst."""
    q = select(Mailing)
    if status_:
        q = q.where(Mailing.status == status_)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(Mailing.erstellt_am.desc(), Mailing.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite))
    return Seite[MailingAusgabe](eintraege=[_aus(sitzung, m) for m in zeilen], gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.post("/mailings", response_model=MailingAusgabe, status_code=status.HTTP_201_CREATED, summary="Mailing anlegen",
             responses={**FEHLER, 422: {"model": Fehler, "description": "platzhalter_unbekannt, auswahlwert_unbekannt, vorlage_unbekannt, inhalt_fehlt"}})
def post_mailing(eingabe: MailingNeu, angemeldet: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Mailing mit gespeichertem Zielgruppenfilter. Betreff/Text aus der Vorlage, wenn nicht angegeben."""
    betreff, inhalt = eingabe.betreff, eingabe.inhalt
    if eingabe.textvorlage_id is not None:
        t = sitzung.get(Textvorlage, eingabe.textvorlage_id)
        if t is None:
            raise ApiFehler(422, "vorlage_unbekannt", "Diese Textvorlage gibt es nicht.", {"feld": "textvorlage_id"})
        betreff, inhalt = betreff or t.betreff, inhalt or t.inhalt
    if not (betreff or "").strip() or not (inhalt or "").strip():
        raise ApiFehler(422, "inhalt_fehlt", "Bitte Betreff und Text angeben (oder eine Vorlage wählen).", {"feld": "inhalt"})
    platzhalter_pruefen(betreff, inhalt)
    zielgruppe_pruefen(sitzung, eingabe.zielgruppe)
    m = Mailing(
        name=eingabe.name.strip(), textvorlage_id=eingabe.textvorlage_id, betreff=betreff.strip(), inhalt=inhalt,
        zielgruppe=eingabe.zielgruppe.model_dump(), status="geplant" if eingabe.geplant_fuer else "entwurf",
        geplant_fuer=eingabe.geplant_fuer, erstellt_von=angemeldet.benutzer.id,
    )
    sitzung.add(m)
    sitzung.commit()
    sitzung.refresh(m)
    return _aus(sitzung, m)


@router.get("/mailings/{mailing_id}", response_model=MailingAusgabe, summary="Ein Mailing", responses={**FEHLER, 404: {"model": Fehler}})
def get_mailing(mailing_id: int, _: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19]"""
    return _aus(sitzung, _holen(sitzung, mailing_id))


@router.patch("/mailings/{mailing_id}", response_model=MailingAusgabe, summary="Mailing ändern",
              responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "mailing_nicht_offen"}, 422: {"model": Fehler}})
def patch_mailing(mailing_id: int, eingabe: MailingAenderung, _: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Nur vor dem Versand. `geplant_fuer` setzen = geplant, auf null = Entwurf."""
    m = _holen(sitzung, mailing_id, sperren=True)
    _bearbeitbar(m)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("name", "betreff", "inhalt", "zielgruppe"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    platzhalter_pruefen(daten.get("betreff"), daten.get("inhalt"))
    if "zielgruppe" in daten:
        zielgruppe_pruefen(sitzung, eingabe.zielgruppe)
        m.zielgruppe = eingabe.zielgruppe.model_dump()
    for feld in ("name", "betreff"):
        if feld in daten:
            setattr(m, feld, daten[feld].strip())
    if "inhalt" in daten:
        m.inhalt = daten["inhalt"]
    if "geplant_fuer" in daten:
        m.geplant_fuer = daten["geplant_fuer"]
        m.status = "geplant" if daten["geplant_fuer"] else "entwurf"
    sitzung.commit()
    sitzung.refresh(m)
    return _aus(sitzung, m)


@router.post("/mailings/{mailing_id}/abbrechen", response_model=MailingAusgabe, summary="Mailing abbrechen",
             responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler}})
def post_abbrechen(mailing_id: int, _: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Entwurf oder geplantes Mailing wird nicht versendet (bleibt zur Nachvollziehbarkeit erhalten)."""
    m = _holen(sitzung, mailing_id, sperren=True)
    _bearbeitbar(m)
    m.status = "abgebrochen"
    sitzung.commit()
    sitzung.refresh(m)
    return _aus(sitzung, m)


@router.get("/mailings/{mailing_id}/empfaenger-vorschau", response_model=Vorschau, summary="Empfänger-Vorschau",
            responses={**FEHLER, 404: {"model": Fehler}})
def get_vorschau(mailing_id: int, angemeldet: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Wer das Mailing bekäme. Ohne Werbeeinwilligung oder nach Widerspruch: `ausgeschlossen` mit Grund.
    Nach dem Versand: die tatsächlichen Empfänger mit Status. `beispiel` = fertige Mail an den ersten Empfänger."""
    m = _holen(sitzung, mailing_id)
    zeilen: list[EmpfaengerZeile] = []
    beispiel = None
    if m.status in ("entwurf", "geplant"):
        for k in kandidaten(sitzung, angemeldet, m.zielgruppe):
            zeilen.append(EmpfaengerZeile(
                person=PersonKurz(id=k.person.id, name=personenname((k.person.titel, k.person.vorname, k.person.nachname))),
                firma=FirmaKurz(id=k.firma.id, name=k.firma.name), email=k.email,
                status="ausgeschlossen" if k.grund else "offen", grund=k.grund,
            ))
            if beispiel is None and not k.grund:
                b, t = nachricht_bauen(m, k)
                beispiel = Beispiel(an=k.email, betreff=b, text=t)
    else:
        q = (
            select(MailingEmpfaenger, Person, Beschaeftigung, Firma)
            .join(Person, Person.id == MailingEmpfaenger.person_id)
            .join(Beschaeftigung, Beschaeftigung.id == MailingEmpfaenger.beschaeftigung_id)
            .join(Firma, Firma.id == Beschaeftigung.firma_id)
            .where(MailingEmpfaenger.mailing_id == m.id)
            .order_by(Firma.name, Person.nachname, Person.id)
        )
        for e, p, b, f in sitzung.execute(q).all():
            zeilen.append(EmpfaengerZeile(
                person=PersonKurz(id=p.id, name=personenname((p.titel, p.vorname, p.nachname))), firma=FirmaKurz(id=f.id, name=f.name),
                email=(b.email or "").strip(), status=e.status, grund=None,
            ))
    aus = sum(1 for z in zeilen if z.status == "ausgeschlossen")
    return Vorschau(gesamt=len(zeilen), anzahl_empfaenger=len(zeilen) - aus, anzahl_ausgeschlossen=aus, empfaenger=zeilen, beispiel=beispiel)


@router.post("/mailings/{mailing_id}/senden", response_model=MailingAusgabe, summary="Mailing jetzt senden",
             responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "mailing_nicht_offen"},
                        503: {"model": Fehler, "description": "mailversand_nicht_konfiguriert"}})
def post_senden(mailing_id: int, angemeldet: Angemeldet = Depends(versenden_recht), sitzung: Session = Depends(db_sitzung)):
    """[K-19] Versand über den Mail-Adapter (MAIL_ADAPTER). Je Empfänger eine E-Mail (herkunft crm), Status in
    mailing_empfaenger und ein Verlaufseintrag (Art email) bei der Firma. Ausgeschlossene bekommen nichts."""
    m = _holen(sitzung, mailing_id, sperren=True)
    versenden(sitzung, m, angemeldet)
    sitzung.refresh(m)
    return _aus(sitzung, m)


# ---------------------------------------------------------------- Abmeldung (ohne Login)

_SEITE = Template(
    '<!doctype html><html lang="de"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1"><title>$titel</title></head>'
    '<body style="font-family: sans-serif; max-width: 36rem; margin: 3rem auto; padding: 0 1rem">'
    "<h1>$titel</h1><p>$text</p></body></html>"
)


def _abmelden(token: str, sitzung: Session) -> HTMLResponse:
    try:
        uuid.UUID(token)
    except ValueError:
        p = None
    else:
        p = sitzung.scalars(select(Person).where(Person.abmelde_token == token)).first()
    if p is None or p.anonymisiert_am is not None:
        seite = _SEITE.substitute(titel="Link ungültig", text="Dieser Abmelde-Link ist ungültig oder abgelaufen.")
        return HTMLResponse(seite, status_code=404)
    kontext_setzen(sitzung, None, "abmeldung")  # [T-06] Änderung durch die Person selbst
    if p.werbung_widerspruch_am is None or p.werbung_erlaubt:
        p.werbung_widerspruch_am = p.werbung_widerspruch_am or datetime.now(UTC)
        p.werbung_erlaubt = False
        sitzung.commit()
    return HTMLResponse(_SEITE.substitute(
        titel="Abmeldung bestätigt", text="Sie erhalten von uns keine Mailings mehr. Ihre Abmeldung wurde gespeichert."
    ))


@router.get("/abmelden/{token}", response_class=HTMLResponse, summary="Von Mailings abmelden (ohne Login)",
            responses={404: {"description": "Link ungültig"}})
def get_abmelden(token: str, sitzung: Session = Depends(db_sitzung)):
    """[K-19] Setzt den Widerspruch (person.werbung_widerspruch_am, werbung_erlaubt = false). Mehrfach aufrufbar."""
    return _abmelden(token, sitzung)


@router.post("/abmelden/{token}", response_class=HTMLResponse, summary="Abmelden per Ein-Klick (List-Unsubscribe-Post)",
             responses={404: {"description": "Link ungültig"}})
def post_abmelden(token: str, sitzung: Session = Depends(db_sitzung)):
    """[K-19] Wie GET, für E-Mail-Programme mit Ein-Klick-Abmeldung (RFC 8058)."""
    return _abmelden(token, sitzung)
