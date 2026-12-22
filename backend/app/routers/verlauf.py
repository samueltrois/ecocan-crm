"""Kontaktverlauf mit manuellen Notizen [K-10] [K-07] [R-02].

Jeder Eintrag hat seine eigene firma_id. Wechselt eine Person die Firma (K-07), bleiben ihre
alten Einträge bei der alten Firma. firma_id und projekt_id sind deshalb nicht änderbar.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz, personenname
from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import auswahlwerte_je_id
from app.modelle import EmailNachricht, Firma, Person, Verlaufseintrag
from app.rechte import RECHT_PROJEKT_BEARBEITEN, Angemeldet
from app.schemas import Fehler
from app.schemas_firmen import Seite, WertKurz
from app.schemas_personen import (
    FirmaKurz,
    PersonKurz,
    VerlaufAenderung,
    VerlaufAusgabe,
    VerlaufNeu,
    VerlaufZusammenfassung,
)
from app.sichtbarkeit import firma_holen, firma_sichtbar, person_holen, projekt_pruefen, projekt_sichtbar

router = APIRouter(tags=["Verlauf"])
RECHT_FIRMA_BEARBEITEN = "firma.bearbeiten"


def _recht_pruefen(angemeldet: Angemeldet, firma_id: int | None) -> None:
    """[K-10] [P-14] [R-01] Mit Firma: firma.bearbeiten; Eintrag nur zum Projekt: projekt.bearbeiten (wie P-13)."""
    recht = RECHT_FIRMA_BEARBEITEN if firma_id is not None else RECHT_PROJEKT_BEARBEITEN
    if not angemeldet.hat(recht):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": recht})
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "Recht firma.bearbeiten (mit Firma) bzw. projekt.bearbeiten (nur Projekt) fehlt"},
    404: {"model": Fehler, "description": "Firma, Projekt, Person oder Eintrag nicht vorhanden oder nicht sichtbar (R-02)"},
}


def _text(wert: str | None) -> str | None:
    if wert is None:
        return None
    wert = wert.strip()
    return wert or None


def verlauf_sichtbar(angemeldet: Angemeldet):
    """[R-02] Eintrag sichtbar, wenn seine Firma sichtbar ist; ohne Firma, wenn sein Projekt sichtbar ist."""
    return or_(
        Verlaufseintrag.firma_id.is_not(None) & firma_sichtbar(angemeldet, Verlaufseintrag.firma_id),
        Verlaufseintrag.firma_id.is_(None) & projekt_sichtbar(angemeldet, Verlaufseintrag.projekt_id),
    )


def verlauf_ausgeben(sitzung: Session, eintraege: list[Verlaufseintrag]) -> list[VerlaufAusgabe]:
    werte = auswahlwerte_je_id(sitzung)
    firmen = {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_({e.firma_id for e in eintraege if e.firma_id})))}
    personen = {
        p.id: p for p in sitzung.scalars(select(Person).where(Person.id.in_({e.person_id for e in eintraege if e.person_id})))
    }
    aus = []
    for e in eintraege:
        f = firmen.get(e.firma_id)
        p = personen.get(e.person_id)
        art = werte[e.art_id]
        aus.append(
            VerlaufAusgabe(
                id=e.id,
                firma=FirmaKurz(id=f.id, name=f.name) if f else None,
                projekt_id=e.projekt_id,
                person=PersonKurz(id=p.id, name=personenname((p.titel, p.vorname, p.nachname))) if p else None,
                art=WertKurz(code=art.code, bezeichnung=art.bezeichnung),
                zeitpunkt=e.zeitpunkt,
                betreff=e.betreff,
                text=e.text,
                ki_zusammenfassung=e.ki_zusammenfassung,
                quelle=e.quelle,
                email_nachricht_id=e.email_nachricht_id,
                anruf_id=e.anruf_id,
                erfasst_von=benutzer_kurz(sitzung, e.erfasst_von),
                erstellt_am=e.erstellt_am,
                geaendert_am=e.geaendert_am,
            )
        )
    return aus


def _holen(sitzung: Session, angemeldet: Angemeldet, verlauf_id: int) -> Verlaufseintrag:
    e = sitzung.scalars(select(Verlaufseintrag).where(Verlaufseintrag.id == verlauf_id, verlauf_sichtbar(angemeldet))).first()
    if e is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Verlaufseintrag wurde nicht gefunden.", {"verlauf_id": verlauf_id})
    return e


@router.get(
    "/firmen/{firma_id}/verlauf",
    response_model=Seite[VerlaufAusgabe],
    summary="Kontaktverlauf einer Firma",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_firmen_verlauf(
    firma_id: int,
    art: str | None = Query(default=None, description="Code der Liste verlaufsart"),
    person_id: int | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-10] [K-07] Neueste zuerst. Enthält auch Einträge mit Personen, die inzwischen bei einer
    anderen Firma sind."""
    firma_holen(sitzung, angemeldet, firma_id)
    q = select(Verlaufseintrag).where(Verlaufseintrag.firma_id == firma_id)
    if art:
        q = q.where(Verlaufseintrag.art_id == wert_id(sitzung, "verlaufsart", art, "art"))
    if person_id is not None:
        q = q.where(Verlaufseintrag.person_id == person_id)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    eintraege = sitzung.scalars(
        q.order_by(Verlaufseintrag.zeitpunkt.desc(), Verlaufseintrag.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)
    ).all()
    return Seite[VerlaufAusgabe](eintraege=verlauf_ausgeben(sitzung, list(eintraege)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.post(
    "/verlauf",
    response_model=VerlaufAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Verlaufseintrag (Notiz) anlegen",
    responses={**FEHLER_SCHREIBEN, 422: {"model": Fehler, "description": "bezug_fehlt, inhalt_fehlt, auswahlwert_unbekannt"}},
)
def post_verlauf(eingabe: VerlaufNeu, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-10] [P-14] Manuelle Notiz zu einer Firma und/oder einem Projekt, optional mit Person.
    Recht: firma.bearbeiten mit Firma, projekt.bearbeiten bei einer Notiz nur zum Projekt.
    `erfasst_von` = angemeldete Person, `quelle` = manuell (bzw. mcp bei MCP-Token)."""
    _recht_pruefen(angemeldet, eingabe.firma_id)
    if eingabe.firma_id is None and eingabe.projekt_id is None:
        raise ApiFehler(422, "bezug_fehlt", "Bitte eine Firma oder ein Projekt angeben.", {"feld": "firma_id"})
    if _text(eingabe.text) is None and _text(eingabe.betreff) is None:
        raise ApiFehler(422, "inhalt_fehlt", "Bitte einen Text oder Betreff eingeben.", {"feld": "text"})
    if eingabe.firma_id is not None:
        firma_holen(sitzung, angemeldet, eingabe.firma_id)
    if eingabe.projekt_id is not None:
        projekt_pruefen(sitzung, angemeldet, eingabe.projekt_id)
    if eingabe.person_id is not None:
        person_holen(sitzung, angemeldet, eingabe.person_id)
    e = Verlaufseintrag(
        firma_id=eingabe.firma_id,
        projekt_id=eingabe.projekt_id,
        person_id=eingabe.person_id,
        art_id=wert_id(sitzung, "verlaufsart", eingabe.art, "art"),
        zeitpunkt=eingabe.zeitpunkt or datetime.now(UTC),
        betreff=_text(eingabe.betreff),
        text=_text(eingabe.text),
        quelle="mcp" if angemeldet.kanal == "mcp" else "manuell",
        erfasst_von=angemeldet.benutzer.id,
    )
    sitzung.add(e)
    sitzung.commit()
    sitzung.refresh(e)
    return verlauf_ausgeben(sitzung, [e])[0]


@router.get(
    "/verlauf/{verlauf_id}",
    response_model=VerlaufAusgabe,
    summary="Ein Verlaufseintrag",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_verlauf(verlauf_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-10]"""
    return verlauf_ausgeben(sitzung, [_holen(sitzung, angemeldet, verlauf_id)])[0]


@router.patch(
    "/verlauf/{verlauf_id}",
    response_model=VerlaufAusgabe,
    summary="Verlaufseintrag ändern",
    responses={**FEHLER_SCHREIBEN, 422: {"model": Fehler, "description": "u. a. firma_id/projekt_id nicht änderbar (extra_forbidden)"}},
)
def patch_verlauf(
    verlauf_id: int,
    eingabe: VerlaufAenderung,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-10] Text, Betreff, Art, Zeitpunkt oder Person ändern. Die Firma eines Eintrags bleibt (K-07).
    Jede Änderung steht im Änderungsprotokoll (T-06)."""
    e = _holen(sitzung, angemeldet, verlauf_id)
    _recht_pruefen(angemeldet, e.firma_id)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("art", "zeitpunkt"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    if "art" in daten:
        e.art_id = wert_id(sitzung, "verlaufsart", daten.pop("art"), "art")
    if daten.get("person_id") is not None:
        person_holen(sitzung, angemeldet, daten["person_id"])
    for feld in ("betreff", "text"):
        if feld in daten:
            daten[feld] = _text(daten[feld])
    betreff = daten.get("betreff", e.betreff)
    text_ = daten.get("text", e.text)
    if betreff is None and text_ is None and e.ki_zusammenfassung is None and e.email_nachricht_id is None and e.anruf_id is None:
        raise ApiFehler(422, "inhalt_fehlt", "Bitte einen Text oder Betreff eingeben.", {"feld": "text"})
    for feld, wert in daten.items():
        setattr(e, feld, wert)
    sitzung.commit()
    sitzung.refresh(e)
    return verlauf_ausgeben(sitzung, [e])[0]


@router.post(
    "/verlauf/{verlauf_id}/zusammenfassen",
    response_model=VerlaufZusammenfassung,
    summary="KI-Zusammenfassung erzeugen",
    responses={
        **FEHLER_SCHREIBEN,
        422: {"model": Fehler, "description": "kein_text (nichts zum Zusammenfassen)"},
        503: {"model": Fehler, "description": "ki_nicht_konfiguriert"},
    },
)
def post_zusammenfassen(
    verlauf_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)
):
    """[K-15] Erzeugt mit dem KI-Adapter eine Kurzfassung des Eintrags (Text, bei E-Mails der Mailtext)
    und speichert sie in `ki_zusammenfassung` (überschreibt eine vorhandene). Vor und nach dem
    KI-Adapter läuft der Datenschutz-Filter (K-21, Art. 9 DSGVO); `entfernt` nennt nur Kategorien."""
    from app.erfassung import heute
    from app.zusammenfassung import zusammenfassen

    e = _holen(sitzung, angemeldet, verlauf_id)
    _recht_pruefen(angemeldet, e.firma_id)
    quelle = e.text
    if not quelle and e.email_nachricht_id:
        mail = sitzung.get(EmailNachricht, e.email_nachricht_id)
        quelle = "\n".join(x for x in (mail.betreff, mail.inhalt_text) if x) if mail else None
    if not quelle:
        quelle = e.betreff
    k = zusammenfassen(quelle, heute(sitzung))
    if not k.text:
        raise ApiFehler(422, "kein_text", "Dieser Eintrag enthält keinen Text zum Zusammenfassen.", {"verlauf_id": verlauf_id})
    e.ki_zusammenfassung = k.text
    sitzung.commit()
    sitzung.refresh(e)
    return VerlaufZusammenfassung(**verlauf_ausgeben(sitzung, [e])[0].model_dump(), entfernt=k.entfernt)
