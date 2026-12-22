"""Dokumentenablage je Firma [K-13] [R-02].

Dateien liegen unter <DATEIEN_VERZEICHNIS>/dokumente/JJJJ/MM/<zufälliger Name> (Docker: Volume
dateien = /daten, wird mitgesichert). In der Datenbank stehen nur Metadaten mit SHA-256.
Der Dateiname des Nutzers wird nie als Pfad verwendet.
"""

import hashlib
import mimetypes
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz
from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.config import einstellungen
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import auswahlwerte_je_id
from app.modelle import Bestellung, Dokument, Reklamation
from app.rechte import RECHT_ANGEBOT_BEARBEITEN, RECHT_PROJEKT_BEARBEITEN, Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import Seite, WertKurz
from app.schemas_personen import DokumentAusgabe
from app.sichtbarkeit import firma_holen, firma_sichtbar, projekt_pruefen, projekt_sichtbar

router = APIRouter(tags=["Dokumente"])
RECHT_FIRMA_BEARBEITEN = "firma.bearbeiten"
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
BLOCK = 1024 * 1024


def ablage() -> Path:
    return Path(einstellungen().dateien_verzeichnis) / "dokumente"


def _dateiname(roh: str | None) -> str:
    name = os.path.basename((roh or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return (name or "datei")[:255]


def dokument_sichtbar(angemeldet: Angemeldet):
    """[R-02] sichtbar, wenn die Firma sichtbar ist; ohne Firma, wenn das Projekt sichtbar ist;
    [P-18] außerdem, wenn die Reklamation sichtbar ist; [B-01] wenn die Bestellung sichtbar ist."""
    from app.bestellung_dienst import bestellung_sichtbar
    from app.routers.reklamationen import reklamation_sichtbar

    rekl = select(Reklamation.id).where(Reklamation.id == Dokument.reklamation_id, reklamation_sichtbar(angemeldet)).exists()
    best = select(Bestellung.id).where(Bestellung.id == Dokument.bestellung_id, bestellung_sichtbar(angemeldet)).exists()
    return or_(
        Dokument.firma_id.is_not(None) & firma_sichtbar(angemeldet, Dokument.firma_id),
        Dokument.firma_id.is_(None) & Dokument.projekt_id.is_not(None) & projekt_sichtbar(angemeldet, Dokument.projekt_id),
        Dokument.reklamation_id.is_not(None) & rekl,
        Dokument.bestellung_id.is_not(None) & best,
    )


def _ausgaben(sitzung: Session, dokumente: list[Dokument]) -> list[DokumentAusgabe]:
    werte = auswahlwerte_je_id(sitzung)
    aus = []
    for d in dokumente:
        k = werte.get(d.kategorie_id) if d.kategorie_id else None
        aus.append(
            DokumentAusgabe(
                id=d.id,
                dateiname=d.dateiname,
                mime_typ=d.mime_typ,
                groesse_bytes=d.groesse_bytes,
                sha256=d.sha256,
                kategorie=WertKurz(code=k.code, bezeichnung=k.bezeichnung) if k else None,
                beschreibung=d.beschreibung,
                firma_id=d.firma_id,
                projekt_id=d.projekt_id,
                reklamation_id=d.reklamation_id,
                angebot_id=d.angebot_id,
                bestellung_id=d.bestellung_id,
                hochgeladen_von=benutzer_kurz(sitzung, d.hochgeladen_von),
                hochgeladen_am=d.hochgeladen_am,
            )
        )
    return aus


def _holen(sitzung: Session, angemeldet: Angemeldet, dokument_id: int) -> Dokument:
    d = sitzung.scalars(select(Dokument).where(Dokument.id == dokument_id, dokument_sichtbar(angemeldet))).first()
    if d is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Dokument wurde nicht gefunden.", {"dokument_id": dokument_id})
    return d


@router.post(
    "/dokumente",
    response_model=DokumentAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Dokument hochladen",
    responses={
        **FEHLER,
        403: {"model": Fehler, "description": "Recht firma.bearbeiten (mit Firma) bzw. projekt.bearbeiten (nur Projekt) fehlt"},
        404: {"model": Fehler, "description": "Firma/Projekt nicht vorhanden oder nicht sichtbar"},
        409: {"model": Fehler, "description": "dokument_doppelt (gleiche Datei schon bei dieser Firma/diesem Projekt)"},
        413: {"model": Fehler, "description": "datei_zu_gross"},
        422: {"model": Fehler, "description": "bezug_fehlt, datei_leer, auswahlwert_unbekannt"},
    },
)
def post_dokument(
    datei: UploadFile = File(description="die Datei"),
    firma_id: int | None = Form(default=None, description="[K-13] Firma"),
    projekt_id: int | None = Form(default=None, description="[P-13] Projekt (optional zusätzlich)"),
    reklamation_id: int | None = Form(default=None, description="[P-18] Reklamation/Garantiefall (optional zusätzlich)"),
    angebot_id: int | None = Form(default=None, description="[A-07] Angebot (z. B. Kategorie angebot_pdf); Firma = Firma des Angebots"),
    bestellung_id: int | None = Form(default=None, description="[B-01] Bestellung (allein, ohne weiteren Bezug); Recht bestellung.bearbeiten"),
    kategorie: str | None = Form(default=None, description="Code der Liste dokumentkategorie"),
    beschreibung: str | None = Form(default=None),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-13] [P-13] Multipart-Upload (`datei`, `firma_id`, `projekt_id` und/oder `reklamation_id`, `kategorie`,
    `beschreibung`). Recht: firma.bearbeiten mit Firma, projekt.bearbeiten bei reinen Projektdokumenten
    (docs/architektur.md 11.9). Größenlimit: DOKUMENT_MAX_BYTES (Standard 25 MB) -> 413."""
    if angebot_id is not None:
        # [A-07] Dokument eines Angebots: Recht angebot.bearbeiten, Firma des Angebots (sichtbar nach R-02)
        from app.angebot_dienst import angebot_holen

        angebot = angebot_holen(sitzung, angemeldet, angebot_id)
        if firma_id is not None and firma_id != angebot.firma_id:
            raise ApiFehler(422, "validierung", "Die Firma passt nicht zum Angebot.",
                            [{"feld": "firma_id", "fehler": "falsche_firma", "hinweis": "Firma weglassen oder die des Angebots angeben."}])
        firma_id = angebot.firma_id
    if bestellung_id is not None:
        # [B-01] Dokument einer Bestellung: sichtbar wie die Bestellung, deshalb ohne weiteren Bezug
        from app.bestellung_dienst import bestellung_holen

        if any(x is not None for x in (firma_id, projekt_id, reklamation_id, angebot_id)):
            raise ApiFehler(422, "validierung", "Ein Dokument einer Bestellung hat keinen weiteren Bezug.",
                            [{"feld": "bestellung_id", "fehler": "weiterer_bezug", "hinweis": "Nur bestellung_id angeben."}])
        if not angemeldet.hat("bestellung.bearbeiten"):
            raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": "bestellung.bearbeiten"})
        bestellung_holen(sitzung, angemeldet, bestellung_id)
    elif firma_id is None and projekt_id is None and reklamation_id is None:
        raise ApiFehler(422, "bezug_fehlt", "Bitte eine Firma oder ein Projekt angeben.", {"feld": "firma_id"})
    if bestellung_id is not None:
        recht = "bestellung.bearbeiten"
    elif angebot_id is not None:
        recht = RECHT_ANGEBOT_BEARBEITEN
    else:
        recht = RECHT_FIRMA_BEARBEITEN if firma_id is not None else RECHT_PROJEKT_BEARBEITEN
    if not angemeldet.hat(recht):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": recht})
    if firma_id is not None:
        firma_holen(sitzung, angemeldet, firma_id)
    if projekt_id is not None:
        projekt_pruefen(sitzung, angemeldet, projekt_id)
    if reklamation_id is not None:
        from app.routers.reklamationen import reklamation_holen

        reklamation_holen(sitzung, angemeldet, reklamation_id)
    kategorie_id = wert_id(sitzung, "dokumentkategorie", kategorie or None, "kategorie")

    limit = einstellungen().dokument_max_bytes
    jetzt = datetime.now(UTC)
    relativ = Path(f"{jetzt:%Y}") / f"{jetzt:%m}" / uuid.uuid4().hex
    ziel = ablage() / relativ
    ziel.parent.mkdir(parents=True, exist_ok=True)
    temp = ziel.with_suffix(".teil")
    pruefsumme = hashlib.sha256()
    groesse = 0
    try:
        with temp.open("wb") as aus:
            while block := datei.file.read(BLOCK):
                groesse += len(block)
                if groesse > limit:
                    raise ApiFehler(
                        413,
                        "datei_zu_gross",
                        "Die Datei ist zu groß.",
                        {"max_bytes": limit},
                    )
                pruefsumme.update(block)
                aus.write(block)
        if groesse == 0:
            raise ApiFehler(422, "datei_leer", "Die Datei ist leer.", {"feld": "datei"})
        sha = pruefsumme.hexdigest()
        doppelt = sitzung.scalars(
            select(Dokument).where(
                Dokument.sha256 == sha,
                Dokument.firma_id.is_not_distinct_from(firma_id),
                Dokument.projekt_id.is_not_distinct_from(projekt_id),
                Dokument.reklamation_id.is_not_distinct_from(reklamation_id),
                Dokument.angebot_id.is_not_distinct_from(angebot_id),
                Dokument.bestellung_id.is_not_distinct_from(bestellung_id),
            )
        ).first()
        if doppelt is not None:
            raise ApiFehler(
                409,
                "dokument_doppelt",
                "Diese Datei ist hier bereits abgelegt.",
                {"dokument_id": doppelt.id, "dateiname": doppelt.dateiname},
            )
        os.replace(temp, ziel)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise

    dateiname = _dateiname(datei.filename)
    mime = datei.content_type or mimetypes.guess_type(dateiname)[0] or "application/octet-stream"
    d = Dokument(
        dateiname=dateiname,
        mime_typ=mime,
        groesse_bytes=groesse,
        sha256=sha,
        speicherpfad=relativ.as_posix(),
        kategorie_id=kategorie_id,
        beschreibung=(beschreibung or "").strip() or None,
        firma_id=firma_id,
        projekt_id=projekt_id,
        reklamation_id=reklamation_id,
        angebot_id=angebot_id,
        bestellung_id=bestellung_id,
        hochgeladen_von=angemeldet.benutzer.id,
    )
    try:
        sitzung.add(d)
        sitzung.commit()
    except BaseException:
        ziel.unlink(missing_ok=True)
        raise
    sitzung.refresh(d)
    return _ausgaben(sitzung, [d])[0]


@router.get("/dokumente", response_model=Seite[DokumentAusgabe], summary="Dokumente einer Firma", responses=FEHLER)
def get_dokumente(
    firma_id: int | None = None,
    projekt_id: int | None = None,
    reklamation_id: int | None = Query(default=None, description="[P-18] Dokumente einer Reklamation"),
    angebot_id: int | None = Query(default=None, description="[A-07] Dokumente eines Angebots"),
    bestellung_id: int | None = Query(default=None, description="[B-01] Dokumente einer Bestellung"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-13] [P-13] [R-02] Neueste zuerst. Nicht sichtbare Firma bzw. nicht sichtbares Projekt -> 404."""
    q = select(Dokument).where(dokument_sichtbar(angemeldet))
    if firma_id is not None:
        firma_holen(sitzung, angemeldet, firma_id)
        q = q.where(Dokument.firma_id == firma_id)
    if projekt_id is not None:
        projekt_pruefen(sitzung, angemeldet, projekt_id)
        q = q.where(Dokument.projekt_id == projekt_id)
    if reklamation_id is not None:
        from app.routers.reklamationen import reklamation_holen

        reklamation_holen(sitzung, angemeldet, reklamation_id)
        q = q.where(Dokument.reklamation_id == reklamation_id)
    if angebot_id is not None:
        from app.angebot_dienst import angebot_holen

        angebot_holen(sitzung, angemeldet, angebot_id)
        q = q.where(Dokument.angebot_id == angebot_id)
    if bestellung_id is not None:
        from app.bestellung_dienst import bestellung_holen

        bestellung_holen(sitzung, angemeldet, bestellung_id)
        q = q.where(Dokument.bestellung_id == bestellung_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    dokumente = sitzung.scalars(
        q.order_by(Dokument.hochgeladen_am.desc(), Dokument.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)
    ).all()
    return Seite[DokumentAusgabe](eintraege=_ausgaben(sitzung, list(dokumente)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get(
    "/dokumente/{dokument_id}",
    response_model=DokumentAusgabe,
    summary="Metadaten eines Dokuments",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_dokument(dokument_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-13]"""
    return _ausgaben(sitzung, [_holen(sitzung, angemeldet, dokument_id)])[0]


@router.get(
    "/dokumente/{dokument_id}/datei",
    summary="Datei herunterladen",
    response_class=FileResponse,
    responses={**FEHLER, 404: {"model": Fehler, "description": "nicht_gefunden oder datei_fehlt"}},
)
def get_dokument_datei(
    dokument_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)
):
    """[K-13] [R-02] Liefert die Datei mit Content-Disposition attachment (Umlaute nach RFC 5987)."""
    d = _holen(sitzung, angemeldet, dokument_id)
    basis = ablage().resolve()
    pfad = (basis / d.speicherpfad).resolve()
    if basis not in pfad.parents or not pfad.is_file():
        raise ApiFehler(404, "datei_fehlt", "Die Datei ist in der Ablage nicht vorhanden.", {"dokument_id": d.id})
    return FileResponse(pfad, media_type=d.mime_typ, filename=d.dateiname, content_disposition_type="attachment")
