"""Einstellungen lesen und ändern [P-08] [P-09] [P-16] [P-18] [P-19] [A-03] [A-08] [T-06].

Ab 0005: mindestmarge_pct 0 … 100 und nicht null (422 wert_pflicht), nachfass_tage als aufsteigende
Liste 1 … 365, angebot_gueltig_tage 1 … 365, angebot_oeffnung_verfolgen true/false.

* GET /einstellungen, GET /einstellungen/{schluessel}: angemeldet
* PATCH /einstellungen/{schluessel}: Recht einstellungen.verwalten. Auch ein unveränderter Wert
  wird gespeichert (UPDATE ohne ORM-Abkürzung), damit der Startwert als bestätigt gilt
  (geaendert_von über den Zeitstempel-Trigger, Protokoll T-06; docs/architektur.md 11.2).
"""

import json
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_projekte_b import EinstellungAenderung, EinstellungAusgabe

router = APIRouter(tags=["Einstellungen"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
verwalten = recht_erforderlich("einstellungen.verwalten")

# Schlüssel -> (Typ, Minimum, Maximum)
TYPEN: dict[str, tuple[str, float | None, float | None]] = {
    "ampel_rot_ab_ueberfaellig": ("int", 1, None),
    "wiedervorlage_warnung_tage": ("int", 0, None),
    "garantie_monate_standard": ("int", 0, None),
    "nachfass_tage": ("liste_auf", 1, 365),               # [A-08] Stufen, aufsteigend (ab 0005, 12.12)
    "backup_aufbewahrung_tage": ("int", 1, None),
    "mindestmarge_pct": ("zahl", 0, 100),                 # [A-03] nicht null (12.4)
    "co2_faktor_g_kwh_standard": ("zahl", 0, None),
    "ki_bewertung_nachts": ("bool", None, None),
    "foerderung_erinnerung_tage": ("liste", 0, 365),   # [P-17] Liste ganzer Zahlen (11.11)
    "garantie_erinnerung_tage": ("int", 0, None),       # [P-18]
    "angebot_gueltig_tage": ("int", 1, 365),            # [A-08] (12.6, Frage 23)
    "angebot_oeffnung_verfolgen": ("bool", None, None),  # [A-08] (12.12)
    "auswertung_ist_basis": ("auswahl", None, None),     # [W-01] [W-02] (15.1, Frage 4)
}
# Typ auswahl: erlaubte Werte je Schlüssel [W-01] [W-02]
AUSWAHL: dict[str, list[str]] = {"auswertung_ist_basis": ["auftragseingang", "rechnung"]}
# [A-03] Ohne Mindestmarge bräuchte jedes Angebot eine Freigabe (fail closed, 12.4); null ist nicht erlaubt.
PFLICHT = {"mindestmarge_pct", "auswertung_ist_basis"}   # [W-01] Ist-Basis nie null (15.1)


def _pruefen(schluessel: str, wert):
    if wert is None and schluessel in PFLICHT:
        raise ApiFehler(422, "wert_pflicht", "Diese Einstellung braucht einen Wert.", {"feld": "wert", "schluessel": schluessel})
    if wert is None or schluessel not in TYPEN:
        return wert
    typ, mini, maxi = TYPEN[schluessel]

    def fehler():
        return ApiFehler(422, "validierung", "Der Wert passt nicht zu dieser Einstellung.", {"feld": "wert", "schluessel": schluessel})

    if typ == "auswahl":
        if not isinstance(wert, str) or wert not in AUSWAHL[schluessel]:
            raise ApiFehler(422, "validierung", "Der Wert passt nicht zu dieser Einstellung.",
                            {"feld": "wert", "schluessel": schluessel, "erlaubt": AUSWAHL[schluessel]})
        return wert
    if typ == "bool":
        if not isinstance(wert, bool):
            raise fehler()
        return wert
    if typ in ("liste", "liste_auf"):
        if not isinstance(wert, list) or not wert or any(isinstance(n, bool) or not isinstance(n, int) or n < mini or n > maxi for n in wert):
            raise fehler()
        if len(set(wert)) != len(wert):
            raise fehler()
        return sorted(wert, reverse=typ == "liste")
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise fehler()
    if typ == "int":
        if isinstance(wert, float):
            if not wert.is_integer():
                raise fehler()
            wert = int(wert)
    if (mini is not None and wert < mini) or (maxi is not None and wert > maxi):
        raise fehler()
    return wert


TYP_NAME = {"int": "ganzzahl", "zahl": "dezimal", "bool": "bool", "liste": "liste_ganzzahl", "liste_auf": "liste_ganzzahl", "auswahl": "auswahl"}


def _aus(sitzung: Session, z) -> EinstellungAusgabe:
    typ, mini, maxi = TYPEN.get(z["schluessel"], ("text", None, None))
    wert = z["wert"]
    if isinstance(wert, Decimal):
        wert = float(wert)
    return EinstellungAusgabe(
        schluessel=z["schluessel"],
        wert=wert,
        beschreibung=z["beschreibung"],
        kennungen=z["kennungen"],
        geaendert_am=z["geaendert_am"],
        geaendert_von=benutzer_kurz(sitzung, z["geaendert_von"]),
        startwert_unbestaetigt=z["wert"] is not None and z["geaendert_von"] is None,
        typ=TYP_NAME.get(typ, "text"),
        min=mini,
        max=maxi,
        werte=AUSWAHL.get(z["schluessel"]),
    )


def _laden(sitzung: Session, schluessel: str):
    z = sitzung.execute(text("SELECT * FROM einstellung WHERE schluessel = :s"), {"s": schluessel}).mappings().first()
    if z is None:
        raise ApiFehler(404, "nicht_gefunden", "Diese Einstellung gibt es nicht.", {"schluessel": schluessel})
    return z


@router.get("/einstellungen", response_model=list[EinstellungAusgabe], summary="Alle Einstellungen", responses=FEHLER)
def get_einstellungen(_: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-09] [P-08] Einstellungen mit Hinweis „Startwert – noch nicht bestätigt“ (startwert_unbestaetigt)."""
    zeilen = sitzung.execute(text("SELECT * FROM einstellung ORDER BY schluessel")).mappings().all()
    return [_aus(sitzung, z) for z in zeilen]


@router.get(
    "/einstellungen/{schluessel}", response_model=EinstellungAusgabe, summary="Eine Einstellung", responses={**FEHLER, 404: {"model": Fehler}}
)
def get_einstellung(schluessel: str, _: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    return _aus(sitzung, _laden(sitzung, schluessel))


@router.patch(
    "/einstellungen/{schluessel}",
    response_model=EinstellungAusgabe,
    summary="Einstellung ändern oder Startwert bestätigen",
    responses={**FEHLER, 403: {"model": Fehler}, 404: {"model": Fehler}, 422: {"model": Fehler, "description": "validierung"}},
)
def patch_einstellung(
    schluessel: str, eingabe: EinstellungAenderung, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)
):
    """[P-09] z. B. Ampel-Schwelle; [P-08] Warnfrist. Typprüfung je Schlüssel, null = nicht festgelegt."""
    _laden(sitzung, schluessel)
    wert = _pruefen(schluessel, eingabe.wert)
    sitzung.execute(
        text("UPDATE einstellung SET wert = CAST(:w AS jsonb) WHERE schluessel = :s"),
        {"w": None if wert is None else json.dumps(wert), "s": schluessel},
    )
    sitzung.commit()
    return _aus(sitzung, _laden(sitzung, schluessel))
