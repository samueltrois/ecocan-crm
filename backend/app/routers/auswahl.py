"""Auswahllisten lesen und verwalten [R-03] [T-04] [K-01] [K-08] [K-11] [K-12] (docs/architektur.md 11.3, 14.4).

Die Oberfläche braucht die Werte für Firmentyp, Kundenstatus, A/B/C, Lead-Quelle usw.
Neue Werte (R-03, docs/architektur.md 11.3): direkt nur mit felder.verwalten
(POST /auswahllisten/{liste}/werte); alle anderen schlagen vor (POST /auswahllisten/{liste}/vorschlaege),
daraus wird eine Freigabe vom Typ auswahlwert_anlage.

Block R (14.4), alles mit felder.verwalten: neue Liste, Liste umbenennen (nicht Systemlisten), Wert ändern
(Bezeichnung, Übersetzungen, Sortierung, aktiv), Reihenfolge. code und liste eines Werts sind fest (Trigger aus 0008),
Systemwerte bleiben aktiv, in kundenstatus (K-09) und projektphase (P-03) ist die Reihenfolge fest. Kein DELETE (405).
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler, trigger_fehler
from app.modelle import Auswahlliste, Auswahlwert
from app.rechte import RECHT_FELDER_VERWALTEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import AuswahllisteAusgabe, AuswahlwertAusgabe, WertKurz

router = APIRouter(tags=["Auswahllisten"])


@router.get(
    "/auswahllisten",
    response_model=list[AuswahllisteAusgabe],
    summary="Alle Auswahllisten mit Werten",
    responses={401: {"model": Fehler}},
)
def get_auswahllisten(
    nur_aktive: bool = Query(default=True, description="inaktive Werte ausblenden"),
    _: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [T-04] Listen (code, bezeichnung) mit Werten, sortiert nach `sortierung`.
    `uebersetzungen` enthält weitere Sprachen, z. B. {"it": "..."}."""
    q = select(Auswahlwert).order_by(Auswahlwert.liste, Auswahlwert.sortierung, Auswahlwert.code)
    if nur_aktive:
        q = q.where(Auswahlwert.aktiv.is_(True))
    werte: dict[str, list[AuswahlwertAusgabe]] = {}
    for w in sitzung.scalars(q):
        werte.setdefault(w.liste, []).append(
            AuswahlwertAusgabe(
                id=w.id,
                code=w.code,
                bezeichnung=w.bezeichnung,
                uebersetzungen=w.uebersetzungen or {},
                sortierung=w.sortierung,
                aktiv=w.aktiv,
                system=w.system,
                merkmale=w.merkmale or {},
            )
        )
    return [
        AuswahllisteAusgabe(
            code=l.code, bezeichnung=l.bezeichnung, erweiterbar=l.erweiterbar, system=l.system, werte=werte.get(l.code, [])
        )
        for l in sitzung.scalars(select(Auswahlliste).order_by(Auswahlliste.code))
    ]


class WertNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bezeichnung: str = Field(min_length=1, max_length=200)
    sortierung: int | None = None


class WertVorschlag(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bezeichnung: str = Field(min_length=1, max_length=200)


class WertMitId(WertKurz):
    id: int


class WertVorschlagErgebnis(BaseModel):
    ergebnis: Literal["vorhanden", "angelegt", "freigabe"]
    wert: WertMitId | None
    freigabe_id: int | None


def _erweiterbare_liste(sitzung: Session, liste: str) -> Auswahlliste:
    l = sitzung.get(Auswahlliste, liste)
    if l is None:
        raise ApiFehler(404, "nicht_gefunden", "Diese Auswahlliste gibt es nicht.", {"liste": liste})
    if not l.erweiterbar:
        raise ApiFehler(422, "liste_nicht_erweiterbar", "Diese Auswahlliste lässt keine neuen Werte zu.", {"liste": liste})
    return l


def _name(roh: str) -> str:
    name = " ".join(roh.split())
    if not name:
        raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", {"feld": "bezeichnung"})
    return name


@router.post(
    "/auswahllisten/{liste}/werte",
    response_model=AuswahlwertAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Neuen Auswahlwert anlegen",
    responses={
        401: {"model": Fehler}, 403: {"model": Fehler, "description": "felder.verwalten fehlt"}, 404: {"model": Fehler},
        409: {"model": Fehler, "description": "auswahlwert_doppelt"}, 422: {"model": Fehler, "description": "liste_nicht_erweiterbar, validierung"},
    },
)
def post_wert(
    liste: str,
    eingabe: WertNeu,
    _: Angemeldet = Depends(recht_erforderlich(RECHT_FELDER_VERWALTEN)),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [P-01] [P-07] [P-17] Nur mit felder.verwalten. Gleicher Name (Groß/Klein, Akzente, Leerzeichen
    egal) -> 409 auswahlwert_doppelt."""
    from app.projekt_dienst import _norm_sql, auswahlwert_anlegen, wert_gleichen_namens

    _erweiterbare_liste(sitzung, liste)
    name = _name(eingabe.bezeichnung)
    sitzung.execute(select(func.pg_advisory_xact_lock(func.hashtext(func.concat("auswahlwert:", liste, ":", _norm_sql(name))))))
    vorhanden = wert_gleichen_namens(sitzung, liste, name)
    if vorhanden is not None:
        raise ApiFehler(409, "auswahlwert_doppelt", "Diesen Wert gibt es in der Liste schon.", {"auswahlwert_id": vorhanden.id, "code": vorhanden.code})
    w = auswahlwert_anlegen(sitzung, liste, name)
    if eingabe.sortierung is not None:
        w.sortierung = eingabe.sortierung
    sitzung.commit()
    sitzung.refresh(w)
    return AuswahlwertAusgabe(id=w.id, code=w.code, bezeichnung=w.bezeichnung, uebersetzungen=w.uebersetzungen or {},
                              sortierung=w.sortierung, aktiv=w.aktiv, system=w.system, merkmale=w.merkmale or {})


@router.post(
    "/auswahllisten/{liste}/vorschlaege",
    response_model=WertVorschlagErgebnis,
    summary="Neuen Auswahlwert vorschlagen",
    responses={401: {"model": Fehler}, 404: {"model": Fehler}, 422: {"model": Fehler, "description": "liste_nicht_erweiterbar, validierung"}},
)
def post_vorschlag(
    liste: str,
    eingabe: WertVorschlag,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [P-01] (11.3, Punkt 5) Vorhandener Wert gleichen Namens -> „vorhanden“; mit felder.verwalten
    -> „angelegt“; sonst Freigabe auswahlwert_anlage (je Liste und Name nur eine offene) -> „freigabe“."""
    from app.projekt_dienst import wert_vorschlagen

    _erweiterbare_liste(sitzung, liste)
    ergebnis, wert, freigabe = wert_vorschlagen(sitzung, angemeldet, liste, _name(eingabe.bezeichnung))
    sitzung.commit()
    return WertVorschlagErgebnis(
        ergebnis=ergebnis,
        wert=WertMitId(id=wert.id, code=wert.code, bezeichnung=wert.bezeichnung) if wert else None,
        freigabe_id=freigabe.id if freigabe else None,
    )


# ---------------------------------------------------------------- Verwalten [R-03] [T-04] (14.4)

REIHENFOLGE_FEST = ("kundenstatus", "projektphase")  # K-09 „Angebote zuerst“, P-03 Ablauf der Phasen
verwalten = recht_erforderlich(RECHT_FELDER_VERWALTEN)
FEHLER_VERWALTEN = {401: {"model": Fehler}, 403: {"model": Fehler, "description": "felder.verwalten fehlt"}, 404: {"model": Fehler}}


class ListeNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=40)
    bezeichnung: str = Field(min_length=1, max_length=200)


class ListeAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bezeichnung: str = Field(min_length=1, max_length=200)


class WertAenderung(BaseModel):
    """code und liste sind nicht änderbar (unbekannte Felder -> 422 validierung)."""

    model_config = ConfigDict(extra="forbid")
    bezeichnung: str | None = Field(default=None, min_length=1, max_length=200)
    uebersetzungen: dict[str, str] | None = None
    sortierung: int | None = None
    aktiv: bool | None = None


class Reihenfolge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[int] = Field(description="alle Werte der Liste (auch inaktive) in neuer Reihenfolge; sortierung = 10, 20, 30 …")


class AuswahlwertVerwendet(AuswahlwertAusgabe):
    anzahl_verwendet: int = Field(description="Datensätze mit diesem Wert (Fachspalten und eigene Felder)")


def _wert_ausgabe(w: Auswahlwert) -> AuswahlwertAusgabe:
    return AuswahlwertAusgabe(id=w.id, code=w.code, bezeichnung=w.bezeichnung, uebersetzungen=w.uebersetzungen or {},
                              sortierung=w.sortierung, aktiv=w.aktiv, system=w.system, merkmale=w.merkmale or {})


def _liste_ausgabe(sitzung: Session, l: Auswahlliste) -> AuswahllisteAusgabe:
    werte = sitzung.scalars(select(Auswahlwert).where(Auswahlwert.liste == l.code).order_by(Auswahlwert.sortierung, Auswahlwert.code))
    return AuswahllisteAusgabe(code=l.code, bezeichnung=l.bezeichnung, erweiterbar=l.erweiterbar, system=l.system,
                               werte=[_wert_ausgabe(w) for w in werte])


def _liste_holen(sitzung: Session, liste: str) -> Auswahlliste:
    l = sitzung.get(Auswahlliste, liste)
    if l is None:
        raise ApiFehler(404, "nicht_gefunden", "Diese Auswahlliste gibt es nicht.", {"liste": liste})
    return l


def _speichern(sitzung: Session) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        raise (trigger_fehler(e) or e) from e


def anzahl_verwendet(sitzung: Session, w: Auswahlwert) -> int:
    """[R-03] Datensätze mit diesem Wert: alle Fremdschlüssel-Spalten auf auswahlwert (Fachspalten, auch firma_typ)
    plus eigene Felder mit dieser Liste."""
    fach = sitzung.execute(
        text(
            "SELECT coalesce(sum((xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I WHERE %I = %s', "
            "cl.relname, att.attname, CAST(:id AS bigint)), false, true, '')))[1]::text::bigint), 0) "
            "FROM pg_constraint c JOIN pg_class cl ON cl.oid = c.conrelid "
            "JOIN pg_attribute att ON att.attrelid = c.conrelid AND att.attnum = c.conkey[1] "
            "WHERE c.contype = 'f' AND c.confrelid = 'auswahlwert'::regclass"
        ),
        {"id": w.id},
    ).scalar_one()
    from app.zusatzfelder import anzahl_mit_code

    return int(fach) + anzahl_mit_code(sitzung, w.liste, w.code)


@router.post("/auswahllisten", response_model=AuswahllisteAusgabe, status_code=status.HTTP_201_CREATED, summary="Neue Auswahlliste",
             responses={**FEHLER_VERWALTEN, 409: {"model": Fehler, "description": "liste_vorhanden"}})
def post_liste(eingabe: ListeNeu, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-03] Für eigene Felder vom Typ auswahl/mehrfachauswahl. erweiterbar = true, system = false."""
    if sitzung.get(Auswahlliste, eingabe.code) is not None:
        raise ApiFehler(409, "liste_vorhanden", "Diese Auswahlliste gibt es schon.", {"liste": eingabe.code})
    l = Auswahlliste(code=eingabe.code, bezeichnung=_name(eingabe.bezeichnung), erweiterbar=True, system=False)
    sitzung.add(l)
    _speichern(sitzung)
    return _liste_ausgabe(sitzung, l)


@router.patch("/auswahllisten/{liste}", response_model=AuswahllisteAusgabe, summary="Auswahlliste umbenennen",
              responses={**FEHLER_VERWALTEN, 409: {"model": Fehler, "description": "systemwert_gesperrt (Systemliste)"}})
def patch_liste(liste: str, eingabe: ListeAenderung, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-03] Nur die Bezeichnung; Systemlisten (vom Programm genutzt) nicht."""
    l = _liste_holen(sitzung, liste)
    if l.system:
        raise ApiFehler(409, "systemwert_gesperrt", "Systemlisten können nicht umbenannt werden.", {"liste": liste})
    l.bezeichnung = _name(eingabe.bezeichnung)
    _speichern(sitzung)
    return _liste_ausgabe(sitzung, l)


@router.patch("/auswahllisten/{liste}/werte/{wert_id}", response_model=AuswahlwertVerwendet, summary="Auswahlwert ändern",
              responses={**FEHLER_VERWALTEN, 409: {"model": Fehler, "description": "auswahlwert_doppelt, systemwert_gesperrt, reihenfolge_fest"}})
def patch_wert(liste: str, wert_id: int, eingabe: WertAenderung, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-03] [T-04] Bezeichnung (Dublettenprüfung wie beim Anlegen), Übersetzungen, Sortierung, aktiv. Systemwerte:
    nur Bezeichnung und Übersetzungen (Deaktivieren 409). Deaktivieren eines benutzten Werts ist erlaubt; vorhandene
    Datensätze behalten ihn, neu wählen geht nicht mehr."""
    from app.projekt_dienst import _norm_sql, wert_gleichen_namens

    _liste_holen(sitzung, liste)
    w = sitzung.get(Auswahlwert, wert_id)
    if w is None or w.liste != liste:
        raise ApiFehler(404, "nicht_gefunden", "Diesen Wert gibt es in der Liste nicht.", {"liste": liste, "wert_id": wert_id})
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("bezeichnung", "uebersetzungen", "sortierung", "aktiv"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    if daten.get("aktiv") is False and w.system:
        raise ApiFehler(409, "systemwert_gesperrt", "Systemwerte werden vom Programm genutzt und können nicht deaktiviert werden.",
                        {"wert_id": w.id, "code": w.code})
    if "sortierung" in daten and daten["sortierung"] != w.sortierung and liste in REIHENFOLGE_FEST:
        raise ApiFehler(409, "reihenfolge_fest", "Die Reihenfolge dieser Liste ist fest vorgegeben.", {"liste": liste})
    if "bezeichnung" in daten:
        name = _name(daten["bezeichnung"])
        sitzung.execute(select(func.pg_advisory_xact_lock(func.hashtext(func.concat("auswahlwert:", liste, ":", _norm_sql(name))))))
        gleich = wert_gleichen_namens(sitzung, liste, name)
        if gleich is not None and gleich.id != w.id:
            raise ApiFehler(409, "auswahlwert_doppelt", "Diesen Wert gibt es in der Liste schon.", {"auswahlwert_id": gleich.id, "code": gleich.code})
        daten["bezeichnung"] = name
    for feld, wert in daten.items():
        setattr(w, feld, wert)
    _speichern(sitzung)
    sitzung.refresh(w)
    return AuswahlwertVerwendet(**_wert_ausgabe(w).model_dump(), anzahl_verwendet=anzahl_verwendet(sitzung, w))


@router.put("/auswahllisten/{liste}/reihenfolge", response_model=AuswahllisteAusgabe, summary="Reihenfolge der Werte festlegen",
            responses={**FEHLER_VERWALTEN, 409: {"model": Fehler, "description": "reihenfolge_fest"},
                       422: {"model": Fehler, "description": "validierung (nicht genau alle Werte der Liste)"}})
def put_reihenfolge(liste: str, eingabe: Reihenfolge, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[R-03] Alle Werte der Liste (auch inaktive) in neuer Reihenfolge; vergibt sortierung 10, 20, 30 …"""
    l = _liste_holen(sitzung, liste)
    if liste in REIHENFOLGE_FEST:
        raise ApiFehler(409, "reihenfolge_fest", "Die Reihenfolge dieser Liste ist fest vorgegeben.", {"liste": liste})
    werte = {w.id: w for w in sitzung.scalars(select(Auswahlwert).where(Auswahlwert.liste == liste))}
    if len(eingabe.ids) != len(set(eingabe.ids)) or set(eingabe.ids) != set(werte):
        raise ApiFehler(422, "validierung", "Bitte genau alle Werte der Liste angeben.",
                        [{"feld": "ids", "fehler": "nicht_vollstaendig", "hinweis": "Jeder Wert der Liste genau einmal."}])
    for i, wid in enumerate(eingabe.ids, start=1):
        werte[wid].sortierung = i * 10
    _speichern(sitzung)
    return _liste_ausgabe(sitzung, l)
