"""Abgleich der CRM-Aufgaben und -Termine mit dem Outlook-Kalender [P-15] [T-06] (docs/architektur.md 11.7).

* Nur Aufgaben/Termine des CRM, deren Verantwortlicher Outlook verbunden hat; ein Termin wird ein
  Kalendereintrag, eine Aufgabe mit faellig_am ein ganztägiger Eintrag; ohne Datum kein Abgleich.
  Termine, die nur in Outlook entstehen, kommen nicht ins CRM.
* Im CRM geändert: geaendert_am > outlook_sync_am. In Outlook geändert: anderer changeKey.
  Beide geändert: die jüngere Änderung gewinnt (lastModifiedDateTime gegen geaendert_am), Hinweis an den
  Verantwortlichen (kal_konflikt:{aufgabe}:{changeKey}). Gewinnt Outlook, hält das Protokoll den alten
  CRM-Stand; gewinnt das CRM, steht der überschriebene Outlook-Stand im Hinweis.
* outlook_sync_am = now() immer in derselben Anweisung wie die übrigen Änderungen (gleiche
  Transaktionszeit wie geaendert_am aus dem Zeitstempel-Trigger), sonst gälte der Abgleich selbst als
  CRM-Änderung. Ein reiner Abgleich erzeugt so keinen Protokolleintrag (Trigger blendet outlook_sync_am,
  outlook_aenderung, geaendert_am, geaendert_von aus); das erste Verknüpfen (outlook_event_id) wird
  einmal protokolliert, weil das Nachholen von Löschungen diese Spalte aus dem Protokoll liest.
* Löschen im CRM bzw. Wechsel des Verantwortlichen: die API löscht direkt nach dem Commit
  (eintrag_loeschen); schlägt das fehl, holt der Abgleich es nach: Protokoll seit
  benutzer_verbindung.kalender_nachgeholt_bis (sonst verbunden_am) minus 15 Minuten Überlappung; ein
  Eintrag, den es nicht mehr gibt, gilt als gelöscht. Der Stand wird nur bei vollem Erfolg auf die
  Startzeit des Laufs gesetzt (11.11, Punkt 2).
* In Outlook gelöscht: Verknüpfung leeren (outlook_event_id, outlook_aenderung = NULL, outlook_sync_am =
  now()); neu eingetragen wird erst nach einer fachlichen Änderung im CRM (11.11, Punkt 1, ohne Merker).
"""

import logging
from dataclasses import asdict, dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from app.config import einstellungen
from app.integrationen.m365 import Termin, TerminDaten, m365_adapter
from app.modelle import Aufgabe, BenutzerVerbindung

log = logging.getLogger("ecocan.kalender")
DIENST = "microsoft365"
# Überlappung beim Nachholen: fängt Transaktionen ab, die erst nach dem letzten Lauf festgeschrieben wurden
NACHHOLEN_UEBERLAPPUNG_MINUTEN = 15


@dataclass
class KalenderErgebnis:
    angelegt: int = 0
    aktualisiert: int = 0
    uebernommen: int = 0
    konflikte: int = 0
    in_outlook_geloescht: int = 0
    geloescht_nachgeholt: int = 0

    def als_dict(self) -> dict:
        return asdict(self)


def _zone() -> ZoneInfo:
    return ZoneInfo(einstellungen().zeitzone)


def termin_daten(a: Aufgabe) -> TerminDaten | None:
    """CRM -> Outlook. None = nicht abzugleichen (kein Datum)."""
    if a.art == "termin" and a.beginn is not None:
        return TerminDaten(titel=a.titel, beschreibung=a.beschreibung, ort=a.ort, ganztaegig=False, beginn=a.beginn,
                           ende=a.ende, crm_ref=f"aufgabe:{a.id}")
    if a.faellig_am is not None:
        return TerminDaten(titel=a.titel, beschreibung=a.beschreibung, ort=a.ort, ganztaegig=True, datum=a.faellig_am,
                           crm_ref=f"aufgabe:{a.id}")
    return None


def _aus_outlook(a: Aufgabe, t: Termin) -> dict:
    """Outlook -> CRM (nur fachliche Felder)."""
    werte = {"titel": (t.titel or "").strip() or a.titel, "beschreibung": t.beschreibung, "ort": t.ort}
    if a.art == "termin":
        if t.ganztaegig and t.datum is not None:
            werte["beginn"] = datetime.combine(t.datum, time(0, 0), _zone())
            werte["ende"] = None
        else:
            werte["beginn"], werte["ende"] = t.beginn or a.beginn, t.ende
    else:
        werte["faellig_am"] = t.datum or (t.beginn.astimezone(_zone()).date() if t.beginn else a.faellig_am)
    return werte


def _stand_text(t: Termin) -> str:
    wann = t.datum.strftime("%d.%m.%Y") if t.datum else (t.beginn.astimezone(_zone()).strftime("%d.%m.%Y %H:%M") if t.beginn else "–")
    return f"„{t.titel or ''}“, {wann}" + (f", Ort {t.ort}" if t.ort else "")


def _hinweis(sitzung: Session, benutzer_id: int, art: str, titel: str, text_: str, aufgabe_id: int, schluessel: str) -> None:
    from app.fristen_dienst import _einfuegen

    _einfuegen(sitzung, benutzer_id=benutzer_id, art=art, titel=titel, text=text_, bezug_tabelle="aufgabe", bezug_id=aufgabe_id, schluessel=schluessel)


def _setzen(sitzung: Session, aufgabe_id: int, **werte) -> None:
    """Eine Anweisung mit outlook_sync_am = now() (11.7), sofort festgeschrieben: Nach einem erfolgreichen
    Schreiben in Outlook darf ein späterer Fehler die Verknüpfung nicht zurückrollen (sonst Doppeleinträge)."""
    sitzung.execute(
        update(Aufgabe).where(Aufgabe.id == aufgabe_id).values(**werte, outlook_sync_am=func.now()).execution_options(synchronize_session=False)
    )
    sitzung.commit()


def _nachholen(sitzung: Session, adapter, verbindung: BenutzerVerbindung, e: KalenderErgebnis) -> None:
    """Löschungen im alten Kalender nachholen: Aufgabe gelöscht oder Verantwortlicher gewechselt (11.11, Punkt 2).
    Eine Ausnahme (nicht erreichbar, nicht eingerichtet) bricht ab; der Stand bleibt dann unverändert."""
    start = sitzung.scalar(select(func.clock_timestamp()))
    ab = verbindung.kalender_nachgeholt_bis or verbindung.verbunden_am
    zeilen = sitzung.execute(
        text(
            "SELECT DISTINCT alt ->> 'outlook_event_id' FROM aenderungsprotokoll "
            "WHERE tabelle = 'aufgabe' AND (alt ->> 'outlook_event_id') IS NOT NULL "
            "AND zeitpunkt > CAST(:ab AS timestamptz) - make_interval(mins => :ueberlappung) "
            "AND (alt ->> 'verantwortlich_id')::bigint = :b "
            "AND (aktion = 'DELETE' OR (aktion = 'UPDATE' AND (neu ->> 'verantwortlich_id') IS DISTINCT FROM (alt ->> 'verantwortlich_id')))"
        ),
        {"ab": ab, "ueberlappung": NACHHOLEN_UEBERLAPPUNG_MINUTEN, "b": verbindung.benutzer_id},
    ).scalars().all()
    try:
        for event_id in zeilen:
            if sitzung.scalar(select(Aufgabe.id).where(Aufgabe.outlook_event_id == event_id)) is not None:
                continue  # wieder verknüpft (sollte nicht vorkommen)
            if adapter.termin_loeschen(verbindung.konto, event_id):
                e.geloescht_nachgeholt += 1
    except Exception:  # noqa: BLE001
        log.warning("Nachholen der Outlook-Löschungen für %s abgebrochen; nächster Lauf versucht es erneut", verbindung.konto)
        return
    verbindung.kalender_nachgeholt_bis = start
    sitzung.commit()


def abgleichen(sitzung: Session, verbindung: BenutzerVerbindung) -> KalenderErgebnis:
    """[P-15] Kalender eines verbundenen Kontos in beiden Richtungen abgleichen (mit commit)."""
    adapter = m365_adapter()
    e = KalenderErgebnis()
    bid, konto = verbindung.benutzer_id, verbindung.konto
    _nachholen(sitzung, adapter, verbindung, e)

    # 1. Änderungen aus Outlook
    termine, delta = adapter.kalender_abgleichen(konto, verbindung.delta_kalender)
    erledigt: set[int] = set()
    for t in termine:
        a = sitzung.scalars(select(Aufgabe).where(Aufgabe.outlook_event_id == t.event_id, Aufgabe.verantwortlich_id == bid)).first()
        if a is None:
            continue  # Eintrag nur in Outlook: kommt nicht ins CRM
        aid, titel = a.id, a.titel
        if t.geloescht:
            _hinweis(sitzung, bid, "kalender_geloescht", f"In Outlook gelöscht: {titel}",
                     "Der Kalendereintrag wurde in Outlook gelöscht. Die Aufgabe bleibt im CRM. Sie wird erst wieder in Outlook "
                     "eingetragen, wenn sie im CRM geändert wird.", aid, f"kal_geloescht:{aid}:{t.event_id}")
            _setzen(sitzung, aid, outlook_event_id=None, outlook_aenderung=None)
            e.in_outlook_geloescht += 1
            erledigt.add(aid)
            continue
        if t.change_key == a.outlook_aenderung:
            continue  # eigene Änderung, schon bekannt
        crm_geaendert = a.outlook_sync_am is None or a.geaendert_am > a.outlook_sync_am
        if crm_geaendert:
            e.konflikte += 1
            outlook_juenger = t.geaendert_am is not None and t.geaendert_am > a.geaendert_am
            if outlook_juenger:
                werte = {**_aus_outlook(a, t), "outlook_aenderung": t.change_key}
                gewinner = "Die Änderung aus Outlook ist jünger und wurde übernommen; der vorige CRM-Stand steht im Änderungsprotokoll."
            else:
                daten = termin_daten(a)
                neu = adapter.termin_schreiben(konto, a.outlook_event_id, daten) if daten else None
                werte = {"outlook_event_id": neu.event_id, "outlook_aenderung": neu.change_key} if neu else {"outlook_aenderung": t.change_key}
                gewinner = f"Die Änderung im CRM ist jünger und wurde nach Outlook geschrieben. Überschriebener Outlook-Stand: {_stand_text(t)}."
            # Hinweis zusammen mit der Änderung festschreiben (_setzen committet)
            _hinweis(sitzung, bid, "kalender_konflikt", f"Kalenderkonflikt: {titel}",
                     f"Die Aufgabe wurde im CRM und in Outlook geändert. {gewinner}", aid, f"kal_konflikt:{aid}:{t.change_key}")
            _setzen(sitzung, aid, **werte)
        else:
            _setzen(sitzung, aid, **_aus_outlook(a, t), outlook_aenderung=t.change_key)
            e.uebernommen += 1
        erledigt.add(aid)
    verbindung.delta_kalender = delta
    sitzung.commit()

    # 2. Änderungen aus dem CRM
    offen_neu = (
        Aufgabe.outlook_event_id.is_(None)
        & Aufgabe.erledigt_am.is_(None)
        & or_(Aufgabe.faellig_am.is_not(None), Aufgabe.beginn.is_not(None))
        & (Aufgabe.outlook_sync_am.is_(None) | (Aufgabe.geaendert_am > Aufgabe.outlook_sync_am))
    )
    geaendert = Aufgabe.outlook_event_id.is_not(None) & (Aufgabe.outlook_sync_am.is_(None) | (Aufgabe.geaendert_am > Aufgabe.outlook_sync_am))
    for a in sitzung.scalars(select(Aufgabe).where(Aufgabe.verantwortlich_id == bid, or_(offen_neu, geaendert)).order_by(Aufgabe.id)).all():
        if a.id in erledigt:
            continue
        daten = termin_daten(a)
        if daten is None:
            continue
        neu = adapter.termin_schreiben(konto, a.outlook_event_id, daten)
        if a.outlook_event_id is None or neu.event_id != a.outlook_event_id:
            e.angelegt += 1
        else:
            e.aktualisiert += 1
        _setzen(sitzung, a.id, outlook_event_id=neu.event_id, outlook_aenderung=neu.change_key)
    sitzung.commit()
    log.info("Kalender-Abgleich %s: %s", konto, e.als_dict())
    return e


def alle_abgleichen(sitzung: Session) -> list[dict]:
    """Worker: alle verbundenen Konten; ein Fehler in einem Konto hält die anderen nicht auf."""
    aus = []
    for v in sitzung.scalars(select(BenutzerVerbindung).where(BenutzerVerbindung.dienst == DIENST)).all():
        try:
            aus.append({"benutzer_id": v.benutzer_id, **abgleichen(sitzung, v).als_dict()})
        except Exception:  # noqa: BLE001
            sitzung.rollback()
            log.exception("Kalender-Abgleich fehlgeschlagen für Benutzer %s", v.benutzer_id)
    return aus


def eintrag_loeschen(sitzung: Session, benutzer_id: int, event_id: str | None) -> bool:
    """Nach dem Commit von DELETE /aufgaben bzw. Wechsel des Verantwortlichen: Eintrag im Kalender des
    (alten) Verantwortlichen löschen. Fehler werden geschluckt; der Abgleich-Job holt nach."""
    if not event_id:
        return False
    v = sitzung.get(BenutzerVerbindung, (benutzer_id, DIENST))
    if v is None:
        return False
    try:
        return bool(m365_adapter().termin_loeschen(v.konto, event_id))
    except Exception:  # noqa: BLE001 – Outlook nicht erreichbar oder nicht eingerichtet
        log.warning("Outlook-Eintrag %s konnte nicht gelöscht werden; der Abgleich holt das nach", event_id)
        return False
