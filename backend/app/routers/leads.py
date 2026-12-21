"""Leads: Tipps, Website-Anfragen, Messe-Kontakte [K-12] [K-21] [R-02].

Ein Lead ist keine Firma. Eine neue Firma entsteht erst über die Umwandlung mit Freigabe (K-04,
folgt). Tipps aus einer Sprachnotiz kommen mit Quelle `kundentipp` und Verweis auf den Tippgeber.

Sichtbarkeit (R-02): mit firma.lesen_alle alle Leads; sonst eigene (erstellt oder zugewiesen) und
Leads, deren Firma oder Tippgeber-Firma die Person sehen darf.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select, true
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz, personenname
from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Benutzer, Firma, Lead, Person
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_erfassung import LeadAenderung, LeadAusgabe, LeadNeu
from app.schemas_firmen import Seite, WertKurz
from app.schemas_personen import FirmaKurz, PersonKurz
from app.sichtbarkeit import firma_holen, firma_sichtbar, person_holen, sieht_alle

router = APIRouter(tags=["Leads"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
anlegen = recht_erforderlich("firma.vorschlagen")
bearbeiten = recht_erforderlich("firma.bearbeiten")


def lead_sichtbar(angemeldet: Angemeldet):
    if sieht_alle(angemeldet):
        return true()
    me = angemeldet.benutzer.id
    return or_(
        Lead.erstellt_von == me,
        Lead.zugewiesen_an == me,
        Lead.firma_id.is_not(None) & firma_sichtbar(angemeldet, Lead.firma_id),
        Lead.tippgeber_firma_id.is_not(None) & firma_sichtbar(angemeldet, Lead.tippgeber_firma_id),
    )


def lead_ausgeben(sitzung: Session, lead: Lead) -> LeadAusgabe:
    from app.modelle import Auswahlwert

    quelle = sitzung.get(Auswahlwert, lead.quelle_id)

    def firma(fid):
        f = sitzung.get(Firma, fid) if fid else None
        return FirmaKurz(id=f.id, name=f.name) if f else None

    p = sitzung.get(Person, lead.tippgeber_person_id) if lead.tippgeber_person_id else None
    return LeadAusgabe(
        id=lead.id,
        eingang_am=lead.eingang_am,
        kanal=lead.kanal,
        quelle=WertKurz(code=quelle.code, bezeichnung=quelle.bezeichnung),
        tippgeber_firma=firma(lead.tippgeber_firma_id),
        tippgeber_person=PersonKurz(id=p.id, name=personenname((p.titel, p.vorname, p.nachname))) if p else None,
        firmenname=lead.firmenname,
        kontaktname=lead.kontaktname,
        email=lead.email,
        telefon=lead.telefon,
        nachricht=lead.nachricht,
        firma=firma(lead.firma_id),
        projekt_id=lead.projekt_id,
        zugewiesen_an=benutzer_kurz(sitzung, lead.zugewiesen_an),
        status=lead.status,
        erstellt_von=benutzer_kurz(sitzung, lead.erstellt_von),
        erstellt_am=lead.erstellt_am,
        geaendert_am=lead.geaendert_am,
    )


def _holen(sitzung: Session, angemeldet: Angemeldet, lead_id: int) -> Lead:
    lead = sitzung.scalars(select(Lead).where(Lead.id == lead_id, lead_sichtbar(angemeldet))).first()
    if lead is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Lead wurde nicht gefunden.", {"lead_id": lead_id})
    return lead


def _text(wert):
    if wert is None:
        return None
    wert = str(wert).strip()
    return wert or None


def _verweise(sitzung: Session, angemeldet: Angemeldet, daten: dict) -> None:
    for feld in ("firma_id", "tippgeber_firma_id"):
        if daten.get(feld) is not None:
            firma_holen(sitzung, angemeldet, daten[feld])
    if daten.get("tippgeber_person_id") is not None:
        person_holen(sitzung, angemeldet, daten["tippgeber_person_id"])
    if daten.get("zugewiesen_an") is not None and sitzung.get(Benutzer, daten["zugewiesen_an"]) is None:
        raise ApiFehler(422, "benutzer_unbekannt", "Diese Person gibt es nicht.", {"feld": "zugewiesen_an"})


@router.get("/leads", response_model=Seite[LeadAusgabe], summary="Leads-Eingang", responses=FEHLER)
def get_leads(
    status_: str | None = Query(default=None, alias="status", description="neu, in_bearbeitung, umgewandelt, verworfen"),
    quelle: str | None = Query(default=None, description="Code der Liste lead_quelle, z. B. kundentipp"),
    tippgeber_firma_id: int | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-12] [K-21] Neueste zuerst."""
    q = select(Lead).where(lead_sichtbar(angemeldet))
    if status_:
        q = q.where(Lead.status == status_)
    if quelle:
        q = q.where(Lead.quelle_id == wert_id(sitzung, "lead_quelle", quelle, "quelle"))
    if tippgeber_firma_id is not None:
        q = q.where(Lead.tippgeber_firma_id == tippgeber_firma_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    leads = sitzung.scalars(q.order_by(Lead.eingang_am.desc(), Lead.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[LeadAusgabe](eintraege=[lead_ausgeben(sitzung, x) for x in leads], gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.post(
    "/leads",
    response_model=LeadAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Lead manuell anlegen",
    responses={**FEHLER, 403: {"model": Fehler, "description": "Recht firma.vorschlagen fehlt"}, 404: {"model": Fehler}, 422: {"model": Fehler}},
)
def post_lead(eingabe: LeadNeu, angemeldet: Angemeldet = Depends(anlegen), sitzung: Session = Depends(db_sitzung)):
    """[K-12] [K-21] Kanal `manuell`. Mindestens Firmenname, Kontakt, E-Mail, Telefon, Nachricht oder Firma."""
    daten = eingabe.model_dump()
    for feld in ("firmenname", "kontaktname", "email", "telefon", "nachricht"):
        daten[feld] = _text(daten[feld])
    if not any(daten[f] for f in ("firmenname", "kontaktname", "email", "telefon", "nachricht", "firma_id")):
        raise ApiFehler(422, "inhalt_fehlt", "Bitte mindestens Firmenname, Kontakt oder Nachricht angeben.", {"feld": "firmenname"})
    _verweise(sitzung, angemeldet, daten)
    lead = Lead(
        kanal="manuell",
        quelle_id=wert_id(sitzung, "lead_quelle", daten.pop("quelle"), "quelle"),
        status="neu",
        zusatzfelder={},
        erstellt_von=angemeldet.benutzer.id,
        **daten,
    )
    sitzung.add(lead)
    sitzung.commit()
    sitzung.refresh(lead)
    return lead_ausgeben(sitzung, lead)


@router.get("/leads/{lead_id}", response_model=LeadAusgabe, summary="Ein Lead", responses={**FEHLER, 404: {"model": Fehler}})
def get_lead(lead_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-12] [K-21]"""
    return lead_ausgeben(sitzung, _holen(sitzung, angemeldet, lead_id))


@router.patch(
    "/leads/{lead_id}",
    response_model=LeadAusgabe,
    summary="Lead bearbeiten (zuordnen, Status)",
    responses={**FEHLER, 403: {"model": Fehler, "description": "Recht firma.bearbeiten fehlt"}, 404: {"model": Fehler}, 422: {"model": Fehler}},
)
def patch_lead(
    lead_id: int, eingabe: LeadAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[K-12] [K-21] Teiländerung. `umgewandelt` setzt nur die Umwandlung (folgt mit Block K/P)."""
    lead = _holen(sitzung, angemeldet, lead_id)
    if lead.status == "umgewandelt":
        raise ApiFehler(409, "lead_umgewandelt", "Ein umgewandelter Lead kann nicht mehr geändert werden.")
    daten = eingabe.model_dump(exclude_unset=True)
    if "status" in daten and daten["status"] is None:
        raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "status"})
    for feld in ("firmenname", "kontaktname", "email", "telefon", "nachricht"):
        if feld in daten:
            daten[feld] = _text(daten[feld])
    _verweise(sitzung, angemeldet, daten)
    if "quelle" in daten:
        if daten["quelle"] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "quelle"})
        daten["quelle_id"] = wert_id(sitzung, "lead_quelle", daten.pop("quelle"), "quelle")
    for feld, wert in daten.items():
        setattr(lead, feld, wert)
    werte = [lead.firmenname, lead.kontaktname, lead.email, lead.telefon, lead.nachricht, lead.firma_id]
    if not any(werte):
        raise ApiFehler(422, "inhalt_fehlt", "Bitte mindestens Firmenname, Kontakt oder Nachricht angeben.", {"feld": "firmenname"})
    sitzung.commit()
    sitzung.refresh(lead)
    return lead_ausgeben(sitzung, lead)
