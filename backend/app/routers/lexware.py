"""Lexware-Export und Exportprofile [A-01] [A-03] [R-01] [R-02] [T-06] (Architektur 12.11).

* POST /angebote/{id}/export liefert die Datei (CSV oder XLSX nach Profil). Beim ersten Export setzt die API
  exportiert_am; danach sind die Positionen gesperrt (Trigger, 12.6). Jeder Export schreibt eine Zeile in
  lexware_export (Kopfzeile X-Export-Id). Ein zweiter Export nur mit erneut=true.
* Profile lesen: angebot.bearbeiten; anlegen, ändern, löschen: einstellungen.verwalten.
* R-02: Ein Profil mit EK-Quelle exportiert nur, wer preise.ek_sehen hat (403 ek_recht_noetig).
"""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz
from app.angebot_dienst import angebot_holen, ek_recht, flush, kalkulation_roh, marge_pruefen, speichern
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.lexware_export import QUELLEN, dateiname, datei_erzeugen, enthaelt_ek, profil_pruefen
from app.modelle import LexwareExport, LexwareExportprofil
from app.rechte import RECHT_ANGEBOT_BEARBEITEN, RECHT_EINSTELLUNGEN_VERWALTEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler

router = APIRouter(tags=["Lexware-Export"])
bearbeiten = recht_erforderlich(RECHT_ANGEBOT_BEARBEITEN)
verwalten = recht_erforderlich(RECHT_EINSTELLUNGEN_VERWALTEN)
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}, 403: {"model": Fehler, "description": "Recht fehlt"}}
EXPORT_STATUS = ("entwurf", "freigegeben", "versendet", "angenommen")


# ---------------------------------------------------------------- Schemas


class Spalte(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ueberschrift: str = Field(min_length=1)
    quelle: str = Field(description="eine Quelle aus GET /lexware-exportprofile/quellen")
    format: str = Field(default="text", description="text | zahl:N (N = 0..4) | datum | ja_nein")


class ProfilNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    format: str = Field(default="csv", description="csv | xlsx")
    trennzeichen: str = Field(default=";", description="; , | oder Tab")
    dezimaltrenner: str = Field(default=",", pattern=r"^[,.]$")
    zeichensatz: str = Field(default="windows-1252", description="windows-1252 | utf-8 | iso-8859-15")
    kopfzeile: bool = True
    spalten: list[Spalte] = Field(min_length=1)
    ist_standard: bool = False


class ProfilAenderung(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1)
    format: str | None = None
    trennzeichen: str | None = None
    dezimaltrenner: str | None = Field(default=None, pattern=r"^[,.]$")
    zeichensatz: str | None = None
    kopfzeile: bool | None = None
    spalten: list[Spalte] | None = Field(default=None, min_length=1)
    ist_standard: bool | None = None


class ProfilAusgabe(BaseModel):
    id: int
    name: str
    format: str
    trennzeichen: str
    dezimaltrenner: str
    zeichensatz: str
    kopfzeile: bool
    ist_standard: bool
    spalten: list[dict[str, Any]]
    enthaelt_ek: bool


class QuelleAusgabe(BaseModel):
    quelle: str
    bezeichnung: str
    ek: bool


class ExportEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profil_id: int | None = Field(default=None, description="null = Standardprofil")
    erneut: bool = Field(default=False, description="zweiter Export (sonst 409 bereits_exportiert)")


# ---------------------------------------------------------------- Hilfen


def _aus(p: LexwareExportprofil) -> ProfilAusgabe:
    spalten = [{"ueberschrift": s["ueberschrift"], "quelle": s["quelle"], "format": s.get("format") or "text"} for s in p.spalten or []]
    return ProfilAusgabe(id=p.id, name=p.name, format=p.format, trennzeichen=p.trennzeichen, dezimaltrenner=p.dezimaltrenner,
                         zeichensatz=p.zeichensatz, kopfzeile=p.kopfzeile, ist_standard=p.ist_standard, spalten=spalten,
                         enthaelt_ek=enthaelt_ek(spalten))


def _profil(sitzung: Session, profil_id: int, sperren: bool = False) -> LexwareExportprofil:
    q = select(LexwareExportprofil).where(LexwareExportprofil.id == profil_id)
    if sperren:
        q = q.with_for_update()
    p = sitzung.scalars(q).first()
    if p is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Exportprofil wurde nicht gefunden.", {"profil_id": profil_id})
    return p


def _standard_zuruecknehmen(sitzung: Session, ausser_id: int | None) -> None:
    q = update(LexwareExportprofil).where(LexwareExportprofil.ist_standard.is_(True))
    if ausser_id is not None:
        q = q.where(LexwareExportprofil.id != ausser_id)
    sitzung.execute(q.values(ist_standard=False).execution_options(synchronize_session=False))
    sitzung.flush()


def _profil_speichern(sitzung: Session) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        constraint = getattr(getattr(getattr(e, "orig", None), "diag", None), "constraint_name", None)
        if constraint == "lexware_exportprofil_name_key":
            raise ApiFehler(409, "name_doppelt", "Ein Exportprofil mit diesem Namen gibt es schon.", {"feld": "name"}) from e
        raise ApiFehler(409, "konflikt", "Gleichzeitige Änderung. Bitte erneut versuchen.", {"constraint": constraint}) from e


# ---------------------------------------------------------------- Profile


@router.get("/lexware-exportprofile", response_model=list[ProfilAusgabe], summary="Lexware-Exportprofile", responses=FEHLER)
def get_profile(_: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] Standardprofil zuerst. `enthaelt_ek`: mindestens eine EK-Quelle (Export nur mit preise.ek_sehen)."""
    q = select(LexwareExportprofil).order_by(LexwareExportprofil.ist_standard.desc(), LexwareExportprofil.name)
    return [_aus(p) for p in sitzung.scalars(q)]


@router.get("/lexware-exportprofile/quellen", response_model=list[QuelleAusgabe], summary="Erlaubte Quellen", responses=FEHLER)
def get_quellen(_: Angemeldet = Depends(bearbeiten)):
    """[A-01] (12.11) Quellen für Spalten; `ek = true` heißt: nur mit preise.ek_sehen exportierbar (R-02)."""
    return [QuelleAusgabe(quelle=k, bezeichnung=v.bezeichnung, ek=v.ek) for k, v in QUELLEN.items()]


@router.post("/lexware-exportprofile", response_model=ProfilAusgabe, status_code=status.HTTP_201_CREATED, summary="Exportprofil anlegen",
             responses={**FEHLER, 409: {"model": Fehler, "description": "name_doppelt"},
                        422: {"model": Fehler, "description": "quelle_unbekannt, format_unbekannt, validierung"}})
def post_profil(eingabe: ProfilNeu, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] Neues Format = neues Profil (ohne Schemaänderung). `ist_standard=true` nimmt den bisherigen Standard zurück."""
    daten = eingabe.model_dump()
    profil_pruefen(daten)
    daten["name"] = daten["name"].strip()
    if eingabe.ist_standard:
        _standard_zuruecknehmen(sitzung, None)
    p = LexwareExportprofil(**daten)
    sitzung.add(p)
    _profil_speichern(sitzung)
    sitzung.refresh(p)
    return _aus(p)


@router.patch("/lexware-exportprofile/{profil_id}", response_model=ProfilAusgabe, summary="Exportprofil ändern",
              responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "name_doppelt"},
                         422: {"model": Fehler, "description": "quelle_unbekannt, format_unbekannt, validierung"}})
def patch_profil(profil_id: int, eingabe: ProfilAenderung, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] Alle Felder optional. Frühere Exporte bleiben in lexware_export (Dateiname, Zeilen)."""
    p = _profil(sitzung, profil_id, sperren=True)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld, wert in daten.items():
        if wert is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "pflicht"}])
    profil_pruefen(daten)
    if daten.get("ist_standard"):
        _standard_zuruecknehmen(sitzung, p.id)
    for feld, wert in daten.items():
        setattr(p, feld, wert.strip() if feld == "name" else wert)
    _profil_speichern(sitzung)
    sitzung.refresh(p)
    return _aus(p)


@router.delete("/lexware-exportprofile/{profil_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Exportprofil löschen",
               responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "profil_benutzt"}})
def delete_profil(profil_id: int, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] Nur Profile ohne Export (sonst 409 profil_benutzt; das Protokoll in lexware_export bleibt vollständig)."""
    p = _profil(sitzung, profil_id, sperren=True)
    if sitzung.scalar(select(exists().where(LexwareExport.profil_id == p.id))):
        raise ApiFehler(409, "profil_benutzt", "Mit diesem Profil wurde schon exportiert. Es kann nicht gelöscht werden.",
                        {"profil_id": p.id})
    sitzung.delete(p)
    _profil_speichern(sitzung)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- Export


@router.post(
    "/angebote/{angebot_id}/export",
    summary="Angebot für Lexware exportieren",
    response_class=Response,
    responses={
        200: {"description": "Datei (text/csv; charset=… oder XLSX), Kopfzeilen Content-Disposition und X-Export-Id",
              "content": {"text/csv": {}, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}},
        **FEHLER,
        404: {"model": Fehler, "description": "Angebot (R-02) oder Profil nicht gefunden"},
        409: {"model": Fehler, "description": "mindestmarge_freigabe_noetig, bereits_exportiert, angebot_status"},
        422: {"model": Fehler, "description": "zeichen_nicht_darstellbar, keine_positionen, profil_fehlt"},
    },
)
def post_export(angebot_id: int, eingabe: ExportEingabe, angemeldet: Angemeldet = Depends(bearbeiten),
                sitzung: Session = Depends(db_sitzung)):
    """[A-01] [A-03] [R-02] Reihenfolge: Status, bereits exportiert, Profil, EK-Recht, Positionen, Mindestmarge,
    Zeichensatz – erst danach wird exportiert_am gesetzt und lexware_export geschrieben (eine Transaktion)."""
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    if a.status not in EXPORT_STATUS:
        raise ApiFehler(409, "angebot_status", "In diesem Status lässt sich das Angebot nicht exportieren.",
                        {"status": a.status, "erlaubt": list(EXPORT_STATUS)})
    if a.exportiert_am is not None and not eingabe.erneut:
        erster = sitzung.scalars(select(LexwareExport).where(LexwareExport.angebot_id == a.id)
                                 .order_by(LexwareExport.erstellt_am, LexwareExport.id)).first()
        von = benutzer_kurz(sitzung, erster.erstellt_von) if erster else None
        raise ApiFehler(409, "bereits_exportiert",
                        "Das Angebot wurde schon exportiert. Ein zweiter Import legt in Lexware eine Dublette an.",
                        {"exportiert_am": a.exportiert_am.isoformat(), "exportiert_von": von.model_dump() if von else None})
    if eingabe.profil_id is None:
        p = sitzung.scalars(select(LexwareExportprofil).where(LexwareExportprofil.ist_standard.is_(True))).first()
        if p is None:
            raise ApiFehler(422, "profil_fehlt", "Es gibt kein Standard-Exportprofil. Bitte ein Profil wählen.", {"feld": "profil_id"})
    else:
        p = _profil(sitzung, eingabe.profil_id)
    if enthaelt_ek(p.spalten or []) and not ek_recht(angemeldet):
        raise ApiFehler(403, "ek_recht_noetig", "Dieses Profil enthält Einkaufspreise. Dafür fehlt Ihnen die Berechtigung.",
                        {"profil_id": p.id})
    if int(kalkulation_roh(sitzung, a.id).get("anzahl_pflicht") or 0) == 0:
        raise ApiFehler(422, "keine_positionen", "Das Angebot hat keine Pflichtposition.", None)
    marge_pruefen(sitzung, angemeldet, a)
    inhalt, mime, zeilen = datei_erzeugen(sitzung, a, p)   # 422 zeichen_nicht_darstellbar vor jeder Änderung
    name = dateiname(a.nummer, p.name, p.format)
    if a.exportiert_am is None:
        a.exportiert_am = datetime.now(UTC)
    x = LexwareExport(angebot_id=a.id, profil_id=p.id, dateiname=name, zeilen=zeilen, erstellt_von=angemeldet.benutzer.id)
    sitzung.add(x)
    flush(sitzung)   # Trigger (Mindestmarge) als Fehlercode, nie 500
    export_id = x.id
    speichern(sitzung)
    return Response(content=inhalt, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "X-Export-Id": str(export_id),
        "Access-Control-Expose-Headers": "Content-Disposition, X-Export-Id",
    })
