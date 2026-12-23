"""Personen, Beschäftigungen, Ansprechpartner, Firmenwechsel [K-05] [K-07] [R-02].

Ein Mensch ist genau eine Zeile in person. Firmenbezogene Daten (Funktion, Durchwahl,
Firmen-E-Mail) stehen in beschaeftigung. Beliebig viele Ansprechpartner je Firma (K-05).
Beim Firmenwechsel (K-07) endet die alte Beschäftigung (bis), eine neue entsteht. Verlaufseinträge
haben eine eigene firma_id und bleiben deshalb bei der alten Firma.
"""

from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ausgabe import personenname
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app import zusatzfelder as zf
from app.fehler import ApiFehler
from app.modelle import Beschaeftigung, Firma, Person
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import Seite
from app.schemas_personen import (
    AnsprechpartnerAusgabe,
    BeschaeftigungAenderung,
    BeschaeftigungAusgabe,
    BeschaeftigungNeu,
    FirmaKurz,
    FirmenwechselEingabe,
    PersonAenderung,
    PersonAusgabe,
    PersonKurz,
    PersonNeu,
)
from app.sichtbarkeit import firma_holen, firma_sichtbar, person_holen, person_sichtbar

router = APIRouter(tags=["Personen und Ansprechpartner"])
RECHT_BEARBEITEN = "firma.bearbeiten"
bearbeiten = recht_erforderlich(RECHT_BEARBEITEN)
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "Recht firma.bearbeiten fehlt"},
    404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar (R-02)"},
}


def _text(wert: str | None) -> str | None:
    if wert is None:
        return None
    wert = wert.strip()
    return wert or None


def _name(p: Person) -> str:
    return personenname((p.titel, p.vorname, p.nachname))


def _beschaeftigung_ausgabe(sitzung: Session, b: Beschaeftigung, firma: Firma, defs: dict | None = None) -> BeschaeftigungAusgabe:
    return BeschaeftigungAusgabe(
        **zf.ausgeben(sitzung, "beschaeftigung", b.zusatzfelder, defs),
        id=b.id,
        person_id=b.person_id,
        firma=FirmaKurz(id=firma.id, name=firma.name),
        funktion=b.funktion,
        abteilung=b.abteilung,
        telefon=b.telefon,
        email=b.email,
        ist_hauptkontakt=b.ist_hauptkontakt,
        von=b.von,
        bis=b.bis,
        aktuell=b.bis is None,
    )


def person_ausgeben(sitzung: Session, angemeldet: Angemeldet, p: Person) -> PersonAusgabe:
    zeilen = sitzung.execute(
        select(Beschaeftigung, Firma)
        .join(Firma, Firma.id == Beschaeftigung.firma_id)
        .where(Beschaeftigung.person_id == p.id, firma_sichtbar(angemeldet, Beschaeftigung.firma_id))
        .order_by(Beschaeftigung.bis.is_not(None), Beschaeftigung.bis.desc(), Beschaeftigung.id)
    ).all()
    defs = zf.definitionen(sitzung, "beschaeftigung")
    return PersonAusgabe(
        id=p.id,
        anrede=p.anrede,
        titel=p.titel,
        vorname=p.vorname,
        nachname=p.nachname,
        name=_name(p),
        mobil=p.mobil,
        notiz=p.notiz,
        werbung_erlaubt=p.werbung_erlaubt,
        werbung_einwilligung_am=p.werbung_einwilligung_am,
        werbung_widerspruch_am=p.werbung_widerspruch_am,
        anonymisiert_am=p.anonymisiert_am,
        beschaeftigungen=[_beschaeftigung_ausgabe(sitzung, b, f, defs) for b, f in zeilen],
        erstellt_am=p.erstellt_am,
        geaendert_am=p.geaendert_am,
        **zf.ausgeben(sitzung, "person", p.zusatzfelder),
    )


def _aktiv_bei(sitzung: Session, person_id: int, firma_id: int) -> Beschaeftigung | None:
    return sitzung.scalars(
        select(Beschaeftigung).where(
            Beschaeftigung.person_id == person_id, Beschaeftigung.firma_id == firma_id, Beschaeftigung.bis.is_(None)
        )
    ).first()


def _beschaeftigung_anlegen(sitzung: Session, angemeldet: Angemeldet, person_id: int, daten: dict, praefix: str = "") -> Beschaeftigung:
    firma_holen(sitzung, angemeldet, daten["firma_id"])  # 404, wenn nicht sichtbar [R-02]
    # [R-03] Formular-Weg (POST /personen, /beschaeftigungen, /firmenwechsel): Pflicht wird geprüft
    zusatz = zf.pruefen(sitzung, "beschaeftigung", daten.get("zusatzfelder"), None, formular=True, praefix=praefix)
    if _aktiv_bei(sitzung, person_id, daten["firma_id"]):
        raise ApiFehler(
            409,
            "beschaeftigung_vorhanden",
            "Die Person ist bei dieser Firma bereits als Ansprechpartner eingetragen.",
            {"firma_id": daten["firma_id"]},
        )
    b = Beschaeftigung(
        person_id=person_id,
        firma_id=daten["firma_id"],
        funktion=_text(daten.get("funktion")),
        abteilung=_text(daten.get("abteilung")),
        telefon=daten.get("telefon"),
        email=_text(daten.get("email")),
        ist_hauptkontakt=bool(daten.get("ist_hauptkontakt") or False),
        von=daten.get("von"),
        zusatzfelder=zusatz,
    )
    sitzung.add(b)
    sitzung.flush()
    return b


# ---------------------------------------------------------------- Ansprechpartner einer Firma [K-05]


@router.get(
    "/firmen/{firma_id}/ansprechpartner",
    response_model=list[AnsprechpartnerAusgabe],
    summary="Ansprechpartner einer Firma",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_ansprechpartner(
    firma_id: int,
    ehemalige: bool = Query(default=False, description="auch beendete Beschäftigungen (K-07)"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-05] Beliebig viele Ansprechpartner je Firma. Hauptkontakt zuerst, dann nach Nachname."""
    firma_holen(sitzung, angemeldet, firma_id)
    q = (
        select(Beschaeftigung, Person)
        .join(Person, Person.id == Beschaeftigung.person_id)
        .where(Beschaeftigung.firma_id == firma_id)
        .order_by(
            Beschaeftigung.bis.is_not(None),
            Beschaeftigung.ist_hauptkontakt.desc(),
            Person.nachname,
            Person.vorname,
            Beschaeftigung.id,
        )
    )
    if not ehemalige:
        q = q.where(Beschaeftigung.bis.is_(None))
    defs = zf.definitionen(sitzung, "beschaeftigung")
    return [
        AnsprechpartnerAusgabe(
            beschaeftigung_id=b.id,
            person=PersonKurz(id=p.id, name=_name(p)),
            anrede=p.anrede,
            titel=p.titel,
            vorname=p.vorname,
            nachname=p.nachname,
            mobil=p.mobil,
            funktion=b.funktion,
            abteilung=b.abteilung,
            telefon=b.telefon,
            email=b.email,
            ist_hauptkontakt=b.ist_hauptkontakt,
            von=b.von,
            bis=b.bis,
            aktuell=b.bis is None,
            zusatzfelder=zf.ausgeben(sitzung, "beschaeftigung", b.zusatzfelder, defs)["zusatzfelder"],
        )
        for b, p in sitzung.execute(q).all()
    ]


# ---------------------------------------------------------------- Personen [K-05]


@router.get("/personen", response_model=Seite[PersonAusgabe], summary="Personen suchen", responses=FEHLER)
def get_personen(
    suche: str | None = Query(default=None, description="Teil des Namens"),
    firma_id: int | None = Query(default=None, description="nur Personen mit (aktueller oder früherer) Beschäftigung dort"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-05] [R-02] Sichtbar sind Personen mit Beschäftigung bei einer sichtbaren Firma."""
    q = select(Person).where(person_sichtbar(angemeldet))
    if suche and suche.strip():
        norm = sitzung.scalar(select(func.personenname_normalisieren("", suche)))
        q = q.where(or_(Person.name_normalisiert.contains(norm), Person.nachname.ilike(f"%{suche.strip()}%")))
    if firma_id is not None:
        q = q.where(Person.id.in_(select(Beschaeftigung.person_id).where(Beschaeftigung.firma_id == firma_id)))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    personen = sitzung.scalars(
        q.order_by(Person.nachname, Person.vorname, Person.id).offset((seite - 1) * pro_seite).limit(pro_seite)
    ).all()
    return Seite[PersonAusgabe](
        eintraege=[person_ausgeben(sitzung, angemeldet, p) for p in personen], gesamt=gesamt, seite=seite, pro_seite=pro_seite
    )


@router.post(
    "/personen",
    response_model=PersonAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Person anlegen (optional gleich als Ansprechpartner)",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler}},
)
def post_person(eingabe: PersonNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[K-05] Neue Person. Mit `beschaeftigung` wird sie gleich Ansprechpartner der Firma."""
    zusatz = zf.pruefen(sitzung, "person", eingabe.zusatzfelder, None, formular=True)  # [R-03]
    p = Person(
        anrede=_text(eingabe.anrede),
        titel=_text(eingabe.titel),
        vorname=_text(eingabe.vorname),
        nachname=eingabe.nachname.strip(),
        mobil=eingabe.mobil,
        notiz=_text(eingabe.notiz),
        erstellt_von=angemeldet.benutzer.id,
        zusatzfelder=zusatz,
    )
    if not p.nachname:
        raise ApiFehler(422, "validierung", "Der Nachname darf nicht leer sein.", {"feld": "nachname"})
    sitzung.add(p)
    sitzung.flush()
    if eingabe.beschaeftigung is not None:
        _beschaeftigung_anlegen(sitzung, angemeldet, p.id, eingabe.beschaeftigung.model_dump(), praefix="beschaeftigung.")
    sitzung.commit()
    sitzung.refresh(p)
    return person_ausgeben(sitzung, angemeldet, p)


@router.get(
    "/personen/{person_id}",
    response_model=PersonAusgabe,
    summary="Eine Person",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_person(person_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-05] [K-07] Mit aktuellen und früheren Beschäftigungen."""
    return person_ausgeben(sitzung, angemeldet, person_holen(sitzung, angemeldet, person_id))


@router.patch("/personen/{person_id}", response_model=PersonAusgabe, summary="Person ändern", responses=FEHLER_SCHREIBEN)
def patch_person(
    person_id: int,
    eingabe: PersonAenderung,
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-05] Teiländerung der personenbezogenen Daten (Mobilnummer wandert mit, K-07)."""
    p = person_holen(sitzung, angemeldet, person_id)
    daten = eingabe.model_dump(exclude_unset=True)
    zusatz = daten.pop("zusatzfelder", None)
    if zusatz is not None:  # [R-03] je Schlüssel zusammenführen
        p.zusatzfelder = zf.pruefen(sitzung, "person", zusatz, p.zusatzfelder, formular=True)
    if "nachname" in daten and not (daten["nachname"] or "").strip():
        raise ApiFehler(422, "validierung", "Der Nachname darf nicht leer sein.", {"feld": "nachname"})
    if "werbung_erlaubt" in daten:  # [K-19] Einwilligung bzw. Widerspruch mit Zeitpunkt
        erlaubt = daten.pop("werbung_erlaubt")
        if erlaubt is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "werbung_erlaubt"})
        if erlaubt and not p.werbung_erlaubt:
            p.werbung_erlaubt, p.werbung_einwilligung_am, p.werbung_widerspruch_am = True, datetime.now(UTC), None
        elif not erlaubt and (p.werbung_erlaubt or p.werbung_widerspruch_am is None):
            p.werbung_erlaubt, p.werbung_widerspruch_am = False, datetime.now(UTC)
    for feld, wert in daten.items():
        setattr(p, feld, wert if feld == "mobil" else _text(wert))
    sitzung.commit()
    sitzung.refresh(p)
    return person_ausgeben(sitzung, angemeldet, p)


@router.delete(
    "/personen/{person_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Falsch angelegte Person löschen",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "person_in_verwendung"}},
)
def delete_person(person_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[K-05] Nur für versehentlich angelegte Personen ohne Verlauf und andere Bezüge. Personen mit
    Geschichte werden nicht gelöscht (Firmenwechsel: K-07; Löschung nach DSGVO: T-06)."""
    p = person_holen(sitzung, angemeldet, person_id)
    try:
        sitzung.delete(p)
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        raise ApiFehler(
            409,
            "person_in_verwendung",
            "Die Person ist mit Verlauf oder anderen Daten verknüpft und kann nicht gelöscht werden.",
            {"person_id": person_id},
        ) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- Beschäftigungen [K-05] [K-07]


@router.post(
    "/personen/{person_id}/beschaeftigungen",
    response_model=BeschaeftigungAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Person einer Firma als Ansprechpartner zuordnen",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "beschaeftigung_vorhanden"}},
)
def post_beschaeftigung(
    person_id: int,
    eingabe: BeschaeftigungNeu,
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-05] Eine Person kann gleichzeitig bei mehreren Firmen Ansprechpartner sein."""
    person_holen(sitzung, angemeldet, person_id)
    b = _beschaeftigung_anlegen(sitzung, angemeldet, person_id, eingabe.model_dump())
    sitzung.commit()
    sitzung.refresh(b)
    return _beschaeftigung_ausgabe(sitzung, b, sitzung.get(Firma, b.firma_id))


@router.patch(
    "/beschaeftigungen/{beschaeftigung_id}",
    response_model=BeschaeftigungAusgabe,
    summary="Beschäftigung ändern oder beenden",
    responses=FEHLER_SCHREIBEN,
)
def patch_beschaeftigung(
    beschaeftigung_id: int,
    eingabe: BeschaeftigungAenderung,
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-05] [K-07] Funktion, Durchwahl usw. ändern; `bis` setzen beendet die Beschäftigung."""
    b = sitzung.get(Beschaeftigung, beschaeftigung_id)
    if b is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Beschäftigung wurde nicht gefunden.")
    firma = firma_holen(sitzung, angemeldet, b.firma_id)
    daten = eingabe.model_dump(exclude_unset=True)
    zusatz = daten.pop("zusatzfelder", None)
    if zusatz is not None:  # [R-03] je Schlüssel zusammenführen
        daten["zusatzfelder"] = zf.pruefen(sitzung, "beschaeftigung", zusatz, b.zusatzfelder, formular=True)
    if "ist_hauptkontakt" in daten and daten["ist_hauptkontakt"] is None:
        raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "ist_hauptkontakt"})
    von = daten.get("von", b.von)
    bis = daten.get("bis", b.bis)
    if von and bis and bis < von:
        raise ApiFehler(422, "zeitraum_ungueltig", "Das Ende liegt vor dem Beginn.", {"von": str(von), "bis": str(bis)})
    if "bis" in daten and daten["bis"] is None and b.bis is not None and _aktiv_bei(sitzung, b.person_id, b.firma_id):
        raise ApiFehler(409, "beschaeftigung_vorhanden", "Bei dieser Firma gibt es schon eine aktuelle Beschäftigung.")
    for feld, wert in daten.items():
        setattr(b, feld, _text(wert) if feld in ("funktion", "abteilung", "email") else wert)
    sitzung.commit()
    sitzung.refresh(b)
    return _beschaeftigung_ausgabe(sitzung, b, firma)


@router.post(
    "/personen/{person_id}/firmenwechsel",
    response_model=PersonAusgabe,
    summary="Ansprechpartner wechselt die Firma",
    responses={
        **FEHLER_SCHREIBEN,
        409: {"model": Fehler, "description": "beschaeftigung_vorhanden (bei der neuen Firma schon aktuell)"},
        422: {
            "model": Fehler,
            "description": "keine_aktuelle_beschaeftigung, beschaeftigung_angeben, gleiche_firma, zeitraum_ungueltig",
        },
    },
)
def post_firmenwechsel(
    person_id: int,
    eingabe: FirmenwechselEingabe,
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-07] Die Person geht zur neuen Firma mit (dieselbe person-Zeile, Mobilnummer bleibt).
    Die alte Beschäftigung bekommt `bis` = Wechseldatum, bei der neuen Firma entsteht eine neue
    Beschäftigung ab diesem Datum. Verlaufseinträge behalten ihre firma_id und bleiben bei der
    alten Firma."""
    p = person_holen(sitzung, angemeldet, person_id)
    datum = eingabe.datum or date.today()
    aktuelle = sitzung.scalars(
        select(Beschaeftigung).where(Beschaeftigung.person_id == p.id, Beschaeftigung.bis.is_(None))
    ).all()
    if eingabe.beschaeftigung_id is not None:
        alt = next((b for b in aktuelle if b.id == eingabe.beschaeftigung_id), None)
        if alt is None:
            raise ApiFehler(
                422,
                "keine_aktuelle_beschaeftigung",
                "Diese Beschäftigung gehört nicht zur Person oder ist bereits beendet.",
                {"beschaeftigung_id": eingabe.beschaeftigung_id},
            )
    elif len(aktuelle) == 1:
        alt = aktuelle[0]
    elif not aktuelle:
        raise ApiFehler(
            422,
            "keine_aktuelle_beschaeftigung",
            "Die Person hat keine aktuelle Beschäftigung. Bitte eine neue Beschäftigung anlegen.",
        )
    else:
        raise ApiFehler(
            422,
            "beschaeftigung_angeben",
            "Die Person ist bei mehreren Firmen tätig. Bitte angeben, welche Beschäftigung endet.",
            {"beschaeftigungen": [b.id for b in aktuelle]},
        )
    firma_holen(sitzung, angemeldet, alt.firma_id)
    if alt.firma_id == eingabe.neue_firma_id:
        raise ApiFehler(422, "gleiche_firma", "Die neue Firma ist dieselbe wie die bisherige.")
    if alt.von and datum < alt.von:
        raise ApiFehler(
            422, "zeitraum_ungueltig", "Das Wechseldatum liegt vor dem Beginn der bisherigen Beschäftigung.", {"von": str(alt.von)}
        )
    alt.bis = datum
    neu = eingabe.model_dump(exclude={"neue_firma_id", "beschaeftigung_id", "datum"})
    _beschaeftigung_anlegen(sitzung, angemeldet, p.id, {**neu, "firma_id": eingabe.neue_firma_id, "von": datum})
    sitzung.commit()
    sitzung.refresh(p)
    return person_ausgeben(sitzung, angemeldet, p)

