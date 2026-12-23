"""Teams und Soll-Werte [W-01] [W-03] [R-01] [T-06] (Vertrag W1, W2; §15.4, §15.9).

* GET /teams: angemeldet; POST/PATCH/DELETE /teams: benutzer.verwalten. Name eindeutig ohne Groß/Klein und Rand
  (409 team_vorhanden); Löschen nur ohne Mitglieder und Soll-Werte (409 team_in_verwendung mit Anzahlen).
* GET /soll-werte: einstellungen.verwalten oder auswertung.alle; PUT /soll-werte: einstellungen.verwalten.
  Je Monat eine Zeile soll_wert (Kalendermonat); unveränderte Beträge schreiben nichts (kein Protokolleintrag).
* Protokoll: soll_wert und team haben den Protokoll-Trigger seit 0001 (T-06). MCP-Token: schreibend 403 (app.auth).
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auswertung_dienst as ad
from app import bestellung_dienst as bd
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Benutzer, SollWert, Team
from app.rechte import RECHT_BENUTZER_VERWALTEN, RECHT_EINSTELLUNGEN_VERWALTEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_auswertungen import SollEingabe, SollUebersicht, SollZeile, TeamAenderung, TeamAusgabe, TeamNeu

router = APIRouter(tags=["Teams und Soll-Werte"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
verwalten = recht_erforderlich(RECHT_BENUTZER_VERWALTEN)
soll_pflegen = recht_erforderlich(RECHT_EINSTELLUNGEN_VERWALTEN)


# ---------------------------------------------------------------- Teams (W1)


def _team_aus(sitzung: Session, t: Team) -> dict:
    mitglieder = sorted(sitzung.scalars(select(Benutzer).where(Benutzer.team_id == t.id)), key=lambda b: b.kuerzel)
    return {"id": t.id, "name": t.name, "mitglieder": [{"id": b.id, "kuerzel": b.kuerzel, "name": b.name} for b in mitglieder]}


def _team_holen(sitzung: Session, team_id: int) -> Team:
    t = sitzung.get(Team, team_id)
    if t is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Team wurde nicht gefunden.", {"team_id": team_id})
    return t


def _name_frei(sitzung: Session, name: str, ausser_id: int | None = None) -> None:
    q = select(Team.id).where(func.lower(func.btrim(Team.name)) == name.strip().lower())
    if ausser_id is not None:
        q = q.where(Team.id != ausser_id)
    if sitzung.scalar(q) is not None:
        raise ApiFehler(409, "team_vorhanden", "Ein Team mit diesem Namen gibt es schon.", {"feld": "name"})


def _speichern(sitzung: Session) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        if "team_name_lower_uk" in str(e.orig) or "team_name_key" in str(e.orig):
            raise ApiFehler(409, "team_vorhanden", "Ein Team mit diesem Namen gibt es schon.", {"feld": "name"}) from e
        raise


@router.get("/teams", response_model=list[TeamAusgabe], summary="Teams mit Mitgliedern", responses=FEHLER)
def get_teams(_: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[W-03] Teams nach Name, Mitglieder (aktive und inaktive) nach Kürzel."""
    return [_team_aus(sitzung, t) for t in sorted(sitzung.scalars(select(Team)), key=lambda t: t.name.lower())]


@router.post("/teams", response_model=TeamAusgabe, status_code=status.HTTP_201_CREATED, summary="Team anlegen",
             responses={**FEHLER, 403: {"model": Fehler}, 409: {"model": Fehler, "description": "team_vorhanden"}})
def post_team(eingabe: TeamNeu, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[W-03] [R-01] Recht benutzer.verwalten."""
    _name_frei(sitzung, eingabe.name)
    t = Team(name=eingabe.name)
    sitzung.add(t)
    _speichern(sitzung)
    return _team_aus(sitzung, t)


@router.patch("/teams/{team_id}", response_model=TeamAusgabe, summary="Team umbenennen",
              responses={**FEHLER, 403: {"model": Fehler}, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "team_vorhanden"}})
def patch_team(team_id: int, eingabe: TeamAenderung, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    t = _team_holen(sitzung, team_id)
    _name_frei(sitzung, eingabe.name, ausser_id=t.id)
    if t.name != eingabe.name:
        t.name = eingabe.name
        _speichern(sitzung)
    return _team_aus(sitzung, t)


@router.delete("/teams/{team_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Team löschen",
               responses={**FEHLER, 403: {"model": Fehler}, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "team_in_verwendung"}})
def delete_team(team_id: int, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[W-03] [R-01] Nur ohne Mitglieder und Soll-Werte."""
    t = _team_holen(sitzung, team_id)
    benutzer = sitzung.scalar(select(func.count(Benutzer.id)).where(Benutzer.team_id == t.id)) or 0
    soll = sitzung.scalar(select(func.count(SollWert.id)).where(SollWert.team_id == t.id)) or 0
    if benutzer or soll:
        raise ApiFehler(409, "team_in_verwendung", "Das Team hat noch Mitglieder oder Soll-Werte.", {"benutzer": benutzer, "soll_werte": soll})
    sitzung.delete(t)
    sitzung.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- Soll-Werte (W2)


def soll_zeile(sitzung: Session, gj: int, benutzer: Benutzer | None = None, team: Team | None = None) -> dict:
    soll = ad.soll_monate(sitzung, gj, benutzer_id=benutzer.id if benutzer else None, team_id=team.id if team else None)
    monate = [{"monat": f"{j:04d}-{m:02d}", "betrag": ad.rund(soll.get(f"{j:04d}-{m:02d}"))} for j, m in ad.gj_monate(gj)]
    return {
        "gj": gj, "ebene": "verkaeufer" if benutzer else "team" if team else "gesamt",
        "benutzer": {"id": benutzer.id, "kuerzel": benutzer.kuerzel, "name": benutzer.name} if benutzer else None,
        "team": {"id": team.id, "name": team.name} if team else None,
        "monate": monate, "summe": ad.rund(sum(soll.values(), Decimal(0))),
    }


@router.get("/soll-werte", response_model=SollUebersicht, summary="Soll-Werte eines Geschäftsjahres",
            responses={**FEHLER, 403: {"model": Fehler, "description": "weder einstellungen.verwalten noch auswertung.alle"}})
def get_soll_werte(
    gj: int | None = Query(default=None, ge=2000, le=2098, description="Standard: laufendes Geschäftsjahr"),
    ebene: str | None = Query(default=None, pattern="^(gesamt|team|verkaeufer)$"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[W-01] Zeilen gesamt, Teams (Name), Verkäufer (Kürzel; alle aktiven, auch ohne Soll); Summen der Verkäufer- und
    Teamziele als Hinweis neben dem Gesamtziel (Frage 46)."""
    if not (angemeldet.hat(RECHT_EINSTELLUNGEN_VERWALTEN) or angemeldet.hat(ad.RECHT_ALLE)):
        raise ad.keine_berechtigung(ad.RECHT_ALLE)
    gj = bd.geschaeftsjahr_von(stichtag_oder_heute(sitzung, None)) if gj is None else gj
    teams = sorted(sitzung.scalars(select(Team)), key=lambda t: t.name.lower())
    mit_soll = set(sitzung.scalars(select(SollWert.benutzer_id).where(SollWert.geschaeftsjahr == gj, SollWert.benutzer_id.is_not(None))))
    verkaeufer = sorted(
        sitzung.scalars(select(Benutzer).where((Benutzer.ist_verkaeufer & Benutzer.aktiv) | Benutzer.id.in_(mit_soll or {0}))),
        key=lambda b: b.kuerzel,
    )
    zeilen_t = [soll_zeile(sitzung, gj, team=t) for t in teams]
    zeilen_v = [soll_zeile(sitzung, gj, benutzer=b) for b in verkaeufer]
    zeilen = []
    if ebene in (None, "gesamt"):
        zeilen.append(soll_zeile(sitzung, gj))
    if ebene in (None, "team"):
        zeilen += zeilen_t
    if ebene in (None, "verkaeufer"):
        zeilen += zeilen_v
    return {"gj": gj, "zeilen": zeilen, "summe_verkaeufer": ad.rund(sum((Decimal(str(z["summe"])) for z in zeilen_v), Decimal(0))),
            "summe_teams": ad.rund(sum((Decimal(str(z["summe"])) for z in zeilen_t), Decimal(0)))}


@router.put("/soll-werte", response_model=SollZeile, summary="Soll-Werte je Monat setzen",
            responses={**FEHLER, 403: {"model": Fehler},
                       422: {"model": Fehler, "description": "validierung, monat_ausserhalb_gj, kein_verkaeufer, benutzer_unbekannt, team_unbekannt"}})
def put_soll_werte(eingabe: SollEingabe, _: Angemeldet = Depends(soll_pflegen), sitzung: Session = Depends(db_sitzung)):
    """[W-01] Setzt nur die gesendeten Monate; betrag null löscht den Monat. Unveränderte Beträge schreiben nichts."""
    if eingabe.benutzer_id is not None and eingabe.team_id is not None:
        raise ad.validierung("Bitte höchstens eines von benutzer_id und team_id angeben.", {"feld": "team_id"})
    benutzer = team = None
    if eingabe.benutzer_id is not None:
        benutzer = ad.benutzer_pruefen(sitzung, eingabe.benutzer_id)
        if not benutzer.ist_verkaeufer:
            raise ApiFehler(422, "kein_verkaeufer", "Soll-Werte gibt es nur für Verkäufer.", {"benutzer_id": benutzer.id})
    if eingabe.team_id is not None:
        team = ad.team_pruefen(sitzung, eingabe.team_id)
    erlaubt = {f"{j:04d}-{m:02d}": m for j, m in ad.gj_monate(eingabe.gj)}
    gesehen: set[str] = set()
    for i, mo in enumerate(eingabe.monate):
        if mo.monat in gesehen:
            raise ad.validierung("Ein Monat ist doppelt angegeben.", {"feld": f"monate[{i}].monat", "monat": mo.monat})
        gesehen.add(mo.monat)
        if mo.monat not in erlaubt:
            raise ApiFehler(422, "monat_ausserhalb_gj", "Der Monat liegt nicht im Geschäftsjahr (Juli bis Juni).",
                            {"monat": mo.monat, "gj": eingabe.gj})
        if mo.betrag is not None and Decimal(str(mo.betrag)).as_tuple().exponent < -2:
            raise ad.validierung("Höchstens zwei Nachkommastellen.", {"feld": f"monate[{i}].betrag"})
    for mo in eingabe.monate:
        q = select(SollWert).where(SollWert.geschaeftsjahr == eingabe.gj, SollWert.monat == erlaubt[mo.monat])
        q = q.where(SollWert.benutzer_id == eingabe.benutzer_id if benutzer else SollWert.benutzer_id.is_(None))
        q = q.where(SollWert.team_id == eingabe.team_id if team else SollWert.team_id.is_(None))
        vorhanden = sitzung.scalars(q).first()
        if mo.betrag is None:
            if vorhanden is not None:
                sitzung.delete(vorhanden)
            continue
        betrag = Decimal(str(mo.betrag)).quantize(ad.CENT)
        if vorhanden is None:
            sitzung.add(SollWert(geschaeftsjahr=eingabe.gj, monat=erlaubt[mo.monat], benutzer_id=eingabe.benutzer_id,
                                 team_id=eingabe.team_id, betrag=betrag))
        elif Decimal(vorhanden.betrag) != betrag:
            vorhanden.betrag = betrag
    sitzung.commit()
    return soll_zeile(sitzung, eingabe.gj, benutzer=benutzer, team=team)
