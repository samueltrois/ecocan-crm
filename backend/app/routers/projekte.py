"""Projekte [P-01] [P-02] [P-03] [P-04] [P-05] [P-06] [P-07] [P-11] [K-12] [K-21] [R-02].

* GET /projekte, GET /projekte/{id}: nur sichtbare Projekte (R-02: firma.lesen_alle, sonst
  verantwortlich, Provision oder beteiligte sichtbare Firma); nicht sichtbar = 404
* POST /projekte, PATCH /projekte/{id}: Recht projekt.bearbeiten; Nummer vergibt die Datenbank (Z-01)
* PUT /projekte/{id}/beteiligte: ganze Liste ersetzen (P-01, P-04)
* PUT /projekte/{id}/provisionen: Recht provision.bearbeiten, Summe 100 % (P-11)
* GET /projekte/{id}/verlauf, GET /firmen/{id}/projekte (P-02)
* GET /auswahllisten/{liste}/aehnliche: ähnliche Werte beim Tippen (P-07, R-03)
"""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ausgabe import personenname
from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app import zusatzfelder as zf
from app.fehler import ApiFehler, trigger_fehler
from app.firmen_dienst import auswahlwerte_je_id
from app.modelle import (
    Auswahlliste,
    Auswahlwert,
    Benutzer,
    Beschaeftigung,
    Firma,
    Person,
    Projekt,
    ProjektBeteiligung,
    ProjektProvision,
    Verlaufseintrag,
)
from app.projekt_dienst import heute, offene_mitbewerber_vorschlaege, projekt_aendern, projekt_anlegen
from app.rechte import RECHT_PROJEKT_BEARBEITEN, RECHT_PROVISION_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_personen import VerlaufAusgabe
from app.schemas_firmen import BenutzerKurz, Seite, WertKurz
from app.schemas_personen import FirmaKurz, PersonKurz
from app.schemas_projekte import (
    AehnlicherWert,
    AnsprechpartnerKurz,
    BeteiligteEingabe,
    BeteiligungAusgabe,
    FirmaProjekt,
    MitbewerberVorschlag,
    ProjektAenderung,
    ProjektAusgabe,
    ProjektNeu,
    ProvisionAusgabe,
    ProvisionenEingabe,
)
from app.sichtbarkeit import firma_holen, firma_ist_sichtbar, projekt_sichtbar

router = APIRouter(tags=["Projekte"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_404 = {404: {"model": Fehler, "description": "nicht vorhanden oder nach R-02 nicht sichtbar"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    **FEHLER_404,
    403: {"model": Fehler, "description": "Recht fehlt"},
    422: {
        "model": Fehler,
        "description": "verantwortlich_fehlt, wiedervorlage_fehlt, verlustgrund_fehlt, auswahlwert_unbekannt, "
        "benutzer_unbekannt, firma_unbekannt, person_unbekannt, validierung (auch: nummer nicht erlaubt)",
    },
}
bearbeiten = recht_erforderlich(RECHT_PROJEKT_BEARBEITEN)
provision_bearbeiten = recht_erforderlich(RECHT_PROVISION_BEARBEITEN)
SORTIERUNGEN = {
    "erstellt_am": Projekt.erstellt_am,
    "nummer": Projekt.nummer,
    "name": Projekt.name,
    "wiedervorlage_am": Projekt.wiedervorlage_am,
    "vergabemonat": Projekt.vergabemonat,
    "geaendert_am": Projekt.geaendert_am,
}


# ---------------------------------------------------------------- Ausgabe


def _forecast(sitzung: Session, ids: list[int]) -> dict[int, dict]:
    """[P-06] Abgeleitete Werte aus v_projekt_forecast (nicht gespeichert)."""
    zeilen = sitzung.execute(
        text(
            "SELECT projekt_id, ist_offen, ist_pipeline, gewichteter_umsatz, erwartete_marge, gewichtete_marge "
            "FROM v_projekt_forecast WHERE projekt_id = ANY(:ids)"
        ),
        {"ids": ids},
    ).mappings()
    return {z["projekt_id"]: dict(z) for z in zeilen}


def projekte_ausgeben(sitzung: Session, projekte: list[Projekt]) -> list[ProjektAusgabe]:
    if not projekte:
        return []
    werte = auswahlwerte_je_id(sitzung)
    ids = [p.id for p in projekte]
    forecast = _forecast(sitzung, ids)
    beteiligungen = list(sitzung.scalars(select(ProjektBeteiligung).where(ProjektBeteiligung.projekt_id.in_(ids))))
    provisionen = list(sitzung.scalars(select(ProjektProvision).where(ProjektProvision.projekt_id.in_(ids)).order_by(ProjektProvision.id)))
    firmen_ids = {b.firma_id for b in beteiligungen} | {v.partner_firma_id for v in provisionen if v.partner_firma_id}
    firmen_ids |= {p.tippgeber_firma_id for p in projekte if p.tippgeber_firma_id}
    firmen = {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_(firmen_ids)))} if firmen_ids else {}
    benutzer_ids = {p.verantwortlich_id for p in projekte} | {p.erstellt_von for p in projekte} | {v.benutzer_id for v in provisionen}
    benutzer_ids.discard(None)
    benutzer = {b.id: b for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(benutzer_ids)))} if benutzer_ids else {}
    ansprech = {}
    ansprech_ids = {b.ansprechpartner_id for b in beteiligungen if b.ansprechpartner_id}
    if ansprech_ids:
        for bs, person in sitzung.execute(
            select(Beschaeftigung, Person).join(Person, Person.id == Beschaeftigung.person_id).where(Beschaeftigung.id.in_(ansprech_ids))
        ):
            ansprech[bs.id] = AnsprechpartnerKurz(id=bs.id, person_id=person.id, name=personenname((person.titel, person.vorname, person.nachname)))
    personen_ids = {p.tippgeber_person_id for p in projekte if p.tippgeber_person_id}
    personen = {x.id: x for x in sitzung.scalars(select(Person).where(Person.id.in_(personen_ids)))} if personen_ids else {}
    vorschlaege = offene_mitbewerber_vorschlaege(sitzung, ids)
    tag = heute(sitzung)

    def kurz(wid):
        return WertKurz(code=werte[wid].code, bezeichnung=werte[wid].bezeichnung) if wid else None

    def bkurz(bid):
        b = benutzer.get(bid)
        return BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None

    def fkurz(fid):
        f = firmen.get(fid)
        return FirmaKurz(id=f.id, name=f.name) if f else None

    defs = zf.definitionen(sitzung, "projekt")  # [R-03]
    aus = []
    for p in projekte:
        fc = forecast.get(p.id, {})
        eigene = [b for b in beteiligungen if b.projekt_id == p.id]
        eigene.sort(key=lambda b: (werte[b.rolle_id].sortierung, firmen[b.firma_id].name.lower(), b.id))
        empfaenger = next((b for b in eigene if b.ist_rechnungsempfaenger), None)
        tp = personen.get(p.tippgeber_person_id)
        vf = vorschlaege.get(p.id)
        offen = bool(fc.get("ist_offen"))
        aus.append(
            ProjektAusgabe(
                id=p.id,
                nummer=p.nummer,
                fremdreferenz=p.fremdreferenz,
                name=p.name,
                beschreibung=p.beschreibung,
                phase=kurz(p.phase_id),
                phase_seit=p.phase_seit,
                ist_offen=offen,
                ist_pipeline=bool(fc.get("ist_pipeline")),
                verantwortlich=bkurz(p.verantwortlich_id),
                vertriebsweg=kurz(p.vertriebsweg_id),
                rechnungsempfaenger=fkurz(empfaenger.firma_id) if empfaenger else None,
                lead_quelle=kurz(p.lead_quelle_id),
                tippgeber_firma=fkurz(p.tippgeber_firma_id),
                tippgeber_person=PersonKurz(id=tp.id, name=personenname((tp.titel, tp.vorname, tp.nachname))) if tp else None,
                budgetpreis=p.budgetpreis,
                wahrscheinlichkeit_pct=p.wahrscheinlichkeit_pct,
                marge_pct=p.marge_pct,
                vergabemonat=p.vergabemonat,
                umsetzung_von=p.umsetzung_von,
                umsetzung_bis=p.umsetzung_bis,
                gewichteter_umsatz=fc.get("gewichteter_umsatz"),
                erwartete_marge=fc.get("erwartete_marge"),
                erwartete_marge_gewichtet=fc.get("gewichtete_marge"),
                verbrauch_alt_kwh_jahr=p.verbrauch_alt_kwh_jahr,
                verbrauch_neu_kwh_jahr=p.verbrauch_neu_kwh_jahr,
                co2_faktor_g_kwh=p.co2_faktor_g_kwh,
                einsparung_kwh_jahr=p.einsparung_kwh_jahr,
                einsparung_co2_kg_jahr=p.einsparung_co2_kg_jahr,
                als_referenz_freigegeben=bool(p.als_referenz_freigegeben),
                ki_wahrscheinlichkeit_pct=p.ki_wahrscheinlichkeit_pct,
                ki_begruendung=p.ki_begruendung,
                ki_bewertet_am=p.ki_bewertet_am,
                wiedervorlage_am=p.wiedervorlage_am,
                wiedervorlage_notiz=p.wiedervorlage_notiz,
                wiedervorlage_ueberfaellig=offen and p.wiedervorlage_am is not None and p.wiedervorlage_am < tag,
                verlustgrund=kurz(p.verlustgrund_id),
                mitbewerber=kurz(p.mitbewerber_id),
                mitbewerber_vorschlag=MitbewerberVorschlag(freigabe_id=vf.id, bezeichnung=vf.daten.get("bezeichnung", ""))
                if vf and p.mitbewerber_id is None
                else None,
                vergabepreis=p.vergabepreis,
                beteiligte=[
                    BeteiligungAusgabe(
                        id=b.id,
                        firma=fkurz(b.firma_id),
                        rolle=kurz(b.rolle_id),
                        ansprechpartner=ansprech.get(b.ansprechpartner_id),
                        ist_rechnungsempfaenger=b.ist_rechnungsempfaenger,
                        notiz=b.notiz,
                    )
                    for b in eigene
                ],
                provisionen=[
                    ProvisionAusgabe(id=v.id, benutzer=bkurz(v.benutzer_id), partner_firma=fkurz(v.partner_firma_id), anteil_pct=v.anteil_pct)
                    for v in provisionen
                    if v.projekt_id == p.id
                ],
                erstellt_am=p.erstellt_am,
                erstellt_von=bkurz(p.erstellt_von),
                geaendert_am=p.geaendert_am,
                **zf.ausgeben(sitzung, "projekt", p.zusatzfelder, defs),
            )
        )
    return aus


def projekt_ausgeben(sitzung: Session, projekt: Projekt) -> ProjektAusgabe:
    return projekte_ausgeben(sitzung, [projekt])[0]


def projekt_holen(sitzung: Session, angemeldet: Angemeldet, projekt_id: int, sperren: bool = False) -> Projekt:
    """Projekt laden; 404, wenn es nicht existiert oder nach R-02 nicht sichtbar ist."""
    q = select(Projekt).where(Projekt.id == projekt_id, projekt_sichtbar(angemeldet, Projekt.id))
    if sperren:
        q = q.with_for_update(of=Projekt)
    p = sitzung.scalars(q).first()
    if p is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Projekt wurde nicht gefunden.", {"projekt_id": projekt_id})
    return p


def _speichern(sitzung: Session) -> None:
    """Commit; Prüfungen der Datenbank (Trigger) als 422 statt 409/500."""
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        bekannt = trigger_fehler(e)  # [R-03] Block-R-Trigger (zusatzfeld_*)
        if bekannt is not None:
            raise bekannt from e
        diag = getattr(getattr(e, "orig", None), "diag", None)
        meldung = getattr(diag, "message_primary", None) or str(e.orig)
        if getattr(getattr(e, "orig", None), "sqlstate", None) == "23514":  # check_violation
            raise ApiFehler(422, "validierung", meldung, {"constraint": getattr(diag, "constraint_name", None)}) from e
        raise


# ---------------------------------------------------------------- Projekte


@router.get("/projekte", response_model=Seite[ProjektAusgabe], summary="Projekte suchen und filtern", responses=FEHLER)
def get_projekte(
    phase: list[str] | None = Query(default=None, description="[P-03] Code der Liste projektphase, wiederholbar"),
    offen: bool | None = Query(default=None, description="true = offene Phasen, false = abgeschlossen/verloren"),
    verantwortlich_id: int | None = None,
    firma_id: int | None = Query(default=None, description="[P-02] Firma in beliebiger Rolle beteiligt"),
    lead_quelle: str | None = Query(default=None, description="[K-12] Code der Liste lead_quelle"),
    suche: str | None = Query(default=None, description="Teil von Name, Nummer oder Fremdreferenz"),
    sortierung: Literal[
        "erstellt_am", "-erstellt_am", "nummer", "-nummer", "name", "-name", "wiedervorlage_am", "-wiedervorlage_am",
        "vergabemonat", "-vergabemonat", "geaendert_am", "-geaendert_am",
    ] = "-erstellt_am",
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-03] [P-04] [P-05] [K-12] [R-02] Nur für die Person sichtbare Projekte."""
    q = select(Projekt).where(projekt_sichtbar(angemeldet, Projekt.id))
    if phase:
        q = q.where(Projekt.phase_id.in_([wert_id(sitzung, "projektphase", c, "phase") for c in phase]))
    if offen is not None:
        offene = select(Auswahlwert.id).where(
            Auswahlwert.liste == "projektphase", func.coalesce(Auswahlwert.merkmale["offen"].astext, "false") == "true"
        )
        q = q.where(Projekt.phase_id.in_(offene) if offen else Projekt.phase_id.not_in(offene))
    if verantwortlich_id is not None:
        q = q.where(Projekt.verantwortlich_id == verantwortlich_id)
    if firma_id is not None:
        q = q.where(Projekt.id.in_(select(ProjektBeteiligung.projekt_id).where(ProjektBeteiligung.firma_id == firma_id)))
    if lead_quelle:
        q = q.where(Projekt.lead_quelle_id == wert_id(sitzung, "lead_quelle", lead_quelle, "lead_quelle"))
    if suche and suche.strip():
        muster = f"%{suche.strip()}%"
        q = q.where(or_(Projekt.name.ilike(muster), Projekt.nummer.ilike(muster), Projekt.fremdreferenz.ilike(muster)))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    spalte = SORTIERUNGEN[sortierung.lstrip("-")]
    q = q.order_by(spalte.desc().nulls_last() if sortierung.startswith("-") else spalte.asc().nulls_last(), Projekt.id.desc())
    projekte = sitzung.scalars(q.offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[ProjektAusgabe](eintraege=projekte_ausgeben(sitzung, list(projekte)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.post(
    "/projekte",
    response_model=ProjektAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Projekt anlegen",
    responses=FEHLER_SCHREIBEN,
)
def post_projekt(eingabe: ProjektNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-03] [P-04] [P-05] [P-07] [P-08] [K-12] [K-21] [Z-01] Die Nummer (P-JJJJ-NNN) vergibt das System;
    `nummer` im Body ergibt 422. Bei offener Phase sind Verantwortlicher und Wiedervorlage Pflicht."""
    daten = eingabe.model_dump(exclude={"firma_id", "firma_rolle"})
    projekt = projekt_anlegen(sitzung, angemeldet, daten, eingabe.firma_id, eingabe.firma_rolle, formular=True)
    _speichern(sitzung)
    sitzung.refresh(projekt)
    return projekt_ausgeben(sitzung, projekt)


@router.get("/projekte/{projekt_id}", response_model=ProjektAusgabe, summary="Ein Projekt", responses={**FEHLER, **FEHLER_404})
def get_projekt(projekt_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-03] bis [P-07] [P-11] [R-02] mit Forecast (P-06), Beteiligten und Provisionen."""
    return projekt_ausgeben(sitzung, projekt_holen(sitzung, angemeldet, projekt_id))


@router.patch("/projekte/{projekt_id}", response_model=ProjektAusgabe, summary="Projekt ändern", responses=FEHLER_SCHREIBEN)
def patch_projekt(
    projekt_id: int, eingabe: ProjektAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[P-03] Phasenwechsel, [P-04] Vertriebsweg, [P-05] Forecast, [P-07] Verlust mit Grund, Mitbewerber
    (auch als Vorschlag zur Freigabe), Vergabepreis und Bemerkung (als Verlaufseintrag)."""
    projekt = projekt_holen(sitzung, angemeldet, projekt_id, sperren=True)
    projekt_aendern(sitzung, angemeldet, projekt, eingabe.model_dump(exclude_unset=True))
    _speichern(sitzung)
    sitzung.refresh(projekt)
    return projekt_ausgeben(sitzung, projekt)


@router.post(
    "/projekte/{projekt_id}/ki-bewertung",
    response_model=ProjektAusgabe,
    summary="KI-Bewertung der Abschlusschance jetzt erstellen",
    responses={**FEHLER, **FEHLER_404, 403: {"model": Fehler, "description": "Recht fehlt"}, 503: {"model": Fehler, "description": "ki_nicht_konfiguriert"}},
)
def post_ki_bewertung(projekt_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-19] Setzt ki_wahrscheinlichkeit_pct, ki_begruendung und ki_bewertet_am. Die Schätzung des Verkäufers
    (wahrscheinlichkeit_pct) bleibt unverändert; beide Werte stehen nebeneinander."""
    from app.ki_bewertung import bewerten

    projekt = projekt_holen(sitzung, angemeldet, projekt_id, sperren=True)
    bewerten(sitzung, projekt.id)
    sitzung.commit()
    sitzung.refresh(projekt)
    return projekt_ausgeben(sitzung, projekt)


# ---------------------------------------------------------------- Beteiligte [P-01] [P-02] [P-04]


@router.put(
    "/projekte/{projekt_id}/beteiligte",
    response_model=ProjektAusgabe,
    summary="Beteiligte Firmen mit Rolle ersetzen",
    responses={
        **FEHLER_SCHREIBEN,
        422: {"model": Fehler, "description": "beteiligung_doppelt, rechnungsempfaenger_mehrfach, ansprechpartner_ungueltig, firma_unbekannt, auswahlwert_unbekannt"},
    },
)
def put_beteiligte(
    projekt_id: int, eingabe: BeteiligteEingabe, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[P-01] Ersetzt die ganze Liste. Rollen aus der erweiterbaren Liste projektrolle. [P-04] Höchstens
    ein Rechnungsempfänger (fakturiert über diesen Elektriker). Unveränderte Zeilen bleiben unverändert."""
    projekt = projekt_holen(sitzung, angemeldet, projekt_id, sperren=True)
    vorhanden = {(b.firma_id, b.rolle_id): b for b in sitzung.scalars(select(ProjektBeteiligung).where(ProjektBeteiligung.projekt_id == projekt.id))}
    bisherige_firmen = {k[0] for k in vorhanden}
    soll: dict[tuple[int, int], dict] = {}
    for e in eingabe.beteiligte:
        rolle_id = wert_id(sitzung, "projektrolle", e.rolle, "rolle")
        if (e.firma_id, rolle_id) in soll:
            raise ApiFehler(422, "beteiligung_doppelt", "Diese Firma ist in dieser Rolle schon eingetragen.", {"firma_id": e.firma_id, "rolle": e.rolle})
        sichtbar = e.firma_id in bisherige_firmen or (sitzung.get(Firma, e.firma_id) is not None and firma_ist_sichtbar(sitzung, angemeldet, e.firma_id))
        if not sichtbar:
            raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"firma_id": e.firma_id})
        if e.ansprechpartner_id is not None:
            bs = sitzung.get(Beschaeftigung, e.ansprechpartner_id)
            if bs is None or bs.firma_id != e.firma_id:
                raise ApiFehler(
                    422, "ansprechpartner_ungueltig", "Der Ansprechpartner gehört nicht zu dieser Firma.", {"firma_id": e.firma_id, "ansprechpartner_id": e.ansprechpartner_id}
                )
        soll[(e.firma_id, rolle_id)] = {
            "ansprechpartner_id": e.ansprechpartner_id,
            "ist_rechnungsempfaenger": e.ist_rechnungsempfaenger,
            "notiz": (e.notiz or "").strip() or None,
        }
    if sum(1 for v in soll.values() if v["ist_rechnungsempfaenger"]) > 1:
        raise ApiFehler(422, "rechnungsempfaenger_mehrfach", "Es kann nur einen Rechnungsempfänger je Projekt geben.", {"feld": "ist_rechnungsempfaenger"})
    # 1. Entfernte Zeilen löschen und den Rechnungsempfänger-Vermerk zuerst abgeben (eindeutiger Index)
    for schluessel, b in vorhanden.items():
        if schluessel not in soll:
            sitzung.delete(b)
        elif b.ist_rechnungsempfaenger and not soll[schluessel]["ist_rechnungsempfaenger"]:
            b.ist_rechnungsempfaenger = False
    sitzung.flush()
    # 2. Ändern und neu anlegen
    for schluessel, werte in soll.items():
        b = vorhanden.get(schluessel)
        if b is None:
            sitzung.add(ProjektBeteiligung(projekt_id=projekt.id, firma_id=schluessel[0], rolle_id=schluessel[1], **werte))
        else:
            for feld, wert in werte.items():
                if getattr(b, feld) != wert:
                    setattr(b, feld, wert)
    sitzung.flush()
    _speichern(sitzung)
    sitzung.refresh(projekt)
    return projekt_ausgeben(sitzung, projekt)


@router.get(
    "/firmen/{firma_id}/projekte",
    response_model=list[FirmaProjekt],
    summary="Projekte einer Firma mit Rolle",
    responses={**FEHLER, **FEHLER_404},
)
def get_firmen_projekte(firma_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-02] An welchen Projekten die Firma in welcher Rolle beteiligt war (Sicht v_firma_projekte),
    neueste Projekte zuerst. Ist die Firma sichtbar (R-02), sind es auch ihre Projekte."""
    firma_holen(sitzung, angemeldet, firma_id)
    zeilen = sitzung.execute(
        text(
            "SELECT v.projekt_id, v.nummer, v.name, v.rolle_code, v.rolle, v.phase_code, v.phase, b.ist_rechnungsempfaenger "
            "FROM v_firma_projekte v "
            "JOIN projekt_beteiligung b ON b.projekt_id = v.projekt_id AND b.firma_id = v.firma_id "
            "JOIN auswahlwert r ON r.id = b.rolle_id AND r.code = v.rolle_code AND r.liste = 'projektrolle' "
            "WHERE v.firma_id = :f ORDER BY v.projekt_id DESC, r.sortierung"
        ),
        {"f": firma_id},
    ).mappings()
    return [
        FirmaProjekt(
            projekt_id=z["projekt_id"],
            nummer=z["nummer"],
            name=z["name"],
            rolle=WertKurz(code=z["rolle_code"], bezeichnung=z["rolle"]),
            phase=WertKurz(code=z["phase_code"], bezeichnung=z["phase"]),
            ist_rechnungsempfaenger=z["ist_rechnungsempfaenger"],
        )
        for z in zeilen
    ]


# ---------------------------------------------------------------- Provisionen [P-11]


@router.put(
    "/projekte/{projekt_id}/provisionen",
    response_model=ProjektAusgabe,
    summary="Provisionsaufteilung ersetzen",
    responses={
        **FEHLER_SCHREIBEN,
        403: {"model": Fehler, "description": "Recht provision.bearbeiten fehlt"},
        422: {"model": Fehler, "description": "provision_summe_ungueltig, provision_doppelt, benutzer_unbekannt, firma_unbekannt, validierung"},
    },
)
def put_provisionen(
    projekt_id: int,
    eingabe: ProvisionenEingabe,
    angemeldet: Angemeldet = Depends(provision_bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-11] Mehrere Verkäufer und/oder Partnerfirmen mit Anteil. Die Summe muss 100 % ergeben; das prüft
    die Datenbank am Ende der Transaktion (verzögerter Constraint-Trigger) -> 422 provision_summe_ungueltig.
    Leere Liste = keine Aufteilung (Marge dann zu 100 % beim Verantwortlichen)."""
    projekt = projekt_holen(sitzung, angemeldet, projekt_id, sperren=True)
    soll: dict[tuple[str, int], Decimal] = {}
    for v in eingabe.provisionen:
        schluessel = ("benutzer", v.benutzer_id) if v.benutzer_id is not None else ("firma", v.partner_firma_id)
        if schluessel in soll:
            raise ApiFehler(422, "provision_doppelt", "Dieser Empfänger ist schon eingetragen.", {schluessel[0] + "_id": schluessel[1]})
        if schluessel[0] == "benutzer" and sitzung.get(Benutzer, schluessel[1]) is None:
            raise ApiFehler(422, "benutzer_unbekannt", "Diesen Benutzer gibt es nicht.", {"feld": "benutzer_id", "wert": schluessel[1]})
        if schluessel[0] == "firma" and sitzung.get(Firma, schluessel[1]) is None:
            raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "partner_firma_id", "wert": schluessel[1]})
        soll[schluessel] = v.anteil_pct
    vorhanden = {
        (("benutzer", p.benutzer_id) if p.benutzer_id is not None else ("firma", p.partner_firma_id)): p
        for p in sitzung.scalars(select(ProjektProvision).where(ProjektProvision.projekt_id == projekt.id))
    }
    for schluessel, p in vorhanden.items():
        if schluessel not in soll:
            sitzung.delete(p)
        elif p.anteil_pct != soll[schluessel]:
            p.anteil_pct = soll[schluessel]
    for schluessel, anteil in soll.items():
        if schluessel not in vorhanden:
            sitzung.add(
                ProjektProvision(
                    projekt_id=projekt.id,
                    benutzer_id=schluessel[1] if schluessel[0] == "benutzer" else None,
                    partner_firma_id=schluessel[1] if schluessel[0] == "firma" else None,
                    anteil_pct=anteil,
                )
            )
    try:
        sitzung.flush()
        sitzung.commit()  # hier feuert projekt_provision_summe_trg (DEFERRABLE INITIALLY DEFERRED)
    except IntegrityError as e:
        sitzung.rollback()
        if "Provisionsanteile" in str(e.orig):
            summe = float(sum(soll.values(), Decimal(0)))
            raise ApiFehler(422, "provision_summe_ungueltig", "Die Provisionsanteile müssen zusammen 100 % ergeben.", {"summe": summe}) from e
        raise
    sitzung.refresh(projekt)
    return projekt_ausgeben(sitzung, projekt)


# ---------------------------------------------------------------- Verlauf je Projekt, ähnliche Auswahlwerte


@router.get(
    "/projekte/{projekt_id}/verlauf",
    response_model=Seite[VerlaufAusgabe],
    summary="Verlauf eines Projekts",
    responses={**FEHLER, **FEHLER_404},
)
def get_projekt_verlauf(
    projekt_id: int,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-07] [K-10] Einträge mit Bezug zum Projekt (z. B. Bemerkung zum Verlust), neueste zuerst."""
    from app.routers.verlauf import verlauf_ausgeben, verlauf_sichtbar

    projekt_holen(sitzung, angemeldet, projekt_id)
    q = select(Verlaufseintrag).where(Verlaufseintrag.projekt_id == projekt_id, verlauf_sichtbar(angemeldet))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    eintraege = sitzung.scalars(
        q.order_by(Verlaufseintrag.zeitpunkt.desc(), Verlaufseintrag.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)
    ).all()
    return Seite[VerlaufAusgabe](eintraege=verlauf_ausgeben(sitzung, list(eintraege)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get(
    "/auswahllisten/{liste}/aehnliche",
    response_model=list[AehnlicherWert],
    summary="Ähnliche Auswahlwerte beim Tippen",
    responses={**FEHLER, 404: {"model": Fehler, "description": "Liste unbekannt"}},
)
def get_aehnliche_werte(
    liste: str,
    text_: str = Query(alias="text", min_length=1, description="eingegebener Name"),
    _: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-07] [R-03] Vorhandene aktive Werte mit ähnlichem Namen (Trigramm auf lower(bezeichnung)),
    damit kein Doppeleintrag vorgeschlagen wird."""
    if sitzung.get(Auswahlliste, liste) is None:
        raise ApiFehler(404, "nicht_gefunden", "Diese Auswahlliste gibt es nicht.", {"liste": liste})
    eingabe = text_.strip().lower()
    aehnlichkeit = func.similarity(func.lower(Auswahlwert.bezeichnung), eingabe)
    zeilen = sitzung.execute(
        select(Auswahlwert, aehnlichkeit.label("a"))
        .where(
            Auswahlwert.liste == liste,
            Auswahlwert.aktiv.is_(True),
            or_(aehnlichkeit >= 0.3, func.lower(Auswahlwert.bezeichnung).contains(eingabe)),
        )
        .order_by(aehnlichkeit.desc(), Auswahlwert.bezeichnung)
        .limit(10)
    ).all()
    return [AehnlicherWert(id=w.id, code=w.code, bezeichnung=w.bezeichnung, aehnlichkeit=round(float(a), 3)) for w, a in zeilen]
