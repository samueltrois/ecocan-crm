"""Firmenvorschläge und Freigaben [K-04] [K-02] [K-03] [K-21].

Wer das Recht firma.anlegen nicht hat (z. B. Verkauf), reicht mit firma.vorschlagen einen
Vorschlag ein. Er liegt als freigabe (typ firma_anlage) vor, nicht als Firma. Die Freigabe
durch eine Person mit dem Recht aus freigabe.erforderliches_recht legt die Firma an und
durchläuft dabei dieselben Prüfungen wie POST /firmen (K-02 hart, K-03 mit Bestätigung).
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app import zusatzfelder as zf
from app.fehler import ApiFehler
from app.firmen_dienst import firma_anlegen, name_normalisieren, pruefen_fuer_anlage, uid_pruefung_holen
from app.personen_dienst import person_aenderung_ausfuehren, person_anlage_ausfuehren
from app.angebot_dienst import freigabe_daten_filtern, mindestmarge_entscheiden
from app.modelle import Angebot, Benachrichtigung, Benutzer, Firma, Freigabe, Lead
from app.rechte import RECHT_PREISE_EK_SEHEN, Angemeldet, recht_erforderlich
from app.sichtbarkeit import firma_sichtbar
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, FirmaNeu, FreigabeAusgabe, FreigabeEntscheidung, Seite

router = APIRouter(tags=["Freigaben"])
RECHT_VORSCHLAGEN = "firma.vorschlagen"
RECHT_ANLEGEN = "firma.anlegen"
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}


def _benutzer_kurz(sitzung: Session, benutzer_id: int | None) -> BenutzerKurz | None:
    if benutzer_id is None:
        return None
    b = sitzung.get(Benutzer, benutzer_id)
    return BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None


def _bezug(sitzung: Session, f: Freigabe) -> dict | None:
    if f.bezug_tabelle != "angebot" or f.bezug_id is None:
        return None
    a = sitzung.get(Angebot, f.bezug_id)
    if a is None:
        return {"tabelle": "angebot", "id": f.bezug_id, "nummer": None, "firma": None}
    firma = sitzung.get(Firma, a.firma_id)
    return {"tabelle": "angebot", "id": a.id, "nummer": a.nummer, "firma": {"id": firma.id, "name": firma.name} if firma else None}


def freigabe_ausgeben(sitzung: Session, f: Freigabe, angemeldet: Angemeldet | None = None) -> FreigabeAusgabe:
    """[R-02] (12.8) Bei Bezug angebot fehlen ohne preise.ek_sehen EK, Faktor, Marge und Margengründe in daten."""
    daten = f.daten
    if f.bezug_tabelle == "angebot" or f.typ in ("mindestmarge", "ki_angebot"):
        daten = freigabe_daten_filtern(f.typ, f.daten, angemeldet is not None and angemeldet.hat(RECHT_PREISE_EK_SEHEN))
    return FreigabeAusgabe(
        id=f.id,
        typ=f.typ,
        status=f.status,
        erforderliches_recht=f.erforderliches_recht,
        daten=daten,
        bezug=_bezug(sitzung, f),
        bezug_tabelle=f.bezug_tabelle,
        bezug_id=f.bezug_id,
        ergebnis_tabelle=f.ergebnis_tabelle,
        ergebnis_id=f.ergebnis_id,
        beantragt_von=_benutzer_kurz(sitzung, f.beantragt_von),
        beantragt_am=f.beantragt_am,
        entschieden_von=_benutzer_kurz(sitzung, f.entschieden_von),
        entschieden_am=f.entschieden_am,
        kommentar=f.kommentar,
        entwurf_id=f.entwurf_id,
    )


def _benachrichtigen(sitzung: Session, benutzer_id: int, art: str, titel: str, text_: str, freigabe_id: int, schluessel: str):
    sitzung.add(
        Benachrichtigung(
            benutzer_id=benutzer_id,
            art=art,
            titel=titel,
            text=text_,
            bezug_tabelle="freigabe",
            bezug_id=freigabe_id,
            schluessel=schluessel,
        )
    )


def entscheider_benachrichtigen(sitzung: Session, f: Freigabe, titel: str, text_: str) -> None:
    """Alle aktiven Personen mit dem Recht aus erforderliches_recht benachrichtigen [K-04] [K-21]."""
    entscheider = sitzung.execute(
        text(
            "SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id "
            "WHERE r.recht_code = :r AND b.aktiv"
        ),
        {"r": f.erforderliches_recht},
    ).scalars()
    for bid in entscheider:
        _benachrichtigen(sitzung, bid, "freigabe_offen", titel, text_, f.id, f"freigabe:{f.id}:offen:{bid}")


def freigabe_sichtbar(angemeldet: Angemeldet):
    """Freigaben sieht, wer sie entscheiden darf oder sie beantragt hat. [R-02] (12.8) Freigaben mit Bezug
    angebot zusätzlich nur, wenn die Firma des Angebots sichtbar ist; person_anlage/person_aenderung nur, wenn ihre Firma
    (bezug firma) sichtbar ist (H-R3)."""
    angebot_sichtbar = or_(
        Freigabe.bezug_tabelle.is_distinct_from("angebot"),
        Freigabe.bezug_id.in_(select(Angebot.id).where(firma_sichtbar(angemeldet, Angebot.firma_id))),
    )
    # [R-02] Hinweis H-R3 (Abnahme Block R): Ansprechpartner-Vorschläge nur, wenn ihre Firma sichtbar ist
    person_firma_sichtbar = or_(
        Freigabe.typ.not_in(("person_anlage", "person_aenderung")),
        and_(Freigabe.bezug_tabelle == "firma", Freigabe.bezug_id.in_(select(Firma.id).where(firma_sichtbar(angemeldet)))),
    )
    return and_(
        or_(Freigabe.erforderliches_recht.in_(sorted(angemeldet.rechte)), Freigabe.beantragt_von == angemeldet.benutzer.id),
        angebot_sichtbar,
        person_firma_sichtbar,
    )


_sichtbar = freigabe_sichtbar  # [R-02] gemeinsame Bedingung, auch für Benachrichtigungen (§14.13 E5)


@router.post(
    "/firmenvorschlaege",
    response_model=FreigabeAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Firma zur Anlage vorschlagen",
    responses={
        **FEHLER,
        403: {"model": Fehler, "description": "Recht firma.vorschlagen fehlt"},
        409: {
            "model": Fehler,
            "description": "dublette_* (K-02), aehnliche_firmen (K-03, mit aehnliche_bestaetigt=true erneut senden), "
            "vorschlag_vorhanden (gleicher Vorschlag ist schon offen)",
        },
    },
)
def post_firmenvorschlag(
    eingabe: FirmaNeu,
    angemeldet: Angemeldet = Depends(recht_erforderlich(RECHT_VORSCHLAGEN)),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-04] Legt eine Freigabe vom Typ firma_anlage an (Recht zum Entscheiden: firma.anlegen).
    Schon beim Einreichen gelten K-02 (harte Sperre) und K-03 (Bestätigung bei ähnlichen Firmen)."""
    daten = eingabe.model_dump(mode="json")
    # [R-03] Formular-Weg: eigene Felder samt Pflicht prüfen; bei der Freigabe gilt der dann gültige Stand
    daten["zusatzfelder"] = zf.pruefen(sitzung, "firma", eingabe.zusatzfelder, None, formular=True)
    werte, _, _ = pruefen_fuer_anlage(sitzung, angemeldet, daten, eingabe.aehnliche_bestaetigt)
    daten["uid"] = werte["uid"]
    daten["firmenbuchnummer"] = werte["firmenbuchnummer"]
    if eingabe.uid_pruefung_id is not None:  # [K-16] VIES-Ergebnis mit in den Vorschlag
        p = uid_pruefung_holen(sitzung, eingabe.uid_pruefung_id, werte["uid"])
        daten["vies"] = {"gueltig": p.gueltig, "name": p.name, "adresse": p.adresse, "geprueft_am": p.geprueft_am.isoformat()}
    # Derselbe Vorschlag soll nicht zweimal offen liegen (keine Doppeleinträge)
    gleiche = [func.firmenname_normalisieren(Freigabe.daten["name"].astext) == name_normalisieren(sitzung, werte["name"])]
    if werte["uid"]:
        gleiche.append(Freigabe.daten["uid"].astext == werte["uid"])
    if werte["firmenbuchnummer"]:
        gleiche.append(Freigabe.daten["firmenbuchnummer"].astext == werte["firmenbuchnummer"])
    offen = sitzung.scalars(
        select(Freigabe).where(Freigabe.typ == "firma_anlage", Freigabe.status == "offen", or_(*gleiche))
    ).first()
    if offen is not None:
        raise ApiFehler(
            409,
            "vorschlag_vorhanden",
            "Für diese Firma liegt bereits ein offener Vorschlag vor.",
            {"freigabe_id": offen.id, "name": offen.daten.get("name")},
        )
    f = Freigabe(
        typ="firma_anlage",
        status="offen",
        erforderliches_recht=RECHT_ANLEGEN,
        daten=daten,
        beantragt_von=angemeldet.benutzer.id,
    )
    sitzung.add(f)
    sitzung.flush()
    entscheider_benachrichtigen(
        sitzung, f, "Neuer Firmenvorschlag", f"{angemeldet.benutzer.name} schlägt die Firma „{daten['name']}“ vor."
    )
    sitzung.commit()
    sitzung.refresh(f)
    return freigabe_ausgeben(sitzung, f, angemeldet)


@router.get("/freigaben", response_model=Seite[FreigabeAusgabe], summary="Freigaben", responses=FEHLER)
def get_freigaben(
    status_: Literal["offen", "freigegeben", "abgelehnt", "zurueckgezogen"] | None = Query(default=None, alias="status"),
    typ: list[Literal["firma_anlage", "person_anlage", "person_aenderung", "mindestmarge", "ki_angebot", "auswahlwert_anlage"]] | None = Query(
        default=None, description="wiederholbar: ?typ=person_anlage&typ=person_aenderung"
    ),
    meine: bool = Query(default=False, description="true = nur selbst beantragte (z. B. Verkäufer: eigene Firmenvorschläge)"),
    bezug_tabelle: str | None = Query(default=None, description="[A-06] z. B. angebot (Editor sucht die offene KI-Freigabe)"),
    bezug_id: int | None = Query(default=None, description="[A-06] Id des Bezugs, z. B. des Angebots"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-04] Freigaben, die Sie entscheiden dürfen (Recht laut erforderliches_recht) oder selbst
    beantragt haben. Älteste zuerst. `meine=true`: nur selbst beantragte, mit Status und Kommentar
    der Entscheidung."""
    q = select(Freigabe).where(_sichtbar(angemeldet))
    if meine:
        q = q.where(Freigabe.beantragt_von == angemeldet.benutzer.id)
    if status_:
        q = q.where(Freigabe.status == status_)
    if typ:
        q = q.where(Freigabe.typ.in_(typ))
    if bezug_tabelle is not None:
        q = q.where(Freigabe.bezug_tabelle == bezug_tabelle)
    if bezug_id is not None:
        q = q.where(Freigabe.bezug_id == bezug_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    eintraege = sitzung.scalars(q.order_by(Freigabe.beantragt_am, Freigabe.id).offset((seite - 1) * pro_seite).limit(pro_seite))
    return Seite[FreigabeAusgabe](
        eintraege=[freigabe_ausgeben(sitzung, f, angemeldet) for f in eintraege], gesamt=gesamt, seite=seite, pro_seite=pro_seite
    )


def _freigabe_holen(sitzung: Session, angemeldet: Angemeldet, freigabe_id: int, sperren: bool = False) -> Freigabe:
    q = select(Freigabe).where(Freigabe.id == freigabe_id, _sichtbar(angemeldet))
    if sperren:
        q = q.with_for_update()
    f = sitzung.scalars(q).first()
    if f is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Freigabe wurde nicht gefunden.", {"freigabe_id": freigabe_id})
    return f


@router.get(
    "/freigaben/{freigabe_id}",
    response_model=FreigabeAusgabe,
    summary="Eine Freigabe",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_freigabe(freigabe_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-04]"""
    return freigabe_ausgeben(sitzung, _freigabe_holen(sitzung, angemeldet, freigabe_id), angemeldet)


@router.post(
    "/freigaben/{freigabe_id}/entscheiden",
    response_model=FreigabeAusgabe,
    summary="Freigabe erteilen oder ablehnen",
    responses={
        **FEHLER,
        403: {"model": Fehler, "description": "Recht laut erforderliches_recht fehlt"},
        404: {"model": Fehler},
        409: {
            "model": Fehler,
            "description": "freigabe_entschieden (nicht mehr offen), dublette_* (K-02), aehnliche_firmen (K-03, "
            "mit aehnliche_bestaetigt=true erneut senden)",
        },
        422: {"model": Fehler, "description": "vorschlag_ungueltig, freigabetyp_nicht_unterstuetzt"},
    },
)
def post_entscheiden(
    freigabe_id: int,
    eingabe: FreigabeEntscheidung,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [P-07] Bei auswahlwert_anlage wird der Wert angelegt (oder mit `auswahlwert_id` ein
    vorhandener zugeordnet) und in den bezogenen Projekten gesetzt, sofern dort noch leer.
    [K-04] Beim Freigeben eines Firmenvorschlags wird die Firma angelegt, mit denselben
    Prüfungen wie POST /firmen. [K-21] Beim Freigeben eines Ansprechpartner-Vorschlags
    (person_anlage) entstehen Person und Beschäftigung (mit `person_id` wird eine vorhandene Person
    verwendet), bei person_aenderung wird die Beschäftigung geändert. Schlägt eine Prüfung fehl,
    bleibt die Freigabe offen. Die beantragende Person bekommt eine Benachrichtigung."""
    f = _freigabe_holen(sitzung, angemeldet, freigabe_id, sperren=True)
    if not angemeldet.hat(f.erforderliches_recht):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": f.erforderliches_recht})
    if f.status != "offen":
        raise ApiFehler(409, "freigabe_entschieden", "Diese Freigabe ist nicht mehr offen.", {"status": f.status})
    if f.typ == "mindestmarge":  # [A-03] (12.5) Stand prüfen, Angebot freigeben bzw. zurück auf entwurf
        mindestmarge_entscheiden(sitzung, angemeldet, f, eingabe.entscheidung, eingabe.kommentar)
        _benachrichtigen(
            sitzung, f.beantragt_von, "freigabe_entschieden",
            "Mindestmarge freigegeben" if f.status == "freigegeben" else "Mindestmarge abgelehnt",
            f"Angebot {f.daten.get('angebot_nummer', '')}: {f.status}" + (f" – {eingabe.kommentar}" if eingabe.kommentar else ""),
            f.id, f"freigabe:{f.id}:entschieden",
        )
        sitzung.commit()
        sitzung.refresh(f)
        return freigabe_ausgeben(sitzung, f, angemeldet)
    if f.typ == "ki_angebot":  # [A-06] (12.8) Positionen anhängen, Artikel nach 12.9; Fehler: Freigabe bleibt offen
        from app.angebot_dienst import speichern
        from app.lieferanten_pdf import ki_angebot_entscheiden

        ki_angebot_entscheiden(sitzung, angemeldet, f, eingabe)
        f.entschieden_von = angemeldet.benutzer.id
        f.entschieden_am = datetime.now(UTC)
        f.kommentar = eingabe.kommentar
        if f.beantragt_von != angemeldet.benutzer.id:
            _benachrichtigen(
                sitzung, f.beantragt_von, "freigabe_entschieden",
                "KI-Angebot übernommen" if f.status == "freigegeben" else "KI-Angebot abgelehnt",
                f"Angebot {f.daten.get('angebot_nummer', '')}: {f.status}" + (f" – {eingabe.kommentar}" if eingabe.kommentar else ""),
                f.id, f"freigabe:{f.id}:entschieden",
            )
        speichern(sitzung)
        sitzung.refresh(f)
        return freigabe_ausgeben(sitzung, f, angemeldet)
    hinweise: list[str] = []
    if eingabe.entscheidung == "freigeben":
        if f.typ == "firma_anlage":
            try:
                vorschlag = FirmaNeu.model_validate(f.daten)
            except ValidationError as e:
                raise ApiFehler(
                    422, "vorschlag_ungueltig", "Der Vorschlag ist unvollständig oder ungültig.", {"fehler": e.errors(include_url=False, include_context=False)}
                ) from e
            firma = firma_anlegen(sitzung, angemeldet, vorschlag.model_dump(), eingabe.aehnliche_bestaetigt,
                                  zusatz="verwerfen", hinweise=hinweise)  # [R-03]
            f.ergebnis_tabelle = "firma"
            f.ergebnis_id = firma.id
            if f.bezug_tabelle == "lead" and f.bezug_id:  # [K-20] Lead-Umwandlung abschließen
                from app.routers.leads import lead_abschliessen

                lead = sitzung.get(Lead, f.bezug_id)
                if lead is not None and lead.status != "umgewandelt":
                    lead_abschliessen(sitzung, lead, firma, f.beantragt_von, bool(f.daten.get("notiz_uebernehmen", True)))
                    if f.daten.get("projekt"):  # [K-12] Projekt aus der Lead-Umwandlung
                        from app.routers.leads import lead_projekt_anlegen
                        from app.schemas_projekte import ProjektLeadNeu

                        projekt = ProjektLeadNeu.model_validate(f.daten["projekt"]).model_dump()
                        lead_projekt_anlegen(sitzung, angemeldet, lead, firma, projekt)
            titel = "Firmenvorschlag freigegeben"
        elif f.typ == "person_anlage":
            f.ergebnis_tabelle, f.ergebnis_id = "beschaeftigung", person_anlage_ausfuehren(sitzung, angemeldet, f, eingabe.person_id)
            titel = "Ansprechpartner-Vorschlag freigegeben"
        elif f.typ == "person_aenderung":
            f.ergebnis_tabelle, f.ergebnis_id = "beschaeftigung", person_aenderung_ausfuehren(sitzung, angemeldet, f)
            titel = "Änderung des Ansprechpartners freigegeben"
        elif f.typ == "auswahlwert_anlage":  # [R-03] [P-07] (11.3)
            from app.projekt_dienst import auswahlwert_freigeben

            wert = auswahlwert_freigeben(sitzung, f, eingabe.auswahlwert_id, eingabe.bezeichnung)
            f.ergebnis_tabelle, f.ergebnis_id = "auswahlwert", wert.id
            titel = "Neuer Auswahlwert freigegeben"
        else:
            raise ApiFehler(
                422,
                "freigabetyp_nicht_unterstuetzt",
                "Diese Art von Freigabe kann hier noch nicht entschieden werden.",
                {"typ": f.typ},
            )
        f.status = "freigegeben"
    else:
        f.status = "abgelehnt"
        if f.bezug_tabelle == "lead" and f.bezug_id:  # [K-20] Lead wieder bearbeitbar
            with sitzung.no_autoflush:  # Freigabe ist erst nach entschieden_von vollständig
                lead = sitzung.get(Lead, f.bezug_id)
            if lead is not None and lead.status == "in_bearbeitung":
                lead.status = "neu"
        titel = {"firma_anlage": "Firmenvorschlag abgelehnt", "person_anlage": "Ansprechpartner-Vorschlag abgelehnt",
                 "person_aenderung": "Änderung des Ansprechpartners abgelehnt",
                 "auswahlwert_anlage": "Neuer Auswahlwert abgelehnt"}.get(f.typ, "Freigabe abgelehnt")
    f.entschieden_von = angemeldet.benutzer.id
    f.entschieden_am = datetime.now(UTC)
    f.kommentar = eingabe.kommentar
    _benachrichtigen(
        sitzung,
        f.beantragt_von,
        "freigabe_entschieden",
        titel,
        f"„{f.daten.get('name') or f.daten.get('bezeichnung', '')}“: {f.status}" + (f" – {eingabe.kommentar}" if eingabe.kommentar else ""),
        f.id,
        f"freigabe:{f.id}:entschieden",
    )
    sitzung.commit()
    sitzung.refresh(f)
    antwort = freigabe_ausgeben(sitzung, f, angemeldet)
    antwort.hinweise = hinweise
    return antwort
