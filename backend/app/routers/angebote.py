"""Angebote [A-01] [A-02] [A-03] [A-04] [A-05] [R-01] [R-02] [T-06] (Vertrag „# Block A“, Architektur §12).

* Lesen: wer die Firma des Angebots sieht (R-02), sonst 404. Kein eigenes Leserecht (12.1).
* Schreiben: angebot.bearbeiten. Über ein MCP-Token gibt es keine schreibenden Aufrufe (T-08).
* Ohne preise.ek_sehen fehlen EK, Faktor, Faktor-Quelle, Marge und Margengründe in allen Antworten.
* Mindestmarge, Sperren und Statusübergänge prüft zusätzlich die Datenbank (Trigger aus 0005).
"""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.angebot_dienst import (
    aehnliche_positionen,
    angebot_aendern,
    angebot_anlegen,
    angebot_ausgeben,
    angebot_holen,
    angebot_loeschen,
    angebote_kurz_ausgeben,
    duplizieren,
    faktoren_anwenden,
    freigabe_anfordern,
    positionen_ersetzen,
    speichern,
)
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Angebot, Firma
from app.rechte import RECHT_ANGEBOT_BEARBEITEN, Angemeldet, recht_erforderlich
from app.routers.freigaben import entscheider_benachrichtigen, freigabe_ausgeben
from app.schemas import Fehler
from app.schemas_angebote import (
    AehnlichePosition,
    AngebotAenderung,
    AngebotAusgabe,
    AngebotKurz,
    AngebotNeu,
    DuplizierenEingabe,
    FreigabeAnfordern,
    PositionenEingabe,
    VersandEingabe,
    VersandVorschau,
)
from app.schemas_firmen import FreigabeAusgabe, Seite
from app.sichtbarkeit import firma_sichtbar

router = APIRouter(tags=["Angebote"])
bearbeiten = recht_erforderlich(RECHT_ANGEBOT_BEARBEITEN)
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_404 = {404: {"model": Fehler, "description": "nicht vorhanden oder Firma nach R-02 nicht sichtbar"}}
FEHLER_SCHREIBEN = {**FEHLER, **FEHLER_404, 403: {"model": Fehler, "description": "Recht fehlt (angebot.bearbeiten, ek_recht_noetig)"}}
SORTIERUNGEN = {"datum": Angebot.datum, "nummer": Angebot.nummer, "geaendert_am": Angebot.geaendert_am, "gueltig_bis": Angebot.gueltig_bis}


def _antwort(sitzung: Session, angemeldet: Angemeldet, a: Angebot, **zusatz) -> dict:
    sitzung.refresh(a)  # Status kann der Trigger geändert haben (12.5)
    return {**angebot_ausgeben(sitzung, angemeldet, a), **zusatz}


@router.get("/angebote", response_model=Seite[AngebotKurz], response_model_exclude_unset=True, summary="Angebote suchen", responses=FEHLER)
def get_angebote(
    firma_id: int | None = None,
    projekt_id: int | None = None,
    status_: list[str] | None = Query(default=None, alias="status", description="wiederholbar"),
    ersteller_id: int | None = None,
    suche: str | None = Query(default=None, description="Teil von Nummer, Lexware-Nummer oder Firmenname"),
    sortierung: Literal["-datum", "datum", "nummer", "-geaendert_am", "gueltig_bis"] = "-datum",
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[A-01] [R-02] Nur Angebote sichtbarer Firmen."""
    q = select(Angebot).join(Firma, Firma.id == Angebot.firma_id).where(firma_sichtbar(angemeldet, Angebot.firma_id))
    if firma_id is not None:
        q = q.where(Angebot.firma_id == firma_id)
    if projekt_id is not None:
        q = q.where(Angebot.projekt_id == projekt_id)
    if status_:
        q = q.where(Angebot.status.in_(status_))
    if ersteller_id is not None:
        q = q.where(Angebot.ersteller_id == ersteller_id)
    if suche and suche.strip():
        muster = f"%{suche.strip()}%"
        q = q.where(or_(Angebot.nummer.ilike(muster), Angebot.lexware_nummer.ilike(muster), Firma.name.ilike(muster)))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    spalte = SORTIERUNGEN[sortierung.lstrip("-")]
    q = q.order_by(spalte.desc().nulls_last() if sortierung.startswith("-") else spalte.asc().nulls_last(), Angebot.id.desc())
    angebote = list(sitzung.scalars(q.offset((seite - 1) * pro_seite).limit(pro_seite)))
    return {"eintraege": angebote_kurz_ausgeben(sitzung, angebote), "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite}


@router.post(
    "/angebote", response_model=AngebotAusgabe, response_model_exclude_unset=True, status_code=status.HTTP_201_CREATED,
    summary="Angebot anlegen",
    responses={**FEHLER_SCHREIBEN, 422: {"model": Fehler, "description": "vertriebsweg_fehlt, ansprechpartner_falsche_firma, validierung"}},
)
def post_angebot(eingabe: AngebotNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] Nummer A-JJJJ-NNN vergibt das System (Geschäftsjahr aus `datum`); `nummer` im Body ergibt 422.
    Vertriebsweg ohne Angabe aus dem Projekt; `gueltig_bis` Standard datum + angebot_gueltig_tage."""
    a = angebot_anlegen(sitzung, angemeldet, eingabe)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a)


@router.get("/angebote/{angebot_id}", response_model=AngebotAusgabe, response_model_exclude_unset=True,
            summary="Ein Angebot", responses={**FEHLER, **FEHLER_404})
def get_angebot(angebot_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[A-01] bis [A-05] [R-02] mit Positionen, Kalkulation, jüngster Mindestmarge-Freigabe und Mails."""
    return angebot_ausgeben(sitzung, angemeldet, angebot_holen(sitzung, angemeldet, angebot_id))


@router.patch(
    "/angebote/{angebot_id}", response_model=AngebotAusgabe, response_model_exclude_unset=True, summary="Angebot ändern",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "angebot_gesperrt, status_wechsel_unzulaessig, abgelaufen, "
                                         "lexware_nummer_doppelt"}, 422: {"model": Fehler}},
)
def patch_angebot(angebot_id: int, eingabe: AngebotAenderung, angemeldet: Angemeldet = Depends(bearbeiten),
                  sitzung: Session = Depends(db_sitzung)):
    """[A-01] [A-03] [A-08] Sperren nach Versand/Export (12.6). Status von Hand: abgelehnt, storniert,
    angenommen (mit angenommen_name, nur aus versendet und bis gueltig_bis)."""
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    angebot_aendern(sitzung, angemeldet, a, eingabe.model_dump(exclude_unset=True))
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a)


@router.delete("/angebote/{angebot_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Entwurf löschen",
               responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "angebot_nicht_loeschbar"}})
def delete_angebot(angebot_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] Nur Entwürfe ohne Export, Dokumente, Mails, Freigaben und Duplikate; sonst stornieren."""
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    angebot_loeschen(sitzung, a)
    speichern(sitzung)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/angebote/{angebot_id}/positionen", response_model=AngebotAusgabe, response_model_exclude_unset=True,
    summary="Positionen ersetzen",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "angebot_gesperrt"},
               422: {"model": Fehler, "description": "preis_fehlt, artikel_unbekannt, produktgruppe_unbekannt, faktor_ohne_ek, validierung"}},
)
def put_positionen(angebot_id: int, eingabe: PositionenEingabe, angemeldet: Angemeldet = Depends(bearbeiten),
                   sitzung: Session = Depends(db_sitzung)):
    """[A-02] [A-03] [R-02] Ersetzt die ganze Liste (pos_nr aus der Reihenfolge). Faktor: manuell > Projekt
    (gleicher Vertriebsweg) > Standard > keiner (dann VK Pflicht). VK = EK × Faktor kaufmännisch gerundet.
    Jede Änderung setzt eine Mindestmarge-Freigabe zurück (Status entwurf)."""
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    positionen_ersetzen(sitzung, angemeldet, a, eingabe.positionen)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a)


@router.post(
    "/angebote/{angebot_id}/faktoren-anwenden", response_model=AngebotAusgabe, response_model_exclude_unset=True,
    summary="Aktuelle Faktoren anwenden", responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "angebot_gesperrt"}},
)
def post_faktoren_anwenden(angebot_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-02] Positionen mit Faktor aus Standard oder Projekt neu rechnen; manuelle Faktoren und VK direkt bleiben.
    `geaendert` nennt die neu gerechneten pos_nr."""
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    geaendert = faktoren_anwenden(sitzung, a)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a, geaendert=geaendert)


@router.get(
    "/angebotspositionen/aehnliche", response_model=list[AehnlichePosition], response_model_exclude_unset=True,
    summary="Ähnliche frühere Positionen", responses={**FEHLER, 422: {"model": Fehler, "description": "weder text noch artikel_id"}},
)
def get_aehnliche(
    text_: str | None = Query(default=None, alias="text", max_length=500),
    artikel_id: int | None = None,
    ohne_angebot_id: int | None = None,
    limit: int = Query(default=10, ge=1, le=50),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[A-04] [R-02] Gleicher Artikel zuerst, dann ähnlicher Text (Trigramm ≥ 0,3), je nach Ähnlichkeit und
    neuestem Datum. Nur Angebote sichtbarer Firmen, ohne stornierte. EK, Faktor, Marge nur mit preise.ek_sehen."""
    if not (text_ or "").strip() and artikel_id is None:
        raise ApiFehler(422, "validierung", "Bitte Text oder Artikel angeben.",
                        [{"feld": "text", "fehler": "missing", "hinweis": "Text oder artikel_id angeben."}])
    return aehnliche_positionen(sitzung, angemeldet, text_, artikel_id, ohne_angebot_id, limit)


@router.post(
    "/angebote/{angebot_id}/duplizieren", response_model=AngebotAusgabe, response_model_exclude_unset=True,
    status_code=status.HTTP_201_CREATED, summary="Angebot duplizieren",
    responses={**FEHLER_SCHREIBEN, 422: {"model": Fehler, "description": "ansprechpartner_falsche_firma, keine_positionen"}},
)
def post_duplizieren(angebot_id: int, eingabe: DuplizierenEingabe, angemeldet: Angemeldet = Depends(bearbeiten),
                     sitzung: Session = Depends(db_sitzung)):
    """[A-05] Neues Angebot (neue Nummer, Entwurf, vorlage_angebot) mit Mengenfaktor bzw. Menge je Position
    (0 = weglassen). Auch für eine andere sichtbare Firma. Nicht übernommen: Lexware-Nummer, Token, Annahme,
    Nachfass, Export, Status, Freigaben, Mails, Dokumente."""
    vorlage = angebot_holen(sitzung, angemeldet, angebot_id)
    neu = duplizieren(sitzung, angemeldet, vorlage, eingabe)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, neu)


@router.post(
    "/angebote/{angebot_id}/freigabe-anfordern", response_model=FreigabeAusgabe, status_code=status.HTTP_201_CREATED,
    summary="Mindestmarge-Freigabe anfordern",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "keine_freigabe_noetig (nur mit preise.ek_sehen), freigabe_offen, angebot_status"}},
)
def post_freigabe_anfordern(angebot_id: int, eingabe: FreigabeAnfordern, angemeldet: Angemeldet = Depends(bearbeiten),
                            sitzung: Session = Depends(db_sitzung)):
    """[A-03] Legt eine Freigabe (Typ mindestmarge) an, gebunden an den aktuellen Stand (Prüfsumme). Das Angebot
    wechselt in freigabe_noetig; alle mit angebot.marge_freigeben werden benachrichtigt. Ohne preise.ek_sehen
    wird immer angelegt (kein Margen-Orakel, 12.10)."""
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    f = freigabe_anfordern(sitzung, angemeldet, a, eingabe.kommentar)
    entscheider_benachrichtigen(
        sitzung, f, "Angebot unter Mindestmarge",
        f"{angemeldet.benutzer.name} bittet um Freigabe für Angebot {a.nummer}.",
    )
    speichern(sitzung)
    sitzung.refresh(f)
    return freigabe_ausgeben(sitzung, f, angemeldet)


@router.get(
    "/angebote/{angebot_id}/versand-vorschau", response_model=VersandVorschau, summary="Vorschau der Versandmail",
    responses={**FEHLER_SCHREIBEN, 422: {"model": Fehler, "description": "empfaenger_fehlt, ansprechpartner_falsche_firma, platzhalter_unbekannt"}},
)
def get_versand_vorschau(angebot_id: int, textvorlage_id: int | None = None, an_beschaeftigung_id: int | None = None,
                         angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-07] Betreff und Text mit ersetzten Platzhaltern, wie sie beim Versand entstehen (ohne Öffnungspixel).
    Vor dem ersten Versand steht statt des Annahme-Links ein Hinweistext."""
    from app.angebot_versand import vorschau

    return vorschau(sitzung, angebot_holen(sitzung, angemeldet, angebot_id), textvorlage_id, an_beschaeftigung_id)


@router.post(
    "/angebote/{angebot_id}/versenden", response_model=AngebotAusgabe, response_model_exclude_unset=True, summary="Angebot versenden",
    responses={**FEHLER_SCHREIBEN,
               409: {"model": Fehler, "description": "mindestmarge_freigabe_noetig, angebot_status, bereits_versendet, abgelaufen"},
               422: {"model": Fehler, "description": "empfaenger_fehlt, ansprechpartner_falsche_firma, keine_positionen, "
                                                    "platzhalter_unbekannt, anhang_unbekannt, validierung (gueltig_bis fehlt)"},
               503: {"model": Fehler, "description": "mailversand_nicht_konfiguriert, mailversand_fehlgeschlagen (nichts gespeichert)"}},
)
def post_versenden(angebot_id: int, eingabe: VersandEingabe, angemeldet: Angemeldet = Depends(bearbeiten),
                   sitzung: Session = Depends(db_sitzung)):
    """[A-07] [A-08] [A-03] Mail aus Vorlage über den Mail-Adapter mit Link zur Annahmeseite. Setzt annahme_token,
    Status versendet und den Nachfass-Plan (erster Versand), legt email_nachricht und Verlaufseintrag an."""
    from app.angebot_versand import versenden

    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    versenden(sitzung, angemeldet, a, eingabe)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a)


@router.post(
    "/angebote/{angebot_id}/nachfass-stoppen", response_model=AngebotAusgabe, response_model_exclude_unset=True,
    summary="Automatischen Nachfass stoppen",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "angebot_status (nicht versendet)"}},
)
def post_nachfass_stoppen(angebot_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-08] Kein weiterer Nachfass (naechstes_nachfassen_am = NULL); ein Verlaufseintrag hält es fest."""
    from app.nachfass_dienst import nachfass_stoppen

    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    nachfass_stoppen(sitzung, angemeldet, a)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a)


@router.post(
    "/angebote/{angebot_id}/nachfass-fortsetzen", response_model=AngebotAusgabe, response_model_exclude_unset=True,
    summary="Automatischen Nachfass fortsetzen",
    responses={**FEHLER_SCHREIBEN, 409: {"model": Fehler, "description": "angebot_status, nachfass_ende, abgelaufen"}},
)
def post_nachfass_fortsetzen(angebot_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-08] Plant die nächste offene Stufe ab heute + (Abstand zur vorigen Stufe)."""
    from app.nachfass_dienst import nachfass_fortsetzen

    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    nachfass_fortsetzen(sitzung, angemeldet, a)
    speichern(sitzung)
    return _antwort(sitzung, angemeldet, a)


@router.post(
    "/angebote/{angebot_id}/lieferanten-pdf", response_model=FreigabeAusgabe, status_code=status.HTTP_201_CREATED,
    summary="Lieferanten-PDF hochladen und von der KI auslesen lassen",
    responses={**FEHLER_SCHREIBEN,
               409: {"model": Fehler, "description": "angebot_gesperrt, pdf_vorhanden (details.freigabe_id)"},
               413: {"model": Fehler, "description": "datei_zu_gross (höchstens 20 MB)"},
               422: {"model": Fehler, "description": "kein_pdf, pdf_leer"},
               503: {"model": Fehler, "description": "adapter_nicht_konfiguriert (auch Datenschutz-Sperre KI_DOKUMENTE_EXTERN)"}},
)
def post_lieferanten_pdf(
    angebot_id: int,
    datei: UploadFile = File(description="PDF des Lieferanten (application/pdf, höchstens 20 MB)"),
    lieferant_firma_id: int | None = Form(default=None, description="bekannter Lieferant (sonst Vorschlag aus UID/Name)"),
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[A-06] Recht angebot.bearbeiten und preise.ek_sehen. Der KI-Adapter liest Positionen und Lieferant aus und glättet
    die Texte; die API ordnet Artikel (12.9), Produktgruppe und Faktor zu (VK = EK × Faktor). Ergebnis ist eine offene
    Freigabe vom Typ ki_angebot. Erst wenn ein Mensch sie freigibt, entstehen die Positionen."""
    from app.lieferanten_pdf import pdf_hochladen

    f = pdf_hochladen(sitzung, angemeldet, angebot_id, datei, lieferant_firma_id)
    return freigabe_ausgeben(sitzung, f, angemeldet)
