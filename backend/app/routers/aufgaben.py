"""Aufgaben und Termine je Projekt und/oder Firma [P-14] [R-01] [R-02].

* Schreiben: projekt.bearbeiten, wenn die Aufgabe an einem Projekt hängt, sonst firma.bearbeiten
  (docs/architektur.md 11.9); geprüft für den Stand nach der Änderung.
* Sichtbar: Projekt sichtbar oder Firma sichtbar oder man ist selbst verantwortlich.
* outlook_* nur lesen. [P-15] Löschen und Wechsel des Verantwortlichen löschen den Outlook-Eintrag im
  (alten) Kalender direkt nach dem Commit; schlägt das fehl, holt der Abgleich-Job es nach (11.7).
"""

from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import Date, case, cast, func, or_, select
from sqlalchemy.orm import Session

from app.ausgabe import personenname
from app.auth import angemeldeter_benutzer
from app.config import einstellungen
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Aufgabe, Benutzer, Firma, Person, Projekt
from app.rechte import RECHT_PROJEKT_BEARBEITEN, Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.schemas_personen import FirmaKurz, PersonKurz
from app.schemas_projekte_b import AufgabeAenderung, AufgabeAusgabe, AufgabeNeu, ProjektKurz
from app.sichtbarkeit import firma_ist_sichtbar, firma_sichtbar, person_sichtbar, projekt_sichtbar

router = APIRouter(tags=["Aufgaben und Termine"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "projekt.bearbeiten (mit Projekt) bzw. firma.bearbeiten (nur Firma) fehlt"},
    404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar"},
    422: {
        "model": Fehler,
        "description": "bezug_fehlt, beginn_fehlt, zeitraum_ungueltig, projekt_unbekannt, firma_unbekannt, person_unbekannt, benutzer_unbekannt, validierung",
    },
}
RECHT_FIRMA_BEARBEITEN = "firma.bearbeiten"
FAELLIG = func.coalesce(Aufgabe.faellig_am, cast(Aufgabe.beginn, Date))


def aufgabe_sichtbar(angemeldet: Angemeldet):
    return or_(
        Aufgabe.verantwortlich_id == angemeldet.benutzer.id,
        Aufgabe.projekt_id.is_not(None) & projekt_sichtbar(angemeldet, Aufgabe.projekt_id),
        Aufgabe.firma_id.is_not(None) & firma_sichtbar(angemeldet, Aufgabe.firma_id),
    )


def _faellig(a: Aufgabe):
    if a.faellig_am:
        return a.faellig_am
    return a.beginn.astimezone(ZoneInfo(einstellungen().zeitzone)).date() if a.beginn else None


def _ausgeben(sitzung: Session, liste: list[Aufgabe], angemeldet: Angemeldet) -> list[AufgabeAusgabe]:
    """[R-02] Verknüpfte Firma, Person und Projekt erscheinen nur, wenn die Person sie sehen darf (sonst null, wie
    erkannt_firma bei Anrufen). Betrifft eigene Aufgaben mit fremder Firma und Aufgaben eines sichtbaren Projekts."""
    if not liste:
        return []
    heute = stichtag_oder_heute(sitzung, None)

    def laden(modell, ids):
        ids = {i for i in ids if i}
        return {x.id: x for x in sitzung.scalars(select(modell).where(modell.id.in_(ids)))} if ids else {}

    def laden_sichtbar(modell, ids, bedingung):
        ids = {i for i in ids if i}
        return {x.id: x for x in sitzung.scalars(select(modell).where(modell.id.in_(ids), bedingung))} if ids else {}

    projekte = laden_sichtbar(Projekt, (a.projekt_id for a in liste), projekt_sichtbar(angemeldet, Projekt.id))
    firmen = laden_sichtbar(Firma, (a.firma_id for a in liste), firma_sichtbar(angemeldet))
    personen = laden_sichtbar(Person, (a.person_id for a in liste), person_sichtbar(angemeldet))
    benutzer = laden(Benutzer, [*(a.verantwortlich_id for a in liste), *(a.erstellt_von for a in liste)])

    def bk(bid):
        b = benutzer.get(bid)
        return BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None

    aus = []
    for a in liste:
        p, f, pe = projekte.get(a.projekt_id), firmen.get(a.firma_id), personen.get(a.person_id)
        faellig = _faellig(a)
        aus.append(
            AufgabeAusgabe(
                id=a.id, art=a.art, titel=a.titel, beschreibung=a.beschreibung, faellig_am=a.faellig_am,
                beginn=a.beginn, ende=a.ende, ort=a.ort, faellig=faellig,
                ueberfaellig=a.erledigt_am is None and faellig is not None and faellig < heute,
                verantwortlich=bk(a.verantwortlich_id),
                projekt=ProjektKurz(id=p.id, nummer=p.nummer, name=p.name) if p else None,
                firma=FirmaKurz(id=f.id, name=f.name) if f else None,
                person=PersonKurz(id=pe.id, name=personenname((pe.titel, pe.vorname, pe.nachname))) if pe else None,
                erledigt_am=a.erledigt_am, erledigt=a.erledigt_am is not None,
                outlook_event_id=a.outlook_event_id, outlook_sync_am=a.outlook_sync_am,
                erstellt_am=a.erstellt_am, erstellt_von=bk(a.erstellt_von), geaendert_am=a.geaendert_am,
            )
        )
    return aus


def _holen(sitzung: Session, angemeldet: Angemeldet, aid: int) -> Aufgabe:
    a = sitzung.scalars(select(Aufgabe).where(Aufgabe.id == aid, aufgabe_sichtbar(angemeldet))).first()
    if a is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Aufgabe wurde nicht gefunden.", {"aufgabe_id": aid})
    return a


def _recht_pruefen(angemeldet: Angemeldet, projekt_id: int | None) -> None:
    recht = RECHT_PROJEKT_BEARBEITEN if projekt_id is not None else RECHT_FIRMA_BEARBEITEN
    if not angemeldet.hat(recht):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": recht})


def _stand_pruefen(sitzung: Session, angemeldet: Angemeldet, stand: dict, geaendert: set[str]) -> None:
    """Regeln auf dem Stand nach der Änderung; Verweise nur prüfen, wenn sie gesendet wurden."""
    if stand["projekt_id"] is None and stand["firma_id"] is None:
        raise ApiFehler(422, "bezug_fehlt", "Bitte ein Projekt oder eine Firma angeben.", {"feld": "projekt_id"})
    _recht_pruefen(angemeldet, stand["projekt_id"])
    if stand["art"] == "termin" and stand["beginn"] is None:
        raise ApiFehler(422, "beginn_fehlt", "Ein Termin braucht einen Beginn.", {"feld": "beginn"})
    if stand["beginn"] is not None and stand["ende"] is not None and stand["ende"] < stand["beginn"]:
        raise ApiFehler(422, "zeitraum_ungueltig", "Das Ende liegt vor dem Beginn.", {"feld": "ende"})
    if "projekt_id" in geaendert and stand["projekt_id"] is not None:
        if sitzung.scalar(select(Projekt.id).where(Projekt.id == stand["projekt_id"], projekt_sichtbar(angemeldet, Projekt.id))) is None:
            raise ApiFehler(422, "projekt_unbekannt", "Dieses Projekt gibt es nicht.", {"feld": "projekt_id", "wert": stand["projekt_id"]})
    if "firma_id" in geaendert and stand["firma_id"] is not None:
        if sitzung.get(Firma, stand["firma_id"]) is None or not firma_ist_sichtbar(sitzung, angemeldet, stand["firma_id"]):
            raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "firma_id", "wert": stand["firma_id"]})
    if "person_id" in geaendert and stand["person_id"] is not None:
        if sitzung.scalar(select(Person.id).where(Person.id == stand["person_id"], person_sichtbar(angemeldet))) is None:
            raise ApiFehler(422, "person_unbekannt", "Diese Person gibt es nicht.", {"feld": "person_id", "wert": stand["person_id"]})
    if "verantwortlich_id" in geaendert:
        b = sitzung.get(Benutzer, stand["verantwortlich_id"]) if stand["verantwortlich_id"] is not None else None
        if b is None or not b.aktiv:
            raise ApiFehler(422, "benutzer_unbekannt", "Diesen Benutzer gibt es nicht.", {"feld": "verantwortlich_id", "wert": stand["verantwortlich_id"]})


FELDER = ("art", "titel", "beschreibung", "faellig_am", "beginn", "ende", "ort", "verantwortlich_id", "projekt_id", "firma_id", "person_id")


def _texte(daten: dict) -> dict:
    for feld in ("titel", "beschreibung", "ort"):
        if feld in daten and daten[feld] is not None:
            daten[feld] = daten[feld].strip() or None
    if "titel" in daten and daten["titel"] is None:
        raise ApiFehler(422, "validierung", "Der Titel darf nicht leer sein.", {"feld": "titel"})
    return daten


@router.get("/aufgaben", response_model=Seite[AufgabeAusgabe], summary="Aufgaben und Termine", responses=FEHLER)
def get_aufgaben(
    meine: bool = Query(default=False, description="nur eigene (verantwortlich)"),
    verantwortlich_id: int | None = None,
    offen: bool | None = Query(default=None, description="true = nicht erledigt, false = erledigt"),
    faellig_bis: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$", description="Datum JJJJ-MM-TT"),
    projekt_id: int | None = None,
    firma_id: int | None = None,
    art: Literal["aufgabe", "termin"] | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-14] [R-02] Offene zuerst, dann nach Fälligkeit (ohne Datum zuletzt)."""
    q = select(Aufgabe).where(aufgabe_sichtbar(angemeldet))
    if meine:
        q = q.where(Aufgabe.verantwortlich_id == angemeldet.benutzer.id)
    if verantwortlich_id is not None:
        q = q.where(Aufgabe.verantwortlich_id == verantwortlich_id)
    if offen is not None:
        q = q.where(Aufgabe.erledigt_am.is_(None) if offen else Aufgabe.erledigt_am.is_not(None))
    if faellig_bis:
        q = q.where(FAELLIG <= cast(faellig_bis, Date))
    if projekt_id is not None:   # [R-02] nicht sichtbares Projekt: leere Liste (bestätigt keine Verknüpfung)
        q = q.where(Aufgabe.projekt_id == projekt_id, projekt_sichtbar(angemeldet, Aufgabe.projekt_id))
    if firma_id is not None:     # [R-02] nicht sichtbare Firma: leere Liste
        q = q.where(Aufgabe.firma_id == firma_id, firma_sichtbar(angemeldet, Aufgabe.firma_id))
    if art:
        q = q.where(Aufgabe.art == art)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    q = q.order_by(case((Aufgabe.erledigt_am.is_(None), 0), else_=1), FAELLIG.asc().nulls_last(), Aufgabe.beginn.asc().nulls_last(), Aufgabe.id)
    zeilen = sitzung.scalars(q.offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[AufgabeAusgabe](eintraege=_ausgeben(sitzung, list(zeilen), angemeldet), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/aufgaben/{aufgabe_id}", response_model=AufgabeAusgabe, summary="Eine Aufgabe", responses={**FEHLER, 404: {"model": Fehler}})
def get_aufgabe(aufgabe_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    return _ausgeben(sitzung, [_holen(sitzung, angemeldet, aufgabe_id)], angemeldet)[0]


@router.post("/aufgaben", response_model=AufgabeAusgabe, status_code=status.HTTP_201_CREATED, summary="Aufgabe oder Termin anlegen", responses=FEHLER_SCHREIBEN)
def post_aufgabe(eingabe: AufgabeNeu, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-14] Je Projekt und/oder Firma, optional Person; Verantwortlicher Standard: man selbst."""
    daten = _texte(eingabe.model_dump())
    if daten["verantwortlich_id"] is None:
        daten["verantwortlich_id"] = angemeldet.benutzer.id
    _stand_pruefen(sitzung, angemeldet, daten, set(daten))
    a = Aufgabe(**{k: daten[k] for k in FELDER}, erstellt_von=angemeldet.benutzer.id)
    sitzung.add(a)
    sitzung.commit()
    sitzung.refresh(a)
    return _ausgeben(sitzung, [a], angemeldet)[0]


@router.patch("/aufgaben/{aufgabe_id}", response_model=AufgabeAusgabe, summary="Aufgabe ändern, erledigen oder wieder öffnen", responses=FEHLER_SCHREIBEN)
def patch_aufgabe(
    aufgabe_id: int, eingabe: AufgabeAenderung, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)
):
    """[P-14] Nur gesendete Felder; `erledigt: false` öffnet wieder."""
    a = _holen(sitzung, angemeldet, aufgabe_id)
    daten = _texte(eingabe.model_dump(exclude_unset=True))
    erledigt = daten.pop("erledigt", None)
    for feld in ("art", "verantwortlich_id"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    _recht_pruefen(angemeldet, a.projekt_id)  # Recht für den bisherigen Stand
    stand = {k: daten.get(k, getattr(a, k)) for k in FELDER}
    _stand_pruefen(sitzung, angemeldet, stand, {k for k in daten if daten[k] != getattr(a, k)})
    alter_kalender = None
    if "verantwortlich_id" in daten and daten["verantwortlich_id"] != a.verantwortlich_id and a.outlook_event_id:
        # [P-15] im alten Kalender löschen, im neuen beim nächsten Abgleich anlegen
        alter_kalender = (a.verantwortlich_id, a.outlook_event_id)
        a.outlook_event_id = a.outlook_aenderung = a.outlook_sync_am = None
    for feld, wert in daten.items():
        if getattr(a, feld) != wert:
            setattr(a, feld, wert)
    if erledigt is True and a.erledigt_am is None:
        a.erledigt_am = datetime.now(UTC)
    elif erledigt is False and a.erledigt_am is not None:
        a.erledigt_am = None
    sitzung.commit()
    if alter_kalender:
        from app.kalender_dienst import eintrag_loeschen

        eintrag_loeschen(sitzung, *alter_kalender)
    sitzung.refresh(a)
    return _ausgeben(sitzung, [a], angemeldet)[0]


@router.delete(
    "/aufgaben/{aufgabe_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Aufgabe oder Termin löschen",
    responses={k: v for k, v in FEHLER_SCHREIBEN.items() if k != 422},
)
def delete_aufgabe(aufgabe_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-14] [P-15] Löscht die Aufgabe (das Änderungsprotokoll behält sie, T-06) und danach den Eintrag im
    Outlook-Kalender des Verantwortlichen. Ist Outlook nicht erreichbar, bleibt es bei 204; der Abgleich holt nach."""
    from app.kalender_dienst import eintrag_loeschen

    a = _holen(sitzung, angemeldet, aufgabe_id)
    _recht_pruefen(angemeldet, a.projekt_id)
    kalender = (a.verantwortlich_id, a.outlook_event_id)
    sitzung.delete(a)
    sitzung.commit()
    eintrag_loeschen(sitzung, *kalender)


@router.post("/aufgaben/{aufgabe_id}/erledigt", response_model=AufgabeAusgabe, summary="Aufgabe erledigen", responses=FEHLER_SCHREIBEN)
def post_erledigt(aufgabe_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-14] Setzt erledigt_am; ein zweiter Aufruf ändert nichts."""
    a = _holen(sitzung, angemeldet, aufgabe_id)
    _recht_pruefen(angemeldet, a.projekt_id)
    if a.erledigt_am is None:
        a.erledigt_am = datetime.now(UTC)
        sitzung.commit()
        sitzung.refresh(a)
    return _ausgeben(sitzung, [a], angemeldet)[0]
