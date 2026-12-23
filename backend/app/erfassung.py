"""Erfassung per Sprache und zweistufiges Schreiben über Entwürfe [K-21] [T-08] [K-04].

Ablauf (docs/architektur.md, Entscheidungen 12/13, Abschnitt 4.2):
1. Text (Diktat, Transkript oder MCP-Werkzeug) -> Datenschutz-Filter (Art. 9 DSGVO) -> KI-Adapter
   -> Zuordnung zu Firmen und Personen mit den Rechten des Nutzers (R-02) -> `erfassung_entwurf`
   mit Zusammenfassung zum Vorlesen. Es wird **nichts** außer dem Entwurf gespeichert.
2. Nur der Ersteller kann den Entwurf innerhalb von 30 Minuten bestätigen. Erst dann wird
   ausgeführt, mit seinen aktuellen Rechten und in einer Transaktion:
   * Notiz -> verlaufseintrag (quelle sprachnotiz bzw. mcp)
   * nächster Kontakt -> firma.naechster_kontakt
   * neuer / geänderter Ansprechpartner -> nur freigabe (person_anlage / person_aenderung, Recht person.freigeben)
   * Tipp -> lead (Quelle kundentipp, tippgeber_firma_id / tippgeber_person_id)

Im JSON `aktionen` stehen die ausführbaren Schritte sowie Meta-Einträge `{"typ": "entfernt", …}`
(nur Kategorie sensibler Angaben, nie der Text) und `{"typ": "hinweis", "text": …}`.
"""

from datetime import UTC, date, datetime, timedelta

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import datenschutz
from app.auswahl import wert_id
from app.fehler import ApiFehler
from app.firmen_dienst import aehnliche_firmen, name_normalisieren
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.ki import Auswertung, KiKontext, PersonAngabe, ki_adapter
from app.modelle import Beschaeftigung, ErfassungEntwurf, Firma, Freigabe, Lead, Person, Verlaufseintrag
from app.rechte import Angemeldet
from app.schemas_erfassung import Aktion, EntwurfAusgabe, EntferntHinweis
from app.schemas_personen import FirmaKurz
from app.sichtbarkeit import firma_holen, firma_sichtbar, person_holen, person_sichtbar, sieht_alle

ENTWURF_MINUTEN = 30
RECHT_BEARBEITEN = "firma.bearbeiten"
RECHT_VORSCHLAGEN = "firma.vorschlagen"  # Kennungen laut schema.sql: K-04, K-21
RECHT_PERSON_FREIGEBEN = "person.freigeben"
RECHT_JE_AKTION = {
    "notiz": RECHT_BEARBEITEN,
    "naechster_kontakt": RECHT_BEARBEITEN,
    "person_vorschlag": RECHT_VORSCHLAGEN,
    "person_aenderung_vorschlag": RECHT_VORSCHLAGEN,
    "lead": RECHT_VORSCHLAGEN,
}
META_TYPEN = ("entfernt", "hinweis")
_AKTIONEN = TypeAdapter(list[Aktion])


# ---------------------------------------------------------------- Hilfen


def _jetzt(sitzung: Session) -> datetime:
    return sitzung.scalar(select(func.now()))


def heute(sitzung: Session) -> date:
    """Kalendertag laut Datenbank (Sitzungs-Zeitzone Europe/Vienna)."""
    return sitzung.scalar(select(func.current_date()))


def kanal_fuer(angemeldet: Angemeldet) -> str:
    return "mcp" if angemeldet.kanal == "mcp" else "app_sprachnotiz"


def _adapterfehler(e: AdapterNichtKonfiguriert) -> ApiFehler:
    return ApiFehler(503, f"{e.dienst}_nicht_konfiguriert", e.meldung, {"adapter": e.adapter})


def _personen_norm(sitzung: Session, vorname: str | None, nachname: str) -> str:
    return sitzung.scalar(select(func.personenname_normalisieren(vorname or "", nachname))) or ""


def ausfuehrbar(aktionen: list[dict]) -> list[dict]:
    return [a for a in aktionen or [] if a.get("typ") not in META_TYPEN]


def _meta(aktionen: list[dict], typ: str) -> list[dict]:
    return [a for a in aktionen or [] if a.get("typ") == typ]


def _mit_meta(aktionen: list[dict], entfernt: list[dict], hinweise: list[str]) -> list[dict]:
    return (
        list(aktionen)
        + [{"typ": "entfernt", **e} for e in entfernt]
        + [{"typ": "hinweis", "text": h} for h in dict.fromkeys(hinweise)]
    )


def _entfernt_aus(aktionen: list[dict]) -> list[dict]:
    return [{k: v for k, v in a.items() if k != "typ"} for a in _meta(aktionen, "entfernt")]


# ---------------------------------------------------------------- Datenschutz für Aktionen [K-21]

_TEXTFELDER = {
    "notiz": ("text", "betreff"),
    "person_vorschlag": ("funktion", "abteilung", "notiz"),
    "lead": ("firmenname", "kontaktname", "nachricht"),
}


def aktionen_bereinigen(aktionen: list[dict]) -> tuple[list[dict], list[dict]]:
    """Sensible Angaben aus allen Textfeldern entfernen; leere Notizen fallen weg."""
    entfernt: list[dict] = []
    aus = []
    for a in aktionen:
        a = dict(a)
        felder = list(_TEXTFELDER.get(a["typ"], ()))
        for feld in felder:
            if a.get(feld):
                b = datenschutz.bereinigen(a[feld])
                entfernt = datenschutz.entfernt_zusammenfuehren(entfernt, b.entfernt)
                a[feld] = b.text or None
        if a["typ"] == "person_aenderung_vorschlag":
            aend = dict(a.get("aenderungen") or {})
            for feld in ("funktion", "notiz"):
                if aend.get(feld):
                    b = datenschutz.bereinigen(aend[feld])
                    entfernt = datenschutz.entfernt_zusammenfuehren(entfernt, b.entfernt)
                    aend[feld] = b.text or None
            a["aenderungen"] = aend
        if a["typ"] == "notiz" and not a.get("text"):
            continue
        aus.append(a)
    return aus, entfernt


def aktionen_pruefen(roh: list[dict]) -> list[dict]:
    """Aktionen gegen die Schemas prüfen und als JSON-taugliche dicts liefern (422 bei Fehlern)."""
    try:
        return [m.model_dump(mode="json", exclude_none=True) for m in _AKTIONEN.validate_python(roh)]
    except ValidationError as e:
        raise ApiFehler(
            422, "aktion_ungueltig", "Eine Aktion des Entwurfs ist unvollständig oder ungültig.",
            {"fehler": e.errors(include_url=False, include_context=False)},
        ) from e


# ---------------------------------------------------------------- Zuordnung (R-02)


def firma_erkennen(
    sitzung: Session, angemeldet: Angemeldet, name: str | None, text: str
) -> tuple[Firma | None, list[str]]:
    """Besuchte Firma: zuerst über den genannten Namen (Ähnlichkeit, K-03), sonst über einen
    Firmennamen, der wörtlich im Text vorkommt. Nur für die Person sichtbare Firmen (R-02)."""
    if name:
        _, treffer = aehnliche_firmen(sitzung, angemeldet, name)
        sichtbar = [t for t in treffer if t["sichtbar"]]
        if sichtbar:
            beste = sichtbar[0]
            gleich_gut = [t for t in sichtbar[1:] if t["aehnlichkeit"] >= beste["aehnlichkeit"] - 0.05]
            if gleich_gut and beste["aehnlichkeit"] < 0.99:
                namen = ", ".join(f"{t['name']} (Nr. {t['id']})" for t in [beste, *gleich_gut])
                return None, [f"Firma „{name}“ ist nicht eindeutig: {namen}. Bitte die Firma auswählen."]
            return sitzung.get(Firma, beste["id"]), []
        return None, [f"Firma „{name}“ wurde im CRM nicht gefunden. Bitte die Firma auswählen."]
    norm = name_normalisieren(sitzung, text)
    if norm:
        kandidaten = sitzung.scalars(
            select(Firma)
            .where(
                firma_sichtbar(angemeldet),
                func.length(Firma.name_normalisiert) >= 4,
                func.strpos(f" {norm} ", func.concat(" ", Firma.name_normalisiert, " ")) > 0,
            )
            .order_by(func.length(Firma.name_normalisiert).desc(), Firma.id)
            .limit(1)
        ).first()
        if kandidaten:
            return kandidaten, []
    return None, ["Es wurde keine Firma erkannt. Bitte die Firma auswählen."]


def _getippte_firma(sitzung: Session, angemeldet: Angemeldet, name: str | None) -> int | None:
    """Getippte Firma nur bei gleichem normalisiertem Namen übernehmen (sonst bleibt es ein Rohname)."""
    if not name:
        return None
    norm = name_normalisieren(sitzung, name)
    if not norm:
        return None
    return sitzung.scalar(
        select(Firma.id).where(Firma.name_normalisiert == norm, firma_sichtbar(angemeldet)).order_by(Firma.id).limit(1)
    )


def ansprechpartner_finden(sitzung: Session, firma_id: int, vorname: str | None, nachname: str) -> tuple[Person, Beschaeftigung] | None:
    """Aktuellen Ansprechpartner der Firma mit diesem Namen finden (Nachname, ggf. Vorname)."""
    nach = _personen_norm(sitzung, None, nachname)
    zeilen = sitzung.execute(
        select(Person, Beschaeftigung)
        .join(Beschaeftigung, Beschaeftigung.person_id == Person.id)
        .where(
            Beschaeftigung.firma_id == firma_id,
            Beschaeftigung.bis.is_(None),
            func.personenname_normalisieren("", Person.nachname) == nach,
        )
        .order_by(Person.id)
    ).all()
    if vorname:
        vor = _personen_norm(sitzung, None, vorname)
        passend = [z for z in zeilen if not z[0].vorname or _personen_norm(sitzung, None, z[0].vorname) == vor]
        zeilen = passend
    return (zeilen[0][0], zeilen[0][1]) if len(zeilen) == 1 else None


def _person_aktion(sitzung: Session, firma: Firma, p: PersonAngabe, heute_: date) -> tuple[dict | None, list[str]]:
    name = " ".join(x for x in (p.anrede, p.titel, p.vorname, p.nachname) if x)
    gefunden = ansprechpartner_finden(sitzung, firma.id, p.vorname, p.nachname)
    if gefunden:
        person, besch = gefunden
        aend: dict = {}
        if p.funktion and (besch.funktion or "").strip().lower() != p.funktion.strip().lower():
            aend["funktion"] = p.funktion
        if p.telefon and p.telefon != besch.telefon:
            aend["telefon"] = p.telefon
        if p.email and (besch.email or "").lower() != p.email.lower():
            aend["email"] = p.email
        if p.hinweis:
            aend["notiz"] = p.hinweis
        if p.ausgeschieden:
            aend["bis"] = heute_.isoformat()
        if not aend:
            return None, [f"{name}: keine Änderung erkannt."]
        return {
            "typ": "person_aenderung_vorschlag",
            "firma_id": firma.id,
            "person_id": person.id,
            "beschaeftigung_id": besch.id,
            "aenderungen": aend,
        }, []
    if p.ausgeschieden:
        return None, [f"{name} ist bei {firma.name} nicht als aktueller Ansprechpartner eingetragen."]
    aktion = {"typ": "person_vorschlag", "firma_id": firma.id, "nachname": p.nachname}
    for feld in ("anrede", "titel", "vorname", "funktion", "telefon", "email"):
        if getattr(p, feld):
            aktion[feld] = getattr(p, feld)
    if p.hinweis:
        aktion["notiz"] = p.hinweis
    return aktion, []


def aktionen_aus_auswertung(
    sitzung: Session, angemeldet: Angemeldet, a: Auswertung, firma: Firma | None, kanal: str
) -> tuple[list[dict], list[str]]:
    aktionen: list[dict] = []
    hinweise: list[str] = []
    fid = firma.id if firma else None
    if a.notiz:
        art = "besuch" if a.besuch else ("sprachnotiz" if kanal == "app_sprachnotiz" else "notiz")
        aktionen.append({"typ": "notiz", "firma_id": fid, "art": art, "betreff": "Besuch" if a.besuch else "Sprachnotiz", "text": a.notiz})
    for p in a.personen:
        if firma is None:
            hinweise.append(f"Ansprechpartner {p.nachname}: erst nach Auswahl der Firma zuordenbar.")
            continue
        aktion, h = _person_aktion(sitzung, firma, p, heute(sitzung))
        hinweise += h
        if aktion:
            aktionen.append(aktion)
    for t in a.tipps:
        aktion = {"typ": "lead", "quelle": "kundentipp", "nachricht": t.beschreibung}
        if t.firmenname:
            aktion["firmenname"] = t.firmenname
            if (getippt := _getippte_firma(sitzung, angemeldet, t.firmenname)) and getippt != fid:
                aktion["firma_id"] = getippt
        if fid:
            aktion["tippgeber_firma_id"] = fid
            if t.tippgeber_name and (gefunden := ansprechpartner_finden(sitzung, fid, None, t.tippgeber_name)):
                aktion["tippgeber_person_id"] = gefunden[0].id
        aktionen.append(aktion)
    if a.naechster_kontakt:
        aktionen.append({"typ": "naechster_kontakt", "firma_id": fid, "datum": a.naechster_kontakt.isoformat()})
    return aktionen, hinweise + list(a.hinweise if firma is None else [])


def _auswerten(sitzung: Session, angemeldet: Angemeldet, text: str, firma_vorgabe: Firma | None, kanal: str):
    """Text bereinigen, auswerten, zuordnen. Liefert (bereinigter Text, Firma, Aktionen, entfernt, Hinweise)."""
    bereinigt = datenschutz.bereinigen(text)
    try:
        a = ki_adapter().sprachnotiz_auswerten(bereinigt.text, KiKontext(heute=heute(sitzung)))
    except AdapterNichtKonfiguriert as e:
        raise _adapterfehler(e) from e
    firma, hinweise = (firma_vorgabe, []) if firma_vorgabe else firma_erkennen(sitzung, angemeldet, a.firmenname, bereinigt.text)
    aktionen, h2 = aktionen_aus_auswertung(sitzung, angemeldet, a, firma, kanal)
    aktionen, entfernt2 = aktionen_bereinigen(aktionen_pruefen(aktionen))
    entfernt = datenschutz.entfernt_zusammenfuehren(bereinigt.entfernt, entfernt2)
    return bereinigt.text, firma, aktionen, entfernt, hinweise + h2


# ---------------------------------------------------------------- Verweise prüfen (R-02)


def verweise_pruefen(sitzung: Session, angemeldet: Angemeldet, aktionen: list[dict], firma_id: int | None) -> list[dict]:
    """Fehlende firma_id ergänzen, Verweise mit R-02 prüfen (404), Beschäftigung für Änderungen ermitteln."""
    aus = []
    for a in aktionen:
        a = dict(a)
        if a["typ"] != "lead" and a.get("firma_id") is None and firma_id is not None:
            a["firma_id"] = firma_id
        if a["typ"] == "lead" and a.get("quelle", "kundentipp") == "kundentipp" and a.get("tippgeber_firma_id") is None and firma_id:
            a["tippgeber_firma_id"] = firma_id
        for feld in ("firma_id", "tippgeber_firma_id"):
            if a.get(feld) is not None:
                firma_holen(sitzung, angemeldet, a[feld])
        for feld in ("person_id", "tippgeber_person_id"):
            if a.get(feld) is not None:
                person_holen(sitzung, angemeldet, a[feld])
        if a["typ"] == "notiz":
            wert_id(sitzung, "verlaufsart", a.get("art", "notiz"), "art")
        if a["typ"] == "lead":
            wert_id(sitzung, "lead_quelle", a.get("quelle", "kundentipp"), "quelle")
        if a["typ"] == "person_aenderung_vorschlag" and a.get("firma_id") is not None:
            a["beschaeftigung_id"] = _beschaeftigung_fuer(sitzung, a).id
        aus.append(a)
    return aus


def _beschaeftigung_fuer(sitzung: Session, a: dict) -> Beschaeftigung:
    q = select(Beschaeftigung).where(
        Beschaeftigung.person_id == a["person_id"], Beschaeftigung.firma_id == a["firma_id"], Beschaeftigung.bis.is_(None)
    )
    if a.get("beschaeftigung_id"):
        q = q.where(Beschaeftigung.id == a["beschaeftigung_id"])
    b = sitzung.scalars(q).first()
    if b is None:
        raise ApiFehler(
            422,
            "keine_aktuelle_beschaeftigung",
            "Die Person ist bei dieser Firma nicht (mehr) als Ansprechpartner eingetragen.",
            {"person_id": a["person_id"], "firma_id": a["firma_id"]},
        )
    return b


# ---------------------------------------------------------------- Zusammenfassung zum Vorlesen [K-21]


def _datum_text(d: str | date) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    monate = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
    return f"{d.day}. {monate[d.month - 1]} {d.year}"


def _firmenname(sitzung: Session, firma_id: int | None) -> str | None:
    if firma_id is None:
        return None
    f = sitzung.get(Firma, firma_id)
    return f.name if f else None


def _personname(sitzung: Session, person_id: int | None) -> str | None:
    if person_id is None:
        return None
    p = sitzung.get(Person, person_id)
    return " ".join(x for x in (p.anrede, p.titel, p.vorname, p.nachname) if x) if p else None


def beschreibung(sitzung: Session, a: dict) -> str:
    firma = _firmenname(sitzung, a.get("firma_id")) or "(Firma fehlt)"
    if a["typ"] == "notiz":
        return f"Notiz im Verlauf von {firma}: „{a['text']}“"
    if a["typ"] == "naechster_kontakt":
        return f"Nächster Kontakt bei {firma}: {_datum_text(a['datum'])}"
    if a["typ"] == "person_vorschlag":
        name = " ".join(x for x in (a.get("anrede"), a.get("titel"), a.get("vorname"), a["nachname"]) if x)
        zusatz = ", ".join(x for x in (a.get("funktion"), a.get("notiz")) if x)
        return f"Neuer Ansprechpartner bei {firma} (zur Freigabe): {name}" + (f", {zusatz}" if zusatz else "")
    if a["typ"] == "person_aenderung_vorschlag":
        aend = a.get("aenderungen") or {}
        teile = []
        if aend.get("funktion"):
            teile.append(f"Funktion {aend['funktion']}")
        for feld, wort in (("abteilung", "Abteilung"), ("telefon", "Durchwahl"), ("email", "E-Mail")):
            if aend.get(feld):
                teile.append(f"{wort} {aend[feld]}")
        if aend.get("notiz"):
            teile.append(aend["notiz"])
        if aend.get("bis"):
            teile.append(f"nicht mehr bei der Firma ab {_datum_text(aend['bis'])}")
        return f"Geänderter Ansprechpartner bei {firma} (zur Freigabe): {_personname(sitzung, a['person_id'])} – " + "; ".join(teile)
    if a["typ"] == "lead":
        ziel = _firmenname(sitzung, a.get("firma_id")) or a.get("firmenname") or "unbekannte Firma"
        geber = _firmenname(sitzung, a.get("tippgeber_firma_id"))
        person = _personname(sitzung, a.get("tippgeber_person_id"))
        von = ", ".join(x for x in (person, geber) if x)
        quelle = "Kundentipp" if a.get("quelle", "kundentipp") == "kundentipp" else f"Quelle {a.get('quelle')}"
        text = f" – {a['nachricht']}" if a.get("nachricht") else ""
        return f"Neuer Lead ({quelle}{' von ' + von if von else ''}): {ziel}{text}"
    return a["typ"]


def zusammenfassung_bauen(sitzung: Session, firma_id: int | None, aktionen: list[dict]) -> str:
    schritte = ausfuehrbar(aktionen)
    zeilen = [f"Firma: {_firmenname(sitzung, firma_id) or 'nicht erkannt'}."]
    if schritte:
        zeilen.append("Ich speichere nach Ihrer Bestätigung:")
        zeilen += [f"{i}. {beschreibung(sitzung, a)}." for i, a in enumerate(schritte, 1)]
    else:
        zeilen.append("Es gibt nichts zu speichern.")
    for e in _entfernt_aus(aktionen):
        zeilen.append(f"Nicht übernommen (Datenschutz): {e['hinweis']}.")
    for h in _meta(aktionen, "hinweis"):
        zeilen.append(f"Hinweis: {h['text']}")
    zeilen.append("Soll ich das so speichern?" if schritte else "Bitte korrigieren oder verwerfen.")
    return "\n".join(zeilen)


# ---------------------------------------------------------------- Entwurf anlegen, lesen, ändern


def _speichern(sitzung: Session, e: ErfassungEntwurf, firma_id: int | None, aktionen: list[dict], entfernt: list[dict], hinweise: list[str]):
    e.erkannt_firma_id = firma_id
    e.aktionen = _mit_meta(aktionen, entfernt, hinweise)
    e.zusammenfassung = zusammenfassung_bauen(sitzung, firma_id, e.aktionen)


def entwurf_aus_text(
    sitzung: Session, angemeldet: Angemeldet, text: str, werkzeug: str | None, firma_id: int | None
) -> ErfassungEntwurf:
    vorgabe = firma_holen(sitzung, angemeldet, firma_id) if firma_id is not None else None
    kanal = kanal_fuer(angemeldet)
    bereinigt, firma, aktionen, entfernt, hinweise = _auswerten(sitzung, angemeldet, text, vorgabe, kanal)
    e = ErfassungEntwurf(benutzer_id=angemeldet.benutzer.id, kanal=kanal, werkzeug=werkzeug, eingabe_text=bereinigt or None, zusammenfassung="")
    _speichern(sitzung, e, firma.id if firma else None, aktionen, entfernt, hinweise)
    sitzung.add(e)
    sitzung.flush()
    return e


def entwurf_aus_aktionen(
    sitzung: Session, angemeldet: Angemeldet, roh: list[dict], werkzeug: str | None, firma_id: int | None
) -> ErfassungEntwurf:
    aktionen, entfernt = aktionen_bereinigen(aktionen_pruefen(roh))
    aktionen = verweise_pruefen(sitzung, angemeldet, aktionen, firma_id)
    hinweise = [] if aktionen else ["Alle Angaben wurden aus Datenschutzgründen entfernt."]
    erkannt = firma_id if firma_id is not None else next((a["firma_id"] for a in aktionen if a.get("firma_id")), None)
    e = ErfassungEntwurf(benutzer_id=angemeldet.benutzer.id, kanal=kanal_fuer(angemeldet), werkzeug=werkzeug, zusammenfassung="")
    _speichern(sitzung, e, erkannt, aktionen, entfernt, hinweise)
    sitzung.add(e)
    sitzung.flush()
    return e


def entwurf_holen(sitzung: Session, angemeldet: Angemeldet, entwurf_id: int, sperren: bool = False) -> ErfassungEntwurf:
    """Nur der Ersteller sieht seinen Entwurf; für alle anderen 404 [T-08]."""
    q = select(ErfassungEntwurf).where(ErfassungEntwurf.id == entwurf_id, ErfassungEntwurf.benutzer_id == angemeldet.benutzer.id)
    if sperren:
        q = q.with_for_update()
    e = sitzung.scalars(q).first()
    if e is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Entwurf wurde nicht gefunden.", {"entwurf_id": entwurf_id})
    return e


def ablauf_pruefen(sitzung: Session, e: ErfassungEntwurf) -> bool:
    """Abgelaufene Entwürfe auf `abgelaufen` setzen (wird sofort gespeichert). True = abgelaufen."""
    if e.status == "entwurf" and e.ablauf_am <= _jetzt(sitzung):
        e.status = "abgelaufen"
        sitzung.commit()
    return e.status == "abgelaufen"


def offen_pruefen(sitzung: Session, e: ErfassungEntwurf) -> None:
    if ablauf_pruefen(sitzung, e):
        raise ApiFehler(
            409, "entwurf_abgelaufen", f"Der Entwurf ist nach {ENTWURF_MINUTEN} Minuten abgelaufen. Bitte neu erfassen.",
            {"ablauf_am": e.ablauf_am.isoformat()},
        )
    if e.status != "entwurf":
        raise ApiFehler(409, "entwurf_nicht_offen", "Der Entwurf ist nicht mehr offen.", {"status": e.status})


def entwurf_korrigieren(
    sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf, daten: dict
) -> ErfassungEntwurf:
    offen_pruefen(sitzung, e)
    firma_id = daten.get("firma_id", e.erkannt_firma_id)
    if "firma_id" in daten and firma_id is not None:
        firma_holen(sitzung, angemeldet, firma_id)
    text = daten.get("text")
    if text is None and daten.get("aktionen") is None and "firma_id" in daten and e.eingabe_text:
        text = e.eingabe_text  # neue Firma: Text mit dieser Firma neu zuordnen (Ansprechpartner, Tippgeber)
    if text is not None:
        vorgabe = sitzung.get(Firma, firma_id) if firma_id is not None else None
        bereinigt, firma, aktionen, entfernt, hinweise = _auswerten(sitzung, angemeldet, text, vorgabe, e.kanal)
        e.eingabe_text = bereinigt or None
        entfernt = datenschutz.entfernt_zusammenfuehren(_entfernt_aus(e.aktionen), entfernt) if daten.get("text") is None else entfernt
        _speichern(sitzung, e, firma.id if firma else None, aktionen, entfernt, hinweise)
    else:
        if daten.get("aktionen") is not None:
            aktionen, entfernt_neu = aktionen_bereinigen(aktionen_pruefen(daten["aktionen"]))
        else:
            alt = e.erkannt_firma_id
            aktionen = []
            for a in ausfuehrbar(e.aktionen):
                a = dict(a)
                if a.get("firma_id") in (None, alt) and a["typ"] != "lead":
                    a["firma_id"] = firma_id
                if a["typ"] == "lead" and a.get("tippgeber_firma_id") in (None, alt):
                    a["tippgeber_firma_id"] = firma_id
                aktionen.append({k: v for k, v in a.items() if v is not None})
            entfernt_neu = []
        aktionen = verweise_pruefen(sitzung, angemeldet, aktionen, firma_id)
        entfernt = datenschutz.entfernt_zusammenfuehren(_entfernt_aus(e.aktionen), entfernt_neu)
        _speichern(sitzung, e, firma_id, aktionen, entfernt, [])
    e.ablauf_am = _jetzt(sitzung) + timedelta(minutes=ENTWURF_MINUTEN)
    return e


ENTWURF_AUSGEBLENDET = "Dieser Entwurf enthält Daten, die Sie nicht (mehr) sehen dürfen."


def _verweise(wert: object, endung: str) -> set[int]:
    """Alle Ids unter Schlüsseln, die auf `endung` enden (firma_id, tippgeber_firma_id, person_id …), rekursiv."""
    ids: set[int] = set()
    if isinstance(wert, dict):
        for k, v in wert.items():
            if k.endswith(endung) and isinstance(v, int) and not isinstance(v, bool):
                ids.add(v)
            else:
                ids |= _verweise(v, endung)
    elif isinstance(wert, list):
        for v in wert:
            ids |= _verweise(v, endung)
    return ids


def entwurf_verborgen(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf) -> bool:
    """[R-02] Befund B-R1: Nennt der Entwurf eine Firma oder Person, die die Person nicht (mehr) sehen darf?"""
    if sieht_alle(angemeldet):
        return False
    firmen = _verweise(e.aktionen, "firma_id") | ({e.erkannt_firma_id} if e.erkannt_firma_id else set())
    personen = _verweise(e.aktionen, "person_id")
    if firmen and len(set(sitzung.scalars(select(Firma.id).where(Firma.id.in_(firmen), firma_sichtbar(angemeldet))))) < len(
            set(sitzung.scalars(select(Firma.id).where(Firma.id.in_(firmen))))):
        return True
    if personen and len(set(sitzung.scalars(select(Person.id).where(Person.id.in_(personen), person_sichtbar(angemeldet))))) < len(
            set(sitzung.scalars(select(Person.id).where(Person.id.in_(personen))))):
        return True
    return False


def entwurf_ausgeben(sitzung: Session, e: ErfassungEntwurf, angemeldet: Angemeldet) -> EntwurfAusgabe:
    """[K-21] [R-02] Nennt der Entwurf Nicht-Sichtbares (Befund B-R1), fehlen alle Inhalte: erkannte_firma null,
    neutrale Zusammenfassung, keine Aktionen, kein Transkript, kein Ergebnis; `ausgeblendet: true`."""
    if entwurf_verborgen(sitzung, angemeldet, e):
        return EntwurfAusgabe(
            id=e.id, status=e.status, kanal=e.kanal, werkzeug=e.werkzeug, eingabe_text=None, erkannte_firma=None,
            zusammenfassung=ENTWURF_AUSGEBLENDET, aktionen=[], entfernt=[], hinweise=[], erstellt_am=e.erstellt_am,
            ablauf_am=e.ablauf_am, bestaetigt_am=e.bestaetigt_am, ausgefuehrt_am=e.ausgefuehrt_am, ergebnis=None,
            ausgeblendet=True,
        )
    firma = sitzung.get(Firma, e.erkannt_firma_id) if e.erkannt_firma_id else None
    return EntwurfAusgabe(
        id=e.id,
        status=e.status,
        kanal=e.kanal,
        werkzeug=e.werkzeug,
        eingabe_text=e.eingabe_text,
        erkannte_firma=FirmaKurz(id=firma.id, name=firma.name) if firma else None,
        zusammenfassung=e.zusammenfassung,
        aktionen=[{**a, "beschreibung": beschreibung(sitzung, a)} for a in ausfuehrbar(e.aktionen)],
        entfernt=[EntferntHinweis(**x) for x in _entfernt_aus(e.aktionen)],
        hinweise=[h["text"] for h in _meta(e.aktionen, "hinweis")],
        erstellt_am=e.erstellt_am,
        ablauf_am=e.ablauf_am,
        bestaetigt_am=e.bestaetigt_am,
        ausgefuehrt_am=e.ausgefuehrt_am,
        ergebnis=e.ergebnis,
    )


# ---------------------------------------------------------------- Ausführen nach Bestätigung [K-21] [T-08]


def _rechte_pruefen(angemeldet: Angemeldet, aktionen: list[dict]) -> None:
    fehlend = sorted({RECHT_JE_AKTION[a["typ"]] for a in aktionen} - angemeldet.rechte)
    if fehlend:
        raise ApiFehler(
            403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": fehlend[0], "rechte": fehlend}
        )


def _verlauf(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf, a: dict) -> dict:
    firma_holen(sitzung, angemeldet, a["firma_id"])
    if a.get("person_id"):
        person_holen(sitzung, angemeldet, a["person_id"])
    v = Verlaufseintrag(
        firma_id=a["firma_id"],
        person_id=a.get("person_id"),
        art_id=wert_id(sitzung, "verlaufsart", a.get("art", "notiz"), "art"),
        zeitpunkt=datetime.now(UTC),
        betreff=a.get("betreff"),
        text=a["text"],
        ki_zusammenfassung=_kurzfassung(sitzung, e.eingabe_text or (a["text"] if e.kanal == "app_sprachnotiz" else None)),
        quelle="mcp" if e.kanal == "mcp" else "sprachnotiz",
        erfasst_von=angemeldet.benutzer.id,
    )
    sitzung.add(v)
    sitzung.flush()
    return {"typ": "notiz", "tabelle": "verlaufseintrag", "id": v.id, "ki_zusammenfassung": v.ki_zusammenfassung is not None}


def _kurzfassung(sitzung: Session, text: str | None) -> str | None:
    """[K-15] Gespräch/Sprachnotiz -> KI-Zusammenfassung im Verlauf. Ist der KI-Dienst (noch) nicht
    konfiguriert, wird die Notiz trotzdem gespeichert (die Kurzfassung lässt sich später mit
    POST /verlauf/{id}/zusammenfassen nachholen)."""
    if not text:
        return None
    from app.zusammenfassung import zusammenfassen

    try:
        return zusammenfassen(text, heute(sitzung)).text
    except AdapterNichtKonfiguriert:
        return None


def _naechster_kontakt(sitzung: Session, angemeldet: Angemeldet, a: dict) -> dict:
    firma = firma_holen(sitzung, angemeldet, a["firma_id"])
    firma.naechster_kontakt = date.fromisoformat(a["datum"])
    sitzung.flush()
    return {"typ": "naechster_kontakt", "tabelle": "firma", "id": firma.id, "datum": a["datum"]}


def _freigabe_beantragen(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf, typ: str, daten: dict, firma_id: int) -> Freigabe:
    from app.routers.freigaben import entscheider_benachrichtigen  # zyklischen Import vermeiden

    f = Freigabe(
        typ=typ,
        status="offen",
        erforderliches_recht=RECHT_PERSON_FREIGEBEN,
        daten=daten,
        bezug_tabelle="firma",
        bezug_id=firma_id,
        entwurf_id=e.id,
        beantragt_von=angemeldet.benutzer.id,
    )
    sitzung.add(f)
    sitzung.flush()
    titel = "Neuer Ansprechpartner-Vorschlag" if typ == "person_anlage" else "Änderung eines Ansprechpartners"
    entscheider_benachrichtigen(
        sitzung, f, titel, f"{angemeldet.benutzer.name}: {daten['name']} bei {daten['firma_name']} ({titel})."
    )
    return f


def _person_vorschlag(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf, a: dict) -> dict:
    firma = firma_holen(sitzung, angemeldet, a["firma_id"])
    norm = _personen_norm(sitzung, a.get("vorname"), a["nachname"])
    for f in sitzung.scalars(
        select(Freigabe).where(Freigabe.typ == "person_anlage", Freigabe.status == "offen", Freigabe.bezug_id == firma.id)
    ):
        if _personen_norm(sitzung, f.daten.get("vorname"), f.daten.get("nachname", "")) == norm:
            return {"typ": "person_vorschlag", "tabelle": "freigabe", "id": f.id, "bereits_offen": True}
    felder = ("anrede", "titel", "vorname", "nachname", "funktion", "abteilung", "telefon", "mobil", "email", "notiz")
    daten = {k: a.get(k) for k in felder}
    daten.update(
        firma_id=firma.id,
        firma_name=firma.name,
        name=" ".join(x for x in (a.get("anrede"), a.get("titel"), a.get("vorname"), a["nachname"]) if x),
    )
    f = _freigabe_beantragen(sitzung, angemeldet, e, "person_anlage", daten, firma.id)
    return {"typ": "person_vorschlag", "tabelle": "freigabe", "id": f.id}


def _person_aenderung(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf, a: dict) -> dict:
    firma = firma_holen(sitzung, angemeldet, a["firma_id"])
    person = person_holen(sitzung, angemeldet, a["person_id"])
    besch = _beschaeftigung_fuer(sitzung, a)
    aend = {k: v for k, v in (a.get("aenderungen") or {}).items() if v is not None}
    vorher = {k: (getattr(besch, k) if k != "notiz" else person.notiz) for k in aend}
    daten = {
        "firma_id": firma.id,
        "firma_name": firma.name,
        "person_id": person.id,
        "beschaeftigung_id": besch.id,
        "name": _personname(sitzung, person.id),
        "aenderungen": aend,
        "vorher": {k: (v.isoformat() if isinstance(v, date) else v) for k, v in vorher.items()},
    }
    f = _freigabe_beantragen(sitzung, angemeldet, e, "person_aenderung", daten, firma.id)
    return {"typ": "person_aenderung_vorschlag", "tabelle": "freigabe", "id": f.id}


def _lead(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf, a: dict) -> dict:
    for feld in ("firma_id", "tippgeber_firma_id"):
        if a.get(feld):
            firma_holen(sitzung, angemeldet, a[feld])
    if a.get("tippgeber_person_id"):
        person_holen(sitzung, angemeldet, a["tippgeber_person_id"])
    quelle_id = wert_id(sitzung, "lead_quelle", a.get("quelle", "kundentipp"), "quelle")
    # keine Doppeleinträge: derselbe offene Tipp (gleiche Firma bzw. gleicher Name, gleicher Tippgeber)
    offen = select(Lead).where(Lead.status.in_(("neu", "in_bearbeitung")), Lead.quelle_id == quelle_id)
    if a.get("firma_id"):
        offen = offen.where(Lead.firma_id == a["firma_id"])
    elif a.get("firmenname"):
        offen = offen.where(func.firmenname_normalisieren(Lead.firmenname) == name_normalisieren(sitzung, a["firmenname"]))
    else:
        offen = None
    if offen is not None:
        offen = offen.where(Lead.tippgeber_firma_id.is_not_distinct_from(a.get("tippgeber_firma_id")))
        if vorhanden := sitzung.scalars(offen.limit(1)).first():
            return {"typ": "lead", "tabelle": "lead", "id": vorhanden.id, "bereits_offen": True}
    lead = Lead(
        kanal="mcp" if e.kanal == "mcp" else "sprachnotiz",
        quelle_id=quelle_id,
        tippgeber_firma_id=a.get("tippgeber_firma_id"),
        tippgeber_person_id=a.get("tippgeber_person_id"),
        firmenname=a.get("firmenname"),
        kontaktname=a.get("kontaktname"),
        email=a.get("email"),
        telefon=a.get("telefon"),
        nachricht=a.get("nachricht"),
        firma_id=a.get("firma_id"),
        status="neu",
        zusatzfelder={},
        erstellt_von=angemeldet.benutzer.id,
    )
    sitzung.add(lead)
    sitzung.flush()
    return {"typ": "lead", "tabelle": "lead", "id": lead.id}


AUSFUEHREN = {
    "notiz": _verlauf,
    "naechster_kontakt": lambda s, an, e, a: _naechster_kontakt(s, an, a),
    "person_vorschlag": _person_vorschlag,
    "person_aenderung_vorschlag": _person_aenderung,
    "lead": _lead,
}


def bestaetigen(sitzung: Session, angemeldet: Angemeldet, e: ErfassungEntwurf) -> ErfassungEntwurf:
    """Bestätigten Entwurf ausführen, alles oder nichts. Bei Fehlern (Rechte, R-02, fehlende Firma)
    bleibt der Entwurf offen und kann korrigiert werden."""
    offen_pruefen(sitzung, e)
    aktionen = ausfuehrbar(e.aktionen)
    if not aktionen:
        raise ApiFehler(422, "entwurf_leer", "Der Entwurf enthält nichts zum Speichern.")
    ohne_firma = [a["typ"] for a in aktionen if a["typ"] != "lead" and a.get("firma_id") is None]
    if ohne_firma:
        raise ApiFehler(
            422, "firma_fehlt", "Bitte zuerst die Firma auswählen (Entwurf korrigieren).", {"aktionen": ohne_firma}
        )
    _rechte_pruefen(angemeldet, aktionen)
    jetzt = datetime.now(UTC)
    ergebnis = [AUSFUEHREN[a["typ"]](sitzung, angemeldet, e, a) for a in aktionen]
    e.status = "ausgefuehrt"
    e.bestaetigt_am = jetzt
    e.ausgefuehrt_am = jetzt
    e.ergebnis = ergebnis
    return e


def verwerfen(sitzung: Session, e: ErfassungEntwurf) -> ErfassungEntwurf:
    offen_pruefen(sitzung, e)
    e.status = "verworfen"
    return e
