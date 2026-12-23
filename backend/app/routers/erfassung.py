"""Sprachnotiz und Entwürfe: Erfassen -> Zusammenfassung -> Bestätigen [K-21] [T-08] [K-15].

Ohne Bestätigung wird nichts gespeichert außer dem Entwurf selbst (serverseitig erzwungen).
Nur der Ersteller sieht, korrigiert, bestätigt oder verwirft seinen Entwurf (sonst 404).
Entwürfe verfallen nach 30 Minuten. Audio wird nie gespeichert.
"""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.formparsers import MultiPartParser

from app import erfassung
from app.auth import angemeldeter_benutzer
from app.config import einstellungen
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.transkription import transkription_adapter
from app.modelle import ErfassungEntwurf
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_erfassung import EntwurfAusgabe, EntwurfKorrektur, EntwurfNeu
from app.schemas_firmen import Seite

router = APIRouter(tags=["Sprachnotiz und Entwürfe"])

# Audio nie auf die Platte: Uploads bis zur Audio-Grenze hält der Multipart-Parser im Speicher
# (Standard wäre eine temporäre Datei ab 1 MB).
MultiPartParser.spool_max_size = max(MultiPartParser.spool_max_size, einstellungen().audio_max_bytes + 1)

# [K-21] Erlaubte Audioformate (MIME-Typ ohne Parameter wie ;codecs=opus): Aufnahmen aus Browsern
# (MediaRecorder: Chrome/Firefox webm/ogg, Safari mp4) und gängige Dateien
AUDIO_MIME_TYPEN = {
    "audio/webm", "audio/mp4", "audio/m4a", "audio/x-m4a", "audio/ogg", "audio/wav", "audio/x-wav", "audio/wave",
    "audio/mpeg", "audio/aac", "video/webm",
}
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_ENTWURF = {
    **FEHLER,
    404: {"model": Fehler, "description": "Entwurf nicht vorhanden oder von einer anderen Person"},
    409: {"model": Fehler, "description": "entwurf_abgelaufen (nach 30 Minuten), entwurf_nicht_offen"},
}


@router.post(
    "/sprachnotizen",
    response_model=EntwurfAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Sprachnotiz auswerten (Text oder Audio) -> Entwurf",
    responses={
        **FEHLER,
        404: {"model": Fehler, "description": "firma_id nicht sichtbar (R-02)"},
        413: {"model": Fehler, "description": "audio_zu_gross (details.max_bytes)"},
        415: {"model": Fehler, "description": "audio_format_unbekannt (details.erlaubt)"},
        422: {"model": Fehler, "description": "eingabe_fehlt"},
        503: {"model": Fehler, "description": "ki_nicht_konfiguriert / transkription_nicht_konfiguriert"},
    },
)
def post_sprachnotiz(
    text: str | None = Form(default=None, description="diktierter oder gesprochener Text"),
    audio: UploadFile | None = File(default=None, description="Aufnahme; wird transkribiert und nicht gespeichert"),
    firma_id: int | None = Form(default=None, description="Firma vorgeben (z. B. Knopf auf der Firmenseite)"),
    werkzeug: str | None = Form(default=None, description="z. B. besuch_erfassen (MCP)"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-21] multipart/form-data mit `text` und/oder `audio`. Audio wird mit dem
    Transkriptions-Adapter in Text umgewandelt (nur im Speicher). Sensible Angaben (Art. 9 DSGVO)
    werden entfernt, bevor irgendetwas gespeichert oder ausgewertet wird. Ergebnis ist ein Entwurf
    mit Zusammenfassung zum Vorlesen; gespeichert wird erst mit `POST /entwuerfe/{id}/bestaetigen`."""
    teile = []
    if audio is not None:
        mime = (audio.content_type or "").split(";")[0].strip().lower()
        if mime not in AUDIO_MIME_TYPEN:
            raise ApiFehler(
                415, "audio_format_unbekannt", "Dieses Audioformat wird nicht unterstützt.",
                {"mime_typ": audio.content_type, "erlaubt": sorted(AUDIO_MIME_TYPEN)},
            )
        grenze = einstellungen().audio_max_bytes
        daten = audio.file.read(grenze + 1)
        audio.file.close()
        if len(daten) > grenze:
            raise ApiFehler(413, "audio_zu_gross", "Die Aufnahme ist zu groß.", {"max_bytes": grenze})
        if daten:
            try:
                teile.append(transkription_adapter().transkribieren(daten, audio.content_type))
            except AdapterNichtKonfiguriert as e:
                raise ApiFehler(503, f"{e.dienst}_nicht_konfiguriert", e.meldung, {"adapter": e.adapter}) from e
        del daten  # Audio nie speichern
    if text and text.strip():
        teile.append(text.strip())
    if not teile:
        raise ApiFehler(422, "eingabe_fehlt", "Bitte einen Text oder eine Aufnahme senden.", {"feld": "text"})
    e = erfassung.entwurf_aus_text(sitzung, angemeldet, " ".join(teile), werkzeug or "sprachnotiz", firma_id)
    sitzung.commit()
    sitzung.refresh(e)
    return erfassung.entwurf_ausgeben(sitzung, e, angemeldet)


@router.post(
    "/entwuerfe",
    response_model=EntwurfAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Einzelaktion(en) als Entwurf (für MCP-Werkzeuge)",
    responses={**FEHLER, 404: {"model": Fehler, "description": "Firma/Person nicht sichtbar (R-02)"}, 422: {"model": Fehler}},
)
def post_entwurf(eingabe: EntwurfNeu, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[T-08] Notiz, nächster Kontakt, Ansprechpartner-Vorschlag, Ansprechpartner-Änderung oder
    Lead als Entwurf. Gespeichert wird erst nach Bestätigung."""
    if eingabe.firma_id is not None:
        from app.sichtbarkeit import firma_holen

        firma_holen(sitzung, angemeldet, eingabe.firma_id)
    roh = [a.model_dump(mode="json", exclude_none=True) for a in eingabe.aktionen]
    e = erfassung.entwurf_aus_aktionen(sitzung, angemeldet, roh, eingabe.werkzeug, eingabe.firma_id)
    sitzung.commit()
    sitzung.refresh(e)
    return erfassung.entwurf_ausgeben(sitzung, e, angemeldet)


@router.get("/entwuerfe", response_model=Seite[EntwurfAusgabe], summary="Eigene Entwürfe", responses=FEHLER)
def get_entwuerfe(
    status_: str | None = Query(default="entwurf", alias="status", description="leer = alle"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=20, ge=1, le=100),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-21] Nur eigene Entwürfe, neueste zuerst. Abgelaufene offene Entwürfe werden dabei geschlossen."""
    sitzung.execute(
        ErfassungEntwurf.__table__.update()
        .where(
            ErfassungEntwurf.benutzer_id == angemeldet.benutzer.id,
            ErfassungEntwurf.status == "entwurf",
            ErfassungEntwurf.ablauf_am <= func.now(),
        )
        .values(status="abgelaufen")
    )
    sitzung.commit()
    q = select(ErfassungEntwurf).where(ErfassungEntwurf.benutzer_id == angemeldet.benutzer.id)
    if status_:
        q = q.where(ErfassungEntwurf.status == status_)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    eintraege = sitzung.scalars(q.order_by(ErfassungEntwurf.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[EntwurfAusgabe](
        eintraege=[erfassung.entwurf_ausgeben(sitzung, e, angemeldet) for e in eintraege], gesamt=gesamt, seite=seite, pro_seite=pro_seite
    )


@router.get("/entwuerfe/{entwurf_id}", response_model=EntwurfAusgabe, summary="Ein Entwurf", responses=FEHLER_ENTWURF)
def get_entwurf(entwurf_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-21] Mit Zusammenfassung zum Vorlesen. Abgelaufene Entwürfe haben Status `abgelaufen`."""
    e = erfassung.entwurf_holen(sitzung, angemeldet, entwurf_id)
    erfassung.ablauf_pruefen(sitzung, e)
    return erfassung.entwurf_ausgeben(sitzung, e, angemeldet)


@router.patch(
    "/entwuerfe/{entwurf_id}",
    response_model=EntwurfAusgabe,
    summary="Entwurf korrigieren",
    responses={**FEHLER_ENTWURF, 422: {"model": Fehler}},
)
def patch_entwurf(
    entwurf_id: int,
    eingabe: EntwurfKorrektur,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-21] `text`: neu auswerten (ersetzt die Aktionen). `aktionen`: Aktionen ersetzen.
    `firma_id`: Firma setzen (Text-Entwürfe werden dafür neu zugeordnet). Danach neue Zusammenfassung,
    der Datenschutz-Filter läuft erneut, und die 30 Minuten beginnen neu."""
    e = erfassung.entwurf_holen(sitzung, angemeldet, entwurf_id, sperren=True)
    daten = eingabe.model_dump(exclude_unset=True, mode="json")
    if not daten:
        raise ApiFehler(422, "eingabe_fehlt", "Bitte text, aktionen oder firma_id angeben.")
    erfassung.entwurf_korrigieren(sitzung, angemeldet, e, daten)
    sitzung.commit()
    sitzung.refresh(e)
    return erfassung.entwurf_ausgeben(sitzung, e, angemeldet)


@router.post(
    "/entwuerfe/{entwurf_id}/bestaetigen",
    response_model=EntwurfAusgabe,
    summary="Entwurf bestätigen und speichern",
    responses={
        **FEHLER_ENTWURF,
        403: {"model": Fehler, "description": "Rechte fehlen (firma.bearbeiten für Notiz/nächsten Kontakt, firma.vorschlagen für Ansprechpartner/Lead)"},
        422: {"model": Fehler, "description": "firma_fehlt, entwurf_leer, keine_aktuelle_beschaeftigung"},
    },
)
def post_bestaetigen(entwurf_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-21] [T-08] Erst jetzt wird gespeichert, mit den Rechten der bestätigenden Person (= Ersteller)
    und in einer Transaktion: Notiz -> Verlauf, nächster Kontakt -> Firma, Ansprechpartner -> Freigabe
    (person_anlage / person_aenderung), Tipp -> Lead (Kundentipp, Tippgeber). Bei einem Fehler wird nichts
    gespeichert, und der Entwurf bleibt offen."""
    e = erfassung.entwurf_holen(sitzung, angemeldet, entwurf_id, sperren=True)
    erfassung.bestaetigen(sitzung, angemeldet, e)
    sitzung.commit()
    sitzung.refresh(e)
    return erfassung.entwurf_ausgeben(sitzung, e, angemeldet)


@router.post("/entwuerfe/{entwurf_id}/verwerfen", response_model=EntwurfAusgabe, summary="Entwurf verwerfen", responses=FEHLER_ENTWURF)
def post_verwerfen(entwurf_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-21] Nichts wird gespeichert."""
    e = erfassung.entwurf_holen(sitzung, angemeldet, entwurf_id, sperren=True)
    erfassung.verwerfen(sitzung, e)
    sitzung.commit()
    sitzung.refresh(e)
    return erfassung.entwurf_ausgeben(sitzung, e, angemeldet)
