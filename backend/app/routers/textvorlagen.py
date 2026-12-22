"""Textvorlagen und Textbausteine [A-07] [A-08] [K-19] [R-01] [T-06] (Architektur 12.1, 12.12).

* Lesen: angebot.bearbeiten ODER mailing.versenden ODER textvorlagen.verwalten.
* Anlegen und Ändern: textvorlagen.verwalten (neu ab 0005; vorher mailing.versenden).
* Platzhalter beim Speichern je art: email = Mailing- und Angebots-Platzhalter, nachfass/textbaustein = nur Angebot.
* ist_standard: höchstens eine je art und sprache; das Setzen nimmt den bisherigen Standard zurück (eine Transaktion).
"""

from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.mailing_dienst import PLATZHALTER_JE_VERWENDUNG, platzhalter_pruefen
from app.modelle import Textvorlage
from app.rechte import (
    RECHT_ANGEBOT_BEARBEITEN,
    RECHT_TEXTVORLAGEN_VERWALTEN,
    Angemeldet,
    recht_erforderlich,
)
from app.schemas import Fehler

router = APIRouter(tags=["Textvorlagen"])
verwalten = recht_erforderlich(RECHT_TEXTVORLAGEN_VERWALTEN)
LESE_RECHTE = (RECHT_ANGEBOT_BEARBEITEN, "mailing.versenden", RECHT_TEXTVORLAGEN_VERWALTEN)
FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "Recht fehlt (lesen: angebot.bearbeiten, mailing.versenden oder textvorlagen.verwalten; "
                                         "schreiben: textvorlagen.verwalten)"},
}

# Verwendung beim Speichern je art (12.12)
SPEICHER_VERWENDUNG = {"email": "vorlage_email", "nachfass": "angebot", "textbaustein": "angebot"}


def lesen(angemeldet: Angemeldet = Depends(angemeldeter_benutzer)) -> Angemeldet:
    """[A-07] [R-01] Vorlagen lesen darf, wer Angebote bearbeitet, Mailings versendet oder Vorlagen verwaltet."""
    if not any(angemeldet.hat(r) for r in LESE_RECHTE):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": " oder ".join(LESE_RECHTE)})
    return angemeldet


class TextvorlageNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    art: Literal["email", "textbaustein", "nachfass"] = "email"
    name: str = Field(min_length=1)
    betreff: str | None = None
    inhalt: str = Field(min_length=1)
    sprache: Literal["de", "it"] = "de"
    aktiv: bool = True
    ist_standard: bool = False


class TextvorlageAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1)
    betreff: str | None = None
    inhalt: str | None = Field(default=None, min_length=1)
    sprache: Literal["de", "it"] | None = None
    aktiv: bool | None = None
    ist_standard: bool | None = None


class TextvorlageAusgabe(BaseModel):
    id: int
    art: str
    name: str
    betreff: str | None
    inhalt: str
    sprache: str
    aktiv: bool
    ist_standard: bool


def _aus(t: Textvorlage) -> TextvorlageAusgabe:
    return TextvorlageAusgabe(id=t.id, art=t.art, name=t.name, betreff=t.betreff, inhalt=t.inhalt, sprache=t.sprache,
                              aktiv=t.aktiv, ist_standard=bool(t.ist_standard))


def _standard_zuruecknehmen(sitzung: Session, art: str, sprache: str, ausser_id: int | None) -> None:
    """Teilindex textvorlage_standard_uk: zuerst den bisherigen Standard zurücknehmen und flushen."""
    q = update(Textvorlage).where(Textvorlage.art == art, Textvorlage.sprache == sprache, Textvorlage.ist_standard.is_(True))
    if ausser_id is not None:
        q = q.where(Textvorlage.id != ausser_id)
    sitzung.execute(q.values(ist_standard=False).execution_options(synchronize_session=False))
    sitzung.flush()


def _speichern(sitzung: Session) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        constraint = getattr(getattr(getattr(e, "orig", None), "diag", None), "constraint_name", None)
        if constraint == "textvorlage_art_name_sprache_key":
            raise ApiFehler(409, "name_doppelt", "Eine Vorlage dieser Art mit diesem Namen gibt es schon.", {"feld": "name"}) from e
        if constraint == "textvorlage_standard_uk":
            raise ApiFehler(409, "konflikt", "Gleichzeitig wurde ein anderer Standard gesetzt. Bitte erneut versuchen.", None) from e
        raise


@router.get("/textvorlagen", response_model=list[TextvorlageAusgabe], summary="Textvorlagen", responses=FEHLER)
def get_textvorlagen(art: Literal["email", "textbaustein", "nachfass"] | None = None, aktiv: bool | None = True,
                     _: Angemeldet = Depends(lesen), sitzung: Session = Depends(db_sitzung)):
    """[A-07] [K-19] Vorlagen je art. `aktiv` Standard true (nur aktive); `aktiv=false` nur inaktive.
    Standardvorlagen stehen je art zuerst."""
    q = select(Textvorlage).order_by(Textvorlage.art, Textvorlage.ist_standard.desc(), Textvorlage.name)
    if art:
        q = q.where(Textvorlage.art == art)
    if aktiv is not None:
        q = q.where(Textvorlage.aktiv.is_(aktiv))
    return [_aus(t) for t in sitzung.scalars(q)]


@router.get("/textvorlagen/platzhalter", response_model=dict[str, str], summary="Platzhalter je Verwendung", responses=FEHLER)
def get_platzhalter(verwendung: Literal["angebot", "mailing"] = "angebot", _: Angemeldet = Depends(lesen)):
    """[A-07] [K-19] Erlaubte Platzhalter (`{{name}}`) mit Beispielwert."""
    return PLATZHALTER_JE_VERWENDUNG[verwendung]


@router.post("/textvorlagen", response_model=TextvorlageAusgabe, status_code=status.HTTP_201_CREATED, summary="Textvorlage anlegen",
             responses={**FEHLER, 409: {"model": Fehler, "description": "name_doppelt"},
                        422: {"model": Fehler, "description": "platzhalter_unbekannt, validierung"}})
def post_textvorlage(eingabe: TextvorlageNeu, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[A-07] [K-19] Name je art und sprache eindeutig. Platzhalter je art geprüft (12.12)."""
    platzhalter_pruefen(eingabe.betreff, eingabe.inhalt, verwendung=SPEICHER_VERWENDUNG[eingabe.art])
    daten = eingabe.model_dump()
    daten["name"] = daten["name"].strip()
    if eingabe.ist_standard:
        _standard_zuruecknehmen(sitzung, eingabe.art, eingabe.sprache, None)
    t = Textvorlage(**daten)
    sitzung.add(t)
    _speichern(sitzung)
    sitzung.refresh(t)
    return _aus(t)


@router.patch("/textvorlagen/{vorlage_id}", response_model=TextvorlageAusgabe, summary="Textvorlage ändern",
              responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "name_doppelt"},
                         422: {"model": Fehler, "description": "platzhalter_unbekannt, validierung"}})
def patch_textvorlage(vorlage_id: int, eingabe: TextvorlageAenderung, _: Angemeldet = Depends(verwalten),
                      sitzung: Session = Depends(db_sitzung)):
    """[A-07] Alle Felder optional; `art` ist nicht änderbar. Eine inaktive Vorlage ist nie Standard."""
    t = sitzung.scalars(select(Textvorlage).where(Textvorlage.id == vorlage_id).with_for_update()).first()
    if t is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Textvorlage wurde nicht gefunden.", {"textvorlage_id": vorlage_id})
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("name", "inhalt", "sprache", "aktiv", "ist_standard"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "pflicht"}])
    platzhalter_pruefen(daten.get("betreff", t.betreff), daten.get("inhalt", t.inhalt), verwendung=SPEICHER_VERWENDUNG[t.art])
    sprache = daten.get("sprache", t.sprache)
    aktiv = daten.get("aktiv", t.aktiv)
    standard = daten.get("ist_standard", t.ist_standard) and aktiv
    if standard:
        _standard_zuruecknehmen(sitzung, t.art, sprache, t.id)
    if "name" in daten:
        t.name = daten["name"].strip()
    for feld in ("betreff", "inhalt", "sprache", "aktiv"):
        if feld in daten:
            setattr(t, feld, daten[feld])
    t.ist_standard = bool(standard)
    _speichern(sitzung)
    sitzung.refresh(t)
    return _aus(t)
