"""Benutzer- und Rechteverwaltung [R-01] [R-02] [R-03].

Alle Endpunkte verlangen das Recht benutzer.verwalten. Jede Änderung landet per Trigger
im Änderungsprotokoll mit dem angemeldeten Benutzer [T-06].
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Benutzer, BenutzerRecht, Recht, Rollenvorlage, RollenvorlageRecht, Team
from app.rechte import RECHT_BENUTZER_VERWALTEN, Angemeldet, recht_erforderlich, wirksame_rechte
from app.schemas import (
    BenutzerAenderung,
    BenutzerAusgabe,
    BenutzerAuswahl,
    BenutzerNeu,
    Fehler,
    RechtAbweichung,
    RechtAusgabe,
    RechteEingabe,
    RollenvorlageAusgabe,
    RollenvorlageKurz,
)
from app.sicherheit import passwort_hashen

router = APIRouter(tags=["Benutzer und Rechte"])
verwalten = recht_erforderlich(RECHT_BENUTZER_VERWALTEN)
FEHLER = {
    401: {"model": Fehler, "description": "nicht angemeldet"},
    403: {"model": Fehler, "description": "Recht benutzer.verwalten fehlt"},
}


def _ausgabe(sitzung: Session, b: Benutzer) -> BenutzerAusgabe:
    abw = sitzung.scalars(
        select(BenutzerRecht).where(BenutzerRecht.benutzer_id == b.id).order_by(BenutzerRecht.recht_code)
    ).all()
    return BenutzerAusgabe(
        id=b.id,
        kuerzel=b.kuerzel,
        vorname=b.vorname,
        nachname=b.nachname,
        name=b.name,
        email=b.email,
        rollenvorlage=RollenvorlageKurz(code=b.rollenvorlage.code, bezeichnung=b.rollenvorlage.bezeichnung),
        team_id=b.team_id,
        ist_verkaeufer=b.ist_verkaeufer,
        nebenstelle=b.nebenstelle,
        sprache=b.sprache,
        aktiv=b.aktiv,
        hat_login=b.passwort_hash is not None,
        abweichungen=[RechtAbweichung(recht_code=a.recht_code, erlaubt=a.erlaubt) for a in abw],
        rechte=wirksame_rechte(sitzung, b.id),
    )


def _rollenvorlage(sitzung: Session, code: str) -> Rollenvorlage:
    vorlage = sitzung.scalars(select(Rollenvorlage).where(Rollenvorlage.code == code)).first()
    if vorlage is None:
        raise ApiFehler(422, "rollenvorlage_unbekannt", "Diese Rollenvorlage gibt es nicht.", {"rollenvorlage": code})
    return vorlage


def _team_pruefen(sitzung: Session, team_id: int | None) -> None:
    if team_id is not None and sitzung.get(Team, team_id) is None:
        raise ApiFehler(422, "team_unbekannt", "Dieses Team gibt es nicht.", {"team_id": team_id})


def _eindeutig_pruefen(sitzung: Session, kuerzel: str | None, email: str | None, ausser_id: int | None = None) -> None:
    if kuerzel is not None:
        q = select(Benutzer.id).where(Benutzer.kuerzel == kuerzel)
        if ausser_id:
            q = q.where(Benutzer.id != ausser_id)
        if sitzung.scalars(q).first():
            raise ApiFehler(409, "kuerzel_vergeben", "Dieses Kürzel ist bereits vergeben.", {"kuerzel": kuerzel})
    if email is not None:
        q = select(Benutzer.id).where(func.lower(Benutzer.email) == email.lower())
        if ausser_id:
            q = q.where(Benutzer.id != ausser_id)
        if sitzung.scalars(q).first():
            raise ApiFehler(409, "email_vergeben", "Diese E-Mail-Adresse ist bereits vergeben.", {"email": email})


def _benutzer_holen(sitzung: Session, benutzer_id: int) -> Benutzer:
    b = sitzung.get(Benutzer, benutzer_id)
    if b is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Benutzer wurde nicht gefunden.")
    return b


@router.get("/benutzer", response_model=list[BenutzerAusgabe], summary="Alle Benutzer", responses=FEHLER)
def get_benutzer(_: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-01] Benutzer mit Rollenvorlage, Abweichungen und wirksamen Rechten."""
    alle = sitzung.scalars(select(Benutzer).order_by(Benutzer.nachname, Benutzer.vorname)).all()
    return [_ausgabe(sitzung, b) for b in alle]


@router.get(
    "/benutzer/auswahl",
    response_model=list[BenutzerAuswahl],
    summary="Benutzer zur Auswahl (z. B. Betreuer)",
    responses={401: {"model": Fehler, "description": "nicht angemeldet"}},
)
def get_benutzer_auswahl(
    alle: bool = False,
    _: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-02] [K-09] Für alle angemeldeten Personen: aktive Benutzer mit id, name, kuerzel und
    ist_verkaeufer, z. B. für die Auswahl des Betreuers. `alle=true` zeigt auch inaktive (z. B.
    ehemalige Mitarbeiter aus dem Import, für Filter). Keine Rechte, keine E-Mail-Adressen."""
    q = select(Benutzer).order_by(Benutzer.nachname, Benutzer.vorname, Benutzer.id)
    if not alle:
        q = q.where(Benutzer.aktiv.is_(True))
    return [
        BenutzerAuswahl(id=b.id, kuerzel=b.kuerzel, name=b.name, ist_verkaeufer=b.ist_verkaeufer, aktiv=b.aktiv)
        for b in sitzung.scalars(q)
    ]


@router.get("/benutzer/{benutzer_id}", response_model=BenutzerAusgabe, summary="Ein Benutzer", responses=FEHLER)
def get_ein_benutzer(benutzer_id: int, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-01]"""
    return _ausgabe(sitzung, _benutzer_holen(sitzung, benutzer_id))


@router.post(
    "/benutzer",
    response_model=BenutzerAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Benutzer anlegen",
    responses={**FEHLER, 409: {"model": Fehler, "description": "Kürzel oder E-Mail vergeben"}},
)
def post_benutzer(eingabe: BenutzerNeu, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-01] Neuer Benutzer mit Rollenvorlage. Ohne Passwort kein Login (z. B. Kürzel aus dem Import)."""
    kuerzel = eingabe.kuerzel.upper()
    email = eingabe.email.lower() if eingabe.email else None
    _eindeutig_pruefen(sitzung, kuerzel, email)
    _team_pruefen(sitzung, eingabe.team_id)
    vorlage = _rollenvorlage(sitzung, eingabe.rollenvorlage)
    b = Benutzer(
        kuerzel=kuerzel,
        vorname=eingabe.vorname.strip(),
        nachname=eingabe.nachname.strip(),
        email=email,
        passwort_hash=passwort_hashen(eingabe.passwort) if eingabe.passwort else None,
        rollenvorlage_id=vorlage.id,
        team_id=eingabe.team_id,
        ist_verkaeufer=eingabe.ist_verkaeufer,
        nebenstelle=eingabe.nebenstelle,
        sprache=eingabe.sprache,
        aktiv=eingabe.aktiv,
    )
    sitzung.add(b)
    sitzung.commit()
    sitzung.refresh(b)
    return _ausgabe(sitzung, b)


@router.patch(
    "/benutzer/{benutzer_id}",
    response_model=BenutzerAusgabe,
    summary="Benutzer ändern",
    responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler}},
)
def patch_benutzer(
    benutzer_id: int,
    eingabe: BenutzerAenderung,
    angemeldet: Angemeldet = Depends(verwalten),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-01] Teiländerung. Nur übergebene Felder werden geändert."""
    b = _benutzer_holen(sitzung, benutzer_id)
    daten = eingabe.model_dump(exclude_unset=True)
    if daten.get("aktiv") is False and b.id == angemeldet.benutzer.id:
        raise ApiFehler(409, "selbst_deaktivieren", "Sie können sich nicht selbst deaktivieren.")
    if "kuerzel" in daten and daten["kuerzel"] is not None:
        daten["kuerzel"] = daten["kuerzel"].upper()
    if "email" in daten and daten["email"] is not None:
        daten["email"] = str(daten["email"]).lower()
    _eindeutig_pruefen(sitzung, daten.get("kuerzel"), daten.get("email"), ausser_id=b.id)
    if "team_id" in daten:
        _team_pruefen(sitzung, daten["team_id"])
    for pflicht in ("kuerzel", "vorname", "nachname", "rollenvorlage", "ist_verkaeufer", "sprache", "aktiv"):
        if pflicht in daten and daten[pflicht] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": pflicht})
    if "rollenvorlage" in daten:
        b.rollenvorlage_id = _rollenvorlage(sitzung, daten.pop("rollenvorlage")).id
    if "passwort" in daten:
        pw = daten.pop("passwort")
        b.passwort_hash = passwort_hashen(pw) if pw else None
    for feld, wert in daten.items():
        setattr(b, feld, wert.strip() if isinstance(wert, str) and feld in ("vorname", "nachname") else wert)
    sitzung.commit()
    sitzung.expire(b, ["rollenvorlage"])
    return _ausgabe(sitzung, b)


@router.put(
    "/benutzer/{benutzer_id}/rechte",
    response_model=BenutzerAusgabe,
    summary="Rechte einer Person festlegen (Abweichungen von der Rollenvorlage)",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def put_rechte(
    benutzer_id: int,
    eingabe: RechteEingabe,
    _: Angemeldet = Depends(verwalten),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-01] [R-02] [R-03] Ersetzt alle Abweichungen. `erlaubt=false` entzieht ein Recht der Vorlage
    (z. B. preise.ek_sehen, firma.lesen_alle), `erlaubt=true` gibt ein zusätzliches Recht
    (z. B. felder.verwalten)."""
    b = _benutzer_holen(sitzung, benutzer_id)
    codes = [a.recht_code for a in eingabe.abweichungen]
    if len(set(codes)) != len(codes):
        raise ApiFehler(422, "recht_doppelt", "Ein Recht darf nur einmal vorkommen.")
    bekannt = set(sitzung.scalars(select(Recht.code)).all())
    unbekannt = sorted(set(codes) - bekannt)
    if unbekannt:
        raise ApiFehler(422, "recht_unbekannt", "Diese Rechte gibt es nicht.", {"rechte": unbekannt})
    sitzung.execute(delete(BenutzerRecht).where(BenutzerRecht.benutzer_id == b.id))
    for a in eingabe.abweichungen:
        sitzung.add(BenutzerRecht(benutzer_id=b.id, recht_code=a.recht_code, erlaubt=a.erlaubt))
    sitzung.commit()
    return _ausgabe(sitzung, b)


@router.get("/rollenvorlagen", response_model=list[RollenvorlageAusgabe], summary="Rollenvorlagen", responses=FEHLER)
def get_rollenvorlagen(_: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-01] Geschäftsführung, Verkauf, Innendienst/Technik, Externe Akquise mit ihren Rechten."""
    vorlagen = sitzung.scalars(select(Rollenvorlage).order_by(Rollenvorlage.id)).all()
    zuordnung: dict[int, list[str]] = {}
    for rr in sitzung.scalars(select(RollenvorlageRecht).order_by(RollenvorlageRecht.recht_code)):
        zuordnung.setdefault(rr.rollenvorlage_id, []).append(rr.recht_code)
    return [
        RollenvorlageAusgabe(id=v.id, code=v.code, bezeichnung=v.bezeichnung, rechte=zuordnung.get(v.id, []))
        for v in vorlagen
    ]


@router.get("/rechte", response_model=list[RechtAusgabe], summary="Katalog der Einzelrechte", responses=FEHLER)
def get_rechte(_: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-01] [R-02] [R-03] Alle Rechte mit Bezeichnung und Kennungen."""
    return sitzung.scalars(select(Recht).order_by(Recht.code)).all()
