"""Projekt-Dienst: Anlegen und Ändern von Projekten, für POST/PATCH /projekte und die Lead-Umwandlung
[P-03] [P-04] [P-05] [P-07] [P-08] [K-12] [K-21] [R-03] [Z-01].

* Die Nummer vergibt die Datenbank (Trigger projekt_nummer_trg, P-JJJJ-NNN), nie die API (11.1).
* Pflichtregeln (offene Phase: Verantwortlicher und Wiedervorlage; verloren: Verlustgrund) werden
  vorab auf den Werten nach der Änderung geprüft, damit es 422 mit klarem Code gibt statt eines
  Datenbankfehlers. Der Trigger projekt_pflicht_trg bleibt als zweite Sicherung.
* Neue Mitbewerber legt nur an, wer felder.verwalten hat (R-03); sonst entsteht eine Freigabe
  vom Typ auswahlwert_anlage (docs/architektur.md 11.3).
"""

import re
import unicodedata
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.auswahl import wert_id
from app import zusatzfelder as zf
from app.fehler import ApiFehler
from app.modelle import (
    Auswahlliste,
    Auswahlwert,
    Benutzer,
    Firma,
    Freigabe,
    Person,
    Projekt,
    ProjektBeteiligung,
    Verlaufseintrag,
)
from app.rechte import RECHT_BENUTZER_VERWALTEN, RECHT_FELDER_VERWALTEN, Angemeldet
from app.sichtbarkeit import firma_holen

# Eingabefeld -> (Spalte, Auswahlliste)
CODE_FELDER = {
    "phase": ("phase_id", "projektphase"),
    "vertriebsweg": ("vertriebsweg_id", "vertriebsweg"),
    "lead_quelle": ("lead_quelle_id", "lead_quelle"),
    "verlustgrund": ("verlustgrund_id", "verlustgrund"),
    "mitbewerber": ("mitbewerber_id", "mitbewerber"),
}
TEXT_FELDER = ("name", "beschreibung", "fremdreferenz", "wiedervorlage_notiz")
# Ziel-Spalten, die eine Freigabe auswahlwert_anlage setzen darf (11.3)
ZIEL_SPALTEN = {"mitbewerber_id": ("mitbewerber", Projekt.mitbewerber_id)}


def _text(wert):
    if wert is None:
        return None
    wert = str(wert).strip()
    return wert or None


def phase_info(sitzung: Session, phase_id: int) -> tuple[str, bool, bool]:
    """(code, offen, pipeline) einer Projektphase aus auswahlwert.merkmale."""
    w = sitzung.get(Auswahlwert, phase_id)
    merkmale = w.merkmale or {}
    return w.code, bool(merkmale.get("offen")), bool(merkmale.get("pipeline"))


def vorbereiten(sitzung: Session, daten: dict) -> dict:
    """Eingabe (nur gesendete Felder) in Spaltenwerte übersetzen und Verweise prüfen.
    Entfernt die Sonderfelder mitbewerber_vorschlag und verlust_bemerkung nicht (Aufrufer)."""
    werte: dict = {}
    for feld, wert in daten.items():
        if feld in CODE_FELDER:
            spalte, liste = CODE_FELDER[feld]
            werte[spalte] = wert_id(sitzung, liste, wert, feld)
        elif feld in TEXT_FELDER:
            werte[feld] = _text(wert)
        elif feld == "vergabemonat":
            werte[feld] = wert.replace(day=1) if wert is not None else None  # [P-05] immer der 1. des Monats
        else:
            werte[feld] = wert
    if "name" in werte and werte["name"] is None:
        raise ApiFehler(422, "validierung", "Der Name darf nicht leer sein.", {"feld": "name"})
    if werte.get("verantwortlich_id") is not None:
        b = sitzung.get(Benutzer, werte["verantwortlich_id"])
        if b is None or not b.aktiv:
            raise ApiFehler(
                422, "benutzer_unbekannt", "Diesen aktiven Benutzer gibt es nicht.", {"feld": "verantwortlich_id", "wert": werte["verantwortlich_id"]}
            )
    if werte.get("tippgeber_firma_id") is not None and sitzung.get(Firma, werte["tippgeber_firma_id"]) is None:
        raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "tippgeber_firma_id", "wert": werte["tippgeber_firma_id"]})
    if werte.get("tippgeber_person_id") is not None and sitzung.get(Person, werte["tippgeber_person_id"]) is None:
        raise ApiFehler(422, "person_unbekannt", "Diese Person gibt es nicht.", {"feld": "tippgeber_person_id", "wert": werte["tippgeber_person_id"]})
    return werte


def pflicht_pruefen(sitzung: Session, stand: dict) -> None:
    """[P-08] [P-07] Regeln auf dem Stand nach der Änderung (Spaltennamen)."""
    code, offen, _ = phase_info(sitzung, stand["phase_id"])
    if offen and stand.get("verantwortlich_id") is None:
        raise ApiFehler(
            422, "verantwortlich_fehlt", "Ein offenes Projekt braucht einen Verantwortlichen.", {"feld": "verantwortlich_id", "phase": code}
        )
    if offen and stand.get("wiedervorlage_am") is None:
        raise ApiFehler(
            422, "wiedervorlage_fehlt", "Ein offenes Projekt braucht ein Wiedervorlage-Datum.", {"feld": "wiedervorlage_am", "phase": code}
        )
    if code == "verloren" and stand.get("verlustgrund_id") is None:
        raise ApiFehler(422, "verlustgrund_fehlt", "Ein verlorenes Projekt braucht einen Verlustgrund.", {"feld": "verlustgrund", "phase": code})
    von, bis = stand.get("umsetzung_von"), stand.get("umsetzung_bis")
    if von is not None and bis is not None and bis < von:
        raise ApiFehler(422, "validierung", "Das Ende der Umsetzung liegt vor dem Beginn.", {"feld": "umsetzung_bis"})
    return None


def _bemerkung_pruefen(sitzung: Session, stand: dict, bemerkung: str | None) -> str | None:
    bemerkung = _text(bemerkung)
    if bemerkung is not None and phase_info(sitzung, stand["phase_id"])[0] != "verloren":
        raise ApiFehler(422, "validierung", "Eine Verlust-Bemerkung ist nur bei Phase „Verloren“ möglich.", {"feld": "verlust_bemerkung"})
    return bemerkung


def vorpruefen(sitzung: Session, daten: dict) -> None:
    """Neuanlage nur prüfen, ohne zu speichern (Lead-Umwandlung mit Firmenvorschlag)."""
    daten = dict(daten)
    bemerkung = daten.pop("verlust_bemerkung", None)
    daten.pop("mitbewerber_vorschlag", None)
    daten.pop("firma_id", None)
    zf.pruefen(sitzung, "projekt", daten.pop("zusatzfelder", None), None, formular=False)  # [R-03] Lead-Umwandlung
    rolle = daten.pop("firma_rolle", None)
    if rolle is not None:
        wert_id(sitzung, "projektrolle", rolle, "firma_rolle")
    werte = vorbereiten(sitzung, daten)
    pflicht_pruefen(sitzung, werte)
    _bemerkung_pruefen(sitzung, werte, bemerkung)


def projekt_anlegen(
    sitzung: Session,
    angemeldet: Angemeldet,
    daten: dict,
    firma_id: int | None = None,
    firma_rolle: str = "auftraggeber",
    formular: bool = False,
) -> Projekt:
    """[P-03] [P-05] [K-12] Projekt anlegen (ohne commit). `daten` = Felder von ProjektLeadNeu.
    Mit `firma_id` wird die Firma gleich als Beteiligte eingetragen (R-02: muss sichtbar sein)."""
    daten = dict(daten)
    bemerkung = daten.pop("verlust_bemerkung", None)
    vorschlag = _text(daten.pop("mitbewerber_vorschlag", None))
    # [R-03] eigene Felder; Pflicht nur im Formular-Weg (POST /projekte), nicht bei der Lead-Umwandlung
    zusatz = zf.pruefen(sitzung, "projekt", daten.pop("zusatzfelder", None), None, formular=formular)
    rolle_id = wert_id(sitzung, "projektrolle", firma_rolle, "firma_rolle") if firma_id is not None else None
    if firma_id is not None:
        firma_holen(sitzung, angemeldet, firma_id)  # 404, wenn nicht sichtbar
    werte = vorbereiten(sitzung, daten)
    pflicht_pruefen(sitzung, werte)
    bemerkung = _bemerkung_pruefen(sitzung, werte, bemerkung)
    if werte.get("als_referenz_freigegeben") is None:
        werte.pop("als_referenz_freigegeben", None)
    if werte.get("co2_faktor_g_kwh") is None:  # [P-16] Standardfaktor nur, wenn festgelegt (11.2), als Momentaufnahme
        standard = co2_faktor_standard(sitzung)
        if standard is not None:
            werte["co2_faktor_g_kwh"] = standard
    projekt = Projekt(**werte, erstellt_von=angemeldet.benutzer.id, zusatzfelder=zusatz)
    sitzung.add(projekt)
    sitzung.flush()
    if firma_id is not None:
        sitzung.add(ProjektBeteiligung(projekt_id=projekt.id, firma_id=firma_id, rolle_id=rolle_id, ist_rechnungsempfaenger=False))
    if vorschlag:
        mitbewerber_vorschlagen(sitzung, angemeldet, projekt, vorschlag)
    if bemerkung:
        verlust_bemerkung_ablegen(sitzung, angemeldet, projekt, bemerkung)
    sitzung.flush()
    return projekt


def co2_faktor_standard(sitzung: Session):
    """[P-16] einstellung.co2_faktor_g_kwh_standard (NULL = nicht festgelegt, Frage 19)."""
    wert = sitzung.execute(text("SELECT wert #>> '{}' FROM einstellung WHERE schluessel = 'co2_faktor_g_kwh_standard'")).scalar()
    return None if wert in (None, "", "null") else Decimal(wert)


def projekt_aendern(sitzung: Session, angemeldet: Angemeldet, projekt: Projekt, daten: dict) -> Projekt:
    """[P-03] [P-04] [P-05] [P-07] Teiländerung (nur gesendete Felder, ohne commit)."""
    daten = dict(daten)
    if "phase" in daten and daten["phase"] is None:
        raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "phase"})
    if "name" in daten and daten["name"] is None:
        raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "name"})
    if "als_referenz_freigegeben" in daten and daten["als_referenz_freigegeben"] is None:
        raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": "als_referenz_freigegeben"})
    bemerkung = daten.pop("verlust_bemerkung", None)
    vorschlag = _text(daten.pop("mitbewerber_vorschlag", None))
    zusatz = daten.pop("zusatzfelder", None)
    if zusatz is not None:  # [R-03] je Schlüssel zusammenführen, Pflicht für den zusammengeführten Stand
        projekt.zusatzfelder = zf.pruefen(sitzung, "projekt", zusatz, projekt.zusatzfelder, formular=True)
    werte = vorbereiten(sitzung, daten)
    spalten = ("phase_id", "verantwortlich_id", "wiedervorlage_am", "verlustgrund_id", "umsetzung_von", "umsetzung_bis")
    stand = {s: werte.get(s, getattr(projekt, s)) for s in spalten}
    pflicht_pruefen(sitzung, stand)
    bemerkung = _bemerkung_pruefen(sitzung, stand, bemerkung)
    for feld, wert in werte.items():
        setattr(projekt, feld, wert)
    sitzung.flush()
    if vorschlag:
        mitbewerber_vorschlagen(sitzung, angemeldet, projekt, vorschlag)
    if bemerkung:
        verlust_bemerkung_ablegen(sitzung, angemeldet, projekt, bemerkung)
    sitzung.flush()
    return projekt


def verlust_bemerkung_ablegen(sitzung: Session, angemeldet: Angemeldet, projekt: Projekt, bemerkung: str) -> None:
    """[P-07] Erläuterung zum Verlust als Verlaufseintrag am Projekt (keine eigene Spalte, 11.3)."""
    sitzung.add(
        Verlaufseintrag(
            projekt_id=projekt.id,
            art_id=wert_id(sitzung, "verlaufsart", "notiz", "art"),
            zeitpunkt=datetime.now(UTC),
            betreff="Projekt verloren",
            text=bemerkung,
            quelle="manuell",
            erfasst_von=angemeldet.benutzer.id,
        )
    )


# ---------------------------------------------------------------- Auswahlwerte vorschlagen [R-03] [P-07]


def _norm_sql(ausdruck):
    return func.lower(func.unaccent(func.regexp_replace(func.btrim(ausdruck), r"\s+", " ", "g")))


def wert_gleichen_namens(sitzung: Session, liste: str, bezeichnung: str) -> Auswahlwert | None:
    """Aktiver Wert der Liste mit gleichem Namen (Groß/Klein, Akzente, Leerzeichen egal)."""
    return sitzung.scalars(
        select(Auswahlwert)
        .where(Auswahlwert.liste == liste, Auswahlwert.aktiv.is_(True), _norm_sql(Auswahlwert.bezeichnung) == _norm_sql(bezeichnung))
        .order_by(Auswahlwert.id)
    ).first()


def _code_aus_name(name: str) -> str:
    s = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:40].strip("_")
    return s or "wert"


def auswahlwert_anlegen(sitzung: Session, liste: str, bezeichnung: str) -> Auswahlwert:
    """Neuen Wert anlegen oder den vorhandenen gleichen Namens liefern (keine Doppeleinträge)."""
    bezeichnung = " ".join(bezeichnung.split())
    vorhanden = wert_gleichen_namens(sitzung, liste, bezeichnung)
    if vorhanden is not None:
        return vorhanden
    basis = _code_aus_name(bezeichnung)
    codes = set(sitzung.scalars(select(Auswahlwert.code).where(Auswahlwert.liste == liste)))
    code, n = basis, 2
    while code in codes:
        code, n = f"{basis}_{n}", n + 1
    sortierung = (sitzung.scalar(select(func.max(Auswahlwert.sortierung)).where(Auswahlwert.liste == liste)) or 0) + 10
    w = Auswahlwert(liste=liste, code=code, bezeichnung=bezeichnung, sortierung=sortierung, aktiv=True, system=False, merkmale={}, uebersetzungen={})
    sitzung.add(w)
    sitzung.flush()
    return w


def _offene_wert_freigabe(sitzung: Session, liste: str, bezeichnung: str) -> Freigabe | None:
    return sitzung.scalars(
        select(Freigabe)
        .where(
            Freigabe.typ == "auswahlwert_anlage",
            Freigabe.status == "offen",
            Freigabe.daten["liste"].astext == liste,
            _norm_sql(Freigabe.daten["bezeichnung"].astext) == _norm_sql(bezeichnung),
        )
        .order_by(Freigabe.id)
        .with_for_update()
    ).first()


def mitbewerber_vorschlagen(sitzung: Session, angemeldet: Angemeldet, projekt: Projekt, name: str) -> Freigabe | None:
    """[P-07] [R-03] (11.3) Vorhandener Wert -> zuordnen; mit felder.verwalten -> anlegen und zuordnen;
    sonst Freigabe auswahlwert_anlage (je Liste und Name nur eine offene, weitere Projekte in weitere_bezuege)."""
    liste, spalte = "mitbewerber", "mitbewerber_id"
    name = " ".join(name.split())
    # Gleichzeitige Vorschläge desselben Namens nacheinander abarbeiten (bis zum Ende der Transaktion),
    # damit auch parallel keine zweite Freigabe oder kein zweiter Wert entsteht
    sitzung.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(func.concat("auswahlwert:", liste, ":", _norm_sql(name)))))
    )
    vorhanden = wert_gleichen_namens(sitzung, liste, name)
    if vorhanden is not None:
        projekt.mitbewerber_id = vorhanden.id
        return None
    if angemeldet.hat(RECHT_FELDER_VERWALTEN):
        projekt.mitbewerber_id = auswahlwert_anlegen(sitzung, liste, name).id
        return None
    f = _offene_wert_freigabe(sitzung, liste, name)
    if f is not None:
        bezuege = list(f.daten.get("weitere_bezuege") or [])
        if projekt.id != f.bezug_id and projekt.id not in bezuege:
            f.daten = {**f.daten, "weitere_bezuege": [*bezuege, projekt.id]}  # neues dict, sonst erkennt SQLAlchemy die Änderung nicht
        return f
    f = Freigabe(
        typ="auswahlwert_anlage",
        status="offen",
        erforderliches_recht=RECHT_FELDER_VERWALTEN,
        daten={"liste": liste, "bezeichnung": name, "ziel_spalte": spalte, "weitere_bezuege": []},
        bezug_tabelle="projekt",
        bezug_id=projekt.id,
        beantragt_von=angemeldet.benutzer.id,
    )
    sitzung.add(f)
    sitzung.flush()
    wert_freigabe_benachrichtigen(sitzung, f, angemeldet)
    return f


def wert_vorschlagen(sitzung: Session, angemeldet: Angemeldet, liste: str, name: str) -> tuple[str, Auswahlwert | None, Freigabe | None]:
    """[R-03] [P-01] (11.3, Punkt 5) Allgemeiner Vorschlag für eine erweiterbare Liste, ohne Projektbezug.
    Ergebnis: ("vorhanden", wert, None) | ("angelegt", wert, None) mit felder.verwalten | ("freigabe", None, freigabe)."""
    name = " ".join(name.split())
    sitzung.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(func.concat("auswahlwert:", liste, ":", _norm_sql(name)))))
    )
    vorhanden = wert_gleichen_namens(sitzung, liste, name)
    if vorhanden is not None:
        return "vorhanden", vorhanden, None
    if angemeldet.hat(RECHT_FELDER_VERWALTEN):
        return "angelegt", auswahlwert_anlegen(sitzung, liste, name), None
    f = _offene_wert_freigabe(sitzung, liste, name)
    if f is not None:
        return "freigabe", None, f
    f = Freigabe(
        typ="auswahlwert_anlage",
        status="offen",
        erforderliches_recht=RECHT_FELDER_VERWALTEN,
        daten={"liste": liste, "bezeichnung": name, "ziel_spalte": None, "weitere_bezuege": []},
        bezug_tabelle=None,
        bezug_id=None,
        beantragt_von=angemeldet.benutzer.id,
    )
    sitzung.add(f)
    sitzung.flush()
    wert_freigabe_benachrichtigen(sitzung, f, angemeldet)
    return "freigabe", None, f


def wert_freigabe_benachrichtigen(sitzung: Session, f: Freigabe, angemeldet: Angemeldet) -> None:
    """Hinweis an alle mit felder.verwalten; hat niemand das Recht, an alle mit benutzer.verwalten (11.3, Punkt 6)."""
    from app.routers.freigaben import _benachrichtigen, entscheider_benachrichtigen

    liste = sitzung.get(Auswahlliste, f.daten["liste"])
    titel = f"Neuer Wert für „{liste.bezeichnung if liste else f.daten['liste']}“ vorgeschlagen"
    text_ = f"{angemeldet.benutzer.name} schlägt „{f.daten['bezeichnung']}“ vor."
    hat_entscheider = sitzung.execute(
        text(
            "SELECT 1 FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id WHERE r.recht_code = :r AND b.aktiv LIMIT 1"
        ),
        {"r": RECHT_FELDER_VERWALTEN},
    ).first()
    if hat_entscheider:
        entscheider_benachrichtigen(sitzung, f, titel, text_)
        return
    verwalter = sitzung.execute(
        text("SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id WHERE r.recht_code = :r AND b.aktiv"),
        {"r": RECHT_BENUTZER_VERWALTEN},
    ).scalars()
    for bid in verwalter:
        _benachrichtigen(
            sitzung,
            bid,
            "recht_vergeben",
            "Recht felder.verwalten vergeben",
            f"{text_} Niemand hat das Recht felder.verwalten, um neue Auswahlwerte freizugeben. Bitte das Recht vergeben (R-03).",
            f.id,
            f"freigabe:{f.id}:recht_vergeben:{bid}",
        )


def auswahlwert_freigeben(sitzung: Session, f: Freigabe, auswahlwert_id: int | None, bezeichnung: str | None) -> Auswahlwert:
    """[R-03] [P-07] Freigabe auswahlwert_anlage: Wert anlegen oder vorhandenen zuordnen, dann die
    Zielspalte in allen bezogenen Projekten setzen, sofern dort noch leer (11.3, Punkt 4)."""
    liste = f.daten.get("liste")
    ziel = f.daten.get("ziel_spalte")
    if ziel is None:  # allgemeiner Vorschlag ohne Zielspalte (11.3, Punkt 5)
        if not liste or sitzung.get(Auswahlliste, liste) is None:
            raise ApiFehler(422, "vorschlag_ungueltig", "Der Vorschlag ist unvollständig oder ungültig.", {"liste": liste})
    elif ziel not in ZIEL_SPALTEN or ZIEL_SPALTEN[ziel][0] != liste:
        raise ApiFehler(422, "vorschlag_ungueltig", "Der Vorschlag ist unvollständig oder ungültig.", {"ziel_spalte": ziel, "liste": liste})
    if auswahlwert_id is not None:
        wert = sitzung.get(Auswahlwert, auswahlwert_id)
        if wert is None or wert.liste != liste or not wert.aktiv:
            raise ApiFehler(
                422, "auswahlwert_unbekannt", "Dieser Wert ist in der Auswahlliste nicht vorhanden.", {"feld": "auswahlwert_id", "liste": liste, "wert": auswahlwert_id}
            )
    else:
        name = _text(bezeichnung) or f.daten.get("bezeichnung")
        if not _text(name):
            raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", {"feld": "bezeichnung"})
        wert = auswahlwert_anlegen(sitzung, liste, name)
    ids = [i for i in [f.bezug_id, *(f.daten.get("weitere_bezuege") or [])] if i is not None]
    if ziel is not None and ids and f.bezug_tabelle == "projekt":
        spalte = ZIEL_SPALTEN[ziel][1]
        sitzung.execute(
            update(Projekt).where(Projekt.id.in_(ids), spalte.is_(None)).values({spalte: wert.id}).execution_options(synchronize_session="fetch")
        )
    return wert


def offene_mitbewerber_vorschlaege(sitzung: Session, projekt_ids: list[int]) -> dict[int, Freigabe]:
    """Offene Freigaben für Mitbewerber je Projekt (Bezug oder weitere_bezuege)."""
    if not projekt_ids:
        return {}
    ergebnis: dict[int, Freigabe] = {}
    offene = sitzung.scalars(
        select(Freigabe)
        .where(Freigabe.typ == "auswahlwert_anlage", Freigabe.status == "offen", Freigabe.daten["ziel_spalte"].astext == "mitbewerber_id")
        .order_by(Freigabe.id)
    )
    gesucht = set(projekt_ids)
    for f in offene:
        for pid in [f.bezug_id, *(f.daten.get("weitere_bezuege") or [])]:
            if pid in gesucht:
                ergebnis.setdefault(pid, f)
    return ergebnis


def heute(sitzung: Session) -> date:
    return sitzung.scalar(select(func.current_date()))
