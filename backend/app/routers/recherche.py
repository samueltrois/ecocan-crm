"""Firmenanlage aus dem Internet: Recherche nach Name oder Website, UID-Prüfung über VIES [K-16] [K-02] [K-03] [K-04].

Die Recherche schreibt keine Firma. Sie liefert Vorschläge samt Ergebnis der UID-Prüfung, Dublettenhinweis
(K-02) und ähnlichen Firmen (K-03). Übernommen wird erst durch einen Menschen: mit Recht firma.anlegen per
POST /firmen, sonst als Vorschlag per POST /firmenvorschlaege (Freigabe K-04). Beide Wege prüfen K-02/K-03
erneut und übernehmen mit `uid_pruefung_id` den Nachweis der VIES-Abfrage.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import aehnliche_firmen, dubletten_pruefen, firmenbuchnummer_normalisieren, uid_normalisieren
from app.integrationen.recherche import recherche_adapter, vies_adapter
from app.modelle import UidPruefung
from app.rechte import Angemeldet
from app.schemas import Fehler

router = APIRouter(tags=["Firmenrecherche"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}


class RechercheEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, description="Firmenname (ganz oder teilweise)")
    website: str | None = Field(default=None, description="Website oder Domain, z. B. beispiel.example")


class UidPruefungAusgabe(BaseModel):
    id: int
    uid: str
    gueltig: bool | None
    name: str | None
    adresse: str | None
    geprueft_am: datetime
    adapter: str


class VorschlagDaten(BaseModel):
    name: str
    strasse: str | None
    plz: str | None
    ort: str | None
    land: str
    uid: str | None
    firmenbuchnummer: str | None
    telefon: str | None
    email: str | None
    website: str | None


class RechercheVorschlag(BaseModel):
    daten: VorschlagDaten = Field(description="Vorschlagswerte; als Grundlage für POST /firmen bzw. /firmenvorschlaege")
    quelle: str | None
    uid_pruefung: UidPruefungAusgabe | None
    dublette: dict | None = Field(description="K-02: {code, meldung, treffer}, wenn UID/Firmenbuchnummer schon vergeben ist (Anlage gesperrt)")
    aehnliche: list[dict] = Field(description="K-03: ähnliche Firmen (Neuanlage nur mit Bestätigung)")
    uebernahme: str = Field(description="anlegen (Recht firma.anlegen) | vorschlagen (firma.vorschlagen) | keine")


class RechercheAntwort(BaseModel):
    adapter: str
    vorschlaege: list[RechercheVorschlag]


def uid_pruefen_und_speichern(sitzung: Session, angemeldet: Angemeldet, uid: str) -> UidPruefungAusgabe:
    """[K-16] VIES-Abfrage, Ergebnis als Nachweis in uid_pruefung."""
    adapter = vies_adapter()
    e = adapter.uid_pruefen(uid)
    p = UidPruefung(
        uid=uid, gueltig=e.gueltig, name=e.name, adresse=e.adresse, antwort={**e.antwort, "adapter": adapter.name},
        geprueft_von=angemeldet.benutzer.id,
    )
    sitzung.add(p)
    sitzung.flush()
    sitzung.refresh(p)
    return UidPruefungAusgabe(id=p.id, uid=p.uid, gueltig=p.gueltig, name=p.name, adresse=p.adresse, geprueft_am=p.geprueft_am, adapter=adapter.name)


def _uebernahme(angemeldet: Angemeldet) -> str:
    if angemeldet.hat("firma.anlegen"):
        return "anlegen"
    return "vorschlagen" if angemeldet.hat("firma.vorschlagen") else "keine"


@router.post(
    "/firmen/recherche",
    response_model=RechercheAntwort,
    summary="Firmendaten aus dem Internet vorschlagen",
    responses={**FEHLER, 403: {"model": Fehler}, 422: {"model": Fehler, "description": "eingabe_fehlt"}, 503: {"model": Fehler}},
)
def post_recherche(eingabe: RechercheEingabe, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-16] Name oder Website → Vorschläge (Name, Adresse, UID, Firmenbuchnummer, Kontakt) über den
    Recherche-Adapter; jede UID wird über VIES geprüft (Nachweis in uid_pruefung). Dazu K-02-Dublette und
    K-03-ähnliche Firmen. Es wird **keine Firma** angelegt. Recht: firma.anlegen oder firma.vorschlagen."""
    if not (angemeldet.hat("firma.anlegen") or angemeldet.hat("firma.vorschlagen")):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": "firma.vorschlagen"})
    name = (eingabe.name or "").strip() or None
    website = (eingabe.website or "").strip() or None
    if not name and not website:
        raise ApiFehler(422, "eingabe_fehlt", "Bitte einen Firmennamen oder eine Website eingeben.", {"feld": "name"})
    adapter = recherche_adapter()
    vorschlaege = []
    for v in adapter.recherchieren(name, website):
        daten = v.daten()
        try:
            daten["uid"] = uid_normalisieren(daten["uid"])
        except ApiFehler:
            daten["uid"] = None
        try:
            daten["firmenbuchnummer"] = firmenbuchnummer_normalisieren(daten["firmenbuchnummer"])
        except ApiFehler:
            daten["firmenbuchnummer"] = None
        pruefung = uid_pruefen_und_speichern(sitzung, angemeldet, daten["uid"]) if daten["uid"] else None
        dublette = None
        try:
            dubletten_pruefen(
                sitzung, angemeldet, uid=daten["uid"], firmenbuchnummer=daten["firmenbuchnummer"],
                ist_gemeinde=False, name=daten["name"], plz=daten["plz"],
            )
        except ApiFehler as f:
            dublette = {"code": f.code, "meldung": f.meldung, "treffer": (f.details or {}).get("treffer", [])}
        _, aehnliche = aehnliche_firmen(sitzung, angemeldet, daten["name"])
        vorschlaege.append(
            RechercheVorschlag(
                daten=VorschlagDaten(**daten), quelle=v.quelle, uid_pruefung=pruefung, dublette=dublette,
                aehnliche=aehnliche, uebernahme="keine" if dublette else _uebernahme(angemeldet),
            )
        )
    sitzung.commit()
    return RechercheAntwort(adapter=adapter.name, vorschlaege=vorschlaege)


@router.get(
    "/uid/{uid}/pruefung",
    response_model=UidPruefungAusgabe,
    summary="UID über die EU-Prüfung (VIES) prüfen",
    responses={**FEHLER, 422: {"model": Fehler, "description": "uid_ungueltig (Format)"}, 503: {"model": Fehler, "description": "vies_nicht_konfiguriert"}},
)
def get_uid_pruefung(
    uid: str = Path(description="UID, z. B. ATU99000001 (Leerzeichen erlaubt)"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-16] [K-02] Prüft die UID und speichert das Ergebnis als Nachweis (uid_pruefung). Die `id` kann
    beim Anlegen bzw. Vorschlagen der Firma als `uid_pruefung_id` mitgegeben werden."""
    n = uid_normalisieren(uid)
    if n is None:
        raise ApiFehler(422, "uid_ungueltig", "Die UID hat kein gültiges Format (z. B. ATU12345678).", {"feld": "uid", "wert": uid})
    aus = uid_pruefen_und_speichern(sitzung, angemeldet, n)
    sitzung.commit()
    return aus
