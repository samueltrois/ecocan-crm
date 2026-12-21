"""Telefonie: Anrufer erkennen, Klick zum Wählen, Telefonnotiz [K-17] [K-10] [R-02].

* POST /integrationen/telefon/ereignis – die Telefonanlage meldet Anrufe (gemeinsames Geheimnis im
  Kopf `X-Telefon-Geheimnis`, Variable TELEFON_EREIGNIS_GEHEIMNIS). Gleiche `anlage_ref` = derselbe
  Anruf (Dauer/angenommen werden ergänzt, keine Doppelten).
* GET /telefon/erkennen?nummer= – wer ruft an (E.164, v_telefonverzeichnis, nur sichtbare Daten).
* POST /telefon/waehlen – Telefon-Adapter (test, tel_link, Anlage in Phase 6).
* GET /anrufe – eigene Anrufe (Oberfläche fragt regelmäßig nach neuen eingehenden Anrufen).
* POST /anrufe/{id}/notiz – Telefonnotiz als Verlaufseintrag Art `telefon` mit `anruf_id`.
"""

import hmac
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz, personenname
from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.config import einstellungen
from app.db import db_sitzung, kontext_setzen
from app.fehler import ApiFehler
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.telefon import telefon_adapter
from app.modelle import Anruf, Benutzer, Firma, Person, Verlaufseintrag
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.schemas_personen import FirmaKurz, PersonKurz, VerlaufAusgabe
from app.sichtbarkeit import firma_holen, firma_ist_sichtbar, firma_sichtbar, person_holen, sieht_alle
from app.telefon_dienst import erkennen, nummer_normalisieren, nummer_pruefen, treffer_ausgeben

router = APIRouter(tags=["Telefonie"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
bearbeiten = recht_erforderlich("firma.bearbeiten")


# ---------------------------------------------------------------- Schemas


class TelefonEreignis(BaseModel):
    """Allgemeines Ereignisformat der Telefonanlage (docs/architektur.md, Abschnitt 2)."""

    model_config = ConfigDict(extra="ignore")
    richtung: Literal["eingehend", "ausgehend"]
    rufnummer: str = Field(min_length=1, description="Nummer der Gegenseite, beliebiges Format; wird nach E.164 normalisiert")
    nebenstelle: str | None = Field(default=None, description="Nebenstelle des Mitarbeiters (benutzer.nebenstelle)")
    zeitpunkt: datetime | None = Field(default=None, description="Beginn; Standard jetzt")
    anlage_ref: str | None = Field(default=None, description="ID des Anrufs in der Anlage; gleiche ID = derselbe Anruf")
    dauer_sekunden: int | None = Field(default=None, ge=0)
    angenommen: bool | None = None


class TrefferAusgabe(BaseModel):
    art: Literal["person", "firma", "zentrale"]
    firma: FirmaKurz | None
    person: PersonKurz | None


class AnrufAusgabe(BaseModel):
    id: int
    richtung: str
    rufnummer: str
    benutzer: BenutzerKurz | None
    beginn: datetime
    dauer_sekunden: int | None
    angenommen: bool | None
    anlage_ref: str | None
    herkunft: Literal["ereignis", "waehlen", "testanruf"] = Field(
        description="Entstehung: ereignis = Meldung der Telefonanlage, waehlen = Klick zum Wählen, testanruf = simuliert"
    )
    erkannt_firma: FirmaKurz | None = Field(description="null, wenn nicht erkannt oder für Sie nicht sichtbar (R-02)")
    erkannt_person: PersonKurz | None
    verlauf_ids: list[int] = Field(description="Telefonnotizen zu diesem Anruf")


class EreignisAntwort(BaseModel):
    anruf_id: int
    neu: bool
    rufnummer: str
    benutzer_id: int | None
    treffer: list[TrefferAusgabe]


class ErkennenAntwort(BaseModel):
    nummer: str
    erkannt: TrefferAusgabe | None
    treffer: list[TrefferAusgabe]


class WaehlenEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nummer: str = Field(min_length=1)
    firma_id: int | None = None
    person_id: int | None = None


class WaehlenAntwort(BaseModel):
    adapter: str
    status: Literal["gewaehlt", "tel_link"]
    nummer: str
    tel_link: str = Field(description="tel:+43… zum Öffnen am Handy/PC")
    anruf_id: int


class TelefonnotizNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1)
    betreff: str | None = None
    firma_id: int | None = Field(default=None, description="Standard: erkannte Firma des Anrufs")
    person_id: int | None = Field(default=None, description="Standard: erkannte Person des Anrufs")


# ---------------------------------------------------------------- Hilfen


def _anruf_ausgeben(sitzung: Session, angemeldet: Angemeldet, a: Anruf) -> AnrufAusgabe:
    f = sitzung.get(Firma, a.erkannt_firma_id) if a.erkannt_firma_id else None
    if f is not None and not firma_ist_sichtbar(sitzung, angemeldet, f.id):
        f = None
    p = sitzung.get(Person, a.erkannt_person_id) if a.erkannt_person_id else None
    if p is not None and f is None and a.erkannt_firma_id:
        p = None  # Person einer nicht sichtbaren Firma nicht zeigen
    verlauf = list(sitzung.scalars(select(Verlaufseintrag.id).where(Verlaufseintrag.anruf_id == a.id).order_by(Verlaufseintrag.id)))
    return AnrufAusgabe(
        id=a.id,
        richtung=a.richtung,
        rufnummer=a.rufnummer,
        benutzer=benutzer_kurz(sitzung, a.benutzer_id),
        beginn=a.beginn,
        dauer_sekunden=a.dauer_sekunden,
        angenommen=a.angenommen,
        anlage_ref=a.anlage_ref,
        herkunft=a.herkunft,
        erkannt_firma=FirmaKurz(id=f.id, name=f.name) if f else None,
        erkannt_person=PersonKurz(id=p.id, name=personenname((p.titel, p.vorname, p.nachname))) if p else None,
        verlauf_ids=verlauf,
    )


def _anruf_sichtbar(angemeldet: Angemeldet):
    """Eigene Anrufe; mit firma.lesen_alle alle; sonst auch Anrufe erkannter sichtbarer Firmen."""
    if sieht_alle(angemeldet):
        return Anruf.id.is_not(None)
    return or_(
        Anruf.benutzer_id == angemeldet.benutzer.id,
        Anruf.erkannt_firma_id.is_not(None) & firma_sichtbar(angemeldet, Anruf.erkannt_firma_id),
    )


def _anruf_holen(sitzung: Session, angemeldet: Angemeldet, anruf_id: int) -> Anruf:
    a = sitzung.scalars(select(Anruf).where(Anruf.id == anruf_id, _anruf_sichtbar(angemeldet))).first()
    if a is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Anruf wurde nicht gefunden.", {"anruf_id": anruf_id})
    return a


# ---------------------------------------------------------------- Ereignis der Telefonanlage


@router.post(
    "/integrationen/telefon/ereignis",
    response_model=EreignisAntwort,
    status_code=status.HTTP_201_CREATED,
    summary="Anrufereignis der Telefonanlage (ohne Login, gemeinsames Geheimnis)",
    responses={
        200: {"description": "Anruf mit gleicher anlage_ref aktualisiert"},
        401: {"model": Fehler, "description": "geheimnis_ungueltig"},
        422: {"model": Fehler},
        503: {"model": Fehler, "description": "telefon_nicht_konfiguriert (TELEFON_EREIGNIS_GEHEIMNIS fehlt)"},
    },
)
def post_telefon_ereignis(
    ereignis: TelefonEreignis,
    response: Response,
    x_telefon_geheimnis: str | None = Header(default=None),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-17] Die Anlage meldet Beginn (und später Ende) eines Anrufs. Die API erkennt Firma/Person über
    v_telefonverzeichnis (alle Firmen, die Anlage hat keine Rechte) und ordnet den Anruf über die
    Nebenstelle einem Benutzer zu. Ohne konfiguriertes Geheimnis wird nichts angenommen (503)."""
    geheimnis = einstellungen().telefon_ereignis_geheimnis
    if not geheimnis:
        raise AdapterNichtKonfiguriert(
            "telefon", "ereignis",
            "Der Empfang von Anrufereignissen ist nicht konfiguriert (TELEFON_EREIGNIS_GEHEIMNIS fehlt).",
        )
    if not x_telefon_geheimnis or not hmac.compare_digest(x_telefon_geheimnis.encode(), geheimnis.encode()):
        raise ApiFehler(401, "geheimnis_ungueltig", "Das Geheimnis der Telefonanlage ist falsch oder fehlt.")
    kontext_setzen(sitzung, None, "integration")  # [T-06]
    nummer = nummer_normalisieren(ereignis.rufnummer) or ereignis.rufnummer.strip()
    benutzer_id = None
    if ereignis.nebenstelle:
        benutzer_id = sitzung.scalar(
            select(Benutzer.id).where(Benutzer.nebenstelle == ereignis.nebenstelle.strip(), Benutzer.aktiv.is_(True)).order_by(Benutzer.id)
        )
    treffer = erkennen(sitzung, nummer) if nummer.startswith("+") else []
    anruf = None
    if ereignis.anlage_ref:
        anruf = sitzung.scalars(select(Anruf).where(Anruf.anlage_ref == ereignis.anlage_ref).with_for_update()).first()
    neu = anruf is None
    if neu:
        anruf = Anruf(
            herkunft="ereignis",  # [K-17] bleibt bei späteren Meldungen mit gleicher anlage_ref unverändert
            anlage_ref=ereignis.anlage_ref,
            richtung=ereignis.richtung,
            rufnummer=nummer,
            benutzer_id=benutzer_id,
            beginn=ereignis.zeitpunkt or datetime.now(UTC),
            dauer_sekunden=ereignis.dauer_sekunden,
            angenommen=ereignis.angenommen,
            erkannt_firma_id=treffer[0].firma_id if treffer else None,
            erkannt_person_id=treffer[0].person_id if treffer else None,
        )
        sitzung.add(anruf)
    else:
        if ereignis.dauer_sekunden is not None:
            anruf.dauer_sekunden = ereignis.dauer_sekunden
        if ereignis.angenommen is not None:
            anruf.angenommen = ereignis.angenommen
        if anruf.benutzer_id is None and benutzer_id is not None:
            anruf.benutzer_id = benutzer_id
        response.status_code = status.HTTP_200_OK
    sitzung.commit()
    return EreignisAntwort(
        anruf_id=anruf.id,
        neu=neu,
        rufnummer=anruf.rufnummer,
        benutzer_id=anruf.benutzer_id,
        treffer=[TrefferAusgabe(**t) for t in treffer_ausgeben(sitzung, treffer)],
    )


# ---------------------------------------------------------------- Erkennen, Wählen


@router.get(
    "/telefon/erkennen",
    response_model=ErkennenAntwort,
    summary="Anrufer erkennen",
    responses={**FEHLER, 422: {"model": Fehler, "description": "nummer_ungueltig"}},
)
def get_erkennen(
    nummer: str = Query(min_length=1, description="beliebiges Format, z. B. 0664 1234567 oder +43 1 234 56"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-17] Normalisiert nach E.164 und sucht in Firmennummern, Durchwahlen und Mobilnummern
    (v_telefonverzeichnis). Reihenfolge: Person, Firma, Zentrale (Durchwahl einer Firmennummer).
    Nur Firmen/Personen, die Sie sehen dürfen (R-02). `erkannt` = erster Treffer."""
    n = nummer_pruefen(nummer)
    treffer = [TrefferAusgabe(**t) for t in treffer_ausgeben(sitzung, erkennen(sitzung, n, angemeldet))]
    return ErkennenAntwort(nummer=n, erkannt=treffer[0] if treffer else None, treffer=treffer)


@router.post(
    "/telefon/waehlen",
    response_model=WaehlenAntwort,
    summary="Klick zum Wählen",
    responses={**FEHLER, 404: {"model": Fehler}, 422: {"model": Fehler, "description": "nummer_ungueltig"}, 503: {"model": Fehler}},
)
def post_waehlen(eingabe: WaehlenEingabe, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-17] Wählt über den Telefon-Adapter von der Nebenstelle der angemeldeten Person und legt einen
    ausgehenden Anruf an (für die Telefonnotiz). `tel_link` öffnet die Oberfläche selbst."""
    n = nummer_pruefen(eingabe.nummer)
    firma_id = person_id = None
    if eingabe.firma_id is not None:
        firma_id = firma_holen(sitzung, angemeldet, eingabe.firma_id).id
    if eingabe.person_id is not None:
        person_id = person_holen(sitzung, angemeldet, eingabe.person_id).id
    if firma_id is None and person_id is None and (t := erkennen(sitzung, n, angemeldet)):
        firma_id, person_id = t[0].firma_id, t[0].person_id
    adapter = telefon_adapter()
    ergebnis = adapter.waehlen(angemeldet.benutzer.nebenstelle, n)
    anruf = Anruf(
        herkunft="waehlen",  # [K-17]
        anlage_ref=ergebnis.anlage_ref,
        richtung="ausgehend",
        rufnummer=n,
        benutzer_id=angemeldet.benutzer.id,
        beginn=datetime.now(UTC),
        erkannt_firma_id=firma_id,
        erkannt_person_id=person_id,
    )
    sitzung.add(anruf)
    sitzung.commit()
    return WaehlenAntwort(adapter=adapter.name, status=ergebnis.status, nummer=n, tel_link=f"tel:{n}", anruf_id=anruf.id)


class TestanrufEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rufnummer: str = Field(min_length=1)


@router.post(
    "/telefon/testanruf",
    response_model=AnrufAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Testanruf simulieren (nur TELEFON_ADAPTER=test)",
    responses={**FEHLER, 409: {"model": Fehler, "description": "nur_im_testmodus"}, 422: {"model": Fehler}},
)
def post_testanruf(eingabe: TestanrufEingabe, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-17] Knopf „Testanruf simulieren“: ein eingehender Anruf an die angemeldete Person, wie ihn die
    Anlage melden würde (Erkennung wie beim Ereignis). Nur im Testmodus."""
    if telefon_adapter().name != "test":
        raise ApiFehler(409, "nur_im_testmodus", "Testanrufe gibt es nur mit TELEFON_ADAPTER=test.")
    n = nummer_pruefen(eingabe.rufnummer, "rufnummer")
    t = erkennen(sitzung, n)
    a = Anruf(
        herkunft="testanruf",  # [K-17]
        anlage_ref=f"test-{uuid.uuid4()}", richtung="eingehend", rufnummer=n, benutzer_id=angemeldet.benutzer.id,
        beginn=datetime.now(UTC), angenommen=True,
        erkannt_firma_id=t[0].firma_id if t else None, erkannt_person_id=t[0].person_id if t else None,
    )
    sitzung.add(a)
    sitzung.commit()
    return _anruf_ausgeben(sitzung, angemeldet, a)


# ---------------------------------------------------------------- Anrufe und Telefonnotiz


@router.get("/anrufe", response_model=Seite[AnrufAusgabe], summary="Anrufe", responses=FEHLER)
def get_anrufe(
    alle: bool = Query(default=False, description="false = nur eigene (Nebenstelle); true = alle sichtbaren"),
    richtung: Literal["eingehend", "ausgehend"] | None = None,
    seit: datetime | None = Query(default=None, description="nur Anrufe ab diesem Zeitpunkt (für regelmäßiges Abfragen)"),
    firma_id: int | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-17] Neueste zuerst. Die Oberfläche fragt mit `seit` nach neuen eingehenden Anrufen und zeigt den
    erkannten Anrufer an."""
    q = select(Anruf).where(_anruf_sichtbar(angemeldet))
    if not alle:
        q = q.where(Anruf.benutzer_id == angemeldet.benutzer.id)
    if richtung:
        q = q.where(Anruf.richtung == richtung)
    if seit is not None:
        q = q.where(Anruf.beginn >= seit)
    if firma_id is not None:
        q = q.where(Anruf.erkannt_firma_id == firma_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(Anruf.beginn.desc(), Anruf.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite))
    return Seite[AnrufAusgabe](eintraege=[_anruf_ausgeben(sitzung, angemeldet, a) for a in zeilen], gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/anrufe/{anruf_id}", response_model=AnrufAusgabe, summary="Ein Anruf", responses={**FEHLER, 404: {"model": Fehler}})
def get_anruf(anruf_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-17]"""
    return _anruf_ausgeben(sitzung, angemeldet, _anruf_holen(sitzung, angemeldet, anruf_id))


@router.post(
    "/anrufe/{anruf_id}/notiz",
    response_model=VerlaufAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Telefonnotiz zum Anruf",
    responses={
        **FEHLER,
        403: {"model": Fehler, "description": "Recht firma.bearbeiten fehlt"},
        404: {"model": Fehler},
        422: {"model": Fehler, "description": "firma_fehlt (Anrufer nicht erkannt: firma_id angeben)"},
    },
)
def post_telefonnotiz(
    anruf_id: int, eingabe: TelefonnotizNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[K-17] [K-10] Verlaufseintrag Art `telefon` mit `anruf_id` bei der erkannten (oder angegebenen) Firma.
    Quelle `telefonanlage`, wenn der Anruf von der Anlage gemeldet wurde, sonst `manuell`. Mehrere Notizen
    je Anruf sind möglich. Die KI-Kurzfassung (K-15) lässt sich danach mit POST /verlauf/{id}/zusammenfassen erzeugen."""
    from app.routers.verlauf import verlauf_ausgeben

    a = _anruf_holen(sitzung, angemeldet, anruf_id)
    text_ = eingabe.text.strip()
    if not text_:
        raise ApiFehler(422, "inhalt_fehlt", "Bitte einen Text eingeben.", {"feld": "text"})
    firma_id = eingabe.firma_id if eingabe.firma_id is not None else a.erkannt_firma_id
    if firma_id is None:
        raise ApiFehler(
            422, "firma_fehlt", "Der Anrufer wurde nicht erkannt. Bitte die Firma auswählen.", {"feld": "firma_id", "rufnummer": a.rufnummer}
        )
    firma_holen(sitzung, angemeldet, firma_id)
    person_id = eingabe.person_id if eingabe.person_id is not None else (a.erkannt_person_id if firma_id == a.erkannt_firma_id else None)
    if person_id is not None:
        person_holen(sitzung, angemeldet, person_id)
    # [K-17] Anruf ist der (Test-)Anlage bekannt: gemeldet oder simuliert; gewählt nur, wenn der Adapter
    # über die Anlage gewählt hat (anlage_ref), nicht beim reinen tel:-Link
    von_anlage = a.herkunft in ("ereignis", "testanruf") or a.anlage_ref is not None
    v = Verlaufseintrag(
        firma_id=firma_id,
        person_id=person_id,
        art_id=wert_id(sitzung, "verlaufsart", "telefon", "art"),
        zeitpunkt=a.beginn,
        betreff=(eingabe.betreff or "").strip() or ("Anruf von " if a.richtung == "eingehend" else "Anruf bei ") + a.rufnummer,
        text=text_,
        quelle="telefonanlage" if von_anlage else "manuell",
        anruf_id=a.id,
        erfasst_von=angemeldet.benutzer.id,
    )
    sitzung.add(v)
    sitzung.commit()
    sitzung.refresh(v)
    return verlauf_ausgeben(sitzung, [v])[0]
