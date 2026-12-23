"""Änderungsprotokoll [T-06].

Geschrieben wird ausschließlich per Datenbank-Trigger protokoll_schreiben()
(backend/schema.sql, Abschnitt 17/18). Die API sorgt nur dafür, dass je Transaktion
app.benutzer_id und app.kanal gesetzt sind (siehe app.db.kontext_setzen).

Kanäle: web (Browser-Sitzung), api (persönliches API-Token), mcp (MCP-Token),
job (Worker, Start-Admin), import (Excel-Import), integration (Telefonanlage, Website-Formular,
ohne Benutzer), abmeldung (Person meldet sich über den Link im Mailing ab, ohne Benutzer).
"""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

KANAELE = ("web", "api", "mcp", "job", "import", "integration", "abmeldung", "kunde")


def eintraege(sitzung: Session, tabelle: str, datensatz_id: int | str | None = None) -> list[dict[str, Any]]:
    """Protokolleinträge zu einer Tabelle (optional einem Datensatz), neueste zuerst."""
    sql = (
        "SELECT id, zeitpunkt, benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu "
        "FROM aenderungsprotokoll WHERE tabelle = :t"
    )
    werte: dict[str, Any] = {"t": tabelle}
    if datensatz_id is not None:
        sql += " AND datensatz_id = :d"
        werte["d"] = str(datensatz_id)
    sql += " ORDER BY id DESC"
    return [dict(z._mapping) for z in sitzung.execute(text(sql), werte)]


# [R-02] (Architektur 13.10, 14.6) EK-Felder, die ohne preise.ek_sehen aus alt/neu entfernt werden. Regel: Das Protokoll
# zeigt ein Feld nur, wenn die Lese-API desselben Datensatzes es dieser Person zeigt. Abgeleitet aus schema.sql und 0005;
# der Abdeckungstest (tests/test_r_protokoll_lesen.py) vergleicht diese Liste mit information_schema.columns.
EK_FELDER_JE_TABELLE: dict[str, tuple[str, ...]] = {
    "bestellung": ("ek_netto",),
    "lieferung": ("ek_netto",),
    "angebot_position": ("ek_einzel", "ek_gesamt", "faktor", "faktor_quelle"),   # 12.10: der Faktor verrät den EK
    "artikel": ("ek_listenpreis",),
}

# [R-02] Tabellen, deren Einträge ohne preise.ek_sehen ganz fehlen (die Tabelle besteht im Kern aus dem Faktor).
# Dazu kommt rechnung mit art = 'eingang' (Lieferantenrechnung), siehe protokoll_abfrage().
EK_TABELLEN_GANZ: tuple[str, ...] = ("aufschlagsfaktor", "projekt_faktor")

# [R-01] Einträge dieser Tabellen nur mit benutzer.verwalten (14.6). zugangstoken hat keinen Trigger, steht hier zur
# Sicherheit, falls einer dazukommt. benutzer_verbindung (Outlook-Verbindung je Person, personenbezogen) und recht
# (Rechte-Katalog) auf Wunsch des Orchestrators ebenfalls (Block R, Teil 2).
BENUTZER_TABELLEN: tuple[str, ...] = (
    "benutzer", "benutzer_recht", "rollenvorlage_recht", "zugangstoken", "benutzer_verbindung", "recht",
)

# [T-06] Objekt -> [(Tabelle, Spalte des Bezugs)] für den Reiter „Änderungen“ (14.6). Spaltennamen nur aus dieser Liste.
OBJEKT_TABELLEN: dict[str, tuple[tuple[str, str], ...]] = {
    "firma": (("firma", "id"), ("firma_typ", "firma_id")),
    "person": (("person", "id"), ("beschaeftigung", "person_id")),
    "projekt": (("projekt", "id"), ("projekt_beteiligung", "projekt_id"), ("projekt_provision", "projekt_id"),
                ("projekt_faktor", "projekt_id")),
    "angebot": (("angebot", "id"), ("angebot_position", "angebot_id")),
    "bestellung": (("bestellung", "id"), ("lieferung", "bestellung_id")),
    "lead": (("lead", "id"),),
}

# geaenderte_felder: technische Spalten zählen nicht als Änderung
NICHT_ALS_AENDERUNG = ("geaendert_am", "geaendert_von")


def ohne_ek(eintrag: dict[str, Any], darf_ek: bool) -> dict[str, Any]:
    """Protokolleintrag für die Ausgabe: ohne preise.ek_sehen fehlen die EK-Felder in alt und neu ganz [R-02].
    freigabe.daten wird wie in GET /freigaben gefiltert (freigabe_daten_filtern, 12.8)."""
    if darf_ek:
        return eintrag
    tabelle = eintrag.get("tabelle")
    felder = EK_FELDER_JE_TABELLE.get(tabelle, ())
    if not felder and tabelle != "freigabe":
        return eintrag
    aus = dict(eintrag)
    for seite in ("alt", "neu"):
        wert = aus.get(seite)
        if not isinstance(wert, dict):
            continue
        wert = {k: v for k, v in wert.items() if k not in felder}
        if tabelle == "freigabe" and "daten" in wert:
            from app.angebot_dienst import freigabe_daten_filtern  # zyklischen Import vermeiden

            wert["daten"] = freigabe_daten_filtern(wert.get("typ") or "", wert["daten"], False)
        aus[seite] = wert
    return aus


def geaenderte_felder(eintrag: dict[str, Any]) -> list[str] | None:
    """[T-06] Bei UPDATE die Schlüssel mit alt ≠ neu (nach dem Feldfilter, ohne geaendert_am/geaendert_von), sonst None."""
    if eintrag.get("aktion") != "UPDATE":
        return None
    alt = eintrag.get("alt") or {}
    neu = eintrag.get("neu") or {}
    schluessel = sorted(set(alt) | set(neu))
    return [k for k in schluessel if k not in NICHT_ALS_AENDERUNG and alt.get(k) != neu.get(k)]


def protokoll_abfrage(
    sitzung: Session,
    *,
    darf_ek: bool,
    darf_benutzer: bool,
    objekt: str | None = None,
    objekt_id: int | None = None,
    tabelle: str | None = None,
    datensatz_id: str | None = None,
    benutzer_id: int | None = None,
    kanaele: list[str] | None = None,
    aktion: str | None = None,
    von: Any = None,
    bis: Any = None,
    seite: int = 1,
    pro_seite: int = 50,
) -> tuple[list[dict[str, Any]], int]:
    """[T-06] [R-01] [R-02] Einträge (neueste zuerst) und Gesamtzahl. Ganze Einträge filtert SQL, damit gesamt und
    das Seitenblättern stimmen; Felder filtert ohne_ek() danach."""
    bedingungen: list[str] = []
    werte: dict[str, Any] = {}
    if objekt is not None:
        teile = []
        for i, (t, spalte) in enumerate(OBJEKT_TABELLEN[objekt]):
            teile.append(f"(tabelle = :ot{i} AND coalesce(neu, alt) ->> '{spalte}' = :oid)")
            werte[f"ot{i}"] = t
        werte["oid"] = str(objekt_id)
        bedingungen.append("(" + " OR ".join(teile) + ")")
    if tabelle is not None:
        bedingungen.append("tabelle = :tabelle")
        werte["tabelle"] = tabelle
    if datensatz_id is not None:
        bedingungen.append("datensatz_id = :datensatz_id")
        werte["datensatz_id"] = str(datensatz_id)
    if benutzer_id is not None:
        bedingungen.append("benutzer_id = :benutzer_id")
        werte["benutzer_id"] = benutzer_id
    if kanaele:
        kanal_teile = []
        echte = [k for k in kanaele if k != "ohne"]
        if echte:
            kanal_teile.append("kanal = ANY(:kanaele)")
            werte["kanaele"] = echte
        if "ohne" in kanaele:
            kanal_teile.append("kanal IS NULL")
        bedingungen.append("(" + " OR ".join(kanal_teile) + ")")
    if aktion is not None:
        bedingungen.append("aktion = :aktion")
        werte["aktion"] = aktion
    # von/bis: Kalendertage in Europe/Vienna (Sitzungs-Zeitzone, app.db), inklusiv
    if von is not None:
        bedingungen.append("zeitpunkt >= CAST(:von AS date)")
        werte["von"] = von
    if bis is not None:
        bedingungen.append("zeitpunkt < CAST(:bis AS date) + 1")
        werte["bis"] = bis
    if not darf_benutzer:
        bedingungen.append("tabelle <> ALL(:benutzer_tabellen)")
        werte["benutzer_tabellen"] = list(BENUTZER_TABELLEN)
    if not darf_ek:
        bedingungen.append("tabelle <> ALL(:ek_tabellen)")
        werte["ek_tabellen"] = list(EK_TABELLEN_GANZ)
        # Lieferantenrechnung: art = 'eingang' in alt oder neu (coalesce, damit ein fehlendes alt/neu nicht NULL ergibt)
        bedingungen.append(
            "NOT (tabelle = 'rechnung' AND (coalesce(alt ->> 'art', '') = 'eingang' OR coalesce(neu ->> 'art', '') = 'eingang'))"
        )
    wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
    gesamt = sitzung.execute(text("SELECT count(*) FROM aenderungsprotokoll" + wo), werte).scalar_one()
    werte["limit"] = pro_seite
    werte["offset"] = (seite - 1) * pro_seite
    zeilen = sitzung.execute(
        text(
            "SELECT id, zeitpunkt, benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu FROM aenderungsprotokoll"
            + wo + " ORDER BY id DESC LIMIT :limit OFFSET :offset"
        ),
        werte,
    )
    return [ohne_ek(dict(z._mapping), darf_ek) for z in zeilen], int(gesamt)


def protokollierte_tabellen(sitzung: Session, *, darf_ek: bool, darf_benutzer: bool) -> list[str]:
    """[T-06] Tabellen mit Protokoll-Trigger (aus information_schema.triggers), ohne die, deren Einträge die Person
    nicht sehen darf (Benutzer-Tabellen, ganz ausgeblendete EK-Tabellen). rechnung bleibt (Kundenrechnungen)."""
    tabellen = sitzung.execute(text(
        "SELECT DISTINCT event_object_table FROM information_schema.triggers "
        "WHERE trigger_schema = 'public' AND action_statement LIKE '%protokoll_schreiben%' ORDER BY 1"
    )).scalars().all()
    weg = set() if darf_benutzer else set(BENUTZER_TABELLEN)
    if not darf_ek:
        weg |= set(EK_TABELLEN_GANZ)
    return [t for t in tabellen if t not in weg]
