"""KI-Bewertung der Abschlusschance [P-19] (docs/architektur.md 11.8).

* Schreibt nur ki_wahrscheinlichkeit_pct, ki_begruendung und ki_bewertet_am = now() in EINER Anweisung.
  Der Zeitstempel-Trigger setzt geaendert_am auf dieselbe Transaktionszeit; die eigene Bewertung löst
  daher keine neue aus. wahrscheinlichkeit_pct (Schätzung des Verkäufers) wird nie geändert.
* An den Adapter gehen nur Kennzahlen ohne Namen (Datenschutz).
* Letzter Kontakt und Kontakte in 90 Tagen ohne Einträge mit quelle = system (automatische Nachfass-Mail ist
  kein Kontakt, 12.16). quelle ist NOT NULL, daher reicht <>.
* Nachts nur Pipeline-Projekte (Anfrage bis Verhandlung), die nie bewertet wurden oder seit der letzten
  Bewertung geändert wurden (jüngerer Wert aus projekt.geaendert_am und letztem Verlaufseintrag);
  nur wenn einstellung.ki_bewertung_nachts = true.
"""

import logging
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.ki import KiKontext, ProjektKennzahlen, ki_adapter

log = logging.getLogger("ecocan.ki")

KENNZAHLEN = text(
    "SELECT ph.code AS phase, (current_date - p.phase_seit) AS tage_in_phase, "
    "  (SELECT current_date - max(v.zeitpunkt)::date FROM verlaufseintrag v WHERE v.projekt_id = p.id AND v.quelle <> 'system') AS tage_kontakt, "
    "  (SELECT count(*) FROM verlaufseintrag v WHERE v.projekt_id = p.id AND v.quelle <> 'system' "
    "     AND v.zeitpunkt >= now() - interval '90 days') AS kontakte_90, "
    "  greatest(0, current_date - p.wiedervorlage_am) AS wv_ueberfaellig, "
    "  p.budgetpreis IS NOT NULL AS budget, "
    "  EXISTS (SELECT 1 FROM ausschreibung a WHERE a.projekt_id = p.id AND a.abgegeben_am IS NULL) AS ausschreibung "
    "FROM projekt p JOIN auswahlwert ph ON ph.id = p.phase_id WHERE p.id = :id"
)


def kennzahlen(sitzung: Session, projekt_id: int) -> ProjektKennzahlen:
    z = sitzung.execute(KENNZAHLEN, {"id": projekt_id}).mappings().one()
    return ProjektKennzahlen(
        phase=z["phase"], tage_in_phase=int(z["tage_in_phase"] or 0), tage_seit_letztem_kontakt=z["tage_kontakt"],
        kontakte_90_tage=int(z["kontakte_90"]), wiedervorlage_ueberfaellig_tage=int(z["wv_ueberfaellig"] or 0),
        budget_vorhanden=bool(z["budget"]), offene_ausschreibung=bool(z["ausschreibung"]),
    )


def bewerten(sitzung: Session, projekt_id: int) -> None:
    """[P-19] Ein Projekt bewerten (ohne commit). AdapterNichtKonfiguriert geht an den Aufrufer (API: 503)."""
    heute: date = sitzung.execute(text("SELECT current_date")).scalar_one()
    ergebnis = ki_adapter().abschlusschance(kennzahlen(sitzung, projekt_id), KiKontext(heute=heute))
    pct = max(0, min(100, int(ergebnis.pct)))
    sitzung.execute(
        text("UPDATE projekt SET ki_wahrscheinlichkeit_pct = :pct, ki_begruendung = :b, ki_bewertet_am = now() WHERE id = :id"),
        {"pct": pct, "b": (ergebnis.begruendung or "").strip() or None, "id": projekt_id},
    )


def nachts_aktiv(sitzung: Session) -> bool:
    wert = sitzung.execute(text("SELECT wert #>> '{}' FROM einstellung WHERE schluessel = 'ki_bewertung_nachts'")).scalar()
    return wert == "true"


def faellige_projekte(sitzung: Session) -> list[int]:
    return list(
        sitzung.execute(
            text(
                "SELECT f.projekt_id FROM v_projekt_forecast f JOIN projekt p ON p.id = f.projekt_id "
                "WHERE f.ist_pipeline AND (p.ki_bewertet_am IS NULL OR p.ki_bewertet_am < greatest(p.geaendert_am, "
                "  (SELECT max(greatest(v.erstellt_am, v.geaendert_am)) FROM verlaufseintrag v WHERE v.projekt_id = p.id))) "
                "ORDER BY f.projekt_id"
            )
        ).scalars()
    )


def nachts_bewerten(sitzung: Session) -> dict:
    """[P-19] Nächtlicher Lauf; jedes Projekt in eigener Transaktion, ein Fehler hält die anderen nicht auf."""
    if not nachts_aktiv(sitzung):
        return {"aktiv": False, "bewertet": 0, "fehler": 0}
    bewertet = fehler = 0
    for pid in faellige_projekte(sitzung):
        try:
            bewerten(sitzung, pid)
            sitzung.commit()
            bewertet += 1
        except AdapterNichtKonfiguriert as e:
            sitzung.rollback()
            log.warning("KI-Bewertung übersprungen: %s", e.meldung)
            return {"aktiv": True, "bewertet": bewertet, "fehler": fehler, "hinweis": "ki_nicht_konfiguriert"}
        except Exception:  # noqa: BLE001
            sitzung.rollback()
            fehler += 1
            log.exception("KI-Bewertung fehlgeschlagen für Projekt %s", pid)
    return {"aktiv": True, "bewertet": bewertet, "fehler": fehler}
