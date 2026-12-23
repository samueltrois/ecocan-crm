"""Firmen [K-01] [K-02] [K-03] [K-04] [K-06] [K-08] [K-11] [K-12] [R-02].

* GET /firmen: Liste mit Filtern und Seitenblättern, nur sichtbare Firmen (R-02)
* GET /firmen/aehnliche?name=: ähnliche Firmen beim Tippen (K-03), über alle Firmen
* POST /firmen: nur mit Recht firma.anlegen (K-04); 409 bei Dublette (K-02) oder ähnlichen
  Firmen ohne aehnliche_bestaetigt=true (K-03)
* GET/PATCH /firmen/{id}: Detail und Teiländerung (PATCH mit Recht firma.bearbeiten)
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auswahl import wert_id, werte_ids
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import (
    aehnliche_firmen,
    auswahlwerte_je_id,
    dubletten_pruefen,
    firma_anlegen,
    firmenbuchnummer_normalisieren,
    integritaet_uebersetzen,
    name_normalisieren,
    typen_setzen,
    uid_normalisieren,
    verweise_pruefen,
)
from app.modelle import Auswahlwert, Benutzer, Firma, FirmaTyp, Konzern
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import (
    AehnlicheAntwort,
    BenutzerKurz,
    FirmaAenderung,
    FirmaAusgabe,
    FirmaNeu,
    KonzernKurz,
    Seite,
    WertKurz,
)
from app.sichtbarkeit import firma_holen, firma_sichtbar
from app import zusatzfelder as zf

router = APIRouter(tags=["Firmen"])
RECHT_ANLEGEN = "firma.anlegen"
RECHT_BEARBEITEN = "firma.bearbeiten"
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_409 = {
    409: {
        "model": Fehler,
        "description": "dublette_uid / dublette_firmenbuchnummer / dublette_gemeinde (K-02, harte Sperre) "
        "oder aehnliche_firmen (K-03, mit aehnliche_bestaetigt=true erneut senden); details.treffer",
    }
}
SORTIERUNGEN = {
    "name": Firma.name,
    "naechster_kontakt": Firma.naechster_kontakt,
    "geaendert_am": Firma.geaendert_am,
    "erstellt_am": Firma.erstellt_am,
}


# ---------------------------------------------------------------- Ausgabe


def firmen_ausgeben(sitzung: Session, firmen: list[Firma]) -> list[FirmaAusgabe]:
    """Firmen mit Auswahlwerten, Typen, Konzern und Betreuer (gesammelt geladen)."""
    if not firmen:
        return []
    werte = auswahlwerte_je_id(sitzung)
    ids = [f.id for f in firmen]
    typen: dict[int, list[Auswahlwert]] = {}
    for ft in sitzung.scalars(select(FirmaTyp).where(FirmaTyp.firma_id.in_(ids))):
        typen.setdefault(ft.firma_id, []).append(werte[ft.typ_id])
    konzerne = {
        k.id: k
        for k in sitzung.scalars(select(Konzern).where(Konzern.id.in_({f.konzern_id for f in firmen if f.konzern_id})))
    }
    betreuer = {
        b.id: b
        for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_({f.betreuer_id for f in firmen if f.betreuer_id})))
    }

    def kurz(wid):
        return WertKurz(code=werte[wid].code, bezeichnung=werte[wid].bezeichnung) if wid else None

    defs = zf.definitionen(sitzung, "firma")  # [R-03]
    aus = []
    for f in firmen:
        k = konzerne.get(f.konzern_id)
        b = betreuer.get(f.betreuer_id)
        aus.append(
            FirmaAusgabe(
                id=f.id,
                name=f.name,
                name_normalisiert=f.name_normalisiert,
                ist_gemeinde=f.ist_gemeinde,
                uid=f.uid,
                firmenbuchnummer=f.firmenbuchnummer,
                konzern=KonzernKurz(id=k.id, name=k.name) if k else None,
                strasse=f.strasse,
                plz=f.plz,
                ort=f.ort,
                land=f.land,
                telefon=f.telefon,
                email=f.email,
                website=f.website,
                geo_breite=f.geo_breite,
                geo_laenge=f.geo_laenge,
                status=kurz(f.status_id),
                naechster_kontakt=f.naechster_kontakt,
                klassifizierung=kurz(f.klassifizierung_id),
                lead_quelle=kurz(f.lead_quelle_id),
                typen=[kurz(t.id) for t in sorted(typen.get(f.id, []), key=lambda t: (t.sortierung, t.code))],
                tippgeber_firma_id=f.tippgeber_firma_id,
                tippgeber_person_id=f.tippgeber_person_id,
                betreuer=BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None,
                besuchsintervall_tage=f.besuchsintervall_tage,
                aktiv=f.aktiv,
                aehnliche_bestaetigt_von=f.aehnliche_bestaetigt_von,
                aehnliche_bestaetigt_am=f.aehnliche_bestaetigt_am,
                **zf.ausgeben(sitzung, "firma", f.zusatzfelder, defs),
                erstellt_am=f.erstellt_am,
                erstellt_von=f.erstellt_von,
                geaendert_am=f.geaendert_am,
            )
        )
    return aus


def firma_ausgeben(sitzung: Session, firma: Firma) -> FirmaAusgabe:
    return firmen_ausgeben(sitzung, [firma])[0]


# ---------------------------------------------------------------- Endpunkte


@router.get("/firmen", response_model=Seite[FirmaAusgabe], summary="Firmen suchen und filtern", responses=FEHLER)
def get_firmen(
    suche: str | None = Query(default=None, description="Teil des Namens (auch ohne Rechtsform), UID oder Firmenbuchnummer"),
    typ: str | None = Query(default=None, description="[K-01] Code der Liste firmentyp"),
    status_: str | None = Query(default=None, alias="status", description="[K-08] Code der Liste kundenstatus"),
    klassifizierung: str | None = Query(default=None, description="[K-11] a, b, c"),
    lead_quelle: str | None = Query(default=None, description="[K-12] Code der Liste lead_quelle"),
    konzern_id: int | None = Query(default=None, description="[K-06]"),
    betreuer_id: int | None = None,
    aktiv: bool | None = None,
    ist_gemeinde: bool | None = None,
    sortierung: Literal[
        "name", "-name", "naechster_kontakt", "-naechster_kontakt", "geaendert_am", "-geaendert_am", "erstellt_am", "-erstellt_am"
    ] = "name",
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-01] [K-08] [K-11] [K-12] [R-02] Nur für die Person sichtbare Firmen."""
    q = select(Firma).where(firma_sichtbar(angemeldet))
    if suche and suche.strip():
        roh = suche.strip()
        norm = name_normalisieren(sitzung, roh)
        kompakt = "".join(z for z in roh.upper() if z.isalnum())
        bedingungen = [Firma.name.ilike(f"%{roh}%")]
        if norm:
            bedingungen.append(Firma.name_normalisiert.contains(norm))
        if kompakt:
            bedingungen += [Firma.uid.contains(kompakt), Firma.firmenbuchnummer.contains(kompakt.removeprefix("FN") or kompakt)]
        q = q.where(or_(*bedingungen))
    if typ:
        tid = wert_id(sitzung, "firmentyp", typ, "typ")
        q = q.where(Firma.id.in_(select(FirmaTyp.firma_id).where(FirmaTyp.typ_id == tid)))
    if status_:
        q = q.where(Firma.status_id == wert_id(sitzung, "kundenstatus", status_, "status"))
    if klassifizierung:
        q = q.where(Firma.klassifizierung_id == wert_id(sitzung, "klassifizierung", klassifizierung, "klassifizierung"))
    if lead_quelle:
        q = q.where(Firma.lead_quelle_id == wert_id(sitzung, "lead_quelle", lead_quelle, "lead_quelle"))
    if konzern_id is not None:
        q = q.where(Firma.konzern_id == konzern_id)
    if betreuer_id is not None:
        q = q.where(Firma.betreuer_id == betreuer_id)
    if aktiv is not None:
        q = q.where(Firma.aktiv.is_(aktiv))
    if ist_gemeinde is not None:
        q = q.where(Firma.ist_gemeinde.is_(ist_gemeinde))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    spalte = SORTIERUNGEN[sortierung.lstrip("-")]
    q = q.order_by(spalte.desc() if sortierung.startswith("-") else spalte, Firma.id)
    firmen = sitzung.scalars(q.offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[FirmaAusgabe](eintraege=firmen_ausgeben(sitzung, list(firmen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get(
    "/firmen/aehnliche",
    response_model=AehnlicheAntwort,
    summary="Ähnliche Firmen beim Tippen",
    responses=FEHLER,
)
def get_aehnliche(
    name: str = Query(min_length=1, description="eingegebener Firmenname"),
    ausser_id: int | None = Query(default=None, description="diese Firma nicht melden (beim Bearbeiten)"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-03] Vergleich über den normalisierten Namen ohne Rechtsform (GmbH, AG, KG ...),
    Trigramm-Ähnlichkeit. Gesucht wird über alle Firmen, damit keine Dublette entsteht. Für
    Firmen, die Sie nach R-02 nicht sehen, kommen nur Name, PLZ und Ort (id = null)."""
    norm, treffer = aehnliche_firmen(sitzung, angemeldet, name, ausser_id)
    return AehnlicheAntwort(suchbegriff_normalisiert=norm, treffer=treffer)


@router.post(
    "/firmen",
    response_model=FirmaAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Firma anlegen",
    responses={**FEHLER, 403: {"model": Fehler, "description": "Recht firma.anlegen fehlt (K-04)"}, **FEHLER_409},
)
def post_firma(
    eingabe: FirmaNeu,
    angemeldet: Angemeldet = Depends(recht_erforderlich(RECHT_ANLEGEN)),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-01] [K-02] [K-03] [K-04] [K-08] [K-11] [K-12] Nur Personen mit Recht firma.anlegen.
    Ohne dieses Recht: POST /firmenvorschlaege."""
    firma = firma_anlegen(sitzung, angemeldet, eingabe.model_dump(), eingabe.aehnliche_bestaetigt)
    sitzung.commit()
    sitzung.refresh(firma)
    return firma_ausgeben(sitzung, firma)


@router.get(
    "/firmen/{firma_id}",
    response_model=FirmaAusgabe,
    summary="Eine Firma",
    responses={**FEHLER, 404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar (R-02)"}},
)
def get_firma(firma_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-01] [K-08] [K-11] [K-12] [R-02]"""
    return firma_ausgeben(sitzung, firma_holen(sitzung, angemeldet, firma_id))


PFLICHT_BEI_AENDERUNG = ("name", "status", "naechster_kontakt", "ist_gemeinde", "land", "aktiv", "typen")


@router.patch(
    "/firmen/{firma_id}",
    response_model=FirmaAusgabe,
    summary="Firma ändern",
    responses={
        **FEHLER,
        403: {"model": Fehler, "description": "Recht firma.bearbeiten fehlt"},
        404: {"model": Fehler},
        409: {"model": Fehler, "description": "dublette_uid / dublette_firmenbuchnummer / dublette_gemeinde (K-02)"},
    },
)
def patch_firma(
    firma_id: int,
    eingabe: FirmaAenderung,
    angemeldet: Angemeldet = Depends(recht_erforderlich(RECHT_BEARBEITEN)),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-01] [K-02] [K-06] [K-08] [K-11] [K-12] Teiländerung. `status` und `naechster_kontakt`
    sind Pflicht und können nicht geleert werden (K-08). Doppelte UID/Firmenbuchnummer -> 409."""
    firma = firma_holen(sitzung, angemeldet, firma_id)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in PFLICHT_BEI_AENDERUNG:
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    if "uid" in daten:
        daten["uid"] = uid_normalisieren(daten["uid"])
    if "firmenbuchnummer" in daten:
        daten["firmenbuchnummer"] = firmenbuchnummer_normalisieren(daten["firmenbuchnummer"])
    if "name" in daten:
        daten["name"] = daten["name"].strip()
        if not daten["name"]:
            raise ApiFehler(422, "validierung", "Der Name darf nicht leer sein.", {"feld": "name"})
    if "land" in daten:
        daten["land"] = daten["land"].upper()
    for feld in ("strasse", "plz", "ort", "email", "website"):
        if isinstance(daten.get(feld), str):
            daten[feld] = daten[feld].strip() or None
    if "geo_breite" in daten or "geo_laenge" in daten:
        breite = daten.get("geo_breite", firma.geo_breite)
        laenge = daten.get("geo_laenge", firma.geo_laenge)
        if (breite is None) != (laenge is None):
            raise ApiFehler(422, "validierung", "geo_breite und geo_laenge nur gemeinsam angeben.", {"feld": "geo_breite"})
    verweise_pruefen(sitzung, daten)
    if daten.get("tippgeber_firma_id") == firma.id:
        raise ApiFehler(422, "validierung", "Eine Firma kann nicht ihr eigener Tippgeber sein.", {"feld": "tippgeber_firma_id"})
    if "status" in daten:
        daten["status_id"] = wert_id(sitzung, "kundenstatus", daten.pop("status"), "status")
    if "klassifizierung" in daten:
        daten["klassifizierung_id"] = wert_id(sitzung, "klassifizierung", daten.pop("klassifizierung"), "klassifizierung")
    if "lead_quelle" in daten:
        daten["lead_quelle_id"] = wert_id(sitzung, "lead_quelle", daten.pop("lead_quelle"), "lead_quelle")
    typ_ids = werte_ids(sitzung, "firmentyp", daten.pop("typen"), "typen") if "typen" in daten else None
    # [R-03] eigene Felder je Schlüssel zusammenführen; Pflicht nur, wenn zusatzfelder mitgesendet wird
    zusatz = daten.pop("zusatzfelder", None)
    if zusatz is not None:
        daten["zusatzfelder"] = zf.pruefen(sitzung, "firma", zusatz, firma.zusatzfelder, formular=True)

    # [K-02] Dublettenschutz mit den Werten nach der Änderung
    neu = {k: daten.get(k, getattr(firma, k)) for k in ("uid", "firmenbuchnummer", "ist_gemeinde", "name", "plz")}
    dubletten_pruefen(sitzung, angemeldet, ausser_id=firma.id, **neu)

    for feld, wert in daten.items():
        setattr(firma, feld, wert)
    try:
        sitzung.flush()
        if typ_ids is not None:
            typen_setzen(sitzung, firma.id, typ_ids)
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        raise (integritaet_uebersetzen(e) or e) from e
    sitzung.refresh(firma)
    return firma_ausgeben(sitzung, firma)
