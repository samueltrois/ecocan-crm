"""Monatsbericht: erstellen, filtern, versenden [W-05] [R-02] [T-06] (docs/architektur.md 15.8, Vertrag „# Block W“ W8).

* Der Bericht wird einmal je Monat gespeichert (UNIQUE art, zeitraum_von) und mit voller Sicht berechnet. Alle Teile kommen aus
  den Funktionen der Auswertungs-Endpunkte (eine Rechenregel). Zeiträume enden immer am Monatsende (Stichtag).
* Lesen und Post nur für Berichtsberechtigte (`fehlendes_recht`): bericht.empfangen, auswertung.alle und firma.lesen_alle. Ohne
  preise.ek_sehen filtert `inhalt_fuer` / `hinweise_fuer` je Leser, in der API und in der Mail.
* KI: Die Eingabe wird aus einer festen Feldliste aufgebaut (`ki_kennzahlen`), nicht durch Weglassen. Keine Firmen-, Konzern-,
  Mitbewerber-, Team- oder Personennamen; Verkäufer nur als Kürzel. Zwei Aufrufe: ohne EK-Werte und nur Margen.
* Versand: je Empfänger eine Transaktion mit Zeilensperre. Wer schon `versendet` hat, bekommt nichts mehr.
* Namen (15.13, T-06): `bericht.inhalt` speichert Kunden, Konzerne und Verkäufer nur mit Id bzw. Kürzel (`ohne_namen`). Beim Lesen und in der
  Mail setzt `mit_namen` die heutigen Namen in eine Kopie ein. Diese Kopie nie an `b.inhalt` zuweisen, sonst stehen die Namen wieder in der DB.
* Der Job versendet nur einen Bericht, den er selbst neu erstellt hat. Alles andere holt POST /berichte/{id}/versenden nach.
"""

import logging
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from html import escape
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auswertung_dienst as ad
from app import auswertung_projekte as ap
from app import bestellung_dienst as bd
from app.config import einstellungen
from app.fehler import ApiFehler
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.ki import KiKontext, ki_adapter
from app.integrationen.mailversand import Nachricht, absender, mail_adapter
from app.modelle import Benutzer, Bericht, Firma, Konzern
from app.rechte import RECHT_FIRMA_LESEN_ALLE, RECHT_PREISE_EK_SEHEN, Angemeldet, wirksame_rechte

log = logging.getLogger("ecocan.bericht")

RECHT_BERICHT = "bericht.empfangen"
BERICHT_RECHTE = (RECHT_BERICHT, ad.RECHT_ALLE, RECHT_FIRMA_LESEN_ALLE)   # Reihenfolge = „erstes fehlendes Recht“
MONATE = ("Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
MAX_HINWEISE, MAX_HINWEIS_ZEICHEN = 30, 500
MAX_FEHLERTEXT = 300


# ---------------------------------------------------------------- Rechte und Filter je Leser [R-02]


def fehlendes_recht(rechte: set[str]) -> str | None:
    """Erstes fehlendes Recht für den Bericht; None = berichtsberechtigt (gilt für Lesen und für Post)."""
    return next((r for r in BERICHT_RECHTE if r not in rechte), None)


def berechtigung_pruefen(angemeldet: Angemeldet) -> None:
    fehlt = fehlendes_recht(angemeldet.rechte)
    if fehlt is not None:
        raise ad.keine_berechtigung(fehlt)


def inhalt_fuer(inhalt: dict, darf_ek: bool) -> dict:
    return inhalt if darf_ek else ad.ohne_ek(inhalt)


def hinweise_fuer(bericht: Bericht, darf_ek: bool) -> list[str]:
    return [h["text"] for h in bericht.ki_hinweise if darf_ek or h.get("ek") is False]


# ---------------------------------------------------------------- Namen (15.13) [T-06]

NAMENSOBJEKTE = {"kunde": "firma", "konzern": "konzern", "verkaeufer": "benutzer", "benutzer": "benutzer"}   # Schlüssel -> Tabelle


def ohne_namen(x: Any) -> Any:
    """Kopie ohne `name` in den Objekten kunde, konzern, verkaeufer und benutzer, an jeder Stelle. Team- und Mitbewerbernamen bleiben."""
    if isinstance(x, list):
        return [ohne_namen(v) for v in x]
    if not isinstance(x, dict):
        return x
    return {k: ohne_namen({n: w for n, w in v.items() if n != "name"} if k in NAMENSOBJEKTE and isinstance(v, dict) else v)
            for k, v in x.items()}


def mit_namen(s: Session, inhalt: dict) -> dict:
    """Kopie mit den heutigen Namen aus firma, konzern und benutzer; fehlt der Datensatz, steht „?“. Nur zum Ausgeben, nie speichern."""
    kopie = ohne_namen(inhalt)
    fundstellen: list[tuple[str, dict]] = []

    def suchen(x: Any) -> None:
        if isinstance(x, list):
            for v in x:
                suchen(v)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k in NAMENSOBJEKTE and isinstance(v, dict):
                    fundstellen.append((NAMENSOBJEKTE[k], v))
                suchen(v)

    suchen(kopie)
    namen: dict[tuple[str, int], str] = {}
    for tabelle, modell in (("firma", Firma), ("konzern", Konzern), ("benutzer", Benutzer)):
        ids = {o["id"] for t, o in fundstellen if t == tabelle and o.get("id") is not None}
        if ids:
            namen |= {(tabelle, d.id): d.name for d in s.scalars(select(modell).where(modell.id.in_(ids)).execution_options(populate_existing=True))}
    for tabelle, o in fundstellen:
        o["name"] = namen.get((tabelle, o.get("id")), "?")
    return kopie


def altberichte_ohne_namen(s: Session) -> int:
    """[T-06] Namen aus schon gespeicherten Berichten entfernen, auch aus versendeten (idempotent, ohne commit). Rückgabe: geänderte Berichte."""
    geaendert = 0
    for b in s.scalars(select(Bericht).order_by(Bericht.id).with_for_update()):
        neu = ohne_namen(b.inhalt)
        if neu != b.inhalt:
            b.inhalt = neu
            geaendert += 1
    return geaendert


def ki_adapter_von(bericht: Bericht) -> str | None:
    """[T-03] Adapter beim Erstellen. Altbestand ohne Schlüssel: Hinweise konnte bis dahin nur der Test-Adapter liefern."""
    if "ki_adapter" in bericht.inhalt:
        return bericht.inhalt["ki_adapter"]
    return "test" if bericht.ki_status == "ok" else None


def inhalt_ausgeben(s: Session, bericht: Bericht, darf_ek: bool) -> dict:
    """Inhalt für einen Leser: Kopie mit heutigen Namen, ohne ki_adapter (steht außerhalb), ohne EK-Schlüssel, wenn das Recht fehlt."""
    inhalt = mit_namen(s, bericht.inhalt)
    inhalt.pop("ki_adapter", None)
    return inhalt_fuer(inhalt, darf_ek)


# ---------------------------------------------------------------- Inhalt


def monatsname(monat: str) -> str:
    jahr, m = monat.split("-")
    return f"{MONATE[int(m) - 1]} {jahr}"


def vormonat(tag: date) -> date:
    return (tag.replace(day=1) - timedelta(days=1)).replace(day=1)


def volle_sicht() -> Angemeldet:
    """Der Job rechnet ohne Person über alle Firmen, mit EK (15.8). Gefiltert wird je Leser."""
    return Angemeldet(benutzer=None, rechte={RECHT_FIRMA_LESEN_ALLE, RECHT_PREISE_EK_SEHEN, ad.RECHT_ALLE}, kanal="job")  # type: ignore[arg-type]


def inhalt_berechnen(s: Session, monat: date) -> dict:
    """Projekte haben keine Historie: Forecast, Pipeline und Ampel zeigen den Stand beim Erstellen; Bestellungen, Rechnungen, Leads
    und Verlust sind auf den Zeitraum bis Monatsende begrenzt."""
    wer = volle_sicht()
    ende = date(monat.year, monat.month, monthrange(monat.year, monat.month)[1])
    name, gj = ad.monat_text(monat), bd.geschaeftsjahr_von(monat)
    voll: dict[str, Any] = {"stichtag": ende, "volle_sicht": True}
    im_monat = {"von": monat, "bis": ende, **voll}
    im_gj = {"von": date(gj, 7, 1), "bis": ende, **voll}

    gesamt = ad.ist_soll(s, wer, gj=gj, ebene="gesamt", vergleich="zeitraum", **voll)
    zeile = next(m for m in gesamt["monate"] if m["monat"] == name)
    um_monat = ad.umsatz_marge(s, wer, gruppe="verkaeufer", pro_seite=None, **im_monat)
    um_kunden = ad.umsatz_marge(s, wer, gruppe="kunde", pro_seite=None, **im_gj)
    um_konzerne = ad.umsatz_marge(s, wer, gruppe="konzern", pro_seite=None, **im_gj)

    def beste(antwort: dict, n: int) -> list[dict]:
        return [z for z in antwort["eintraege"] if z["art"] == "eintrag"][:n]

    drei = {"von": ad.monat_text(ap.monat_plus(monat, 1)), "bis": ad.monat_text(ap.monat_plus(monat, 3)), **voll}
    pipeline = ap.pipeline(s, wer, **voll)
    verlust = ap.verlust(s, wer, **im_monat)
    return jsonable_encoder({
        "version": 1, "monat": name, "gj": gj, "stichtag": ende, "ist_basis": gesamt["ist_basis"],
        "ist_soll": {
            "monat": {k: zeile[k] for k in ("soll", "ist", "auftragseingang", "umsatz_rechnung", "vorjahr_ist", "erreichung_pct")},
            "gj_kumuliert": gesamt["summe"],
            "je_verkaeufer": ad.ist_soll(s, wer, gj=gj, ebene="verkaeufer", vergleich="zeitraum", **voll)["zeilen"],
            "je_team": ad.ist_soll(s, wer, gj=gj, ebene="team", vergleich="zeitraum", **voll)["zeilen"],
        },
        "umsatz_marge": {
            "gesamt_monat": um_monat["summe"], "gesamt_gj": um_kunden["summe"], "top_kunden": beste(um_kunden, 10),
            "top_konzerne": beste(um_konzerne, 5), "je_verkaeufer": um_monat["eintraege"],
        },
        "forecast": {
            "naechste_monate": [z for z in ap.forecast(s, wer, gruppe="monat", **drei)["zeilen"] if z["art"] == "eintrag"],
            "je_verkaeufer": ap.forecast(s, wer, gruppe="verkaeufer", **drei)["zeilen"],
        },
        "pipeline": {
            "phasen": pipeline["phasen"], "summe_pipeline": pipeline["summe_pipeline"], "ampel": ap.ampel(s, wer, **voll)["verkaeufer"],
        },
        "lead_quellen": ap.lead_quellen(s, wer, **im_monat)["zeilen"],
        "verlust": {k: verlust[k] for k in ("zeitraum", "summe", "je_grund", "je_mitbewerber")},
    })


# ---------------------------------------------------------------- KI-Hinweise (Datenschutz 15.8)

_IST_SOLL = ("soll", "soll_bis_stichtag", "ist", "auftragseingang", "umsatz_rechnung", "vorjahr_ist", "erreichung_pct", "veraenderung_pct")
_LEADS = ("leads", "leads_umgewandelt", "leads_verworfen", "leads_offen", "projekte_neu", "projekte_gewonnen", "projekte_verloren")


def _nur(d: dict, felder) -> dict:
    return {k: d[k] for k in felder if k in d}


def ki_kennzahlen(inhalt: dict, mindestmarge_pct: float | None) -> tuple[dict, dict]:
    """(ohne EK-Werte, nur Margen). Nur ausdrücklich genannte Felder; Verkäufer als Kürzel, keine weiteren Namen."""
    i = inhalt
    allgemein = {
        "teil": "allgemein", "monat": i["monat"], "ist_basis": i["ist_basis"],
        "ist_soll_monat": _nur(i["ist_soll"]["monat"], _IST_SOLL),
        "ist_soll_gj": _nur(i["ist_soll"]["gj_kumuliert"], _IST_SOLL),
        "je_verkaeufer": [{"kuerzel": z["benutzer"]["kuerzel"], **_nur(z["summe"], _IST_SOLL)} for z in i["ist_soll"]["je_verkaeufer"]],
        "forecast": [_nur(z, ("monat", "anzahl", "budget", "gewichteter_umsatz")) for z in i["forecast"]["naechste_monate"]],
        "pipeline": [{"phase": p["phase"]["code"], **_nur(p, ("anzahl", "budget", "gewichteter_umsatz", "anzahl_ueberfaellig"))}
                     for p in i["pipeline"]["phasen"]],
        "ampel": [{"kuerzel": z["benutzer"]["kuerzel"], **_nur(z, ("anzahl_offen", "anzahl_ueberfaellig", "rot"))} for z in i["pipeline"]["ampel"]],
        "lead_quellen": [{"quelle": z["quelle"]["bezeichnung"], **_nur(z, _LEADS)} for z in i["lead_quellen"] if z["art"] == "eintrag"],
        "verlust": [{"grund": z["grund"]["bezeichnung"], **_nur(z, ("anzahl", "anteil_pct"))} for z in i["verlust"]["je_grund"]
                    if z["art"] == "eintrag"],
    }
    um = i["umsatz_marge"]
    margen = {
        "teil": "margen", "monat": i["monat"], "mindestmarge_pct": mindestmarge_pct,
        "gesamt_monat": _nur(um["gesamt_monat"], ad.EK_SCHLUESSEL), "gesamt_gj": _nur(um["gesamt_gj"], ad.EK_SCHLUESSEL),
        "je_verkaeufer": [{"kuerzel": z["verkaeufer"]["kuerzel"], **_nur(z, ad.EK_SCHLUESSEL)} for z in um["je_verkaeufer"]
                          if z["art"] == "eintrag"],
    }
    return allgemein, margen


def ki_hinweise(s: Session, inhalt: dict, heute: date) -> tuple[list[dict], str, str | None]:
    """([{text, ek}], ki_status, Name des (versuchten) Adapters). Fehler der KI verhindern den Bericht nie."""
    if (einstellungen().ki_adapter or "test").strip().lower() == "aus":
        return [], "aus", None
    grenze = bd.einstellung(s, "mindestmarge_pct")
    allgemein, margen = ki_kennzahlen(inhalt, float(grenze) if isinstance(grenze, (int, float)) and not isinstance(grenze, bool) else None)
    name = None   # bleibt None, wenn schon die Auswahl des Adapters scheitert
    try:
        adapter, aus = ki_adapter(), []
        name = adapter.name
        for kennzahlen, ek in ((allgemein, False), (margen, True)):
            texte = [str(t).strip()[:MAX_HINWEIS_ZEICHEN] for t in adapter.bericht_hinweise(kennzahlen, KiKontext(heute=heute))]
            aus += [{"text": t, "ek": ek} for t in texte[:MAX_HINWEISE] if t]
        return aus, "ok", name
    except Exception:  # noqa: BLE001 – jeder KI-Fehler: Bericht ohne Hinweise
        log.exception("Monatsbericht %s: KI-Hinweise nicht verfügbar", inhalt["monat"])
        return [], "fehler", name


# ---------------------------------------------------------------- Erstellen


def _heute(s: Session) -> date:
    return s.execute(text("SELECT current_date")).scalar_one()


def _suchen(s: Session, monat: date, sperren: bool = False) -> Bericht | None:
    q = select(Bericht).where(Bericht.art == "monatsbericht", Bericht.zeitraum_von == monat)
    if sperren:
        q = q.with_for_update().execution_options(populate_existing=True)
    return s.scalars(q).first()


def _fuellen(s: Session, b: Bericht, monat: date, benutzer_id: int | None) -> None:
    inhalt = ohne_namen(inhalt_berechnen(s, monat))
    hinweise, status, adapter = ki_hinweise(s, inhalt, _heute(s))
    b.inhalt = {**inhalt, "ki_adapter": adapter}   # erst fertig zuweisen: spätere Änderungen am Objekt speichert JSONB nicht
    b.ki_hinweise, b.ki_status = hinweise, status
    b.erstellt_am, b.erstellt_von, b.empfaenger, b.versendet_am = datetime.now(UTC), benutzer_id, [], None


def erstellen(s: Session, monat: date, benutzer_id: int | None = None) -> Bericht | None:
    """Neuer Bericht (commit); None, wenn es ihn schon gibt, auch bei gleichzeitigem Lauf (UNIQUE art, zeitraum_von)."""
    if _suchen(s, monat) is not None:
        return None
    b = Bericht(art="monatsbericht", zeitraum_von=monat, zeitraum_bis=ad.monatsende(monat.year, monat.month))
    _fuellen(s, b, monat, benutzer_id)
    s.add(b)
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        if _suchen(s, monat) is None:
            raise
        return None
    return b


def von_hand(s: Session, benutzer_id: int, monat: str | None, neu_berechnen: bool) -> tuple[Bericht, bool]:
    """POST /berichte/monatsbericht: (Bericht, neu angelegt)."""
    laufend = _heute(s).replace(day=1)
    von = vormonat(laufend) if monat is None else date(int(monat[:4]), int(monat[5:]), 1)
    if von >= laufend:
        raise ApiFehler(422, "monat_nicht_abgeschlossen", "Den Bericht gibt es erst, wenn der Monat vorbei ist.", {"monat": ad.monat_text(von)})
    b = erstellen(s, von, benutzer_id)
    if b is not None:
        return b, True
    if not neu_berechnen:
        raise ApiFehler(409, "bericht_vorhanden", "Für diesen Monat gibt es schon einen Bericht.",
                        {"monat": ad.monat_text(von), "bericht_id": _suchen(s, von).id})
    b = _suchen(s, von, sperren=True)
    if b.versendet_am is not None or any(e["status"] == "versendet" for e in b.empfaenger):
        raise ApiFehler(409, "bericht_versendet", "Der Bericht wurde schon versendet und bleibt unverändert.", {"bericht_id": b.id})
    _fuellen(s, b, von, benutzer_id)
    s.commit()
    return b, False


# ---------------------------------------------------------------- Mail


def _euro(wert) -> str:
    return "–" if wert is None else f"{wert:,.2f} €".replace(",", "#").replace(".", ",").replace("#", ".")


def _pct(wert) -> str:
    return "–" if wert is None else f"{wert:.2f} %".replace(".", ",")


def _anzahl(n: int, einzahl: str, mehrzahl: str) -> str:
    return f"{n} {einzahl if n == 1 else mehrzahl}"


def mail_teile(s: Session, bericht: Bericht, darf_ek: bool) -> list[tuple[str, list[str]]]:
    """Überschrift und Zeilen, für den Empfänger gefiltert und mit heutigen Namen; Grundlage für Text und HTML."""
    i = inhalt_ausgeben(s, bericht, darf_ek)
    m, g, um = i["ist_soll"]["monat"], i["ist_soll"]["gj_kumuliert"], i["umsatz_marge"]
    teile = [
        (monatsname(i["monat"]), [f"Ist {_euro(m['ist'])}, Soll {_euro(m['soll'])}, Erreichung {_pct(m['erreichung_pct'])}",
                                  f"Vorjahresmonat {_euro(m['vorjahr_ist'])}"]),
        (f"Geschäftsjahr {i['gj']}/{i['gj'] + 1} bis Monatsende", [
            f"Ist {_euro(g['ist'])}, Soll bis Stichtag {_euro(g['soll_bis_stichtag'])}, Erreichung {_pct(g['erreichung_pct'])}",
            f"Vorjahr {_euro(g['vorjahr_ist'])}, Veränderung {_pct(g['veraenderung_pct'])}"]),
    ]
    if darf_ek:
        teile.append(("Marge der Bestellungen", [
            f"Monat {_euro(um['gesamt_monat']['marge_bestellung_eur'])} ({_pct(um['gesamt_monat']['marge_bestellung_pct'])})",
            f"Geschäftsjahr {_euro(um['gesamt_gj']['marge_bestellung_eur'])} ({_pct(um['gesamt_gj']['marge_bestellung_pct'])})"]))
    teile.append(("Forecast der nächsten drei Monate (gewichtet)",
                  [f"{monatsname(z['monat'])}: {_euro(z['gewichteter_umsatz'])} aus {_anzahl(z['anzahl'], 'Projekt', 'Projekten')}"
                   for z in i["forecast"]["naechste_monate"]]))
    rot = [f"{z['benutzer']['kuerzel']}: {_anzahl(z['anzahl_ueberfaellig'], 'überfällige Wiedervorlage', 'überfällige Wiedervorlagen')}"
           for z in i["pipeline"]["ampel"] if z["rot"]]
    teile.append(("Rote Ampeln", rot or ["keine"]))
    teile.append(("Top 5 Kunden im Geschäftsjahr", [f"{z['kunde']['name']}: {_euro(z['ist'])}" for z in um["top_kunden"][:5]] or ["keine"]))
    hinweise = hinweise_fuer(bericht, darf_ek)
    if bericht.ki_status == "fehler":
        hinweise = ["KI-Hinweise nicht verfügbar"]
    if bericht.ki_status != "aus":
        titel = "Auffälligkeiten (KI-Hinweise, Testmodus)" if ki_adapter_von(bericht) == "test" else "Auffälligkeiten (KI-Hinweise)"
        teile.append((titel, hinweise or ["keine"]))
    return teile


def mail_erzeugen(s: Session, bericht: Bericht, an: Benutzer, darf_ek: bool) -> Nachricht:
    monat = bericht.inhalt["monat"]
    betreff = f"EcoCan CRM – Monatsbericht {monatsname(monat)}"
    link = f"{einstellungen().oeffentliche_url.rstrip('/')}/berichte/{bericht.id}"
    basis = "Auftragseingang" if bericht.inhalt["ist_basis"] == "auftragseingang" else "Umsatz laut Rechnungen"
    teile = mail_teile(s, bericht, darf_ek)
    zeilen = [betreff, f"Ist-Basis: {basis}", ""]
    html = [f"<h1>{escape(betreff)}</h1><p>Ist-Basis: {escape(basis)}</p>"]
    for titel, punkte in teile:
        zeilen += [titel, *(f"- {p}" for p in punkte), ""]
        html.append(f"<h2>{escape(titel)}</h2><ul>" + "".join(f"<li>{escape(p)}</li>" for p in punkte) + "</ul>")
    zeilen.append(f"Zum Bericht: {link}")
    html.append(f'<p><a href="{escape(link, quote=True)}">Zum Bericht</a>: {escape(link)}</p>')
    domain = absender().rsplit("@", 1)[-1] or "ecocan.example"
    return Nachricht(an=an.email or "", an_name=an.name, betreff=betreff, text="\n".join(zeilen), html="".join(html),
                     message_id=f"<monatsbericht-{monat}-{bericht.id}-{an.id}@{domain}>")


# ---------------------------------------------------------------- Versand


def _empfaenger_ids(s: Session) -> list[int]:
    return list(s.scalars(text(
        "SELECT b.id FROM benutzer b JOIN v_benutzer_recht r ON r.benutzer_id = b.id AND r.recht_code = :r WHERE b.aktiv ORDER BY b.kuerzel"
    ), {"r": RECHT_BERICHT}))


def _einer(s: Session, bericht_id: int, benutzer_id: int, adapter, adapter_fehler: str | None) -> str | None:
    """Ein Empfänger in eigener Transaktion. Die Zeilensperre verhindert doppelte Post bei gleichzeitigen Läufen."""
    b = s.scalars(select(Bericht).where(Bericht.id == bericht_id).with_for_update().execution_options(populate_existing=True)).one()
    if any(e["benutzer_id"] == benutzer_id and e["status"] == "versendet" for e in b.empfaenger):
        s.rollback()
        return None
    person = s.get(Benutzer, benutzer_id)
    rechte = set(wirksame_rechte(s, benutzer_id))
    fehlt = fehlendes_recht(rechte)
    jetzt = datetime.now(UTC)
    if fehlt is not None:
        status, grund = "ausgelassen", f"recht_fehlt:{fehlt}"
    elif not (person.email or "").strip():
        status, grund = "ausgelassen", "keine_email"
    elif adapter is None:
        status, grund = "fehler", adapter_fehler
    else:
        try:
            adapter.senden(mail_erzeugen(s, b, person, RECHT_PREISE_EK_SEHEN in rechte))
            status, grund = "versendet", None
        except Exception as f:  # noqa: BLE001 – ein Empfänger darf die anderen nicht aufhalten
            log.exception("Monatsbericht %s an Benutzer %s fehlgeschlagen", bericht_id, benutzer_id)
            status, grund = "fehler", (str(f) or type(f).__name__)[:MAX_FEHLERTEXT]
    eintrag = {"benutzer_id": benutzer_id, "status": status, "grund": grund, "zeitpunkt": jetzt.isoformat()}
    b.empfaenger = [e for e in b.empfaenger if e["benutzer_id"] != benutzer_id] + [eintrag]   # neue Liste, sonst speichert JSONB nicht
    if status == "versendet" and b.versendet_am is None:
        b.versendet_am = jetzt
    s.commit()
    return status


def versenden(s: Session, bericht_id: int) -> dict[str, int]:
    """An alle aktiven Personen mit bericht.empfangen, die noch nicht `versendet` sind. Rückgabe: Zähler je Status."""
    zaehler = {"versendet": 0, "ausgelassen": 0, "fehler": 0}
    ids = _empfaenger_ids(s)
    s.rollback()   # Lesetransaktion beenden; je Empfänger beginnt eine neue
    adapter, adapter_fehler = None, None
    try:
        adapter = mail_adapter()
    except AdapterNichtKonfiguriert as f:
        log.error("Monatsbericht: %s", f.meldung)
        adapter_fehler = f.meldung
    for benutzer_id in ids:
        status = _einer(s, bericht_id, benutzer_id, adapter, adapter_fehler)
        if status is not None:
            zaehler[status] += 1
    return zaehler


def _schon_vorher_in_betrieb(s: Session, erster: date) -> bool:
    """Gab es das CRM vor dem Monatsersten? Sonst ginge nach einer Neuinstallation ein leerer Bericht hinaus (15.13)."""
    return bool(s.execute(text("SELECT min(erstellt_am)::date < :e FROM benutzer"), {"e": erster}).scalar_one())


def monatslauf(s: Session, stichtag: date | None = None) -> dict:
    """Job vom 1. bis 7. (15.13): Fehlt der Bericht des Vormonats, erstellen und genau einmal versenden. Gibt es ihn schon, gleich von wem und
    mit welchem Versandstand, geschieht nichts. Ab dem 8. nur von Hand, weil Forecast und Ampel dann nicht mehr zum Monat passen."""
    heute = stichtag or _heute(s)
    monat = vormonat(heute)
    faellig = heute.day == 1 or (heute.day <= 7 and _schon_vorher_in_betrieb(s, heute.replace(day=1)))
    neu = erstellen(s, monat) if faellig else None
    b = neu or _suchen(s, monat)
    ergebnis = {"monat": ad.monat_text(monat), "bericht_id": b.id if b else None, "erstellt": neu is not None, "ki_status": b.ki_status if b else None}
    return {**ergebnis, **(versenden(s, b.id) if neu is not None else {"versendet": 0, "ausgelassen": 0, "fehler": 0})}
