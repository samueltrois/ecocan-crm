"""Leads: Tipps, Website-Anfragen, Messe-Kontakte [K-12] [K-21] [R-02].

Ein Lead ist keine Firma. Eine neue Firma entsteht erst über die Umwandlung mit Freigabe (K-04,
folgt). Tipps aus einer Sprachnotiz kommen mit Quelle `kundentipp` und Verweis auf den Tippgeber.

Sichtbarkeit (R-02): mit firma.lesen_alle alle Leads; sonst eigene (erstellt oder zugewiesen) und
Leads, deren Firma oder Tippgeber-Firma die Person sehen darf.
"""

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, true
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz, personenname
from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app import zusatzfelder as zf
from app.fehler import ApiFehler
from app.modelle import Auswahlwert, Benutzer, Firma, Freigabe, Lead, Person, Verlaufseintrag
from app.rechte import Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_erfassung import LeadAenderung, LeadAusgabe, LeadNeu
from app.schemas_projekte import ProjektLeadNeu
from app.schemas_firmen import FirmaNeu, Seite, WertKurz
from app.schemas_personen import FirmaKurz, PersonKurz
from app.email_zuordnung import zuordnen
from app.firmen_dienst import aehnliche_firmen
from app.sichtbarkeit import firma_holen, firma_ist_sichtbar, firma_sichtbar, person_holen, sieht_alle

router = APIRouter(tags=["Leads"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
anlegen = recht_erforderlich("firma.vorschlagen")
bearbeiten = recht_erforderlich("firma.bearbeiten")


def lead_sichtbar(angemeldet: Angemeldet):
    if sieht_alle(angemeldet):
        return true()
    me = angemeldet.benutzer.id
    return or_(
        Lead.erstellt_von == me,
        Lead.zugewiesen_an == me,
        Lead.firma_id.is_not(None) & firma_sichtbar(angemeldet, Lead.firma_id),
        Lead.tippgeber_firma_id.is_not(None) & firma_sichtbar(angemeldet, Lead.tippgeber_firma_id),
    )


def dubletten_hinweis(sitzung: Session, angemeldet: Angemeldet | None, lead: Lead) -> list[dict]:
    """[K-20] [K-03] Gibt es die Firma schon? Über E-Mail (Ansprechpartner, Firma, Domain) und den
    Firmennamen (Ähnlichkeit wie K-03). Nicht sichtbare Firmen (R-02) nur mit Name, PLZ, Ort."""
    if lead.firma_id is not None or lead.status in ("umgewandelt", "verworfen"):
        return []
    hinweise: dict[int | str, dict] = {}
    for z in zuordnen(sitzung, lead.email):
        f = sitzung.get(Firma, z.firma_id)
        sichtbar = angemeldet is None or firma_ist_sichtbar(sitzung, angemeldet, f.id)
        hinweise[f.id] = {
            "id": f.id if sichtbar else None, "name": f.name, "plz": f.plz, "ort": f.ort,
            "grund": f"email_{z.grund}",
            "aehnlichkeit": None, "sichtbar": sichtbar,
        }
    if lead.firmenname and angemeldet is not None:
        _, treffer = aehnliche_firmen(sitzung, angemeldet, lead.firmenname)
        for t in treffer:
            schluessel = t["id"] if t["id"] is not None else f"{t['name']}|{t['plz']}"
            if t["id"] is not None and t["id"] in hinweise:
                hinweise[t["id"]]["aehnlichkeit"] = t["aehnlichkeit"]
                continue
            hinweise.setdefault(schluessel, {**{k: t[k] for k in ("id", "name", "plz", "ort", "aehnlichkeit", "sichtbar")}, "grund": "name"})
    return list(hinweise.values())


def lead_ausgeben(sitzung: Session, lead: Lead, angemeldet: Angemeldet | None = None) -> LeadAusgabe:
    quelle = sitzung.get(Auswahlwert, lead.quelle_id)

    def firma(fid):
        f = sitzung.get(Firma, fid) if fid else None
        return FirmaKurz(id=f.id, name=f.name) if f else None

    p = sitzung.get(Person, lead.tippgeber_person_id) if lead.tippgeber_person_id else None
    return LeadAusgabe(
        id=lead.id,
        eingang_am=lead.eingang_am,
        kanal=lead.kanal,
        quelle=WertKurz(code=quelle.code, bezeichnung=quelle.bezeichnung),
        tippgeber_firma=firma(lead.tippgeber_firma_id),
        tippgeber_person=PersonKurz(id=p.id, name=personenname((p.titel, p.vorname, p.nachname))) if p else None,
        firmenname=lead.firmenname,
        kontaktname=lead.kontaktname,
        email=lead.email,
        telefon=lead.telefon,
        nachricht=lead.nachricht,
        firma=firma(lead.firma_id),
        projekt_id=lead.projekt_id,
        zugewiesen_an=benutzer_kurz(sitzung, lead.zugewiesen_an),
        status=lead.status,
        erstellt_von=benutzer_kurz(sitzung, lead.erstellt_von),
        erstellt_am=lead.erstellt_am,
        geaendert_am=lead.geaendert_am,
        **zf.ausgeben(sitzung, "lead", lead.zusatzfelder),
        dubletten_hinweis=dubletten_hinweis(sitzung, angemeldet, lead) if angemeldet is not None else [],
    )


def _holen(sitzung: Session, angemeldet: Angemeldet, lead_id: int) -> Lead:
    lead = sitzung.scalars(select(Lead).where(Lead.id == lead_id, lead_sichtbar(angemeldet))).first()
    if lead is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Lead wurde nicht gefunden.", {"lead_id": lead_id})
    return lead


def _text(wert):
    if wert is None:
        return None
    wert = str(wert).strip()
    return wert or None


def _verweise(sitzung: Session, angemeldet: Angemeldet, daten: dict) -> None:
    for feld in ("firma_id", "tippgeber_firma_id"):
        if daten.get(feld) is not None:
            firma_holen(sitzung, angemeldet, daten[feld])
    if daten.get("tippgeber_person_id") is not None:
        person_holen(sitzung, angemeldet, daten["tippgeber_person_id"])
    if daten.get("zugewiesen_an") is not None and sitzung.get(Benutzer, daten["zugewiesen_an"]) is None:
        raise ApiFehler(422, "benutzer_unbekannt", "Diese Person gibt es nicht.", {"feld": "zugewiesen_an"})


@router.get("/leads", response_model=Seite[LeadAusgabe], summary="Leads-Eingang", responses=FEHLER)
def get_leads(
    status_: str | None = Query(default=None, alias="status", description="neu, in_bearbeitung, umgewandelt, verworfen"),
    quelle: str | None = Query(default=None, description="Code der Liste lead_quelle, z. B. kundentipp"),
    tippgeber_firma_id: int | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-12] [K-21] Neueste zuerst."""
    q = select(Lead).where(lead_sichtbar(angemeldet))
    if status_:
        q = q.where(Lead.status == status_)
    if quelle:
        q = q.where(Lead.quelle_id == wert_id(sitzung, "lead_quelle", quelle, "quelle"))
    if tippgeber_firma_id is not None:
        q = q.where(Lead.tippgeber_firma_id == tippgeber_firma_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    leads = sitzung.scalars(q.order_by(Lead.eingang_am.desc(), Lead.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[LeadAusgabe](eintraege=[lead_ausgeben(sitzung, x, angemeldet) for x in leads], gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.post(
    "/leads",
    response_model=LeadAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Lead manuell anlegen",
    responses={**FEHLER, 403: {"model": Fehler, "description": "Recht firma.vorschlagen fehlt"}, 404: {"model": Fehler}, 422: {"model": Fehler}},
)
def post_lead(eingabe: LeadNeu, angemeldet: Angemeldet = Depends(anlegen), sitzung: Session = Depends(db_sitzung)):
    """[K-12] [K-21] Kanal `manuell`. Mindestens Firmenname, Kontakt, E-Mail, Telefon, Nachricht oder Firma."""
    daten = eingabe.model_dump()
    zusatz = zf.pruefen(sitzung, "lead", daten.pop("zusatzfelder"), None, formular=True)  # [R-03] Formular-Weg
    for feld in ("firmenname", "kontaktname", "email", "telefon", "nachricht"):
        daten[feld] = _text(daten[feld])
    if not any(daten[f] for f in ("firmenname", "kontaktname", "email", "telefon", "nachricht", "firma_id")):
        raise ApiFehler(422, "inhalt_fehlt", "Bitte mindestens Firmenname, Kontakt oder Nachricht angeben.", {"feld": "firmenname"})
    _verweise(sitzung, angemeldet, daten)
    lead = Lead(
        kanal="manuell",
        quelle_id=wert_id(sitzung, "lead_quelle", daten.pop("quelle"), "quelle"),
        status="neu",
        zusatzfelder=zusatz,
        erstellt_von=angemeldet.benutzer.id,
        **daten,
    )
    sitzung.add(lead)
    sitzung.commit()
    sitzung.refresh(lead)
    return lead_ausgeben(sitzung, lead, angemeldet)


@router.get("/leads/{lead_id}", response_model=LeadAusgabe, summary="Ein Lead", responses={**FEHLER, 404: {"model": Fehler}})
def get_lead(lead_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-12] [K-21]"""
    return lead_ausgeben(sitzung, _holen(sitzung, angemeldet, lead_id), angemeldet)


@router.patch(
    "/leads/{lead_id}",
    response_model=LeadAusgabe,
    summary="Lead bearbeiten (zuordnen, Status)",
    responses={**FEHLER, 403: {"model": Fehler, "description": "Recht firma.bearbeiten fehlt"}, 404: {"model": Fehler}, 422: {"model": Fehler}},
)
def patch_lead(
    lead_id: int, eingabe: LeadAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[K-12] [K-21] Teiländerung. `umgewandelt` setzt nur POST /leads/{id}/umwandeln."""
    lead = _holen(sitzung, angemeldet, lead_id)
    if lead.status == "umgewandelt":
        raise ApiFehler(409, "lead_umgewandelt", "Ein umgewandelter Lead kann nicht mehr geändert werden.")
    daten = eingabe.model_dump(exclude_unset=True)
    if "status" in daten and daten["status"] is None:
        raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "status"})
    zusatz = daten.pop("zusatzfelder", None)
    if zusatz is not None:  # [R-03] je Schlüssel zusammenführen, Pflicht für den zusammengeführten Stand
        daten["zusatzfelder"] = zf.pruefen(sitzung, "lead", zusatz, lead.zusatzfelder, formular=True)
    for feld in ("firmenname", "kontaktname", "email", "telefon", "nachricht"):
        if feld in daten:
            daten[feld] = _text(daten[feld])
    _verweise(sitzung, angemeldet, daten)
    if "quelle" in daten:
        if daten["quelle"] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "quelle"})
        daten["quelle_id"] = wert_id(sitzung, "lead_quelle", daten.pop("quelle"), "quelle")
    for feld, wert in daten.items():
        setattr(lead, feld, wert)
    werte = [lead.firmenname, lead.kontaktname, lead.email, lead.telefon, lead.nachricht, lead.firma_id]
    if not any(werte):
        raise ApiFehler(422, "inhalt_fehlt", "Bitte mindestens Firmenname, Kontakt oder Nachricht angeben.", {"feld": "firmenname"})
    sitzung.commit()
    sitzung.refresh(lead)
    return lead_ausgeben(sitzung, lead, angemeldet)


# ---------------------------------------------------------------- Umwandlung [K-20] [K-02] [K-03] [K-04]

QUELLE_JE_KANAL = {"website": "website", "mcp": "mcp", "sprachnotiz": "sprachnotiz", "manuell": "manuell", "veranstaltung": "manuell"}


class LeadUmwandlung(BaseModel):
    """Genau eines von `firma_id` (bestehende Firma) oder `firma` (neue Firma)."""

    model_config = ConfigDict(extra="forbid")
    firma_id: int | None = Field(default=None, description="bestehende Firma zuordnen (z. B. aus dubletten_hinweis)")
    firma: FirmaNeu | None = Field(default=None, description="neue Firma: mit firma.anlegen sofort, sonst als Vorschlag (K-04)")
    notiz_uebernehmen: bool = Field(default=True, description="Anfrage als Verlaufseintrag bei der Firma ablegen")
    projekt: ProjektLeadNeu | None = Field(
        default=None,
        description="[K-12] [K-21] optional gleich ein Projekt anlegen (Recht projekt.bearbeiten); Lead-Quelle und Tippgeber "
        "kommen aus dem Lead, die Firma wird Auftraggeber",
    )


class UmwandlungAntwort(BaseModel):
    lead: LeadAusgabe
    ergebnis: str = Field(description="umgewandelt | freigabe_beantragt")
    firma: FirmaKurz | None
    freigabe_id: int | None
    verlauf_id: int | None
    projekt_id: int | None = Field(default=None, description="[K-12] angelegtes Projekt (bei Firmenvorschlag erst nach der Freigabe)")


def lead_projekt_anlegen(sitzung: Session, angemeldet: Angemeldet, lead: Lead, firma: Firma, projekt: dict) -> int:
    """[K-12] [K-21] Projekt über denselben Dienst wie POST /projekte anlegen: Firma als Auftraggeber,
    Lead-Quelle und Tippgeber aus dem Lead (sofern im Projekt nicht angegeben), lead.projekt_id setzen."""
    from app.projekt_dienst import projekt_anlegen

    daten = dict(projekt)
    if daten.get("lead_quelle") is None:
        daten["lead_quelle"] = sitzung.get(Auswahlwert, lead.quelle_id).code
    if daten.get("tippgeber_firma_id") is None:
        daten["tippgeber_firma_id"] = lead.tippgeber_firma_id
    if daten.get("tippgeber_person_id") is None:
        daten["tippgeber_person_id"] = lead.tippgeber_person_id
    p = projekt_anlegen(sitzung, angemeldet, daten, firma_id=firma.id, firma_rolle="auftraggeber")
    lead.projekt_id = p.id
    sitzung.flush()
    return p.id


def lead_abschliessen(sitzung: Session, lead: Lead, firma: Firma, erfasst_von: int | None, notiz: bool = True) -> int | None:
    """[K-20] Lead der Firma zuordnen, Status umgewandelt, Anfrage als Verlaufseintrag (Art notiz) ablegen."""
    lead.firma_id = firma.id
    lead.status = "umgewandelt"
    teile = [lead.nachricht]
    kontakt = ", ".join(x for x in (lead.kontaktname, lead.email, lead.telefon) if x)
    if kontakt:
        teile.append(f"Kontakt: {kontakt}")
    text_ = "\n".join(t for t in teile if t)
    verlauf_id = None
    if notiz and text_:
        quelle = sitzung.get(Auswahlwert, lead.quelle_id)
        v = Verlaufseintrag(
            firma_id=firma.id,
            art_id=wert_id(sitzung, "verlaufsart", "notiz", "art"),
            zeitpunkt=lead.eingang_am,
            betreff=f"Lead ({quelle.bezeichnung})" if lead.kanal != "website" else "Website-Anfrage",
            text=text_,
            quelle=QUELLE_JE_KANAL.get(lead.kanal, "manuell"),
            erfasst_von=erfasst_von,
        )
        sitzung.add(v)
        sitzung.flush()
        verlauf_id = v.id
    sitzung.flush()
    return verlauf_id


@router.post(
    "/leads/{lead_id}/umwandeln",
    response_model=UmwandlungAntwort,
    summary="Lead umwandeln (Firma zuordnen oder neu anlegen bzw. vorschlagen)",
    responses={
        **FEHLER,
        403: {"model": Fehler, "description": "firma.bearbeiten fehlt; für neue Firma firma.anlegen oder firma.vorschlagen"},
        404: {"model": Fehler},
        409: {"model": Fehler, "description": "lead_umgewandelt, lead_verworfen, freigabe_offen, dublette_* (K-02), aehnliche_firmen (K-03), vorschlag_vorhanden"},
        422: {"model": Fehler, "description": "umwandlung_ungueltig"},
    },
)
def post_umwandeln(
    lead_id: int, eingabe: LeadUmwandlung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[K-20] [K-12] Bestehende Firma (`firma_id`): Lead wird zugeordnet und umgewandelt. Neue Firma (`firma`):
    K-02 (harte Sperre) und K-03 (Bestätigung bei ähnlichen Firmen) wie bei POST /firmen. Mit Recht
    firma.anlegen wird sie sofort angelegt; sonst entsteht ein Firmenvorschlag (Freigabe K-04, Bezug = Lead),
    der Lead steht auf `in_bearbeitung` und wird bei der Freigabe automatisch umgewandelt (bei Ablehnung
    wieder `neu`). Lead-Quelle und Tippgeber gehen auf die neue Firma über."""
    from app.firmen_dienst import firma_anlegen, pruefen_fuer_anlage
    from app.routers.freigaben import entscheider_benachrichtigen

    lead = _holen(sitzung, angemeldet, lead_id)
    if eingabe.projekt is not None and not angemeldet.hat("projekt.bearbeiten"):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": "projekt.bearbeiten"})
    projekt_daten = eingabe.projekt.model_dump() if eingabe.projekt is not None else None
    if lead.status == "umgewandelt":
        raise ApiFehler(409, "lead_umgewandelt", "Dieser Lead ist bereits umgewandelt.", {"firma_id": lead.firma_id})
    if lead.status == "verworfen":
        raise ApiFehler(409, "lead_verworfen", "Ein verworfener Lead kann nicht umgewandelt werden.")
    if (eingabe.firma_id is None) == (eingabe.firma is None):
        raise ApiFehler(422, "umwandlung_ungueltig", "Bitte entweder eine bestehende Firma oder die Daten einer neuen Firma angeben.", {"feld": "firma_id"})
    offen = sitzung.scalars(
        select(Freigabe).where(Freigabe.bezug_tabelle == "lead", Freigabe.bezug_id == lead.id, Freigabe.status == "offen")
    ).first()
    if offen is not None:
        raise ApiFehler(409, "freigabe_offen", "Für diesen Lead liegt bereits ein offener Firmenvorschlag vor.", {"freigabe_id": offen.id})
    if eingabe.firma_id is not None:
        firma = firma_holen(sitzung, angemeldet, eingabe.firma_id)
        verlauf_id = lead_abschliessen(sitzung, lead, firma, angemeldet.benutzer.id, eingabe.notiz_uebernehmen)
        projekt_id = lead_projekt_anlegen(sitzung, angemeldet, lead, firma, projekt_daten) if projekt_daten else None
        sitzung.commit()
        sitzung.refresh(lead)
        return UmwandlungAntwort(lead=lead_ausgeben(sitzung, lead, angemeldet), ergebnis="umgewandelt",
                                 firma=FirmaKurz(id=firma.id, name=firma.name), freigabe_id=None, verlauf_id=verlauf_id,
                                 projekt_id=projekt_id)
    daten = eingabe.firma.model_dump(mode="json")
    quelle = sitzung.get(Auswahlwert, lead.quelle_id)
    daten["lead_quelle"] = daten.get("lead_quelle") or quelle.code
    daten["tippgeber_firma_id"] = daten.get("tippgeber_firma_id") or lead.tippgeber_firma_id
    daten["tippgeber_person_id"] = daten.get("tippgeber_person_id") or lead.tippgeber_person_id
    if angemeldet.hat("firma.anlegen"):
        if projekt_daten:  # vorab prüfen, damit nicht erst nach Anlage der Firma ein Fehler kommt
            from app.projekt_dienst import vorpruefen

            vorpruefen(sitzung, projekt_daten)
        firma = firma_anlegen(sitzung, angemeldet, daten, eingabe.firma.aehnliche_bestaetigt, zusatz="ohne_pflicht")  # [R-03]
        verlauf_id = lead_abschliessen(sitzung, lead, firma, angemeldet.benutzer.id, eingabe.notiz_uebernehmen)
        projekt_id = lead_projekt_anlegen(sitzung, angemeldet, lead, firma, projekt_daten) if projekt_daten else None
        sitzung.commit()
        sitzung.refresh(lead)
        return UmwandlungAntwort(lead=lead_ausgeben(sitzung, lead, angemeldet), ergebnis="umgewandelt",
                                 firma=FirmaKurz(id=firma.id, name=firma.name), freigabe_id=None, verlauf_id=verlauf_id,
                                 projekt_id=projekt_id)
    if not angemeldet.hat("firma.vorschlagen"):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": "firma.vorschlagen"})
    # [R-03] eigene Felder prüfen (Lead-Umwandlung: ohne Pflicht); bei der Freigabe gilt der dann gültige Stand
    daten["zusatzfelder"] = zf.pruefen(sitzung, "firma", daten.get("zusatzfelder"), None, formular=False)
    werte, _, _ = pruefen_fuer_anlage(sitzung, angemeldet, daten, eingabe.firma.aehnliche_bestaetigt)
    daten["uid"], daten["firmenbuchnummer"] = werte["uid"], werte["firmenbuchnummer"]
    daten["notiz_uebernehmen"] = eingabe.notiz_uebernehmen
    if projekt_daten:  # [K-12] Projekt entsteht bei der Freigabe der Firma; jetzt nur prüfen
        from app.projekt_dienst import vorpruefen

        vorpruefen(sitzung, projekt_daten)
        daten["projekt"] = eingabe.projekt.model_dump(mode="json")
    f = Freigabe(
        typ="firma_anlage", status="offen", erforderliches_recht="firma.anlegen", daten=daten,
        bezug_tabelle="lead", bezug_id=lead.id, beantragt_von=angemeldet.benutzer.id,
    )
    sitzung.add(f)
    sitzung.flush()
    lead.status = "in_bearbeitung"
    entscheider_benachrichtigen(
        sitzung, f, "Neuer Firmenvorschlag aus Lead", f"{angemeldet.benutzer.name} schlägt die Firma „{daten['name']}“ aus einem Lead vor."
    )
    sitzung.commit()
    sitzung.refresh(lead)
    return UmwandlungAntwort(lead=lead_ausgeben(sitzung, lead, angemeldet), ergebnis="freigabe_beantragt", firma=None, freigabe_id=f.id, verlauf_id=None)
