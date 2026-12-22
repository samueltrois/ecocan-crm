"""Reklamationen und Garantiefälle [P-18] [B-02] [R-01] [R-02] (docs/architektur.md 11.5, 13.9).

Schreiben mit projekt.bearbeiten (11.9). Sichtbar: Firma sichtbar oder wirksames Projekt sichtbar oder man ist selbst
verantwortlich. Dokumente hängen über dokument.reklamation_id daran (POST /dokumente).

Lieferung (ab Block B): Mit `lieferung_id` erben Projekt und Lieferant von der Lieferung (wirksames Projekt der
Lieferung, Lieferant der Bestellung) und werden nicht gespeichert (CHECK reklamation_lieferung_ck). Gleiche
mitgesendete Werte werden verworfen, abweichende ergeben 422 lieferung_passt_nicht. Die meldende Firma muss Kunde
der Bestellung oder am wirksamen Projekt der Lieferung beteiligt sein. Wird die Lieferung entfernt, übernimmt die
API die bisher geerbten Werte (sofern nichts anderes gesendet wird).
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.bestellung_dienst import speichern
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Benutzer, Bestellung, Dokument, Firma, Lieferung, Projekt, ProjektBeteiligung, Reklamation
from app.rechte import RECHT_PROJEKT_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.schemas_personen import FirmaKurz
from app.schemas_projekte_b import ProjektKurz
from app.schemas_projekte_c import (
    LieferungBestellung,
    ReklamationAenderung,
    ReklamationAusgabe,
    ReklamationLieferung,
    ReklamationNeu,
    ReklamationsStatus,
)
from app.sichtbarkeit import firma_ist_sichtbar, firma_sichtbar, projekt_sichtbar

router = APIRouter(tags=["Reklamationen"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "projekt.bearbeiten fehlt"},
    404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar"},
    422: {"model": Fehler, "description": "firma_unbekannt, projekt_unbekannt, lieferung_unbekannt, lieferung_passt_nicht, benutzer_unbekannt, validierung"},
}
bearbeiten = recht_erforderlich(RECHT_PROJEKT_BEARBEITEN)
OFFEN = ("offen", "in_bearbeitung")
FELDER = ("art", "firma_id", "projekt_id", "lieferung_id", "lieferant_firma_id", "gemeldet_am", "beschreibung", "status", "erledigt_am", "verantwortlich_id")


def wirksames_projekt():
    """[P-18] [B-02] Projekt der Reklamation: eigenes oder (mit Lieferung) das wirksame Projekt der Lieferung (13.9)."""
    aus_lieferung = (
        select(func.coalesce(Lieferung.projekt_id, Bestellung.projekt_id))
        .join(Bestellung, Bestellung.id == Lieferung.bestellung_id)
        .where(Lieferung.id == Reklamation.lieferung_id)
        .scalar_subquery()
    )
    return func.coalesce(Reklamation.projekt_id, aus_lieferung)


def reklamation_sichtbar(angemeldet: Angemeldet):
    wirksam = wirksames_projekt()
    return or_(
        Reklamation.verantwortlich_id == angemeldet.benutzer.id,
        firma_sichtbar(angemeldet, Reklamation.firma_id),
        wirksam.is_not(None) & projekt_sichtbar(angemeldet, wirksam),
    )


def reklamation_holen(sitzung: Session, angemeldet: Angemeldet, rid: int) -> Reklamation:
    r = sitzung.scalars(select(Reklamation).where(Reklamation.id == rid, reklamation_sichtbar(angemeldet))).first()
    if r is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Reklamation wurde nicht gefunden.", {"reklamation_id": rid})
    return r


def _geerbt(sitzung: Session, lieferung_id: int) -> tuple[Lieferung, Bestellung, int | None]:
    """Lieferung, Bestellung und wirksames Projekt der Lieferung (13.1, 13.9)."""
    l = sitzung.get(Lieferung, lieferung_id)
    b = sitzung.get(Bestellung, l.bestellung_id)
    return l, b, l.projekt_id or b.projekt_id


def _ausgeben(sitzung: Session, liste: list[Reklamation]) -> list[ReklamationAusgabe]:
    if not liste:
        return []

    def laden(modell, ids):
        ids = {i for i in ids if i}
        return {x.id: x for x in sitzung.scalars(select(modell).where(modell.id.in_(ids)))} if ids else {}

    geerbt = {r.lieferung_id: _geerbt(sitzung, r.lieferung_id) for r in liste if r.lieferung_id}
    projekt_je = {r.id: (geerbt[r.lieferung_id][2] if r.lieferung_id else r.projekt_id) for r in liste}
    lieferant_je = {r.id: (geerbt[r.lieferung_id][1].lieferant_firma_id if r.lieferung_id else r.lieferant_firma_id) for r in liste}
    firmen = laden(Firma, [*(r.firma_id for r in liste), *lieferant_je.values()])
    projekte = laden(Projekt, projekt_je.values())
    benutzer = laden(Benutzer, (r.verantwortlich_id for r in liste))
    dokumente = dict(
        sitzung.execute(
            select(Dokument.reklamation_id, func.count()).where(Dokument.reklamation_id.in_([r.id for r in liste])).group_by(Dokument.reklamation_id)
        ).all()
    )
    aus = []
    for r in liste:
        f, l, p, b = firmen[r.firma_id], firmen.get(lieferant_je[r.id]), projekte.get(projekt_je[r.id]), benutzer.get(r.verantwortlich_id)
        lieferung = in_garantie = None
        if r.lieferung_id:
            lf, bs, _ = geerbt[r.lieferung_id]
            lieferung = ReklamationLieferung(id=lf.id, lieferdatum=lf.lieferdatum, lieferschein_nr=lf.lieferschein_nr,
                                             bestellung=LieferungBestellung(id=bs.id, nummer=bs.nummer), garantie_bis=lf.garantie_bis)
            in_garantie = lf.garantie_monate > 0 and r.gemeldet_am <= lf.garantie_bis
        aus.append(
            ReklamationAusgabe(
                id=r.id, art=r.art, firma=FirmaKurz(id=f.id, name=f.name),
                projekt=ProjektKurz(id=p.id, nummer=p.nummer, name=p.name) if p else None,
                lieferung_id=r.lieferung_id, lieferant=FirmaKurz(id=l.id, name=l.name) if l else None,
                aus_lieferung=r.lieferung_id is not None, lieferung=lieferung, in_garantie=in_garantie,
                gemeldet_am=r.gemeldet_am, beschreibung=r.beschreibung, status=r.status, offen=r.status in OFFEN,
                erledigt_am=r.erledigt_am, verantwortlich=BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None,
                dokumente=dokumente.get(r.id, 0), erstellt_am=r.erstellt_am, geaendert_am=r.geaendert_am,
            )
        )
    return aus


def _lieferung_anwenden(sitzung: Session, angemeldet: Angemeldet, stand: dict, gesendet: set[str], alt: Reklamation | None) -> None:
    """[P-18] (13.9) Erben von Projekt und Lieferant, Prüfung der meldenden Firma; Entfernen übernimmt die geerbten Werte."""
    from app.bestellung_dienst import bestellung_sichtbar

    lid = stand["lieferung_id"]
    if lid is None:
        if alt is not None and alt.lieferung_id is not None:
            _, b, projekt = _geerbt(sitzung, alt.lieferung_id)
            if "projekt_id" not in gesendet:
                stand["projekt_id"] = projekt
            if "lieferant_firma_id" not in gesendet:
                stand["lieferant_firma_id"] = b.lieferant_firma_id
        return
    sichtbar = sitzung.scalar(
        select(Lieferung.id).join(Bestellung, Bestellung.id == Lieferung.bestellung_id).where(Lieferung.id == lid, bestellung_sichtbar(angemeldet))
    )
    if sichtbar is None:
        raise ApiFehler(422, "lieferung_unbekannt", "Diese Lieferung gibt es nicht.", {"feld": "lieferung_id", "wert": lid})
    _, b, projekt = _geerbt(sitzung, lid)
    for feld, geerbt in (("projekt_id", projekt), ("lieferant_firma_id", b.lieferant_firma_id)):
        wert = stand[feld]
        if feld in gesendet and wert is not None and wert != geerbt:
            raise ApiFehler(422, "lieferung_passt_nicht", "Projekt und Lieferant kommen aus der Lieferung und dürfen nicht abweichen.",
                            {"feld": feld, "aus_lieferung": geerbt, "wert": wert})
        stand[feld] = None   # Erben (13.1): nicht speichern
    if alt is not None and alt.lieferung_id == lid and alt.firma_id == stand["firma_id"]:
        return   # Lieferung und Firma unverändert: nichts neu zu prüfen
    firma = stand["firma_id"]
    beteiligt = projekt is not None and sitzung.scalar(
        select(ProjektBeteiligung.id).where(ProjektBeteiligung.projekt_id == projekt, ProjektBeteiligung.firma_id == firma).limit(1)
    ) is not None
    if firma != b.kunde_firma_id and not beteiligt:
        raise ApiFehler(422, "lieferung_passt_nicht", "Die Firma ist weder Kunde der Bestellung noch am Projekt der Lieferung beteiligt.",
                        {"feld": "firma_id"})


def _pruefen(sitzung: Session, angemeldet: Angemeldet, stand: dict, geaendert: set[str]) -> None:
    """Verweise nur prüfen, wenn sie gesendet bzw. geändert wurden."""
    for feld in ("firma_id", "lieferant_firma_id"):
        fid = stand[feld]
        if feld in geaendert and fid is not None and (sitzung.get(Firma, fid) is None or not firma_ist_sichtbar(sitzung, angemeldet, fid)):
            raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": feld, "wert": fid})
    if "projekt_id" in geaendert and stand["projekt_id"] is not None:
        if sitzung.scalar(select(Projekt.id).where(Projekt.id == stand["projekt_id"], projekt_sichtbar(angemeldet, Projekt.id))) is None:
            raise ApiFehler(422, "projekt_unbekannt", "Dieses Projekt gibt es nicht.", {"feld": "projekt_id", "wert": stand["projekt_id"]})
    if "verantwortlich_id" in geaendert and stand["verantwortlich_id"] is not None:
        b = sitzung.get(Benutzer, stand["verantwortlich_id"])
        if b is None or not b.aktiv:
            raise ApiFehler(422, "benutzer_unbekannt", "Diesen Benutzer gibt es nicht.", {"feld": "verantwortlich_id", "wert": stand["verantwortlich_id"]})
    if not (stand["beschreibung"] or "").strip():
        raise ApiFehler(422, "validierung", "Bitte das Problem beschreiben.", {"feld": "beschreibung"})


def _erledigt_setzen(stand: dict, heute: date, erledigt_gesendet: bool) -> None:
    if stand["status"] in OFFEN:
        stand["erledigt_am"] = None
    elif stand["erledigt_am"] is None and not erledigt_gesendet:
        stand["erledigt_am"] = heute


@router.get("/reklamationen", response_model=Seite[ReklamationAusgabe], summary="Reklamationen und Garantiefälle", responses=FEHLER)
def get_reklamationen(
    projekt_id: int | None = None,
    firma_id: int | None = None,
    art: str | None = Query(default=None, pattern="^(reklamation|garantiefall)$"),
    status_: ReklamationsStatus | None = Query(default=None, alias="status"),
    offen: bool | None = None,
    verantwortlich_id: int | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-18] [R-02] Offene zuerst, dann neueste Meldung zuerst. Filter projekt_id: wirksames Projekt (eigenes oder aus
    der Lieferung, 13.9)."""
    q = select(Reklamation).where(reklamation_sichtbar(angemeldet))
    if projekt_id is not None:
        q = q.where(wirksames_projekt() == projekt_id)
    if firma_id is not None:
        q = q.where(Reklamation.firma_id == firma_id)
    if art:
        q = q.where(Reklamation.art == art)
    if status_:
        q = q.where(Reklamation.status == status_)
    if offen is not None:
        q = q.where(Reklamation.status.in_(OFFEN) if offen else Reklamation.status.not_in(OFFEN))
    if verantwortlich_id is not None:
        q = q.where(Reklamation.verantwortlich_id == verantwortlich_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    q = q.order_by(case((Reklamation.status.in_(OFFEN), 0), else_=1), Reklamation.gemeldet_am.desc(), Reklamation.id.desc())
    zeilen = sitzung.scalars(q.offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[ReklamationAusgabe](eintraege=_ausgeben(sitzung, list(zeilen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/reklamationen/{reklamation_id}", response_model=ReklamationAusgabe, summary="Eine Reklamation", responses={**FEHLER, 404: {"model": Fehler}})
def get_reklamation(reklamation_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    return _ausgeben(sitzung, [reklamation_holen(sitzung, angemeldet, reklamation_id)])[0]


@router.post("/reklamationen", response_model=ReklamationAusgabe, status_code=status.HTTP_201_CREATED, summary="Reklamation oder Garantiefall anlegen", responses=FEHLER_SCHREIBEN)
def post_reklamation(eingabe: ReklamationNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-18] Art, Kunde, optional Projekt, Lieferung (Projekt und Lieferant dann aus der Lieferung, 13.9) und
    Lieferant, Status, Verantwortlicher (Standard: man selbst)."""
    stand = {**eingabe.model_dump(), "erledigt_am": None}
    stand["beschreibung"] = stand["beschreibung"].strip()
    if stand["verantwortlich_id"] is None:
        stand["verantwortlich_id"] = angemeldet.benutzer.id
    heute = stichtag_oder_heute(sitzung, None)
    if stand["gemeldet_am"] is None:
        stand["gemeldet_am"] = heute
    gesendet = set(eingabe.model_fields_set)
    _lieferung_anwenden(sitzung, angemeldet, stand, gesendet, None)
    _pruefen(sitzung, angemeldet, stand, set(stand))
    _erledigt_setzen(stand, heute, False)
    r = Reklamation(**{k: stand[k] for k in FELDER})
    sitzung.add(r)
    speichern(sitzung)
    sitzung.refresh(r)
    return _ausgeben(sitzung, [r])[0]


@router.patch("/reklamationen/{reklamation_id}", response_model=ReklamationAusgabe, summary="Reklamation ändern oder abschließen", responses=FEHLER_SCHREIBEN)
def patch_reklamation(
    reklamation_id: int, eingabe: ReklamationAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[P-18] Nur gesendete Felder. Status erledigt/abgelehnt setzt erledigt_am auf heute (sofern nicht
    gesendet), zurück auf offen/in_bearbeitung leert es."""
    r = reklamation_holen(sitzung, angemeldet, reklamation_id)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("art", "firma_id", "beschreibung", "status", "gemeldet_am"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    if "beschreibung" in daten:
        daten["beschreibung"] = daten["beschreibung"].strip()
    stand = {k: daten.get(k, getattr(r, k)) for k in FELDER}
    geaendert = {k for k in daten if daten[k] != getattr(r, k)}
    if stand["lieferung_id"] is not None or r.lieferung_id is not None:
        _lieferung_anwenden(sitzung, angemeldet, stand, set(daten), r)
        geaendert = {k for k in stand if stand[k] != getattr(r, k)}
    _pruefen(sitzung, angemeldet, stand, geaendert)
    if "status" in daten and daten["status"] != r.status or "erledigt_am" in daten:
        _erledigt_setzen(stand, stichtag_oder_heute(sitzung, None), "erledigt_am" in daten and daten["erledigt_am"] is not None)
    for feld in FELDER:
        if getattr(r, feld) != stand[feld]:
            setattr(r, feld, stand[feld])
    speichern(sitzung)
    sitzung.refresh(r)
    return _ausgeben(sitzung, [r])[0]
