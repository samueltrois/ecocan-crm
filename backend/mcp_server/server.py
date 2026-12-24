"""MCP-Server EcoCan CRM: Streamable HTTP unter /mcp, Gesundheitsprüfung unter /gesundheit [T-08] [K-21].

Start: python -m mcp_server   (Port MCP_PORT, Standard 8001)

* Der Server ruft nur die REST-API auf (API_BASIS_URL), immer mit dem persönlichen Token des Nutzers
  aus dem Header `Authorization: Bearer <token>` der MCP-Anfrage. Er hat keinen Datenbankzugang und
  keine eigenen Rechte: Es gelten die Rechte des Nutzers (R-01, R-02).
* Lesende Werkzeuge liefern sofort Daten. Schreibende Werkzeuge legen nur einen Entwurf an und
  liefern die Zusammenfassung zum Vorlesen. Gespeichert wird erst mit `entwurf_bestaetigen`, und das
  erzwingt die API: Direkte schreibende Aufrufe mit einem MCP-Token lehnt sie mit 403 ab.
* OAuth 2.1 für die Claude-Apps folgt in Phase 6 (bis dahin persönliches Token der Art `mcp`,
  z. B. für Claude Desktop).
"""

from typing import Any

import httpx
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import einstellungen

ANWEISUNG_ENTWURF = (
    "Lies dem Nutzer die Zusammenfassung vor. Rufe entwurf_bestaetigen erst auf, wenn der Nutzer ausdrücklich "
    "zugestimmt hat. Für Änderungen entwurf_korrigieren, zum Abbrechen entwurf_verwerfen. Der Entwurf verfällt "
    "nach 30 Minuten."
)

server = MCPServer(
    name="ecocan-crm",
    title="EcoCan CRM",
    version="0.2.0",
    instructions=(
        "Zugriff auf das EcoCan CRM mit den Rechten des angemeldeten Nutzers. Lesende Werkzeuge liefern sofort "
        "Daten. Schreibende Werkzeuge legen nur einen Entwurf an und liefern eine Zusammenfassung: Lies sie dem "
        "Nutzer vor und speichere erst nach seiner ausdrücklichen Bestätigung mit entwurf_bestaetigen. Nach einem "
        "Besuch: besuch_erfassen mit dem gesprochenen Text. Gesundheitsangaben und andere sensible Daten "
        "(Art. 9 DSGVO) werden nicht gespeichert."
    ),
)

LESEN = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
ENTWURF = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)

# Tests setzen hier einen httpx-Transport auf die FastAPI-App (kein Netz, keine laufende API nötig).
_transport: httpx.AsyncBaseTransport | None = None


def transport_setzen(transport: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = transport


def _token(ctx: Context) -> str:
    kopf = (ctx.headers or {}).get("authorization", "") if ctx else ""
    if not kopf.lower().startswith("bearer ") or not kopf[7:].strip():
        raise ToolError("Nicht angemeldet: Die MCP-Verbindung braucht ein persönliches CRM-Token (Authorization: Bearer …).")
    return kopf[7:].strip()


async def _api(ctx: Context, methode: str, pfad: str, **kwargs) -> Any:
    """REST-Aufruf mit dem Token des Nutzers. Fehler der API kommen als Werkzeugfehler zurück."""
    headers = {"Authorization": f"Bearer {_token(ctx)}"}
    async with httpx.AsyncClient(base_url=einstellungen().api_basis_url, transport=_transport, timeout=30) as c:
        try:
            r = await c.request(methode, pfad, headers=headers, **kwargs)
        except httpx.HTTPError as e:
            raise ToolError("Die CRM-API ist nicht erreichbar.") from e
    if r.status_code >= 400:
        try:
            f = r.json()
            text = f"{f.get('meldung')} (Code {f.get('code')}, HTTP {r.status_code})"
            if f.get("details"):
                text += f" Details: {f['details']}"
        except ValueError:
            text = f"HTTP {r.status_code}"
        raise ToolError(text)
    return r.json() if r.content else None


def _entwurf(e: dict) -> dict:
    """Antwort schreibender Werkzeuge: Zusammenfassung zum Vorlesen und Entwurf-Nummer."""
    return {
        "entwurf_id": e["id"],
        "status": e["status"],
        "zusammenfassung": e["zusammenfassung"],
        "ablauf_am": e["ablauf_am"],
        "erkannte_firma": e.get("erkannte_firma"),
        "aktionen": [a.get("beschreibung") for a in e.get("aktionen", [])],
        "nicht_uebernommen": [x["hinweis"] for x in e.get("entfernt", [])],
        "hinweise": e.get("hinweise", []),
        "anweisung": ANWEISUNG_ENTWURF if e["status"] == "entwurf" else None,
        "ergebnis": e.get("ergebnis"),
    }


async def _entwurf_anlegen(ctx: Context, werkzeug: str, aktionen: list[dict], firma_id: int | None = None) -> dict:
    body = {"werkzeug": werkzeug, "aktionen": [{k: v for k, v in a.items() if v is not None} for a in aktionen]}
    if firma_id is not None:
        body["firma_id"] = firma_id
    return _entwurf(await _api(ctx, "POST", "/entwuerfe", json=body))


# ---------------------------------------------------------------- lesen


@server.tool(annotations=LESEN)
async def firma_suchen(text: str, ctx: Context) -> dict:
    """[T-08] [K-03] Firma im CRM suchen (Name, auch ohne Rechtsform, UID oder Firmenbuchnummer).
    Liefert passende Firmen mit Nummer (id), Ort, Status und nächstem Kontakt sowie ähnliche Namen."""
    gefunden = await _api(ctx, "GET", "/firmen", params={"suche": text, "pro_seite": 10})
    aehnlich = await _api(ctx, "GET", "/firmen/aehnliche", params={"name": text})
    ids = {f["id"] for f in gefunden["eintraege"]}
    return {
        "treffer": [
            {"id": f["id"], "name": f["name"], "plz": f.get("plz"), "ort": f.get("ort"), "status": f["status"]["bezeichnung"],
             "naechster_kontakt": f["naechster_kontakt"]}
            for f in gefunden["eintraege"]
        ],
        "aehnliche": [t for t in aehnlich.get("treffer", []) if t.get("sichtbar") and t.get("id") not in ids],
    }


@server.tool(annotations=LESEN)
async def verlauf_lesen(firma_id: int, ctx: Context, anzahl: int = 10) -> dict:
    """[T-08] [K-10] Die letzten Einträge im Kontaktverlauf einer Firma (neueste zuerst)."""
    daten = await _api(ctx, "GET", f"/firmen/{firma_id}/verlauf", params={"pro_seite": max(1, min(anzahl, 50))})
    return {
        "gesamt": daten["gesamt"],
        "eintraege": [
            {"zeitpunkt": e["zeitpunkt"], "art": e["art"]["bezeichnung"], "betreff": e.get("betreff"), "text": e.get("text"),
             "person": (e.get("person") or {}).get("name"), "erfasst_von": (e.get("erfasst_von") or {}).get("kuerzel")}
            for e in daten["eintraege"]
        ],
    }


@server.tool(annotations=LESEN)
async def faellige_kunden(ctx: Context, datum: str | None = None) -> dict:
    """[T-08] [K-09] Fällige Kunden („Heute anrufen“): nächster Kontakt heute oder früher, Angebote zuerst.
    Optional `datum` (JJJJ-MM-TT): fällig bis zu diesem Tag."""
    params = {"pro_seite": 100}
    if datum:
        params["bis"] = datum
    daten = await _api(ctx, "GET", "/heute-anrufen", params=params)
    return {
        "gesamt": daten["gesamt"],
        "firmen": [
            {"id": e["firma_id"], "name": e["name"], "status": e["status"]["bezeichnung"], "naechster_kontakt": e["naechster_kontakt"],
             "ueberfaellig_tage": e["ueberfaellig_tage"], "telefon": e.get("telefon")}
            for e in daten["eintraege"]
        ],
    }


@server.tool(annotations=LESEN)
async def projekt_suchen(text: str, ctx: Context) -> dict:
    """[T-08] [P-03] Projekt im CRM suchen (Teil von Name, Projektnummer oder Fremdreferenz). Liefert
    Projekte mit Nummer (id), Phase, Verantwortlichem, Wiedervorlage und Budget, nur sichtbare (R-02)."""
    daten = await _api(ctx, "GET", "/projekte", params={"suche": text, "pro_seite": 10})
    return {
        "treffer": [
            {"id": p["id"], "nummer": p["nummer"], "name": p["name"], "phase": p["phase"]["bezeichnung"],
             "verantwortlich": (p.get("verantwortlich") or {}).get("kuerzel"), "wiedervorlage_am": p.get("wiedervorlage_am"),
             "budgetpreis": p.get("budgetpreis")}
            for p in daten["eintraege"]
        ],
    }


@server.tool(annotations=LESEN)
async def projekt_details(projekt_id: int, ctx: Context) -> dict:
    """[T-08] [P-06] [P-19] [P-16] Details eines Projekts: Phase, Verantwortlicher, Forecast (Budget,
    Wahrscheinlichkeit des Verkäufers, gewichteter Umsatz, Marge), KI-Schätzung der Abschlusschance mit
    Begründung (zusätzlich, nie statt der Schätzung des Verkäufers), Wiedervorlage, Beteiligte und Einsparung.
    Nur sichtbare Projekte (R-02)."""
    p = await _api(ctx, "GET", f"/projekte/{projekt_id}")
    return {
        "id": p["id"], "nummer": p["nummer"], "name": p["name"], "phase": p["phase"]["bezeichnung"],
        "verantwortlich": (p.get("verantwortlich") or {}).get("kuerzel"),
        "budgetpreis": p.get("budgetpreis"), "wahrscheinlichkeit_pct": p.get("wahrscheinlichkeit_pct"),
        "gewichteter_umsatz": p.get("gewichteter_umsatz"), "erwartete_marge": p.get("erwartete_marge"),
        "erwartete_marge_gewichtet": p.get("erwartete_marge_gewichtet"),
        "ki_wahrscheinlichkeit_pct": p.get("ki_wahrscheinlichkeit_pct"), "ki_begruendung": p.get("ki_begruendung"),
        "ki_bewertet_am": p.get("ki_bewertet_am"), "wiedervorlage_am": p.get("wiedervorlage_am"),
        "beteiligte": [{"firma": b["firma"]["name"], "rolle": b["rolle"]["bezeichnung"]} for b in p.get("beteiligte") or []],
        "einsparung_kwh_jahr": p.get("einsparung_kwh_jahr"), "einsparung_co2_kg_jahr": p.get("einsparung_co2_kg_jahr"),
    }


@server.tool(annotations=LESEN)
async def angebote_suchen(ctx: Context, firma: str | None = None, status: str | None = None) -> dict:
    """[T-08] [A-01] Angebote suchen: `firma` = Teil von Firmenname, Angebots- oder Lexware-Nummer; `status` z. B.
    entwurf, freigabe_noetig, freigegeben, versendet, angenommen, abgelehnt, storniert. Liefert Nummer (id), Firma,
    Datum, gültig bis, Status und Nettosumme, nur Angebote sichtbarer Firmen (R-02)."""
    params: dict[str, Any] = {"pro_seite": 20}
    if firma:
        params["suche"] = firma
    if status:
        params["status"] = status
    daten = await _api(ctx, "GET", "/angebote", params=params)
    return {
        "gesamt": daten["gesamt"],
        "treffer": [
            {"id": a["id"], "nummer": a["nummer"], "lexware_nummer": a.get("lexware_nummer"), "firma": a["firma"]["name"],
             "datum": a["datum"], "gueltig_bis": a.get("gueltig_bis"), "status": a["status"], "summe_netto": a["summe_netto"]}
            for a in daten["eintraege"]
        ],
    }


@server.tool(annotations=LESEN)
async def angebot_lesen(angebot_id: int, ctx: Context) -> dict:
    """[T-08] [A-01] [A-03] Ein Angebot mit Positionen und Kalkulation. Einkaufspreise, Faktor und Marge nur,
    wenn der Nutzer Einkaufspreise sehen darf (R-02); sie fehlen sonst ganz. Ändern geht über MCP nicht."""
    a = await _api(ctx, "GET", f"/angebote/{angebot_id}")
    return {
        "id": a["id"], "nummer": a["nummer"], "lexware_nummer": a.get("lexware_nummer"), "firma": a["firma"]["name"],
        "projekt": (a.get("projekt") or {}).get("name"), "vertriebsweg": a["vertriebsweg"]["bezeichnung"],
        "datum": a["datum"], "gueltig_bis": a.get("gueltig_bis"), "status": a["status"], "abgelaufen": a["abgelaufen"],
        "ersteller": (a.get("ersteller") or {}).get("kuerzel"),
        "positionen": [{k: v for k, v in p.items() if k not in ("id", "artikel")} for p in a["positionen"]],
        "kalkulation": a["kalkulation"],
        "freigabe": a.get("freigabe") and {"status": a["freigabe"]["status"],
                                           "gilt_fuer_aktuellen_stand": a["freigabe"]["gilt_fuer_aktuellen_stand"]},
    }


@server.tool(annotations=LESEN)
async def meine_wiedervorlagen(ctx: Context, datum: str | None = None) -> dict:
    """[T-08] [P-08] Eigene Wiedervorlagen offener Projekte, fällig bis heute (überfällige zuerst).
    Optional `datum` (JJJJ-MM-TT): fällig bis zu diesem Tag."""
    params = {"pro_seite": 100}
    if datum:
        params["faellig_bis"] = datum
    daten = await _api(ctx, "GET", "/wiedervorlagen", params=params)
    return {
        "gesamt": daten["gesamt"],
        "wiedervorlagen": [
            {"projekt_id": e["projekt_id"], "nummer": e["nummer"], "name": e["name"], "wiedervorlage_am": e["wiedervorlage_am"],
             "notiz": e.get("wiedervorlage_notiz"), "ueberfaellig_tage": e["ueberfaellig_tage"]}
            for e in daten["eintraege"]
        ],
    }


@server.tool(annotations=LESEN)
async def bestellungen_suchen(
    ctx: Context, text: str | None = None, firma_id: int | None = None, projekt_id: int | None = None, gj: int | None = None,
    lieferstatus: str | None = None,
) -> dict:
    """[T-08] [B-01] [B-03] Bestellungen suchen: `text` = Teil von Bestellnummer, Konditionen, Kunde oder Lieferant;
    `firma_id` als Kunde oder Lieferant; `projekt_id`; `gj` = Startjahr des Geschäftsjahres (2026 = 1.7.2026–30.6.2027, erlaubt 2000–2098);
    `lieferstatus` offen, teilgeliefert, geliefert oder storniert. Antwort {gesamt, treffer}: höchstens 50 Treffer, nur
    sichtbare Bestellungen (R-02). Einkaufspreise und Marge nur, wenn der Nutzer sie sehen darf. Ändern geht über MCP nicht."""
    params: dict[str, Any] = {"pro_seite": 50}
    for name, wert in (("suche", text), ("firma_id", firma_id), ("projekt_id", projekt_id), ("gj", gj), ("lieferstatus", lieferstatus)):
        if wert not in (None, ""):
            params[name] = wert
    daten = await _api(ctx, "GET", "/bestellungen", params=params)
    return {"gesamt": daten["gesamt"], "treffer": daten["eintraege"]}


@server.tool(annotations=LESEN)
async def bestellung_lesen(bestellung_id: int, ctx: Context) -> dict:
    """[T-08] [B-01] [B-02] [P-18] Eine Bestellung mit Lieferungen (Projekt, Anteil, Garantie bis), Wert je Projekt und
    Rechnungen. Einkaufspreise und Marge nur, wenn der Nutzer sie sehen darf (R-02). Ändern geht über MCP nicht."""
    return await _api(ctx, "GET", f"/bestellungen/{bestellung_id}")


@server.tool(annotations=LESEN)
async def bestellungen_vergleich(ctx: Context, gj: int | None = None, firma_id: int | None = None, verkaeufer_id: int | None = None) -> dict:
    """[T-08] [B-03] Vorjahresvergleich der Bestellungen: Anzahl, Verkaufswert und (wenn erlaubt) Einkauf und Marge im
    Geschäftsjahr `gj` (2000–2098; Standard: laufendes, dann gleicher Zeitraum wie im Vorjahr) gegen das Vorjahr, mit Monatsreihe.
    Stornierte zählen nicht. Optional nur eine Firma oder ein Verkäufer."""
    params = {k: v for k, v in (("gj", gj), ("firma_id", firma_id), ("verkaeufer_id", verkaeufer_id)) if v is not None}
    return await _api(ctx, "GET", "/bestellungen/vergleich", params=params)


@server.tool(annotations=LESEN)
async def ist_soll_lesen(ctx: Context, gj: int | None = None, benutzer_id: int | None = None) -> dict:
    """[T-08] [W-01] Ist gegen Soll je Monat und im Geschäftsjahr `gj` (Startjahr, 2026 = 1.7.2026–30.6.2027; Standard laufendes)
    mit Vorjahresvergleich. Optional ein Verkäufer (`benutzer_id`). Wer nur eigene Auswertungen sehen darf, bekommt die
    eigenen Zahlen. Gerechnet wird nur über Daten, die der Nutzer sehen darf (R-02)."""
    params = {k: v for k, v in (("gj", gj), ("benutzer_id", benutzer_id)) if v is not None}
    return await _api(ctx, "GET", "/auswertungen/ist-soll", params=params)


@server.tool(annotations=LESEN)
async def forecast_lesen(ctx: Context, gruppe: str | None = None) -> dict:
    """[T-08] [W-03] Forecast der Pipeline (Anfrage bis Verhandlung): Anzahl, Budget, gewichteter Umsatz und erwartete Marge
    (Planwerte). `gruppe`: monat (Standard, nächste zwölf Monate nach Vergabemonat), verkaeufer, team oder gesamt. Nur Projekte,
    die der Nutzer sehen darf (R-02)."""
    return await _api(ctx, "GET", "/auswertungen/forecast", params={"gruppe": gruppe} if gruppe else {})


# ---------------------------------------------------------------- schreiben (nur als Entwurf)


@server.tool(annotations=ENTWURF)
async def notiz_anlegen(firma_id: int, text: str, ctx: Context, art: str = "notiz") -> dict:
    """[T-08] [K-10] Notiz für den Verlauf einer Firma als Entwurf. Speichert erst nach entwurf_bestaetigen."""
    return await _entwurf_anlegen(ctx, "notiz_anlegen", [{"typ": "notiz", "firma_id": firma_id, "text": text, "art": art}])


@server.tool(annotations=ENTWURF)
async def ansprechpartner_vorschlagen(
    firma_id: int,
    nachname: str,
    ctx: Context,
    vorname: str | None = None,
    anrede: str | None = None,
    titel: str | None = None,
    funktion: str | None = None,
    telefon: str | None = None,
    email: str | None = None,
    notiz: str | None = None,
    person_id: int | None = None,
) -> dict:
    """[T-08] [K-21] [K-04] Neuen Ansprechpartner (ohne person_id) oder Änderung eines vorhandenen
    (mit person_id) als Entwurf. Nach der Bestätigung entsteht eine Freigabe für den Innendienst; erst
    die Freigabe legt die Person an bzw. ändert sie. Telefon im Format +43…"""
    if person_id is not None:
        aend = {"funktion": funktion, "telefon": telefon, "email": email, "notiz": notiz}
        aktion = {"typ": "person_aenderung_vorschlag", "firma_id": firma_id, "person_id": person_id,
                  "aenderungen": {k: v for k, v in aend.items() if v is not None}}
    else:
        aktion = {"typ": "person_vorschlag", "firma_id": firma_id, "nachname": nachname, "vorname": vorname, "anrede": anrede,
                  "titel": titel, "funktion": funktion, "telefon": telefon, "email": email, "notiz": notiz}
    return await _entwurf_anlegen(ctx, "ansprechpartner_vorschlagen", [aktion])


@server.tool(annotations=ENTWURF)
async def lead_anlegen(
    beschreibung: str,
    ctx: Context,
    firmenname: str | None = None,
    tippgeber_firma_id: int | None = None,
    tippgeber_person_id: int | None = None,
    kontaktname: str | None = None,
    quelle: str = "kundentipp",
) -> dict:
    """[T-08] [K-21] [K-12] Neuen Lead (z. B. Tipp eines Kunden auf eine andere Firma) als Entwurf.
    Standard-Quelle ist „Kundentipp“; Tippgeber = Firma und ggf. Person, von der der Tipp kommt."""
    return await _entwurf_anlegen(
        ctx,
        "lead_anlegen",
        [{"typ": "lead", "quelle": quelle, "firmenname": firmenname, "nachricht": beschreibung, "kontaktname": kontaktname,
          "tippgeber_firma_id": tippgeber_firma_id, "tippgeber_person_id": tippgeber_person_id}],
    )


@server.tool(annotations=ENTWURF)
async def naechsten_kontakt_setzen(firma_id: int, datum: str, ctx: Context) -> dict:
    """[T-08] [K-08] Nächsten Kontakt einer Firma (JJJJ-MM-TT) als Entwurf setzen."""
    return await _entwurf_anlegen(ctx, "naechsten_kontakt_setzen", [{"typ": "naechster_kontakt", "firma_id": firma_id, "datum": datum}])


@server.tool(annotations=ENTWURF)
async def besuch_erfassen(freitext: str, ctx: Context, firma_id: int | None = None) -> dict:
    """[K-21] [K-15] Gesprochenen Besuchsbericht auswerten: erkennt die Firma und zerlegt den Text in
    Notiz, neue/geänderte Ansprechpartner (zur Freigabe), Tipp als Lead (Kundentipp) und nächsten Kontakt.
    Ergebnis ist ein Entwurf mit Zusammenfassung zum Vorlesen. Sensible Angaben werden nicht übernommen."""
    daten = {"text": freitext, "werkzeug": "besuch_erfassen"}
    if firma_id is not None:
        daten["firma_id"] = str(firma_id)
    return _entwurf(await _api(ctx, "POST", "/sprachnotizen", data=daten))


@server.tool(annotations=ENTWURF)
async def entwurf_bestaetigen(entwurf_id: int, ctx: Context) -> dict:
    """[T-08] [K-21] Speichert einen Entwurf. Nur aufrufen, nachdem der Nutzer die vorgelesene
    Zusammenfassung ausdrücklich bestätigt hat. Es gelten die Rechte des Nutzers."""
    return _entwurf(await _api(ctx, "POST", f"/entwuerfe/{entwurf_id}/bestaetigen"))


@server.tool(annotations=ENTWURF)
async def entwurf_verwerfen(entwurf_id: int, ctx: Context) -> dict:
    """[T-08] [K-21] Verwirft einen Entwurf; nichts wird gespeichert."""
    return _entwurf(await _api(ctx, "POST", f"/entwuerfe/{entwurf_id}/verwerfen"))


@server.tool(annotations=ENTWURF)
async def entwurf_korrigieren(
    entwurf_id: int,
    ctx: Context,
    text: str | None = None,
    firma_id: int | None = None,
    aktionen: list[dict] | None = None,
) -> dict:
    """[T-08] [K-21] Korrigiert einen Entwurf vor der Bestätigung: `text` = neu gesprochener Text
    (wird neu ausgewertet), `firma_id` = richtige Firma, `aktionen` = Liste der Aktionen ersetzen.
    Liefert die neue Zusammenfassung zum Vorlesen."""
    body: dict[str, Any] = {}
    if text is not None:
        body["text"] = text
    if firma_id is not None:
        body["firma_id"] = firma_id
    if aktionen is not None:
        body["aktionen"] = aktionen
    if not body:
        raise ToolError("Bitte text, firma_id oder aktionen angeben.")
    return _entwurf(await _api(ctx, "PATCH", f"/entwuerfe/{entwurf_id}", json=body))


# ---------------------------------------------------------------- Betrieb


async def api_erreichbar() -> str:
    try:
        async with httpx.AsyncClient(timeout=3, transport=_transport) as c:
            r = await c.get(f"{einstellungen().api_basis_url}/gesundheit")
        return "ok" if r.status_code == 200 else "fehler"
    except httpx.HTTPError:
        return "fehler"


@server.custom_route("/gesundheit", methods=["GET"])
async def gesundheit(_: Request) -> JSONResponse:
    """[T-08] Gesundheitsprüfung des MCP-Servers inkl. Erreichbarkeit der API."""
    api = await api_erreichbar()
    return JSONResponse({"status": "ok", "api": api}, status_code=200)


def app_erzeugen():
    return server.streamable_http_app(streamable_http_path="/mcp", host="0.0.0.0", stateless_http=True)
