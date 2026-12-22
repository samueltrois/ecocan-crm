"""Wiedervorlagen je Verkäufer [P-08] und Pipeline-Ampel [P-09] [R-02].

* GET /wiedervorlagen: Sicht v_wiedervorlage (offene Projekte), Standard eigene, fällig bis heute,
  überfällige zuerst; nur sichtbare Projekte (R-02)
* GET /auswertungen/pipeline-ampel: Sicht v_pipeline_ampel; auswertung.alle = alle Verkäufer,
  auswertung.eigene = nur die eigene Zeile, sonst 403
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Benutzer
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite, WertKurz
from app.schemas_personen import FirmaKurz
from app.schemas_projekte_b import AmpelZeile, PipelineAmpel, WiedervorlageEintrag
from app.sichtbarkeit import projekt_sichtbar, projekt_t

router = APIRouter(tags=["Wiedervorlagen und Pipeline"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}


def sichtbare_projekte_sql(sitzung: Session, angemeldet: Angemeldet) -> str:
    """[R-02] Unterabfrage der sichtbaren Projekt-IDs als SQL-Text (nur ganze Zahlen als Literale)."""
    q = select(projekt_t.c.id).where(projekt_sichtbar(angemeldet, projekt_t.c.id))
    return str(q.compile(sitzung.get_bind(), compile_kwargs={"literal_binds": True}))


@router.get("/wiedervorlagen", response_model=Seite[WiedervorlageEintrag], summary="Wiedervorlagen je Verkäufer", responses=FEHLER)
def get_wiedervorlagen(
    benutzer: int | None = Query(default=None, description="benutzer.id des Verantwortlichen; Standard: man selbst"),
    alle: bool = Query(default=False, description="true = alle Verantwortlichen"),
    faellig_bis: date | None = Query(default=None, description="Standard: heute"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=100, ge=1, le=500),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-08] Tägliche Liste: offene Projekte mit wiedervorlage_am <= faellig_bis, überfällige zuerst. [R-02]"""
    heute = stichtag_oder_heute(sitzung, None)
    bis = faellig_bis or heute
    sichtbar = sichtbare_projekte_sql(sitzung, angemeldet)
    bedingungen = ["w.wiedervorlage_am <= :bis", f"w.projekt_id IN ({sichtbar})"]
    parameter: dict = {"bis": bis, "heute": heute}
    if not alle:
        bedingungen.append("w.verantwortlich_id = :b")
        parameter["b"] = benutzer if benutzer is not None else angemeldet.benutzer.id
    wo = " AND ".join(bedingungen)
    gesamt = sitzung.execute(text(f"SELECT count(*) FROM v_wiedervorlage w WHERE {wo}"), parameter).scalar_one()
    zeilen = sitzung.execute(
        text(
            "SELECT w.projekt_id, w.nummer, w.name, w.verantwortlich_id, w.wiedervorlage_am, w.wiedervorlage_notiz, "
            "ph.code AS phase_code, ph.bezeichnung AS phase, p.budgetpreis, u.kuerzel, "
            "nullif(trim(concat_ws(' ', u.vorname, u.nachname)), '') AS uname, "
            "(SELECT f.id FROM projekt_beteiligung b JOIN auswahlwert r ON r.id = b.rolle_id AND r.code = 'auftraggeber' "
            "   JOIN firma f ON f.id = b.firma_id WHERE b.projekt_id = w.projekt_id ORDER BY b.id LIMIT 1) AS ag_id "
            f"FROM v_wiedervorlage w JOIN projekt p ON p.id = w.projekt_id JOIN auswahlwert ph ON ph.id = p.phase_id "
            f"LEFT JOIN benutzer u ON u.id = w.verantwortlich_id WHERE {wo} "
            "ORDER BY w.wiedervorlage_am, w.nummer, w.projekt_id LIMIT :limit OFFSET :offset"
        ),
        {**parameter, "limit": pro_seite, "offset": (seite - 1) * pro_seite},
    ).mappings().all()
    firmen = {}
    ag_ids = {z["ag_id"] for z in zeilen if z["ag_id"]}
    if ag_ids:
        firmen = dict(sitzung.execute(text("SELECT id, name FROM firma WHERE id = ANY(:i)"), {"i": list(ag_ids)}).all())
    eintraege = []
    for z in zeilen:
        wv = z["wiedervorlage_am"]
        eintraege.append(
            WiedervorlageEintrag(
                projekt_id=z["projekt_id"],
                nummer=z["nummer"],
                name=z["name"],
                phase=WertKurz(code=z["phase_code"], bezeichnung=z["phase"]),
                verantwortlich=BenutzerKurz(id=z["verantwortlich_id"], kuerzel=z["kuerzel"], name=z["uname"] or z["kuerzel"])
                if z["verantwortlich_id"]
                else None,
                auftraggeber=FirmaKurz(id=z["ag_id"], name=firmen[z["ag_id"]]) if z["ag_id"] else None,
                wiedervorlage_am=wv,
                wiedervorlage_notiz=z["wiedervorlage_notiz"],
                ueberfaellig=wv is not None and wv < heute,
                ueberfaellig_tage=(heute - wv).days if wv else None,
                budgetpreis=z["budgetpreis"],
            )
        )
    return Seite[WiedervorlageEintrag](eintraege=eintraege, gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get(
    "/auswertungen/pipeline-ampel",
    response_model=PipelineAmpel,
    summary="Pipeline-Ampel je Verkäufer",
    responses={**FEHLER, 403: {"model": Fehler, "description": "weder auswertung.alle noch auswertung.eigene"}},
)
def get_pipeline_ampel(
    benutzer: int | None = Query(default=None, description="nur diesen Verkäufer (mit auswertung.alle)"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-09] Anzahl, Volumen und gewichtetes Volumen (Pipeline ohne Auftrag/Lieferung, dazu alle offenen),
    Zahl überfälliger Wiedervorlagen, rot ab einstellung.ampel_rot_ab_ueberfaellig."""
    if angemeldet.hat("auswertung.alle"):
        nur = benutzer
    elif angemeldet.hat("auswertung.eigene"):
        nur = angemeldet.benutzer.id
    else:
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": "auswertung.eigene"})
    schwelle = sitzung.execute(text("SELECT wert #>> '{}' FROM einstellung WHERE schluessel = 'ampel_rot_ab_ueberfaellig'")).scalar()
    zeilen = sitzung.execute(
        text(
            "SELECT a.* FROM v_pipeline_ampel a WHERE (CAST(:b AS bigint) IS NULL OR a.benutzer_id = :b) ORDER BY a.kuerzel"
        ),
        {"b": nur},
    ).mappings().all()
    namen = {b.id: b for b in sitzung.query(Benutzer).filter(Benutzer.id.in_([z["benutzer_id"] for z in zeilen]))} if zeilen else {}
    return PipelineAmpel(
        schwelle_rot=int(schwelle) if schwelle is not None else None,
        verkaeufer=[
            AmpelZeile(
                benutzer=BenutzerKurz(id=z["benutzer_id"], kuerzel=z["kuerzel"], name=namen[z["benutzer_id"]].name),
                anzahl_pipeline=z["anzahl_pipeline"],
                volumen_pipeline=z["volumen_pipeline"],
                volumen_pipeline_gewichtet=z["volumen_pipeline_gewichtet"],
                anzahl_offen=z["anzahl_offen"],
                volumen=z["volumen"],
                volumen_gewichtet=z["volumen_gewichtet"],
                anzahl_ueberfaellig=z["anzahl_ueberfaellig"],
                rot=bool(z["rot"]),
            )
            for z in zeilen
        ],
    )
