"""Benutzer- und Rechteverwaltung [R-01] [R-02] [R-03].

Alle Endpunkte verlangen das Recht benutzer.verwalten. Jede Änderung landet per Trigger
im Änderungsprotokoll mit dem angemeldeten Benutzer [T-06].
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler, trigger_fehler
from app.modelle import Benutzer, BenutzerRecht, Recht, Rollenvorlage, RollenvorlageRecht, Team, Zugangstoken
from app.rechte import RECHT_BENUTZER_VERWALTEN, Angemeldet, recht_erforderlich, wirksame_rechte
from app.schemas import (
    BenutzerAenderung,
    BenutzerAusgabe,
    BenutzerAuswahl,
    BenutzerKurzAusgabe,
    BenutzerNeu,
    Fehler,
    RechtAbweichung,
    RechtAusgabe,
    RechtDetail,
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


def _vorlage_rechte(sitzung: Session, vorlage_id: int) -> set[str]:
    return set(sitzung.scalars(select(RollenvorlageRecht.recht_code).where(RollenvorlageRecht.rollenvorlage_id == vorlage_id)))


def _abweichungen(sitzung: Session, benutzer_id: int) -> dict[str, bool]:
    return {a.recht_code: a.erlaubt for a in sitzung.scalars(select(BenutzerRecht).where(BenutzerRecht.benutzer_id == benutzer_id))}


def _ist_admin(aktiv: bool, hat_login: bool, vorlage: set[str], abw: dict[str, bool]) -> bool:
    """[R-01] (14.2) Admin = aktiv, mit Login und benutzer.verwalten wirksam (Vorlage ohne Entzug oder Zusatz)."""
    if not aktiv or not hat_login:
        return False
    return abw.get(RECHT_BENUTZER_VERWALTEN, RECHT_BENUTZER_VERWALTEN in vorlage)


def _andere_admins(sitzung: Session, benutzer_id: int) -> int:
    return sitzung.execute(
        text(
            "SELECT count(*) FROM benutzer b WHERE b.id <> :b AND b.aktiv AND b.passwort_hash IS NOT NULL AND EXISTS "
            "(SELECT 1 FROM v_benutzer_recht v WHERE v.benutzer_id = b.id AND v.recht_code = 'benutzer.verwalten')"
        ),
        {"b": benutzer_id},
    ).scalar_one()


def _admin_sperre(sitzung: Session) -> None:
    """[R-01] Dieselbe Sperre wie der Trigger aus 0008, damit zwei gleichzeitige Entzüge nacheinander geprüft werden."""
    sitzung.execute(text("SELECT pg_advisory_xact_lock(hashtext('ecocan:letzter_admin'))"))


def _letzter_admin(grund: str, benutzer_id: int) -> ApiFehler:
    return ApiFehler(
        409, "letzter_admin", "Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können.",
        {"grund": grund, "benutzer_id": benutzer_id},
    )


def _speichern(sitzung: Session, grund: str, benutzer_id: int) -> None:
    """commit(); der verzögerte Trigger admin_schutz_trg meldet sich erst hier (409 letzter_admin mit details.grund)."""
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        fehler = trigger_fehler(e, {"grund": grund, "benutzer_id": benutzer_id})
        raise (fehler or e) from e


def _token_widerrufen(sitzung: Session, benutzer_id: int, ausser_token_id: int | None = None) -> None:
    """[R-01] Alle Zugangstoken (Sitzung, API, MCP) der Person widerrufen, außer der laufenden Sitzung."""
    q = update(Zugangstoken).where(Zugangstoken.benutzer_id == benutzer_id, Zugangstoken.widerrufen_am.is_(None))
    if ausser_token_id is not None:
        q = q.where(Zugangstoken.id != ausser_token_id)
    sitzung.execute(q.values(widerrufen_am=func.now()))


def _ausgabe(sitzung: Session, b: Benutzer, hinweise: list[str] | None = None) -> BenutzerAusgabe:
    abw = _abweichungen(sitzung, b.id)
    vorlage = _vorlage_rechte(sitzung, b.rollenvorlage_id)
    wirksam = wirksame_rechte(sitzung, b.id)
    admin = RECHT_BENUTZER_VERWALTEN in wirksam and b.aktiv and b.passwort_hash is not None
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
        abweichungen=[RechtAbweichung(recht_code=c, erlaubt=e) for c, e in sorted(abw.items())],
        rechte=wirksam,
        ist_letzter_admin=bool(admin and _andere_admins(sitzung, b.id) == 0),
        rechte_detail=[
            RechtDetail(code=r.code, bezeichnung=r.bezeichnung, kennungen=r.kennungen, vorlage=r.code in vorlage,
                        abweichung=abw.get(r.code), wirksam=r.code in wirksam)
            for r in sitzung.scalars(select(Recht).order_by(Recht.code))
        ],
        hinweise=hinweise or [],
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
def get_benutzer(
    aktiv: bool | None = Query(default=None, description="nur aktive bzw. inaktive"),
    hat_login: bool | None = Query(default=None, description="false = ohne Login (z. B. ehemalige Mitarbeiter aus dem Import)"),
    _: Angemeldet = Depends(verwalten),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-01] Benutzer mit Rollenvorlage, Abweichungen, wirksamen Rechten und rechte_detail."""
    q = select(Benutzer).order_by(Benutzer.nachname, Benutzer.vorname, Benutzer.id)
    if aktiv is not None:
        q = q.where(Benutzer.aktiv.is_(aktiv))
    if hat_login is not None:
        q = q.where(Benutzer.passwort_hash.is_not(None) if hat_login else Benutzer.passwort_hash.is_(None))
    alle = sitzung.scalars(q).all()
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
    responses={
        **FEHLER, 404: {"model": Fehler},
        409: {"model": Fehler, "description": "selbst_deaktivieren, letzter_admin (details.grund, benutzer_id), kuerzel_vergeben, email_vergeben"},
    },
)
def patch_benutzer(
    benutzer_id: int,
    eingabe: BenutzerAenderung,
    angemeldet: Angemeldet = Depends(verwalten),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-01] Teiländerung. Nur übergebene Felder werden geändert.

    * Letzter Admin (14.2): Deaktivieren, Login entfernen (`passwort: null`) und Wechsel auf eine Vorlage ohne
      benutzer.verwalten sind gesperrt, wenn danach keine aktive Person mit Login das Recht hat (409 letzter_admin),
      auch wenn die Person sich selbst ändert.
    * Vorlage wechseln: Abweichungen bleiben; danach überflüssige werden gelöscht (Hinweis abweichungen_bereinigt).
    * Deaktivieren, Login entfernen, Passwort setzen: alle Token der Person werden widerrufen (die eigene laufende
      Sitzung bleibt)."""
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
    hinweise: list[str] = []
    grund = "deaktivieren"
    if {"aktiv", "passwort", "rollenvorlage"} & set(daten):
        # [R-01] (14.2) erst sperren, dann prüfen: zwei gleichzeitige Änderungen sehen sich nacheinander
        _admin_sperre(sitzung)
        war_admin = _war_admin(sitzung, b)
        abw = _abweichungen(sitzung, b.id)
        neue_vorlage = _rollenvorlage(sitzung, daten["rollenvorlage"]) if "rollenvorlage" in daten else b.rollenvorlage
        vorlage_neu = _vorlage_rechte(sitzung, neue_vorlage.id)
        ueberfluessig: list[str] = []
        if neue_vorlage.id != b.rollenvorlage_id:
            # Abweichungen bleiben; nach dem Wechsel überflüssige werden entfernt (wirksame Rechte ändern sich dadurch nicht)
            ueberfluessig = sorted(c for c, erlaubt in abw.items() if erlaubt == (c in vorlage_neu))
            for c in ueberfluessig:
                del abw[c]
        aktiv_neu = daten.get("aktiv", b.aktiv)
        login_neu = bool(daten["passwort"]) if "passwort" in daten else b.passwort_hash is not None
        if not aktiv_neu:
            grund = "deaktivieren"
        elif not login_neu:
            grund = "login_entfernen"
        else:
            grund = "rollenvorlage"
        if war_admin and not _ist_admin(aktiv_neu, login_neu, vorlage_neu, abw) and _andere_admins(sitzung, b.id) == 0:
            raise _letzter_admin(grund, b.id)
        if ueberfluessig:
            sitzung.execute(delete(BenutzerRecht).where(BenutzerRecht.benutzer_id == b.id, BenutzerRecht.recht_code.in_(ueberfluessig)))
            hinweise.append("abweichungen_bereinigt:" + ",".join(ueberfluessig))
        if "rollenvorlage" in daten:
            b.rollenvorlage_id = neue_vorlage.id
        daten.pop("rollenvorlage", None)
    if "passwort" in daten:
        pw = daten.pop("passwort")
        b.passwort_hash = passwort_hashen(pw) if pw else None
        # [R-01] neues Passwort oder Login entfernt: alle Token widerrufen; ändert die Person sich selbst, bleibt ihre Sitzung
        _token_widerrufen(sitzung, b.id, angemeldet.token_id if b.id == angemeldet.benutzer.id else None)
    if daten.get("aktiv") is False and b.aktiv:
        _token_widerrufen(sitzung, b.id)
    for feld, wert in daten.items():
        setattr(b, feld, wert.strip() if isinstance(wert, str) and feld in ("vorname", "nachname") else wert)
    _speichern(sitzung, grund, b.id)
    sitzung.expire(b, ["rollenvorlage"])
    return _ausgabe(sitzung, b, hinweise)


def _war_admin(sitzung: Session, b: Benutzer) -> bool:
    """Ist die Person (Stand in der Datenbank vor dieser Änderung) Admin?"""
    return bool(sitzung.execute(
        text("SELECT b.aktiv AND b.passwort_hash IS NOT NULL AND EXISTS (SELECT 1 FROM v_benutzer_recht v "
             "WHERE v.benutzer_id = b.id AND v.recht_code = 'benutzer.verwalten') FROM benutzer b WHERE b.id = :b"),
        {"b": b.id},
    ).scalar())


@router.put(
    "/benutzer/{benutzer_id}/rechte",
    response_model=BenutzerAusgabe,
    summary="Rechte einer Person festlegen (Abweichungen von der Rollenvorlage)",
    responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "letzter_admin (details.grund = recht_entzogen)"},
               422: {"model": Fehler, "description": "recht_unbekannt, recht_doppelt"}},
)
def put_rechte(
    benutzer_id: int,
    eingabe: RechteEingabe,
    _: Angemeldet = Depends(verwalten),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-01] [R-02] [R-03] Ersetzt alle Abweichungen. `erlaubt=false` entzieht ein Recht der Vorlage
    (z. B. preise.ek_sehen, firma.lesen_alle), `erlaubt=true` gibt ein zusätzliches Recht
    (z. B. felder.verwalten). Gespeichert werden nur echte Abweichungen; überflüssige Einträge (Zusatz zu einem Recht der
    Vorlage, Entzug eines Rechts außerhalb der Vorlage) werden verworfen (Hinweis abweichung_ueberfluessig:<code>).
    Bleibt danach keine aktive Person mit Login und benutzer.verwalten: 409 letzter_admin."""
    b = _benutzer_holen(sitzung, benutzer_id)
    codes = [a.recht_code for a in eingabe.abweichungen]
    if len(set(codes)) != len(codes):
        raise ApiFehler(422, "recht_doppelt", "Ein Recht darf nur einmal vorkommen.")
    bekannt = set(sitzung.scalars(select(Recht.code)).all())
    unbekannt = sorted(set(codes) - bekannt)
    if unbekannt:
        raise ApiFehler(422, "recht_unbekannt", "Diese Rechte gibt es nicht.", {"rechte": unbekannt})
    _admin_sperre(sitzung)
    vorlage = _vorlage_rechte(sitzung, b.rollenvorlage_id)
    neu = {a.recht_code: a.erlaubt for a in eingabe.abweichungen if a.erlaubt != (a.recht_code in vorlage)}
    hinweise = [f"abweichung_ueberfluessig:{a.recht_code}" for a in eingabe.abweichungen if a.recht_code not in neu]
    if _war_admin(sitzung, b) and not _ist_admin(b.aktiv, b.passwort_hash is not None, vorlage, neu) and _andere_admins(sitzung, b.id) == 0:
        raise _letzter_admin("recht_entzogen", b.id)
    sitzung.execute(delete(BenutzerRecht).where(BenutzerRecht.benutzer_id == b.id))
    for code, erlaubt in neu.items():
        sitzung.add(BenutzerRecht(benutzer_id=b.id, recht_code=code, erlaubt=erlaubt))
    _speichern(sitzung, "recht_entzogen", b.id)
    return _ausgabe(sitzung, b, hinweise)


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


@router.get(
    "/rechte/inhaber",
    response_model=list[BenutzerKurzAusgabe],
    summary="Aktive Personen mit einem wirksamen Recht",
    responses={**FEHLER, 422: {"model": Fehler, "description": "recht_unbekannt"}},
)
def get_rechte_inhaber(
    recht: str = Query(description="Code des Rechts, z. B. felder.verwalten"),
    _: Angemeldet = Depends(verwalten),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-01] [R-03] (14.5) Für den Hinweis „Niemand darf neue Felder und Auswahlwerte anlegen“."""
    if sitzung.get(Recht, recht) is None:
        raise ApiFehler(422, "recht_unbekannt", "Dieses Recht gibt es nicht.", {"rechte": [recht]})
    zeilen = sitzung.scalars(
        select(Benutzer)
        .where(Benutzer.aktiv.is_(True), Benutzer.id.in_(text("SELECT benutzer_id FROM v_benutzer_recht WHERE recht_code = :r")))
        .order_by(Benutzer.nachname, Benutzer.vorname, Benutzer.id),
        {"r": recht},
    )
    return [BenutzerKurzAusgabe(id=b.id, kuerzel=b.kuerzel, name=b.name) for b in zeilen]
