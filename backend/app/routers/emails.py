"""E-Mails je Firma und Outlook-Verbindung [K-14] [R-02].

E-Mails sieht, wer eine der Firmen sehen darf, denen die Mail im Verlauf zugeordnet ist (R-02).
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.email_dienst import DIENST, ablage_modus, abgleichen
from app.fehler import ApiFehler
from app.integrationen.m365 import m365_adapter
from app.modelle import BenutzerVerbindung, EmailNachricht, Firma, Verlaufseintrag
from app.rechte import Angemeldet, recht_erforderlich
from app.routers.verlauf import verlauf_sichtbar
from app.schemas import Fehler
from app.schemas_firmen import Seite
from app.schemas_personen import FirmaKurz
from app.schemas_projekte_c import KalenderAbgleich
from app.sichtbarkeit import firma_holen

router = APIRouter(tags=["E-Mail"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}


class EmailAusgabe(BaseModel):
    id: int
    internet_message_id: str | None
    richtung: str
    herkunft: str
    absender: str
    empfaenger: list
    betreff: str | None
    inhalt_text: str | None
    gesendet_am: datetime
    postfach_benutzer_id: int | None
    firmen: list[FirmaKurz] = Field(description="zugeordnete Firmen, die Sie sehen dürfen")
    verlauf_ids: list[int]


class OutlookStatus(BaseModel):
    adapter: str
    verbunden: bool
    konto: str | None
    verbunden_am: datetime | None
    delta: str | None
    ablage: str = Field(description="nur_crm | alle (EMAIL_ABLAGE, offene Frage K-14)")


class AbgleichErgebnis(BaseModel):
    neu: int
    doppelt: int
    nicht_zugeordnet: int
    nicht_aus_crm: int
    verlaufseintraege: int


def _aus(sitzung: Session, angemeldet: Angemeldet, m: EmailNachricht) -> EmailAusgabe:
    zeilen = sitzung.execute(
        select(Verlaufseintrag.id, Firma.id, Firma.name)
        .join(Firma, Firma.id == Verlaufseintrag.firma_id)
        .where(Verlaufseintrag.email_nachricht_id == m.id, verlauf_sichtbar(angemeldet))
        .order_by(Verlaufseintrag.id)
    ).all()
    firmen = {fid: FirmaKurz(id=fid, name=name) for _, fid, name in zeilen}
    return EmailAusgabe(
        id=m.id, internet_message_id=m.internet_message_id, richtung=m.richtung, herkunft=m.herkunft, absender=m.absender,
        empfaenger=m.empfaenger, betreff=m.betreff, inhalt_text=m.inhalt_text, gesendet_am=m.gesendet_am,
        postfach_benutzer_id=m.postfach_benutzer_id, firmen=list(firmen.values()), verlauf_ids=[z[0] for z in zeilen],
    )


@router.get("/emails", response_model=Seite[EmailAusgabe], summary="E-Mails (je Firma)", responses={**FEHLER, 404: {"model": Fehler}})
def get_emails(
    firma_id: int | None = Query(default=None, description="nur Mails dieser Firma"),
    richtung: str | None = Query(default=None, description="eingehend | ausgehend"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-14] Gesendete und empfangene Mails, neueste zuerst. Ohne `firma_id` alle Mails zu sichtbaren Firmen."""
    bedingung = [Verlaufseintrag.email_nachricht_id == EmailNachricht.id, verlauf_sichtbar(angemeldet)]
    if firma_id is not None:
        firma_holen(sitzung, angemeldet, firma_id)
        bedingung.append(Verlaufseintrag.firma_id == firma_id)
    q = select(EmailNachricht).where(exists(select(Verlaufseintrag.id).where(*bedingung)))
    if richtung:
        q = q.where(EmailNachricht.richtung == richtung)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(EmailNachricht.gesendet_am.desc(), EmailNachricht.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite))
    return Seite[EmailAusgabe](eintraege=[_aus(sitzung, angemeldet, m) for m in zeilen], gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/emails/{email_id}", response_model=EmailAusgabe, summary="Eine E-Mail", responses={**FEHLER, 404: {"model": Fehler}})
def get_email(email_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-14]"""
    m = sitzung.scalars(
        select(EmailNachricht).where(
            EmailNachricht.id == email_id,
            exists(select(Verlaufseintrag.id).where(Verlaufseintrag.email_nachricht_id == EmailNachricht.id, verlauf_sichtbar(angemeldet))),
        )
    ).first()
    if m is None:
        raise ApiFehler(404, "nicht_gefunden", "Die E-Mail wurde nicht gefunden.", {"email_id": email_id})
    return _aus(sitzung, angemeldet, m)


class EmailNeu(BaseModel):
    """[A-07] Allgemeine Mail aus Vorlage (12.12)."""

    model_config = ConfigDict(extra="forbid")
    beschaeftigung_id: int
    textvorlage_id: int | None = None
    betreff: str | None = Field(default=None, description="überschreibt den Betreff der Vorlage")
    inhalt: str | None = Field(default=None, description="überschreibt den Text der Vorlage")
    angebot_id: int | None = Field(default=None, description="erlaubt die Platzhalter der Verwendung angebot; Öffnungspixel")


@router.post(
    "/emails", response_model=EmailAusgabe, status_code=status.HTTP_201_CREATED, summary="E-Mail aus Vorlage senden",
    responses={**FEHLER, 403: {"model": Fehler, "description": "firma.bearbeiten fehlt"},
               404: {"model": Fehler, "description": "Empfänger, Vorlage oder Angebot nicht vorhanden oder nicht sichtbar (R-02)"},
               409: {"model": Fehler, "description": "angebot_status (Annahme-Link vor dem ersten Versand)"},
               422: {"model": Fehler, "description": "empfaenger_fehlt, platzhalter_unbekannt, ansprechpartner_falsche_firma, validierung"},
               503: {"model": Fehler, "description": "mailversand_nicht_konfiguriert, mailversand_fehlgeschlagen"}},
)
def post_email(eingabe: EmailNeu, angemeldet: Angemeldet = Depends(recht_erforderlich("firma.bearbeiten")),
               sitzung: Session = Depends(db_sitzung)):
    """[A-07] Mail an eine Beschäftigung über den Mail-Adapter; es entstehen email_nachricht und Verlaufseintrag."""
    from app.angebot_versand import einzelmail_senden

    m = einzelmail_senden(sitzung, angemeldet, eingabe)
    sitzung.commit()
    sitzung.refresh(m)
    return _aus(sitzung, angemeldet, m)


# ---------------------------------------------------------------- Outlook-Verbindung je Nutzer


def _status(sitzung: Session, angemeldet: Angemeldet) -> OutlookStatus:
    v = sitzung.get(BenutzerVerbindung, (angemeldet.benutzer.id, DIENST))
    return OutlookStatus(
        adapter=(m365_adapter().name), verbunden=v is not None, konto=v.konto if v else None,
        verbunden_am=v.verbunden_am if v else None, delta=v.delta_mail if v else None, ablage=ablage_modus(),
    )


@router.get("/integrationen/outlook", response_model=OutlookStatus, summary="Eigene Outlook-Verbindung", responses={**FEHLER, 503: {"model": Fehler}})
def get_outlook(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-14]"""
    return _status(sitzung, angemeldet)


@router.post("/integrationen/outlook/verbinden", response_model=OutlookStatus, status_code=status.HTTP_201_CREATED,
             summary="Eigenes Postfach verbinden", responses={**FEHLER, 422: {"model": Fehler}, 503: {"model": Fehler, "description": "m365_nicht_konfiguriert"}})
def post_verbinden(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-14] Verbindet das Postfach der angemeldeten Person (Konto = ihre E-Mail-Adresse). Mit `graph`
    folgt die Anmeldung bei Microsoft (OAuth) in Phase 6. Der Worker gleicht danach alle 10 Minuten ab."""
    b = angemeldet.benutzer
    if not b.email:
        raise ApiFehler(422, "email_fehlt", "Für Ihr Benutzerkonto ist keine E-Mail-Adresse hinterlegt.", {"feld": "email"})
    m365_adapter().verbinden(b.email.lower())
    v = sitzung.get(BenutzerVerbindung, (b.id, DIENST))
    if v is None:
        sitzung.add(BenutzerVerbindung(benutzer_id=b.id, dienst=DIENST, konto=b.email.lower()))
    sitzung.commit()
    return _status(sitzung, angemeldet)


@router.delete("/integrationen/outlook/verbinden", status_code=status.HTTP_204_NO_CONTENT, summary="Postfach trennen", responses=FEHLER)
def delete_verbinden(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-14] Bereits abgelegte Mails bleiben."""
    v = sitzung.get(BenutzerVerbindung, (angemeldet.benutzer.id, DIENST))
    if v is not None:
        sitzung.delete(v)
        sitzung.commit()


@router.post("/integrationen/outlook/abgleichen", response_model=AbgleichErgebnis, summary="Eigenes Postfach jetzt abgleichen",
             responses={**FEHLER, 409: {"model": Fehler, "description": "nicht_verbunden"}, 503: {"model": Fehler}})
def post_abgleichen(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-14] Wie der Worker-Job, sofort und nur für das eigene Postfach."""
    v = sitzung.get(BenutzerVerbindung, (angemeldet.benutzer.id, DIENST))
    if v is None:
        raise ApiFehler(409, "nicht_verbunden", "Ihr Postfach ist nicht verbunden.")
    return AbgleichErgebnis(**abgleichen(sitzung, v).als_dict())


@router.post(
    "/integrationen/outlook/kalender/abgleichen",
    response_model=KalenderAbgleich,
    summary="Eigenen Outlook-Kalender jetzt abgleichen",
    responses={**FEHLER, 409: {"model": Fehler, "description": "nicht_verbunden"}, 503: {"model": Fehler, "description": "m365_nicht_konfiguriert"}},
)
def post_kalender_abgleichen(angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-15] Wie der Worker-Job (alle 10 Minuten), sofort und nur für die eigenen Aufgaben und Termine:
    beide Richtungen, jüngere Änderung gewinnt, Hinweis bei Konflikt (docs/architektur.md 11.7)."""
    from app.kalender_dienst import abgleichen as kalender_abgleichen

    v = sitzung.get(BenutzerVerbindung, (angemeldet.benutzer.id, DIENST))
    if v is None:
        raise ApiFehler(409, "nicht_verbunden", "Ihr Outlook ist nicht verbunden.")
    return KalenderAbgleich(**kalender_abgleichen(sitzung, v).als_dict())
