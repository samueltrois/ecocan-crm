"""Erinnerungen des Workers: Wiedervorlagen [P-08], Ausschreibungsfristen [P-12], Förderfristen [P-17]
und Garantieablauf je Lieferung [P-18] (vorbereitet, Lieferungen gibt es ab Block B).

Jede Benachrichtigung hat einen eindeutigen `schluessel` (benachrichtigung.schluessel UNIQUE);
eingefügt wird mit ON CONFLICT DO NOTHING. Mehrfaches Ausführen am selben Stichtag erzeugt
daher keine Dubletten. Der Stichtag ist ein Parameter (Tests mit festem Datum), Standard: heute.
"""

from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

EINFUEGEN = text(
    "INSERT INTO benachrichtigung (benutzer_id, art, titel, text, bezug_tabelle, bezug_id, schluessel) "
    "VALUES (:benutzer_id, :art, :titel, :text, :bezug_tabelle, :bezug_id, :schluessel) "
    "ON CONFLICT (schluessel) DO NOTHING RETURNING id"
)


def _einfuegen(sitzung: Session, **werte) -> bool:
    return sitzung.execute(EINFUEGEN, werte).first() is not None


def _einstellung_int(sitzung: Session, schluessel: str) -> int | None:
    wert = sitzung.execute(text("SELECT wert #>> '{}' FROM einstellung WHERE schluessel = :s"), {"s": schluessel}).scalar()
    try:
        return None if wert is None else int(wert)
    except ValueError:
        return None


def stichtag_oder_heute(sitzung: Session, stichtag: date | None) -> date:
    return stichtag or sitzung.execute(text("SELECT current_date")).scalar_one()


def wiedervorlagen_pruefen(sitzung: Session, stichtag: date | None = None) -> dict:
    """[P-08] Je Verkäufer eine Benachrichtigung über fällige Wiedervorlagen (Schlüssel
    wv_faellig:{benutzer}:{stichtag}); Warnung an alle aktiven Personen mit bericht.empfangen, wenn
    stichtag - wiedervorlage_am > einstellung.wiedervorlage_warnung_tage (Schlüssel
    wv_warnung:{projekt}:{wiedervorlage_am}:{empfaenger}, docs/architektur.md 11.2).
    Grundlage ist v_wiedervorlage (nur offene Projekte); überfällig wird gegen den Stichtag gerechnet."""
    tag = stichtag_oder_heute(sitzung, stichtag)
    faellige = sitzung.execute(
        text(
            "SELECT w.verantwortlich_id, count(*) AS anzahl, count(*) FILTER (WHERE w.wiedervorlage_am < :t) AS ueberfaellig "
            "FROM v_wiedervorlage w JOIN benutzer b ON b.id = w.verantwortlich_id AND b.aktiv "
            "WHERE w.wiedervorlage_am <= :t GROUP BY w.verantwortlich_id ORDER BY w.verantwortlich_id"
        ),
        {"t": tag},
    ).all()
    neu_faellig = 0
    for bid, anzahl, ueberfaellig in faellige:
        titel = "1 Wiedervorlage fällig" if anzahl == 1 else f"{anzahl} Wiedervorlagen fällig"
        text_ = f"Stand {tag:%d.%m.%Y}: {anzahl} fällig, davon {ueberfaellig} überfällig. Liste: Meine Wiedervorlagen."
        neu_faellig += _einfuegen(
            sitzung, benutzer_id=bid, art="wiedervorlage_faellig", titel=titel, text=text_,
            bezug_tabelle=None, bezug_id=None, schluessel=f"wv_faellig:{bid}:{tag.isoformat()}",
        )

    neu_warnungen = 0
    tage = _einstellung_int(sitzung, "wiedervorlage_warnung_tage")
    if tage is not None:
        ueber = sitzung.execute(
            text(
                "SELECT w.projekt_id, w.nummer, w.name, w.wiedervorlage_am, u.kuerzel "
                "FROM v_wiedervorlage w LEFT JOIN benutzer u ON u.id = w.verantwortlich_id "
                "WHERE w.wiedervorlage_am IS NOT NULL AND (:t - w.wiedervorlage_am) > :tage ORDER BY w.wiedervorlage_am, w.projekt_id"
            ),
            {"t": tag, "tage": tage},
        ).all()
        empfaenger = list(
            sitzung.execute(
                text(
                    "SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id "
                    "WHERE r.recht_code = 'bericht.empfangen' AND b.aktiv ORDER BY b.id"
                )
            ).scalars()
        )
        for pid, nummer, name, wv_am, kuerzel in ueber:
            seit = (tag - wv_am).days
            for eid in empfaenger:
                neu_warnungen += _einfuegen(
                    sitzung, benutzer_id=eid, art="wiedervorlage_ueberfaellig",
                    titel=f"Wiedervorlage überfällig: {nummer} {name}",
                    text=f"Die Wiedervorlage vom {wv_am:%d.%m.%Y} ist seit {seit} Tagen überfällig (Verantwortlich: {kuerzel or '–'}).",
                    bezug_tabelle="projekt", bezug_id=pid, schluessel=f"wv_warnung:{pid}:{wv_am.isoformat()}:{eid}",
                )
    return {"faellig": neu_faellig, "warnungen": neu_warnungen}


def ausschreibungen_pruefen(sitzung: Session, stichtag: date | None = None) -> int:
    """[P-12] Erinnerung an den Verantwortlichen des Projekts, sobald Fristdatum - Stichtag <= n für ein
    n aus erinnerung_tage_vorher. Bei mehreren erreichten Stufen nur die kleinste (ausgefallener Lauf).
    Nicht nach Abgabe, nicht nach der Frist. Schlüssel ausschreibung:{id}:{frist_datum}:{n}:{empfaenger}."""
    tag = stichtag_oder_heute(sitzung, stichtag)
    zeilen = sitzung.execute(
        text(
            "SELECT a.id, a.bezeichnung, a.abgabefrist, a.abgabefrist::date AS frist, a.erinnerung_tage_vorher, "
            "p.verantwortlich_id, p.nummer, p.name "
            "FROM ausschreibung a JOIN projekt p ON p.id = a.projekt_id JOIN benutzer b ON b.id = p.verantwortlich_id AND b.aktiv "
            "WHERE a.abgegeben_am IS NULL AND a.abgabefrist::date >= :t ORDER BY a.abgabefrist, a.id"
        ),
        {"t": tag},
    ).all()
    neu = 0
    for aid, bezeichnung, frist_zeit, frist, stufen, bid, nummer, name in zeilen:
        rest = (frist - tag).days
        erreicht = [n for n in (stufen or []) if rest <= n]
        if not erreicht:
            continue
        n = min(erreicht)
        wann = "heute" if rest == 0 else ("morgen" if rest == 1 else f"in {rest} Tagen")
        neu += _einfuegen(
            sitzung, benutzer_id=bid, art="ausschreibung_frist",
            titel=f"Abgabefrist {wann}: {bezeichnung}",
            text=f"Ausschreibung „{bezeichnung}“ zu {nummer} {name}: Abgabe bis {frist:%d.%m.%Y}.",
            bezug_tabelle="ausschreibung", bezug_id=aid, schluessel=f"ausschreibung:{aid}:{frist.isoformat()}:{n}:{bid}",
        )
    return neu


# Startwerte (API-Vertrag Block P, Scheibe C): Vorlauf wie bei Ausschreibungen, Garantie 30 Tage vorher
FOERDERUNG_VORLAUF_TAGE = (7, 2)
GARANTIE_VORLAUF_TAGE = 30


def foerderungen_pruefen(sitzung: Session, stichtag: date | None = None) -> int:
    """[P-17] Erinnerung an den Verantwortlichen des Projekts an die aktive Frist (Antrag bei geplant,
    Nachweis bei beantragt/bewilligt), sobald Frist - Stichtag <= n für n aus FOERDERUNG_VORLAUF_TAGE
    (nur die kleinste erreichte Stufe), nicht nach der Frist.
    Schlüssel foerderung:{id}:{antrag|nachweis}:{frist}:{n}:{empfaenger}."""
    tag = stichtag_oder_heute(sitzung, stichtag)
    zeilen = sitzung.execute(
        text(
            "SELECT f.id, f.status, f.frist_antrag, f.frist_nachweis, w.bezeichnung, p.verantwortlich_id, p.nummer, p.name "
            "FROM foerderung f JOIN projekt p ON p.id = f.projekt_id JOIN auswahlwert w ON w.id = f.programm_id "
            "JOIN benutzer b ON b.id = p.verantwortlich_id AND b.aktiv "
            "WHERE f.status IN ('geplant', 'beantragt', 'bewilligt') ORDER BY f.id"
        )
    ).all()
    neu = 0
    for fid, status, frist_antrag, frist_nachweis, programm, bid, nummer, name in zeilen:
        if status == "geplant":
            art, frist = "antrag", frist_antrag
        else:
            art, frist = "nachweis", frist_nachweis
        if frist is None or frist < tag:
            continue
        rest = (frist - tag).days
        erreicht = [n for n in FOERDERUNG_VORLAUF_TAGE if rest <= n]
        if not erreicht:
            continue
        n = min(erreicht)
        wann = "heute" if rest == 0 else ("morgen" if rest == 1 else f"in {rest} Tagen")
        was = "Antragsfrist" if art == "antrag" else "Nachweisfrist"
        neu += _einfuegen(
            sitzung, benutzer_id=bid, art="foerderung_frist",
            titel=f"{was} {wann}: {programm}",
            text=f"Förderung „{programm}“ zu {nummer} {name}: {was} bis {frist:%d.%m.%Y}.",
            bezug_tabelle="foerderung", bezug_id=fid, schluessel=f"foerderung:{fid}:{art}:{frist.isoformat()}:{n}:{bid}",
        )
    return neu


def garantie_pruefen(sitzung: Session, stichtag: date | None = None) -> int:
    """[P-18] Erinnerung vor Ablauf der Garantie einer Lieferung (Ende = garantie_bis, sonst lieferdatum +
    garantie_monate; so bleibt es richtig, falls garantie_bis mit Block B eine generierte Spalte wird, 11.5),
    sobald das Ende in GARANTIE_VORLAUF_TAGE Tagen oder weniger erreicht ist, an den Verantwortlichen des
    Projekts der Lieferung, sonst an den Verkäufer der Bestellung. Schlüssel garantie:{lieferung}:{ende}:{empfaenger}."""
    tag = stichtag_oder_heute(sitzung, stichtag)
    zeilen = sitzung.execute(
        text(
            "SELECT x.id, x.ende, x.empfaenger, x.lieferschein_nr, x.nummer, x.projekt FROM ("
            "  SELECT l.id, coalesce(l.garantie_bis, (l.lieferdatum + make_interval(months => l.garantie_monate))::date) AS ende, "
            "         coalesce(p.verantwortlich_id, bs.verkaeufer_id) AS empfaenger, l.lieferschein_nr, bs.nummer, "
            "         p.nummer || ' ' || p.name AS projekt "
            "  FROM lieferung l JOIN bestellung bs ON bs.id = l.bestellung_id LEFT JOIN projekt p ON p.id = coalesce(l.projekt_id, bs.projekt_id)"
            ") x JOIN benutzer b ON b.id = x.empfaenger AND b.aktiv "
            "WHERE x.ende IS NOT NULL AND x.ende >= :t AND x.ende - :t <= :vorlauf ORDER BY x.ende, x.id"
        ),
        {"t": tag, "vorlauf": GARANTIE_VORLAUF_TAGE},
    ).all()
    neu = 0
    for lid, ende, bid, lieferschein, bestellnummer, projekt in zeilen:
        rest = (ende - tag).days
        bezug = f"Lieferung {lieferschein or lid} zu Bestellung {bestellnummer}" + (f" ({projekt})" if projekt else "")
        neu += _einfuegen(
            sitzung, benutzer_id=bid, art="garantie_ablauf",
            titel=f"Garantie läuft in {rest} Tagen ab" if rest > 1 else ("Garantie läuft morgen ab" if rest == 1 else "Garantie läuft heute ab"),
            text=f"{bezug}: Garantie bis {ende:%d.%m.%Y}.",
            bezug_tabelle="lieferung", bezug_id=lid, schluessel=f"garantie:{lid}:{ende.isoformat()}:{bid}",
        )
    return neu
