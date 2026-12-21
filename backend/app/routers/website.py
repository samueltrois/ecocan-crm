"""Website-Anfragen landen automatisch als Lead [K-20] [K-12].

POST /integrationen/website/anfrage ohne Login, gesichert per HMAC-SHA256 über den unveränderten
Anfragekörper (Kopf `X-Signatur: sha256=<hex>`, Schlüssel WEBSITE_SECRET). Die Felder des
Formulars werden über eine konfigurierbare Zuordnung (WEBSITE_FELDZUORDNUNG, JSON) auf die
Lead-Felder abgebildet; die Originaldaten stehen in lead.rohdaten. Dieselbe Anfrage zweimal
(gleiche `anfrage_id`/`id`/`submission_id` bzw. gleiche Daten) ergibt keinen zweiten Lead: lead.extern_ref
mit UNIQUE (kanal, extern_ref) und INSERT … ON CONFLICT DO NOTHING (Migration 0002).
"""

import hashlib
import hmac
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auswahl import wert_id
from app.config import einstellungen
from app.db import db_sitzung, kontext_setzen
from app.fehler import ApiFehler
from app.integrationen import AdapterNichtKonfiguriert
from app.modelle import Benachrichtigung
from app.schemas import Fehler

router = APIRouter(tags=["Website"])

STANDARD_ZUORDNUNG: dict[str, list[str]] = {
    "firmenname": ["firmenname", "firma", "unternehmen", "company", "organisation"],
    "kontaktname": ["kontaktname", "name", "ansprechpartner", "kontakt"],
    "email": ["email", "e-mail", "e_mail", "mail"],
    "telefon": ["telefon", "tel", "phone", "telefonnummer"],
    "nachricht": ["nachricht", "anfrage", "message", "text", "anliegen"],
}
MAX_FELD = 5000


class AnfrageAntwort(BaseModel):
    lead_id: int
    neu: bool
    status: str = "angenommen"


def zuordnung() -> dict[str, list[str]]:
    roh = einstellungen().website_feldzuordnung
    if not roh:
        return STANDARD_ZUORDNUNG
    try:
        eigene = json.loads(roh)
    except json.JSONDecodeError as e:
        raise AdapterNichtKonfiguriert("website", "feldzuordnung", "WEBSITE_FELDZUORDNUNG ist kein gültiges JSON.") from e
    z = dict(STANDARD_ZUORDNUNG)
    for feld, quelle in eigene.items():
        if feld in z:
            z[feld] = [quelle] if isinstance(quelle, str) else list(quelle)
    return z


def _wert(daten: dict, namen: list[str]) -> str | None:
    klein = {str(k).lower(): v for k, v in daten.items()}
    for n in namen:
        v = klein.get(n.lower())
        if v is not None and not isinstance(v, (dict, list)):
            s = str(v).strip()
            if s:
                return s[:MAX_FELD]
    return None


def felder_abbilden(daten: dict[str, Any]) -> dict[str, str | None]:
    werte = {feld: _wert(daten, namen) for feld, namen in zuordnung().items()}
    if not werte["kontaktname"]:
        name = " ".join(x for x in (_wert(daten, ["vorname", "first_name"]), _wert(daten, ["nachname", "last_name"])) if x)
        werte["kontaktname"] = name or None
    return werte


async def rohkoerper(request: Request) -> bytes:
    """Unveränderter Anfragekörper für die HMAC-Prüfung (vor dem JSON-Parsen)."""
    return await request.body()


def signatur_pruefen(koerper: bytes, signatur: str | None) -> None:
    geheim = einstellungen().website_secret
    if not geheim:
        raise AdapterNichtKonfiguriert(
            "website", "hmac", "Der Empfang von Website-Anfragen ist nicht konfiguriert (WEBSITE_SECRET fehlt)."
        )
    erwartet = hmac.new(geheim.encode(), koerper, hashlib.sha256).hexdigest()
    gegeben = (signatur or "").strip()
    if gegeben.lower().startswith("sha256="):
        gegeben = gegeben[7:]
    if not gegeben or not hmac.compare_digest(gegeben.lower(), erwartet):
        raise ApiFehler(401, "signatur_ungueltig", "Die Signatur der Anfrage ist ungültig.")


# [K-20] Referenz der Anfrage, in PostgreSQL berechnet wie der Backfill in Migration 0002
# (docs/architektur.md 10.4): erste nicht leere ID aus anfrage_id, id, submission_id (Groß/Klein egal,
# ungekürzt), sonst sha256 über rohdaten::jsonb::text (unabhängig von der Reihenfolge der Schlüssel).
EXTERN_REF_SQL = """
SELECT coalesce(
         (SELECT 'id:' || btrim(e.value #>> '{}')
            FROM jsonb_each(l.rohdaten) e
           WHERE lower(e.key) IN ('anfrage_id', 'id', 'submission_id')
             AND jsonb_typeof(e.value) IN ('string', 'number')
             AND btrim(e.value #>> '{}') <> ''
           ORDER BY array_position(ARRAY['anfrage_id', 'id', 'submission_id'], lower(e.key))
           LIMIT 1),
         'sha256:' || encode(sha256(convert_to(l.rohdaten::text, 'UTF8')), 'hex'))
  FROM (SELECT CAST(:daten AS jsonb) AS rohdaten) l
"""

LEAD_EINFUEGEN_SQL = """
INSERT INTO lead (kanal, quelle_id, status, rohdaten, zusatzfelder, extern_ref,
                  firmenname, kontaktname, email, telefon, nachricht)
VALUES ('website', :quelle_id, 'neu', CAST(:daten AS jsonb), '{}', :extern_ref,
        :firmenname, :kontaktname, :email, :telefon, :nachricht)
ON CONFLICT ON CONSTRAINT lead_extern_ref_uk DO NOTHING
RETURNING id
"""


def extern_ref_berechnen(sitzung: Session, daten: dict[str, Any]) -> str:
    """[K-20] extern_ref einer Website-Anfrage (id:<ID> oder sha256:<Hash>)."""
    return sitzung.execute(text(EXTERN_REF_SQL), {"daten": json.dumps(daten)}).scalar_one()


def lead_idempotent_anlegen(sitzung: Session, daten: dict[str, Any], werte: dict[str, str | None]) -> tuple[int, bool]:
    """[K-20] Legt den Lead an oder liefert den vorhandenen: (lead_id, neu).

    INSERT … ON CONFLICT DO NOTHING statt Lesen vor dem Schreiben: Auch gleichzeitige identische
    Anfragen ergeben genau einen Lead. Die zweite wartet auf das Commit der ersten und findet dann deren Lead.
    """
    extern_ref = extern_ref_berechnen(sitzung, daten)
    parameter = {
        "quelle_id": wert_id(sitzung, "lead_quelle", "website", "quelle"),
        "daten": json.dumps(daten),
        "extern_ref": extern_ref,
        **werte,
    }
    for _ in range(2):  # zweiter Versuch nur, falls der vorhandene Lead gerade gelöscht wurde
        neu_id = sitzung.execute(text(LEAD_EINFUEGEN_SQL), parameter).scalar()
        if neu_id is not None:
            return neu_id, True
        vorhanden = sitzung.execute(
            text("SELECT id FROM lead WHERE kanal = 'website' AND extern_ref = :r"), {"r": extern_ref}
        ).scalar()
        if vorhanden is not None:
            return vorhanden, False
    raise ApiFehler(409, "konflikt", "Die Anfrage konnte nicht eindeutig zugeordnet werden. Bitte erneut senden.")


@router.post(
    "/integrationen/website/anfrage",
    response_model=AnfrageAntwort,
    status_code=status.HTTP_201_CREATED,
    summary="Website-Anfrage als Lead (ohne Login, HMAC-Signatur)",
    responses={
        200: {"description": "dieselbe Anfrage war schon da (kein zweiter Lead)"},
        401: {"model": Fehler, "description": "signatur_ungueltig"},
        422: {"model": Fehler, "description": "anfrage_ungueltig, inhalt_fehlt"},
        503: {"model": Fehler, "description": "website_nicht_konfiguriert"},
    },
)
def post_website_anfrage(
    response: Response,
    koerper: bytes = Depends(rohkoerper),
    x_signatur: str | None = Header(default=None),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-20] Legt einen Lead an: Kanal `website`, Quelle `website`, Status `neu`, Originaldaten in `rohdaten`.
    Personen mit Recht firma.anlegen werden benachrichtigt. Den Dublettenhinweis auf bestehende Firmen
    zeigt der Leads-Eingang (LeadAusgabe.dubletten_hinweis); die Website bekommt keine internen Daten zurück."""
    signatur_pruefen(koerper, x_signatur)
    try:
        daten = json.loads(koerper or b"null")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ApiFehler(422, "anfrage_ungueltig", "Die Anfrage ist kein gültiges JSON-Objekt.") from e
    if not isinstance(daten, dict):
        raise ApiFehler(422, "anfrage_ungueltig", "Die Anfrage ist kein gültiges JSON-Objekt.")
    werte = felder_abbilden(daten)
    if not any(werte.values()):
        raise ApiFehler(422, "inhalt_fehlt", "Die Anfrage enthält weder Firma, Kontakt noch Nachricht.")
    kontext_setzen(sitzung, None, "integration")  # [T-06]
    lead_id, neu = lead_idempotent_anlegen(sitzung, daten, werte)
    if not neu:
        sitzung.rollback()
        response.status_code = status.HTTP_200_OK
        return AnfrageAntwort(lead_id=lead_id, neu=False)
    empfaenger = sitzung.execute(
        text("SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id WHERE r.recht_code = 'firma.anlegen' AND b.aktiv")
    ).scalars()
    titel = "Neue Website-Anfrage"
    wer = werte["firmenname"] or werte["kontaktname"] or werte["email"] or "unbekannt"
    for bid in empfaenger:
        sitzung.add(
            Benachrichtigung(
                benutzer_id=bid, art="website_anfrage", titel=titel, text=f"Anfrage von {wer}",
                bezug_tabelle="lead", bezug_id=lead_id, schluessel=f"lead:{lead_id}:website:{bid}",
            )
        )
    sitzung.commit()
    return AnfrageAntwort(lead_id=lead_id, neu=True)
