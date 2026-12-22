"""Artikelstamm ohne Doppeleinträge [A-04] [A-06] [R-01] [R-02] [T-06] (Architektur 12.9).

* Recht: angebot.bearbeiten (lesen und schreiben); ek_listenpreis nur mit preise.ek_sehen (sonst fehlt das Feld,
  eine Eingabe ergibt 403 ek_recht_noetig).
* Doppelt (409 artikel_doppelt, details.artikel_id): gleiche Artikelnummer beim selben Lieferanten ohne Groß-/
  Kleinschreibung, oder ohne Nummer gleiche Bezeichnung beim selben Lieferanten. Die Teilindizes aus 0005
  (artikel_nummer_uk, artikel_nummer_ohne_lieferant_uk, artikel_ohne_nummer_uk) sichern das zusätzlich.
* Ohne Nummer: ähnliche Bezeichnungen desselben Lieferanten (Trigramm ≥ 0,6) -> 409 aehnliche_artikel,
  bis aehnliche_bestaetigt = true mitkommt (wie K-03).
* R-02: Nur Artikel ohne Lieferant oder mit sichtbarem Lieferanten.
"""

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Float, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.angebot_dienst import ek_recht, produktgruppe_id
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Artikel, Firma, Produktgruppe
from app.rechte import RECHT_ANGEBOT_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import Seite
from app.sichtbarkeit import firma_holen, firma_sichtbar

router = APIRouter(tags=["Artikel"])
bearbeiten = recht_erforderlich(RECHT_ANGEBOT_BEARBEITEN)
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"},
          403: {"model": Fehler, "description": "angebot.bearbeiten fehlt; ek_recht_noetig bei ek_listenpreis"}}
AEHNLICH_AB = 0.6
EkPreis = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]


class ArtikelNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lieferant_firma_id: int | None = None
    artikelnummer: str | None = Field(default=None, description="Rand-Leerzeichen werden entfernt, leer -> null")
    hersteller: str | None = None
    bezeichnung: str = Field(min_length=1)
    produktgruppe: str | None = Field(default=None, description="Code der Produktgruppe")
    einheit: str = Field(default="Stk", min_length=1)
    ek_listenpreis: EkPreis | None = Field(default=None, description="nur mit preise.ek_sehen")
    aehnliche_bestaetigt: bool = False


class ArtikelAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lieferant_firma_id: int | None = None
    artikelnummer: str | None = None
    hersteller: str | None = None
    bezeichnung: str | None = Field(default=None, min_length=1)
    produktgruppe: str | None = None
    einheit: str | None = Field(default=None, min_length=1)
    ek_listenpreis: EkPreis | None = None
    aktiv: bool | None = None
    aehnliche_bestaetigt: bool = False


class ArtikelAusgabe(BaseModel):
    id: int
    lieferant: dict | None
    artikelnummer: str | None
    hersteller: str | None
    bezeichnung: str
    produktgruppe: dict | None
    einheit: str
    aktiv: bool
    ek_listenpreis: float | None = Field(default=None, description="nur mit preise.ek_sehen (sonst fehlt das Feld)")


def _nummer(wert: str | None) -> str | None:
    w = (wert or "").strip()
    return w or None


def _sichtbar(angemeldet: Angemeldet):
    return or_(Artikel.lieferant_firma_id.is_(None), firma_sichtbar(angemeldet, Artikel.lieferant_firma_id))


def _aus(sitzung: Session, angemeldet: Angemeldet, x: Artikel) -> dict[str, Any]:
    lieferant = sitzung.get(Firma, x.lieferant_firma_id) if x.lieferant_firma_id else None
    pg = sitzung.get(Produktgruppe, x.produktgruppe_id) if x.produktgruppe_id else None
    aus: dict[str, Any] = {
        "id": x.id, "lieferant": {"id": lieferant.id, "name": lieferant.name} if lieferant else None,
        "artikelnummer": x.artikelnummer, "hersteller": x.hersteller, "bezeichnung": x.bezeichnung,
        "produktgruppe": {"code": pg.code, "name": pg.name} if pg else None, "einheit": x.einheit, "aktiv": x.aktiv,
    }
    if ek_recht(angemeldet):
        aus["ek_listenpreis"] = None if x.ek_listenpreis is None else float(x.ek_listenpreis)
    return aus


def _doppelt(x: Artikel) -> ApiFehler:
    return ApiFehler(409, "artikel_doppelt", "Diesen Artikel gibt es schon.",
                     {"artikel_id": x.id, "artikelnummer": x.artikelnummer, "bezeichnung": x.bezeichnung})


def abgleich(sitzung: Session, lieferant_id: int | None, nummer: str | None, bezeichnung: str,
             ausser_id: int | None = None) -> tuple[Artikel | None, list[tuple[Artikel, float]]]:
    """[A-04] [A-06] (12.9) Abgleich ohne Fehler: (derselbe Artikel, ähnliche Kandidaten).
    Mit Nummer: gleicher Lieferant und Nummer ohne Groß-/Kleinschreibung = derselbe Artikel (keine Kandidaten).
    Ohne Nummer: gleiche Bezeichnung = derselbe Artikel, sonst ähnliche Bezeichnungen desselben Lieferanten (≥ 0,6)."""
    gleicher_lieferant = Artikel.lieferant_firma_id.is_(None) if lieferant_id is None else Artikel.lieferant_firma_id == lieferant_id
    q = select(Artikel).where(gleicher_lieferant)
    if ausser_id is not None:
        q = q.where(Artikel.id != ausser_id)
    if nummer is not None:
        return sitzung.scalars(q.where(func.upper(Artikel.artikelnummer) == nummer.upper())).first(), []
    x = sitzung.scalars(q.where(Artikel.artikelnummer.is_(None),
                                func.lower(func.btrim(Artikel.bezeichnung)) == bezeichnung.strip().lower())).first()
    if x is not None:
        return x, []
    aehnlichkeit = func.similarity(func.lower(Artikel.bezeichnung), bezeichnung.lower())
    treffer = sitzung.execute(
        q.add_columns(aehnlichkeit.cast(Float).label("a")).where(aehnlichkeit >= AEHNLICH_AB).order_by(aehnlichkeit.desc()).limit(10)
    ).all()
    return None, [(t, float(a)) for t, a in treffer]


def treffer_liste(treffer: list[tuple[Artikel, float]]) -> list[dict]:
    return [{"id": t.id, "artikelnummer": t.artikelnummer, "bezeichnung": t.bezeichnung, "aehnlichkeit": round(a, 2)}
            for t, a in treffer]


def dubletten_pruefen(sitzung: Session, lieferant_id: int | None, nummer: str | None, bezeichnung: str,
                      aehnliche_bestaetigt: bool, ausser_id: int | None = None) -> None:
    """[A-04] [A-06] (12.9) Abgleich vor dem Speichern (die Teilindizes sind die zweite Sicherung)."""
    x, treffer = abgleich(sitzung, lieferant_id, nummer, bezeichnung, ausser_id)
    if x is not None:
        raise _doppelt(x)
    if aehnliche_bestaetigt or not treffer:
        return
    raise ApiFehler(
        409, "aehnliche_artikel", "Es gibt ähnliche Artikel bei diesem Lieferanten. Bitte prüfen oder bestätigen.",
        {"treffer": treffer_liste(treffer)},
    )


def _speichern(sitzung: Session, lieferant_id, nummer, bezeichnung) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        constraint = getattr(getattr(getattr(e, "orig", None), "diag", None), "constraint_name", None)
        if constraint in ("artikel_nummer_uk", "artikel_nummer_ohne_lieferant_uk", "artikel_ohne_nummer_uk"):
            try:
                dubletten_pruefen(sitzung, lieferant_id, nummer, bezeichnung, True)
            except ApiFehler as f:
                raise f from e
            raise ApiFehler(409, "artikel_doppelt", "Diesen Artikel gibt es schon.", {"constraint": constraint}) from e
        raise ApiFehler(422, "validierung", "Die Eingaben verletzen eine Regel der Datenbank.", {"constraint": constraint}) from e


def _ek_pruefen(angemeldet: Angemeldet, daten: dict) -> None:
    if "ek_listenpreis" in daten and daten["ek_listenpreis"] is not None and not ek_recht(angemeldet):
        raise ApiFehler(403, "ek_recht_noetig", "Einkaufspreise darf nur eingeben, wer sie sehen darf.", {"feld": "ek_listenpreis"})


@router.get("/artikel", response_model=Seite[ArtikelAusgabe], response_model_exclude_unset=True, summary="Artikel suchen", responses=FEHLER)
def get_artikel(
    suche: str | None = Query(default=None, description="Teil von Bezeichnung, Artikelnummer oder Hersteller"),
    lieferant_id: int | None = None,
    produktgruppe: str | None = Query(default=None, description="Code"),
    aktiv: bool | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[A-04] [R-02] Nur Artikel ohne Lieferant oder mit sichtbarem Lieferanten; nach Bezeichnung sortiert."""
    q = select(Artikel).where(_sichtbar(angemeldet))
    if suche and suche.strip():
        m = f"%{suche.strip()}%"
        q = q.where(or_(Artikel.bezeichnung.ilike(m), Artikel.artikelnummer.ilike(m), Artikel.hersteller.ilike(m)))
    if lieferant_id is not None:
        q = q.where(Artikel.lieferant_firma_id == lieferant_id)
    if produktgruppe:
        q = q.where(Artikel.produktgruppe_id == produktgruppe_id(sitzung, produktgruppe))
    if aktiv is not None:
        q = q.where(Artikel.aktiv.is_(aktiv))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(func.lower(Artikel.bezeichnung), Artikel.id).offset((seite - 1) * pro_seite).limit(pro_seite))
    return {"eintraege": [_aus(sitzung, angemeldet, x) for x in zeilen], "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite}


@router.post("/artikel", response_model=ArtikelAusgabe, response_model_exclude_unset=True, status_code=status.HTTP_201_CREATED,
             summary="Artikel anlegen",
             responses={**FEHLER, 404: {"model": Fehler, "description": "Lieferant nicht sichtbar"},
                        409: {"model": Fehler, "description": "artikel_doppelt, aehnliche_artikel"},
                        422: {"model": Fehler, "description": "produktgruppe_unbekannt, validierung"}})
def post_artikel(eingabe: ArtikelNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-04] [A-06] Abgleich nach 12.9 vor dem Anlegen."""
    daten = eingabe.model_dump()
    _ek_pruefen(angemeldet, daten)
    if eingabe.lieferant_firma_id is not None:
        firma_holen(sitzung, angemeldet, eingabe.lieferant_firma_id)
    nummer = _nummer(eingabe.artikelnummer)
    bezeichnung = eingabe.bezeichnung.strip()
    if not bezeichnung:
        raise ApiFehler(422, "validierung", "Die Bezeichnung fehlt.", [{"feld": "bezeichnung", "fehler": "pflicht"}])
    pg = produktgruppe_id(sitzung, eingabe.produktgruppe)
    dubletten_pruefen(sitzung, eingabe.lieferant_firma_id, nummer, bezeichnung, eingabe.aehnliche_bestaetigt)
    x = Artikel(lieferant_firma_id=eingabe.lieferant_firma_id, artikelnummer=nummer, hersteller=_nummer(eingabe.hersteller),
                bezeichnung=bezeichnung, produktgruppe_id=pg, einheit=eingabe.einheit.strip(), ek_listenpreis=eingabe.ek_listenpreis)
    sitzung.add(x)
    _speichern(sitzung, eingabe.lieferant_firma_id, nummer, bezeichnung)
    sitzung.refresh(x)
    return _aus(sitzung, angemeldet, x)


@router.patch("/artikel/{artikel_id}", response_model=ArtikelAusgabe, response_model_exclude_unset=True, summary="Artikel ändern",
              responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "artikel_doppelt, aehnliche_artikel"},
                         422: {"model": Fehler}})
def patch_artikel(artikel_id: int, eingabe: ArtikelAenderung, angemeldet: Angemeldet = Depends(bearbeiten),
                  sitzung: Session = Depends(db_sitzung)):
    """[A-04] Alle Felder optional. Ändern sich Lieferant, Nummer oder Bezeichnung, wird erneut abgeglichen."""
    x = sitzung.scalars(select(Artikel).where(Artikel.id == artikel_id, _sichtbar(angemeldet)).with_for_update()).first()
    if x is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Artikel wurde nicht gefunden.", {"artikel_id": artikel_id})
    daten = eingabe.model_dump(exclude_unset=True)
    bestaetigt = daten.pop("aehnliche_bestaetigt", False)
    _ek_pruefen(angemeldet, daten)
    if "ek_listenpreis" in daten and not ek_recht(angemeldet):   # auch null setzen nur mit Recht
        raise ApiFehler(403, "ek_recht_noetig", "Einkaufspreise darf nur ändern, wer sie sehen darf.", {"feld": "ek_listenpreis"})
    for feld in ("bezeichnung", "einheit", "aktiv"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "pflicht"}])
    if daten.get("lieferant_firma_id") is not None:
        firma_holen(sitzung, angemeldet, daten["lieferant_firma_id"])
    lieferant = daten.get("lieferant_firma_id", x.lieferant_firma_id)
    nummer = _nummer(daten["artikelnummer"]) if "artikelnummer" in daten else x.artikelnummer
    bezeichnung = daten["bezeichnung"].strip() if "bezeichnung" in daten else x.bezeichnung
    if (lieferant, nummer, bezeichnung) != (x.lieferant_firma_id, x.artikelnummer, x.bezeichnung):
        dubletten_pruefen(sitzung, lieferant, nummer, bezeichnung, bestaetigt, ausser_id=x.id)
    if "produktgruppe" in daten:
        x.produktgruppe_id = produktgruppe_id(sitzung, daten["produktgruppe"])
    x.lieferant_firma_id, x.artikelnummer, x.bezeichnung = lieferant, nummer, bezeichnung
    if "hersteller" in daten:
        x.hersteller = _nummer(daten["hersteller"])
    for feld in ("einheit", "aktiv", "ek_listenpreis"):
        if feld in daten:
            setattr(x, feld, daten[feld])
    _speichern(sitzung, lieferant, nummer, bezeichnung)
    sitzung.refresh(x)
    return _aus(sitzung, angemeldet, x)
