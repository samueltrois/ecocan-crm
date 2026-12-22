"""Lieferungen und Teillieferungen [B-02] [P-18] [R-01] [R-02] [T-06] (Vertrag „# Block B“, Architektur 13.8, 13.9).

Lieferungen folgen ihrer Bestellung (Sichtbarkeit, Recht bestellung.bearbeiten). Anlegen über
POST /bestellungen/{id}/lieferungen (routers/bestellungen.py). Löschen nur für Fehleingaben: nicht, wenn eine
Reklamation auf die Lieferung verweist, und nicht die letzte Lieferung einer gelieferten Bestellung (409).
"""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import bestellung_dienst as bd
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Bestellung, Lieferung, Reklamation
from app.rechte import Angemeldet
from app.routers.bestellungen import FEHLER, FEHLER_404, FEHLER_SCHREIBEN, _ek_eingabe_pruefen, _lieferschein_pruefen, bearbeiten
from app.schemas import Fehler
from app.schemas_bestellungen import LieferungAenderung, LieferungAusgabe
from app.schemas_firmen import Seite

router = APIRouter(tags=["Bestellungen"])


@router.get("/lieferungen", response_model=Seite[LieferungAusgabe], response_model_exclude_unset=True, summary="Lieferungen suchen",
            responses=FEHLER)
def get_lieferungen(
    firma_id: int | None = Query(default=None, description="Kunde der Bestellung oder am wirksamen Projekt beteiligt"),
    projekt_id: int | None = Query(default=None, description="wirksames Projekt"),
    bestellung_id: int | None = None,
    in_garantie: bool | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[B-02] [P-18] [R-02] Auswahl in der Reklamation und Reiter im Projekt; neueste Lieferung zuerst."""
    q = select(Lieferung).join(Bestellung, Bestellung.id == Lieferung.bestellung_id).where(
        *bd.lieferungs_filter(angemeldet, firma_id, projekt_id, bestellung_id)
    )
    if in_garantie is not None:
        q = q.where(bd.in_garantie_bedingung(bd.heute(sitzung), in_garantie))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.with_only_columns(Lieferung.id).subquery()))
    liste = list(sitzung.scalars(q.order_by(Lieferung.lieferdatum.desc(), Lieferung.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)))
    return {"eintraege": bd.lieferungen_ausgeben(sitzung, angemeldet, liste), "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite}


@router.get("/lieferungen/{lieferung_id}", response_model=LieferungAusgabe, response_model_exclude_unset=True, summary="Eine Lieferung",
            responses={**FEHLER, **FEHLER_404})
def get_lieferung(lieferung_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    l, _ = bd.lieferung_holen(sitzung, angemeldet, lieferung_id)
    return bd.lieferungen_ausgeben(sitzung, angemeldet, [l])[0]


@router.patch("/lieferungen/{lieferung_id}", response_model=LieferungAusgabe, response_model_exclude_unset=True, summary="Lieferung ändern",
              responses=FEHLER_SCHREIBEN)
def patch_lieferung(lieferung_id: int, eingabe: LieferungAenderung, angemeldet: Angemeldet = Depends(bearbeiten),
                    sitzung: Session = Depends(db_sitzung)):
    """[B-02] [P-18] Nur gesendete Felder; `projekt_id: null` = wieder wie die Bestellung. Reklamationen zu dieser
    Lieferung folgen dem Projekt automatisch (13.9)."""
    l, b = bd.lieferung_holen(sitzung, angemeldet, lieferung_id)
    daten = eingabe.model_dump(exclude_unset=True)
    _ek_eingabe_pruefen(angemeldet, "ek_netto" in daten)
    for feld in ("lieferdatum", "garantie_monate"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    if b.status == "storniert":
        raise bd.fehler("bestellung_storniert", {"feld": "bestellung_id"})
    if "lieferschein_nr" in daten:
        daten["lieferschein_nr"] = (daten["lieferschein_nr"] or "").strip() or None
        _lieferschein_pruefen(sitzung, b.id, daten["lieferschein_nr"], ausser=l.id)
    if "umfang" in daten:
        daten["umfang"] = (daten["umfang"] or "").strip() or None
    if "lieferdatum" in daten and daten["lieferdatum"] < b.bestelldatum:
        raise ApiFehler(422, "lieferdatum_vor_bestellung", "Das Lieferdatum liegt vor dem Bestelldatum.",
                        {"feld": "lieferdatum", "bestelldatum": b.bestelldatum.isoformat()})
    if "projekt_id" in daten:
        daten["projekt_id"] = bd.lieferung_projekt_pruefen(sitzung, angemeldet, b, daten["projekt_id"])
    if "vk_netto" in daten or "ek_netto" in daten:
        bd.anteile_pruefen(sitzung, angemeldet, b, b.vk_netto, b.ek_netto,
                           {"vk_netto": daten.get("vk_netto", l.vk_netto), "ek_netto": daten.get("ek_netto", l.ek_netto)}, ausser_lieferung_id=l.id)
    for feld, wert in daten.items():
        if getattr(l, feld) != wert:
            setattr(l, feld, wert)
    bd.flush(sitzung)
    bd.speichern(sitzung)
    sitzung.refresh(l)
    return bd.lieferungen_ausgeben(sitzung, angemeldet, [l])[0]


@router.delete("/lieferungen/{lieferung_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Lieferung löschen (Fehleingabe)",
               responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "lieferung_in_reklamation, bestellung_geliefert"}})
def delete_lieferung(lieferung_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[B-02] [T-06] Nur Fehleingaben; das Änderungsprotokoll behält die gelöschte Lieferung."""
    l, b = bd.lieferung_holen(sitzung, angemeldet, lieferung_id)
    if sitzung.scalar(select(Reklamation.id).where(Reklamation.lieferung_id == l.id).limit(1)) is not None:
        raise ApiFehler(409, "lieferung_in_reklamation", "Zu dieser Lieferung gibt es eine Reklamation; sie kann nicht gelöscht werden.",
                        {"lieferung_id": l.id})
    andere = sitzung.scalar(select(func.count()).select_from(Lieferung).where(Lieferung.bestellung_id == b.id, Lieferung.id != l.id))
    if b.status == "geliefert" and andere == 0:
        raise bd.fehler("bestellung_geliefert", {"lieferung_id": l.id})
    sitzung.delete(l)
    bd.flush(sitzung)
    bd.speichern(sitzung)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
