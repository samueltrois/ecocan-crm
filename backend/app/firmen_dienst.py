"""Fachlogik Firmen: Normalisierung, Dublettenschutz, Ähnlichkeitssuche, Anlage
[K-01] [K-02] [K-03] [K-04] [K-06] [K-08] [K-11] [K-12] [R-02].

Dieselben Prüfungen gelten für die Direktanlage (POST /firmen) und für die Freigabe eines
Firmenvorschlags (POST /freigaben/{id}/entscheiden). Die Dublettenprüfungen laufen immer über
alle Firmen, auch über die, die die Person nach R-02 nicht sehen darf.
"""

import re
from datetime import UTC, datetime

from sqlalchemy import Float, and_, cast, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auswahl import wert_id, werte_ids
from app.config import einstellungen
from app.fehler import ApiFehler
from app.modelle import Auswahlwert, Benutzer, Firma, FirmaTyp, Konzern, Person, UidPruefung
from app.rechte import Angemeldet
from app.sichtbarkeit import firma_sichtbar

UID_MUSTER = re.compile(r"^[A-Z]{2}[A-Z0-9]{2,13}$")
FN_MUSTER = re.compile(r"^[0-9]{1,6}[A-Z]$")
MIN_SUCHLAENGE = 2
MAX_TREFFER = 10


# ---------------------------------------------------------------- Normalisierung [K-02] [K-03]


def uid_normalisieren(wert: str | None) -> str | None:
    """'ATU 123 45678' -> 'ATU12345678'. Leer -> None. Ungültiges Format -> 422 [K-02]."""
    if wert is None:
        return None
    uid = re.sub(r"[^A-Za-z0-9]", "", wert).upper()
    if not uid:
        return None
    if not UID_MUSTER.match(uid):
        raise ApiFehler(
            422,
            "uid_ungueltig",
            "Die UID hat kein gültiges Format (z. B. ATU12345678).",
            {"feld": "uid", "wert": wert},
        )
    return uid


def firmenbuchnummer_normalisieren(wert: str | None) -> str | None:
    """'FN 123456 a' -> '123456A'. Leer -> None. Ungültiges Format -> 422 [K-02]."""
    if wert is None:
        return None
    fn = re.sub(r"[^0-9A-Z]", "", wert.strip().upper())
    if fn.startswith("FN"):
        fn = fn[2:]
    if not fn:
        return None
    if not FN_MUSTER.match(fn):
        raise ApiFehler(
            422,
            "firmenbuchnummer_ungueltig",
            "Die Firmenbuchnummer hat kein gültiges Format (z. B. FN 123456 a).",
            {"feld": "firmenbuchnummer", "wert": wert},
        )
    return fn


def name_normalisieren(sitzung: Session, name: str | None) -> str:
    """Gleiche Funktion wie der Datenbank-Trigger (ohne Rechtsform, Akzente, Satzzeichen) [K-03]."""
    return sitzung.scalar(select(func.firmenname_normalisieren(name or ""))) or ""


def _leer_zu_none(wert: str | None) -> str | None:
    if wert is None:
        return None
    wert = wert.strip()
    return wert or None


# ---------------------------------------------------------------- Treffer


def _treffer(sitzung: Session, angemeldet: Angemeldet, firmen_mit_wert: list[tuple[Firma, float]]) -> list[dict]:
    """Trefferliste für 409-Antworten und die Ähnlichkeitssuche. Für nicht sichtbare Firmen
    (R-02) nur Name, PLZ und Ort, keine ID."""
    if not firmen_mit_wert:
        return []
    ids = [f.id for f, _ in firmen_mit_wert]
    sichtbar = set(sitzung.scalars(select(Firma.id).where(Firma.id.in_(ids), firma_sichtbar(angemeldet))))
    return [
        {
            "id": f.id if f.id in sichtbar else None,
            "name": f.name,
            "plz": f.plz,
            "ort": f.ort,
            "aehnlichkeit": round(float(w), 3),
            "sichtbar": f.id in sichtbar,
        }
        for f, w in firmen_mit_wert
    ]


def aehnliche_firmen(
    sitzung: Session, angemeldet: Angemeldet, name: str, ausser_id: int | None = None
) -> tuple[str, list[dict]]:
    """[K-03] Ähnliche Firmen über Trigramme auf name_normalisiert (ohne Rechtsformen).

    Wert = größter von similarity() und word_similarity() (gut beim Tippen: "muster" passt zu
    "muster bau"). Schwelle: einstellungen().aehnlichkeit_schwelle.
    """
    norm = name_normalisieren(sitzung, name)
    if len(norm) < MIN_SUCHLAENGE:
        return norm, []
    wert = cast(
        func.greatest(func.similarity(Firma.name_normalisiert, norm), func.word_similarity(norm, Firma.name_normalisiert)),
        Float,
    ).label("wert")
    q = (
        select(Firma, wert)
        .where(wert >= einstellungen().aehnlichkeit_schwelle)
        .order_by(wert.desc(), Firma.name)
        .limit(MAX_TREFFER)
    )
    if ausser_id is not None:
        q = q.where(Firma.id != ausser_id)
    return norm, _treffer(sitzung, angemeldet, [(f, w) for f, w in sitzung.execute(q).all()])


# ---------------------------------------------------------------- Dublettenschutz [K-02]


def dubletten_pruefen(
    sitzung: Session,
    angemeldet: Angemeldet,
    *,
    uid: str | None,
    firmenbuchnummer: str | None,
    ist_gemeinde: bool,
    name: str,
    plz: str | None,
    ausser_id: int | None = None,
) -> None:
    """Harte Sperre [K-02]: doppelte UID, doppelte Firmenbuchnummer, bei Gemeinden ohne Nummer
    doppelter Name (normalisiert) + PLZ. Werte müssen bereits normalisiert sein. 409 mit Treffern."""

    def _suchen(bedingung, code: str, meldung: str, feld: str, wert) -> None:
        q = select(Firma).where(bedingung)
        if ausser_id is not None:
            q = q.where(Firma.id != ausser_id)
        gefunden = sitzung.scalars(q).all()
        if gefunden:
            raise ApiFehler(
                409,
                code,
                meldung,
                {"feld": feld, "wert": wert, "treffer": _treffer(sitzung, angemeldet, [(f, 1.0) for f in gefunden])},
            )

    if uid:
        _suchen(Firma.uid == uid, "dublette_uid", "Eine Firma mit dieser UID gibt es bereits.", "uid", uid)
    if firmenbuchnummer:
        _suchen(
            Firma.firmenbuchnummer == firmenbuchnummer,
            "dublette_firmenbuchnummer",
            "Eine Firma mit dieser Firmenbuchnummer gibt es bereits.",
            "firmenbuchnummer",
            firmenbuchnummer,
        )
    if ist_gemeinde and not uid and not firmenbuchnummer:
        norm = name_normalisieren(sitzung, name)
        _suchen(
            and_(
                Firma.ist_gemeinde.is_(True),
                Firma.uid.is_(None),
                Firma.firmenbuchnummer.is_(None),
                Firma.name_normalisiert == norm,
                Firma.plz.is_not_distinct_from(plz),
            ),
            "dublette_gemeinde",
            "Eine Gemeinde mit diesem Namen und dieser PLZ gibt es bereits.",
            "name",
            {"name_normalisiert": norm, "plz": plz},
        )


INTEGRITAET_JE_INDEX = {
    "firma_uid_uk": ("dublette_uid", "Eine Firma mit dieser UID gibt es bereits."),
    "firma_firmenbuchnummer_uk": ("dublette_firmenbuchnummer", "Eine Firma mit dieser Firmenbuchnummer gibt es bereits."),
    "firma_gemeinde_name_plz_uk": ("dublette_gemeinde", "Eine Gemeinde mit diesem Namen und dieser PLZ gibt es bereits."),
}


def integritaet_uebersetzen(fehler: IntegrityError) -> ApiFehler | None:
    """Gleichzeitige Anlage: Eindeutigkeitsfehler der Datenbank in die K-02-Codes übersetzen."""
    diag = getattr(getattr(fehler, "orig", None), "diag", None)
    name = getattr(diag, "constraint_name", None)
    if name in INTEGRITAET_JE_INDEX:
        code, meldung = INTEGRITAET_JE_INDEX[name]
        return ApiFehler(409, code, meldung, {"constraint": name})
    return None


# ---------------------------------------------------------------- Verweise prüfen


def verweise_pruefen(sitzung: Session, daten: dict) -> None:
    """Fremdschlüssel vorab prüfen, damit es 422 statt eines Datenbankfehlers gibt."""
    pruefungen = (
        ("konzern_id", Konzern, "konzern_unbekannt", "Diesen Konzern gibt es nicht."),
        ("betreuer_id", Benutzer, "benutzer_unbekannt", "Diesen Benutzer gibt es nicht."),
        ("tippgeber_firma_id", Firma, "firma_unbekannt", "Diese Firma gibt es nicht."),
        ("tippgeber_person_id", Person, "person_unbekannt", "Diese Person gibt es nicht."),
    )
    for feld, modell, code, meldung in pruefungen:
        wert = daten.get(feld)
        if wert is not None and sitzung.get(modell, wert) is None:
            raise ApiFehler(422, code, meldung, {"feld": feld, "wert": wert})


def typen_setzen(sitzung: Session, firma_id: int, typ_ids: list[int]) -> None:
    """[K-01] Typen einer Firma ersetzen (mehrere je Firma)."""
    vorhanden = set(sitzung.scalars(select(FirmaTyp.typ_id).where(FirmaTyp.firma_id == firma_id)))
    soll = set(typ_ids)
    if vorhanden - soll:
        sitzung.execute(delete(FirmaTyp).where(FirmaTyp.firma_id == firma_id, FirmaTyp.typ_id.in_(vorhanden - soll)))
    for t in typ_ids:
        if t not in vorhanden:
            sitzung.add(FirmaTyp(firma_id=firma_id, typ_id=t))


# ---------------------------------------------------------------- Anlage [K-02] [K-03] [K-04]


def vorbereiten(sitzung: Session, daten: dict) -> dict:
    """Eingabe einer neuen Firma normalisieren und Codes auflösen. Gibt Spaltenwerte zurück."""
    werte = {
        "name": daten["name"].strip(),
        "ist_gemeinde": bool(daten.get("ist_gemeinde") or False),
        "uid": uid_normalisieren(daten.get("uid")),
        "firmenbuchnummer": firmenbuchnummer_normalisieren(daten.get("firmenbuchnummer")),
        "konzern_id": daten.get("konzern_id"),
        "strasse": _leer_zu_none(daten.get("strasse")),
        "plz": _leer_zu_none(daten.get("plz")),
        "ort": _leer_zu_none(daten.get("ort")),
        "land": (daten.get("land") or "AT").upper(),
        "telefon": daten.get("telefon"),
        "email": _leer_zu_none(daten.get("email")),
        "website": _leer_zu_none(daten.get("website")),
        "geo_breite": daten.get("geo_breite"),
        "geo_laenge": daten.get("geo_laenge"),
        "status_id": wert_id(sitzung, "kundenstatus", daten["status"], "status"),
        "naechster_kontakt": daten["naechster_kontakt"],
        "klassifizierung_id": wert_id(sitzung, "klassifizierung", daten.get("klassifizierung"), "klassifizierung"),
        "lead_quelle_id": wert_id(sitzung, "lead_quelle", daten.get("lead_quelle"), "lead_quelle"),
        "tippgeber_firma_id": daten.get("tippgeber_firma_id"),
        "tippgeber_person_id": daten.get("tippgeber_person_id"),
        "betreuer_id": daten.get("betreuer_id"),
        "besuchsintervall_tage": daten.get("besuchsintervall_tage"),
        "aktiv": True if daten.get("aktiv") is None else bool(daten["aktiv"]),
    }
    if not werte["name"]:
        raise ApiFehler(422, "validierung", "Der Name darf nicht leer sein.", {"feld": "name"})
    verweise_pruefen(sitzung, werte)
    return werte


def uid_pruefung_holen(sitzung: Session, pruefung_id: int | None, uid: str | None) -> UidPruefung | None:
    """[K-16] Nachweis der VIES-Prüfung zur Firma; 422, wenn es ihn nicht gibt oder er zu einer anderen UID gehört."""
    if pruefung_id is None:
        return None
    p = sitzung.get(UidPruefung, pruefung_id)
    if p is None or p.uid != uid:
        raise ApiFehler(
            422, "uid_pruefung_passt_nicht", "Die UID-Prüfung gehört nicht zu dieser UID.", {"feld": "uid_pruefung_id", "wert": pruefung_id}
        )
    return p


def pruefen_fuer_anlage(sitzung: Session, angemeldet: Angemeldet, daten: dict, aehnliche_bestaetigt: bool) -> tuple[dict, list[int], bool]:
    """Alle Prüfungen vor einer Neuanlage: Normalisierung, K-02 (hart), K-03 (Bestätigung nötig).

    Rückgabe: (Spaltenwerte, Typ-IDs, ob ähnliche Firmen bestätigt wurden).
    """
    werte = vorbereiten(sitzung, daten)
    uid_pruefung_holen(sitzung, daten.get("uid_pruefung_id"), werte["uid"])
    typ_ids = werte_ids(sitzung, "firmentyp", daten.get("typen") or [], "typen")
    dubletten_pruefen(
        sitzung,
        angemeldet,
        uid=werte["uid"],
        firmenbuchnummer=werte["firmenbuchnummer"],
        ist_gemeinde=werte["ist_gemeinde"],
        name=werte["name"],
        plz=werte["plz"],
    )
    _, treffer = aehnliche_firmen(sitzung, angemeldet, werte["name"])
    if treffer and not aehnliche_bestaetigt:
        raise ApiFehler(
            409,
            "aehnliche_firmen",
            "Es gibt bereits ähnliche Firmen. Bitte prüfen und die Neuanlage ausdrücklich bestätigen.",
            {"treffer": treffer},
        )
    return werte, typ_ids, bool(treffer)


def firma_anlegen(
    sitzung: Session, angemeldet: Angemeldet, daten: dict, aehnliche_bestaetigt: bool, zusatz: str = "formular",
    hinweise: list[str] | None = None,
) -> Firma:
    """Firma anlegen (ohne commit) nach allen Prüfungen. erstellt_von = angemeldete Person [K-04].

    [R-03] `zusatz`: "formular" (POST /firmen, Pflicht wird geprüft), "ohne_pflicht" (Lead-Umwandlung) oder
    "verwerfen" (Ausführung einer Freigabe: ungültige Werte entfallen, Hinweis zusatzfeld_verworfen in `hinweise`)."""
    from app import zusatzfelder as zf

    if zusatz == "verwerfen":
        zusatzwerte, verworfen = zf.verwerfen(sitzung, "firma", daten.get("zusatzfelder"))
        if hinweise is not None:
            hinweise.extend(verworfen)
    else:
        zusatzwerte = zf.pruefen(sitzung, "firma", daten.get("zusatzfelder"), None, formular=zusatz == "formular")
    werte, typ_ids, hatte_treffer = pruefen_fuer_anlage(sitzung, angemeldet, daten, aehnliche_bestaetigt)
    firma = Firma(**werte, erstellt_von=angemeldet.benutzer.id, zusatzfelder=zusatzwerte)
    if hatte_treffer:  # [K-03] Nachweis der ausdrücklichen Bestätigung
        firma.aehnliche_bestaetigt_von = angemeldet.benutzer.id
        firma.aehnliche_bestaetigt_am = datetime.now(UTC)
    sitzung.add(firma)
    try:
        sitzung.flush()
    except IntegrityError as e:
        sitzung.rollback()
        raise (integritaet_uebersetzen(e) or e) from e
    typen_setzen(sitzung, firma.id, typ_ids)
    sitzung.flush()
    return firma


def auswahlwerte_je_id(sitzung: Session) -> dict[int, Auswahlwert]:
    return {w.id: w for w in sitzung.scalars(select(Auswahlwert))}

