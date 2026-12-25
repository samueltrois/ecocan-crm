"""DSGVO je Person: Auskunft, Anonymisieren mit Schwärzen, Löschfristen [T-06] [R-02] (docs/architektur.md 14.11,
Vertrag Block R, R6).

Anonymisieren (eine Transaktion, Wartungsschalter app.dsgvo = 'schwaerzen' per SET LOCAL):
1. Originalwerte sammeln (Name, E-Mail-Adressen, Rufnummern), bevor etwas geändert wird.
2. person, beschaeftigung, anruf, email_nachricht (Adressen), freigabe.daten ändern; mailing_empfaenger hat keine eigenen
   Adress- oder Namensspalten (Adresse kommt aus beschaeftigung), seine Protokolleinträge werden mitgeschwärzt.
3. Ausgewählte Freitext-Treffer schwärzen (Name, E-Mail-Adressen, Rufnummern -> „[geschwärzt]“).
4. dsgvo_vorgang (loeschung) anlegen – vor dem Schwärzen des Protokolls, damit auch sein Eintrag im Umfang liegt.
5. Zuletzt in aenderungsprotokoll alle Einträge der geänderten Datensätze schwärzen, auch die aus 2 bis 4.

Belege mit Aufbewahrungspflicht (Angebote, Bestellungen, Rechnungen, E-Mail-Inhalte) bleiben unverändert (Frage 44).

Tabellen- und Spaltennamen im SQL stammen nur aus den festen Listen dieses Moduls (FREITEXT_FELDER,
PROTOKOLL_SCHLUESSEL), nie aus der Eingabe; die Anweisungen werden beim Laden des Moduls gebaut.
"""

import json
import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ausgabe import personenname
from app.fehler import ApiFehler
from app.modelle import Benutzer, Firma, Person
from app.protokoll import geaenderte_felder, ohne_ek
from app.rechte import RECHT_PREISE_EK_SEHEN, Angemeldet
from app.sichtbarkeit import firma_sichtbar, person_sichtbar, projekt_sichtbar, projekt_t, sieht_alle
from app.telefon_dienst import nummer_normalisieren

GESCHWAERZT = "[geschwärzt]"
NEUER_VORNAME = "Gelöschte"
NEUER_NACHNAME = "Person"
BLEIBT_UNVERAENDERT = ["angebote", "bestellungen", "rechnungen", "email_inhalte"]

# Freitext-Felder, in denen die Vorschau sucht: Tabelle -> Felder.
# email_nachricht erscheint nur als Hinweis (schwaerzbar = false): Betreff und Inhalt bleiben (Frage 44).
FREITEXT_FELDER: dict[str, tuple[str, ...]] = {
    "verlaufseintrag": ("betreff", "text", "ki_zusammenfassung"),
    "lead": ("firmenname", "kontaktname", "email", "telefon", "nachricht", "rohdaten"),
    "erfassung_entwurf": ("eingabe_text", "zusammenfassung", "aktionen"),
    "person": ("notiz",),
    "beschaeftigung": ("funktion", "abteilung"),
    "aufgabe": ("titel", "beschreibung"),
    "projekt_beteiligung": ("notiz",),
    "veranstaltung_teilnehmer": ("notiz",),
    "email_nachricht": ("betreff", "inhalt_text"),
}
NICHT_SCHWAERZBAR = ("email_nachricht",)
JSON_FELDER = {("lead", "rohdaten"), ("erfassung_entwurf", "aktionen")}

# Personenbezogene Schlüssel je Tabelle für das Schwärzen im Protokoll (zusätzlich zur Textsuche nach den Originalwerten)
PROTOKOLL_SCHLUESSEL: dict[str, tuple[str, ...]] = {
    "person": ("anrede", "titel", "vorname", "nachname", "name_normalisiert", "mobil", "notiz", "abmelde_token",
               "werbung_einwilligung_am", "zusatzfelder"),
    "beschaeftigung": ("telefon", "email", "zusatzfelder"),
    "anruf": ("rufnummer",),
}
FREIGABE_SCHLUESSEL = ("anrede", "titel", "vorname", "nachname", "name", "telefon", "mobil", "email", "notiz")
FREIGABE_SCHLUESSEL_VERSCHACHTELT = ("telefon", "email", "notiz")

_RUFNUMMER_KANDIDAT = re.compile(r"(?:\+|\b)\d[\d\s/().\-]{3,}\d")


def _freitext_suche_sql(tabelle: str, felder: tuple[str, ...]) -> str:
    teile = []
    for f in felder:
        als_text = "CAST(" + f + " AS text)"
        teile.append("regexp_replace(coalesce(" + als_text + ", ''), '[^0-9]', '', 'g') LIKE ANY(CAST(:z AS text[])) OR " + als_text
                     + " ILIKE ANY(CAST(:b AS text[]))")
    sql = "SELECT id, " + ", ".join(felder) + " FROM " + tabelle + " WHERE (" + " OR ".join(teile) + ")"
    if tabelle == "person":
        sql += " AND id <> :p"
    return sql + " ORDER BY id"


_SQL_FREITEXT_SUCHE = {t: _freitext_suche_sql(t, f) for t, f in FREITEXT_FELDER.items()}
_SQL_FELD_LESEN = {(t, f): "SELECT " + f + " FROM " + t + " WHERE id = :i FOR UPDATE"
                   for t, fs in FREITEXT_FELDER.items() for f in fs}
_SQL_FELD_SETZEN = {(t, f): "UPDATE " + t + " SET " + f + (" = CAST(:v AS jsonb)" if (t, f) in JSON_FELDER else " = :v")
                    + " WHERE id = :i" for t, fs in FREITEXT_FELDER.items() for f in fs}
_SQL_STAND = {t: "SELECT CAST(id AS text) AS id, to_jsonb(x) AS j FROM " + t + " x WHERE CAST(id AS text) = ANY(:i)"
              for t in PROTOKOLL_SCHLUESSEL}


# --------------------------------------------------------------------------- Originalwerte und Muster


class Werte:
    """Originalwerte einer Person und die Suche danach in Texten."""

    def __init__(self, vorname: str | None, nachname: str, name_normalisiert: str | None, emails: set[str], rufnummern: set[str]):
        self.vorname = (vorname or "").strip() or None
        self.nachname = nachname.strip()
        self.name_normalisiert = name_normalisiert
        self.emails = {e.strip().lower() for e in emails if e and e.strip()}
        self.rufnummern = {r for r in rufnummern if r}
        n = re.escape(self.nachname)
        if self.vorname:
            v = re.escape(self.vorname)
            name = r"(?<!\w)(?:" + v + r"\s+" + n + "|" + n + r",?\s+" + v + "|" + n + r")(?!\w)"
        else:
            name = r"(?<!\w)" + n + r"(?!\w)"
        self._name = re.compile(name, re.IGNORECASE)
        self._emails = [re.compile(re.escape(e), re.IGNORECASE) for e in sorted(self.emails, key=len, reverse=True)]
        self._norm = (re.compile(re.escape(name_normalisiert), re.IGNORECASE)
                      if name_normalisiert and len(name_normalisiert) >= 3 else None)

    def ziffern_suche(self) -> list[str]:
        """Letzte sechs Ziffern je Rufnummer (Vorfilter in SQL)."""
        return [re.sub(r"\D", "", n)[-6:] for n in sorted(self.rufnummern)]

    def _rufnummern_spannen(self, s: str) -> list[tuple[int, int]]:
        spannen: list[tuple[int, int]] = []
        if not self.rufnummern:
            return spannen
        for m in _RUFNUMMER_KANDIDAT.finditer(s):
            kandidat = m.group(0).rstrip(" /.-(")
            if kandidat in self.rufnummern or nummer_normalisieren(kandidat) in self.rufnummern:
                spannen.append((m.start(), m.start() + len(kandidat)))
        return spannen

    def erster_treffer(self, s: str) -> tuple[str, int, int] | None:
        """(art, start, ende) des ersten Treffers in Reihenfolge email, nachname, telefon."""
        if not s:
            return None
        for e in self._emails:  # zuerst: die Adresse enthält oft den Nachnamen
            m = e.search(s)
            if m:
                return "email", m.start(), m.end()
        m = self._name.search(s)
        if m:
            return "nachname", m.start(), m.end()
        spannen = self._rufnummern_spannen(s)
        if spannen:
            return "telefon", spannen[0][0], spannen[0][1]
        return None

    def schwaerzen(self, s: str | None) -> str | None:
        """Name, E-Mail-Adressen und Rufnummern der Person im Text -> „[geschwärzt]“."""
        if not s:
            return s
        for e in self._emails:
            s = e.sub(GESCHWAERZT, s)
        for start, ende in reversed(self._rufnummern_spannen(s)):
            s = s[:start] + GESCHWAERZT + s[ende:]
        s = self._name.sub(GESCHWAERZT, s)
        if self._norm is not None:
            s = self._norm.sub(GESCHWAERZT, s)
        return s

    def schwaerzen_json(self, wert: Any) -> Any:
        """Alle Zeichenketten in einem JSON-Wert schwärzen (Schlüssel bleiben)."""
        if isinstance(wert, str):
            return self.schwaerzen(wert)
        if isinstance(wert, list):
            return [self.schwaerzen_json(w) for w in wert]
        if isinstance(wert, dict):
            return {k: self.schwaerzen_json(w) for k, w in wert.items()}
        return wert


def originalwerte(sitzung: Session, person_id: int) -> Werte:
    p = sitzung.execute(
        text("SELECT vorname, nachname, name_normalisiert, mobil FROM person WHERE id = :p"), {"p": person_id}
    ).one()
    besch = sitzung.execute(text("SELECT telefon, email FROM beschaeftigung WHERE person_id = :p"), {"p": person_id}).all()
    emails = {b.email for b in besch if b.email}
    nummern = {b.telefon for b in besch if b.telefon}
    if p.mobil:
        nummern.add(p.mobil)
    return Werte(p.vorname, p.nachname, p.name_normalisiert, emails, nummern)


# --------------------------------------------------------------------------- Betroffene Datensätze


def _ids(sitzung: Session, sql: str, **p) -> list[int]:
    return [int(z[0]) for z in sitzung.execute(text(sql), p)]


def betroffene(sitzung: Session, person_id: int, w: Werte) -> dict[str, list[int]]:
    """Datensätze, die das Anonymisieren ändert (ohne Freitexte), je Tabelle."""
    besch = _ids(sitzung, "SELECT id FROM beschaeftigung WHERE person_id = :p ORDER BY id", p=person_id)
    nummern = sorted(w.rufnummern)
    emails = sorted(w.emails)
    anrufe = _ids(
        sitzung, "SELECT id FROM anruf WHERE erkannt_person_id = :p OR rufnummer = ANY(:n) ORDER BY id", p=person_id, n=nummern
    )
    mails = _ids(
        sitzung,
        "SELECT id FROM email_nachricht e WHERE EXISTS (SELECT 1 FROM unnest(CAST(:m AS text[])) a "
        "WHERE e.absender ILIKE '%' || a || '%' OR e.empfaenger::text ILIKE '%' || a || '%') ORDER BY id",
        m=emails,
    ) if emails else []
    mailing = _ids(sitzung, "SELECT id FROM mailing_empfaenger WHERE person_id = :p ORDER BY id", p=person_id)
    suchbegriffe = emails + nummern
    freigaben = _ids(
        sitzung,
        "SELECT id FROM freigabe f WHERE f.typ IN ('person_anlage', 'person_aenderung') AND ("
        " f.daten ->> 'person_id' = CAST(:p AS text)"
        " OR (f.ergebnis_tabelle = 'beschaeftigung' AND f.ergebnis_id = ANY(:b))"
        " OR (lower(f.daten ->> 'nachname') = lower(:nn) AND coalesce(lower(f.daten ->> 'vorname'), '') = lower(:vn)"
        "     AND f.daten ->> 'firma_id' IN (SELECT CAST(firma_id AS text) FROM beschaeftigung WHERE person_id = :p))"
        " OR EXISTS (SELECT 1 FROM unnest(CAST(:s AS text[])) a WHERE f.daten::text ILIKE '%' || a || '%')"
        ") ORDER BY id",
        p=person_id, b=besch, nn=w.nachname, vn=(w.vorname or ""), s=suchbegriffe,
    )
    return {
        "person": [person_id], "beschaeftigung": besch, "anruf": anrufe, "email_nachricht": mails,
        "mailing_empfaenger": mailing, "freigabe": freigaben,
    }


def benachrichtigungen_mit_werten(sitzung: Session, w: Werte) -> list[int]:
    """[T-06] Befund B-R2: Benachrichtigungen, deren Titel oder Text Name, Adresse oder Nummer der Person nennt."""
    begriffe = ["%" + b + "%" for b in [w.nachname, *sorted(w.emails)] if b]
    ziffern = ["%" + z + "%" for z in w.ziffern_suche() if z]
    zeilen = sitzung.execute(
        text(
            "SELECT id, titel, text FROM benachrichtigung WHERE titel ILIKE ANY(CAST(:b AS text[])) "
            "OR text ILIKE ANY(CAST(:b AS text[])) "
            "OR regexp_replace(coalesce(titel, '') || ' ' || coalesce(text, ''), '[^0-9]', '', 'g') LIKE ANY(CAST(:z AS text[])) "
            "ORDER BY id"
        ),
        {"b": begriffe, "z": ziffern},
    )
    return [int(z.id) for z in zeilen if w.erster_treffer(z.titel or "") or w.erster_treffer(z.text or "")]


def angebote_mit_annahme_name(sitzung: Session, person_id: int, w: Werte) -> list[int]:
    """[T-06] Befund B-R2: angebot.angenommen_name, wenn er den Namen der Person nennt (sie ist Ansprechpartnerin oder bei
    der Firma des Angebots beschäftigt)."""
    zeilen = sitzung.execute(
        text(
            "SELECT id, angenommen_name FROM angebot WHERE angenommen_name IS NOT NULL AND (ansprechpartner_id IN "
            "(SELECT id FROM beschaeftigung WHERE person_id = :p) "
            "OR firma_id IN (SELECT firma_id FROM beschaeftigung WHERE person_id = :p)) ORDER BY id"
        ),
        {"p": person_id},
    )
    return [int(z.id) for z in zeilen if w.erster_treffer(z.angenommen_name)]


def _protokoll_umfang_sql(umfang: dict[str, list[int]]) -> tuple[str, dict[str, Any]]:
    """Bedingung „Eintrag gehört zu einem dieser Datensätze“; Tabellennamen als Parameter."""
    paare = [(t, str(i)) for t, ids in umfang.items() for i in ids]
    return (
        "(tabelle, datensatz_id) IN (SELECT * FROM unnest(CAST(:ut AS text[]), CAST(:ui AS text[])))",
        {"ut": [t for t, _ in paare], "ui": [i for _, i in paare]},
    )


def protokoll_anzahl(sitzung: Session, umfang: dict[str, list[int]]) -> int:
    bedingung, werte = _protokoll_umfang_sql(umfang)
    return int(sitzung.execute(text("SELECT count(*) FROM aenderungsprotokoll WHERE " + bedingung), werte).scalar_one())


# --------------------------------------------------------------------------- Freitext-Treffer


def _als_text(wert: Any) -> str:
    if wert is None:
        return ""
    if isinstance(wert, (dict, list)):
        return json.dumps(wert, ensure_ascii=False)
    return str(wert)


def _ausschnitt(s: str, start: int, ende: int, rand: int = 40) -> str:
    vor = s[max(0, start - rand):start]
    nach = s[ende:ende + rand]
    return ("… " if start > rand else "") + vor + "[" + s[start:ende] + "]" + nach + (" …" if ende + rand < len(s) else "")


def freitext_treffer(sitzung: Session, person_id: int, w: Werte) -> list[dict[str, Any]]:
    """Freitext-Felder mit Name, E-Mail-Adresse oder Rufnummer der Person (je Feld ein Treffer). Die eigene Notiz der
    Person entfällt beim Anonymisieren ohnehin und steht nicht in der Liste."""
    treffer: list[dict[str, Any]] = []
    begriffe = ["%" + b + "%" for b in [w.nachname, *sorted(w.emails)] if b]
    ziffern = ["%" + z + "%" for z in w.ziffern_suche() if z]  # leer: LIKE ANY über ein leeres Feld ist false
    for tabelle, felder in FREITEXT_FELDER.items():
        zeilen = sitzung.execute(text(_SQL_FREITEXT_SUCHE[tabelle]), {"b": begriffe, "z": ziffern, "p": person_id})
        for z in zeilen:
            for feld in felder:
                s = _als_text(getattr(z, feld))
                t = w.erster_treffer(s)
                if t is None:
                    continue
                art, start, ende = t
                treffer.append({
                    "tabelle": tabelle, "id": int(z.id), "feld": feld, "ausschnitt": _ausschnitt(s, start, ende),
                    "treffer": art, "schwaerzbar": tabelle not in NICHT_SCHWAERZBAR,
                })
    return treffer


# --------------------------------------------------------------------------- Vorschau und Anonymisieren


def bereits_anonymisiert_pruefen(sitzung: Session, person_id: int, sperren: bool = False) -> None:
    sql = "SELECT anonymisiert_am FROM person WHERE id = :p" + (" FOR UPDATE" if sperren else "")
    if sitzung.execute(text(sql), {"p": person_id}).scalar() is not None:
        raise ApiFehler(409, "bereits_anonymisiert", "Die Person wurde bereits anonymisiert.", {"person_id": person_id})


def _vorgaenge(sitzung: Session, person_id: int) -> list[int]:
    return _ids(sitzung, "SELECT id FROM dsgvo_vorgang WHERE person_id = :p ORDER BY id", p=person_id)


def vorschau(sitzung: Session, person_id: int) -> dict[str, Any]:
    bereits_anonymisiert_pruefen(sitzung, person_id)
    w = originalwerte(sitzung, person_id)
    b = betroffene(sitzung, person_id, w)
    return {
        "aenderungen": {
            "person": 1, "beschaeftigungen": len(b["beschaeftigung"]), "anrufe": len(b["anruf"]),
            "emails": len(b["email_nachricht"]), "mailing_empfaenger": len(b["mailing_empfaenger"]),
            "freigaben": len(b["freigabe"]),
            "benachrichtigungen": len(benachrichtigungen_mit_werten(sitzung, w)),
            "angebote_annahme_name": len(angebote_mit_annahme_name(sitzung, person_id, w)),
            "protokolleintraege": protokoll_anzahl(sitzung, {**b, "dsgvo_vorgang": _vorgaenge(sitzung, person_id)}),
        },
        "freitext_treffer": freitext_treffer(sitzung, person_id, w),
        "bleibt_unveraendert": BLEIBT_UNVERAENDERT,
    }


def _freigabe_daten_schwaerzen(daten: Any, w: Werte) -> Any:
    if not isinstance(daten, dict):
        return w.schwaerzen_json(daten)
    aus = {}
    for k, v in daten.items():
        if k in FREIGABE_SCHLUESSEL and v not in (None, ""):
            aus[k] = GESCHWAERZT
        elif k in ("aenderungen", "vorher") and isinstance(v, dict):
            aus[k] = {kk: (GESCHWAERZT if kk in FREIGABE_SCHLUESSEL_VERSCHACHTELT and vv not in (None, "") else w.schwaerzen_json(vv))
                      for kk, vv in v.items()}
        else:
            aus[k] = w.schwaerzen_json(v)
    return aus


def _eintrag_schwaerzen(tabelle: str, wert: Any, stand: dict | None, w: Werte, schluesselweise: bool) -> Any:
    """schluesselweise = Datensatz der Person selbst (Person, Beschäftigung, Anruf, Freigabe zu ihr). Fremde Datensätze,
    die nur über die Freitext-Auswahl im Umfang sind (Notiz einer anderen Person), werden nur per Textsuche geschwärzt,
    damit deren eigener Verlauf (alte Nummern, alte Namen) erhalten bleibt."""
    if not isinstance(wert, dict):
        return w.schwaerzen_json(wert)
    aus = dict(wert)
    for k in (PROTOKOLL_SCHLUESSEL.get(tabelle, ()) if schluesselweise else ()):
        if k not in aus or aus[k] in (None, {}, ""):
            continue
        if stand is not None and stand.get(k) == aus[k]:
            continue  # neuer Stand („Gelöschte“, NULL, neues Abmelde-Token) bleibt lesbar
        if k == "zusatzfelder" and isinstance(aus[k], dict):
            aus[k] = {kk: GESCHWAERZT for kk in aus[k]}
        else:
            aus[k] = GESCHWAERZT
    if schluesselweise and tabelle == "freigabe" and "daten" in aus:
        aus["daten"] = _freigabe_daten_schwaerzen(aus["daten"], w)
    return w.schwaerzen_json(aus)


def protokoll_schwaerzen(sitzung: Session, umfang: dict[str, list[int]], w: Werte,
                         eigene: dict[str, list[int]] | None = None) -> int:
    """Letzter Schritt: alle Einträge der geänderten Datensätze schwärzen (Wartungsschalter muss gesetzt sein).
    `eigene`: Datensätze der Person (schlüsselweise geschwärzt); alle anderen nur per Textsuche."""
    eigene_ids = {(t, str(i)) for t, ids in (eigene if eigene is not None else umfang).items() for i in ids}
    bedingung, werte = _protokoll_umfang_sql(umfang)
    zeilen = sitzung.execute(
        text("SELECT id, tabelle, datensatz_id, alt, neu FROM aenderungsprotokoll WHERE " + bedingung + " ORDER BY id FOR UPDATE"),
        werte,
    ).all()
    stand: dict[str, dict[str, dict]] = {}
    for tabelle in _SQL_STAND:
        ids = [str(i) for i in umfang.get(tabelle, [])]
        if ids:
            stand[tabelle] = {z.id: z.j for z in sitzung.execute(text(_SQL_STAND[tabelle]), {"i": ids})}
    for z in zeilen:
        jetzt = stand.get(z.tabelle, {}).get(z.datensatz_id)
        schluesselweise = (z.tabelle, z.datensatz_id) in eigene_ids
        alt = _eintrag_schwaerzen(z.tabelle, z.alt, jetzt, w, schluesselweise)
        neu = _eintrag_schwaerzen(z.tabelle, z.neu, jetzt, w, schluesselweise)
        if alt != z.alt or neu != z.neu:
            sitzung.execute(
                text("UPDATE aenderungsprotokoll SET alt = CAST(:a AS jsonb), neu = CAST(:n AS jsonb) WHERE id = :i"),
                {"a": None if alt is None else json.dumps(alt, ensure_ascii=False),
                 "n": None if neu is None else json.dumps(neu, ensure_ascii=False), "i": z.id},
            )
    return len(zeilen)


def _freitext_schwaerzen(sitzung: Session, auswahl: list[dict[str, Any]], w: Werte) -> dict[str, list[int]]:
    geaendert: dict[str, list[int]] = {}
    for a in auswahl:
        schluessel = (a["tabelle"], a["feld"])
        alt = sitzung.execute(text(_SQL_FELD_LESEN[schluessel]), {"i": a["id"]}).scalar()
        if schluessel in JSON_FELDER:
            neu: Any = json.dumps(w.schwaerzen_json(alt), ensure_ascii=False)
        else:
            neu = w.schwaerzen(alt)
        sitzung.execute(text(_SQL_FELD_SETZEN[schluessel]), {"v": neu, "i": a["id"]})
        geaendert.setdefault(a["tabelle"], []).append(a["id"])
    return geaendert


def anonymisieren(
    sitzung: Session, person_id: int, bestaetigung: str | None, auswahl: list[dict[str, Any]], notiz: str | None,
    benutzer_id: int | None, grund: str | None = None,
) -> int:
    """[T-06] Anonymisieren in der laufenden Transaktion (commit macht der Aufrufer). Liefert die id des dsgvo_vorgang.
    bestaetigung None = ohne Bestätigung (Worker, Löschfrist)."""
    bereits_anonymisiert_pruefen(sitzung, person_id, sperren=True)
    w = originalwerte(sitzung, person_id)
    if bestaetigung is not None and bestaetigung.strip() != w.nachname:  # trim, exakt (wie das Frontend)
        raise ApiFehler(422, "bestaetigung_falsch", "Bitte zur Bestätigung den bisherigen Nachnamen eingeben.",
                        {"feld": "bestaetigung"})
    if auswahl:
        erlaubt = {(t["tabelle"], t["id"], t["feld"]) for t in freitext_treffer(sitzung, person_id, w) if t["schwaerzbar"]}
        gesehen = set()
        for i, a in enumerate(auswahl):
            schluessel = (a["tabelle"], a["id"], a["feld"])
            if schluessel not in erlaubt or schluessel in gesehen:
                raise ApiFehler(422, "validierung", "Dieser Freitext-Treffer steht nicht (mehr) in der Vorschau.",
                                {"feld": "freitext_schwaerzen[" + str(i) + "]"})
            gesehen.add(schluessel)
    sitzung.execute(text("SELECT set_config('app.dsgvo', 'schwaerzen', true)"))
    b = betroffene(sitzung, person_id, w)

    # 2. Datensätze ändern
    sitzung.execute(
        text(
            "UPDATE person SET anrede = NULL, titel = NULL, mobil = NULL, notiz = NULL, werbung_erlaubt = false, "
            "werbung_einwilligung_am = NULL, abmelde_token = gen_random_uuid(), vorname = :v, nachname = :n, "
            "zusatzfelder = '{}'::jsonb, anonymisiert_am = now() WHERE id = :p"
        ),
        {"v": NEUER_VORNAME, "n": NEUER_NACHNAME, "p": person_id},
    )
    sitzung.execute(
        text("UPDATE beschaeftigung SET telefon = NULL, email = NULL, zusatzfelder = '{}'::jsonb WHERE person_id = :p"),
        {"p": person_id},
    )
    if b["anruf"]:
        sitzung.execute(text("UPDATE anruf SET rufnummer = :g WHERE id = ANY(:i)"), {"g": GESCHWAERZT, "i": b["anruf"]})
    for mid in b["email_nachricht"]:
        z = sitzung.execute(text("SELECT absender, empfaenger FROM email_nachricht WHERE id = :i FOR UPDATE"), {"i": mid}).one()
        sitzung.execute(
            text("UPDATE email_nachricht SET absender = :a, empfaenger = CAST(:e AS jsonb) WHERE id = :i"),
            {"a": w.schwaerzen(z.absender), "e": json.dumps(w.schwaerzen_json(z.empfaenger), ensure_ascii=False), "i": mid},
        )
    for fid in b["freigabe"]:
        daten = sitzung.execute(text("SELECT daten FROM freigabe WHERE id = :i FOR UPDATE"), {"i": fid}).scalar_one()
        sitzung.execute(text("UPDATE freigabe SET daten = CAST(:d AS jsonb) WHERE id = :i"),
                        {"d": json.dumps(_freigabe_daten_schwaerzen(daten, w), ensure_ascii=False), "i": fid})

    # 3. ausgewählte Freitexte
    freitext = _freitext_schwaerzen(sitzung, auswahl, w)
    # 3a. Benachrichtigungen (Titel, Text) und Name bei der Annahme eines Angebots (Befund B-R2) per Textsuche
    nachrichten = benachrichtigungen_mit_werten(sitzung, w)
    for nid in nachrichten:
        z = sitzung.execute(text("SELECT titel, text FROM benachrichtigung WHERE id = :i FOR UPDATE"), {"i": nid}).one()
        sitzung.execute(text("UPDATE benachrichtigung SET titel = :t, text = :x WHERE id = :i"),
                        {"t": w.schwaerzen(z.titel), "x": w.schwaerzen(z.text), "i": nid})
    angebote = angebote_mit_annahme_name(sitzung, person_id, w)
    for aid in angebote:
        name = sitzung.execute(text("SELECT angenommen_name FROM angebot WHERE id = :i FOR UPDATE"), {"i": aid}).scalar_one()
        sitzung.execute(text("UPDATE angebot SET angenommen_name = :n WHERE id = :i"), {"n": w.schwaerzen(name), "i": aid})
    if angebote:
        freitext["angebot"] = angebote  # Protokolleinträge dieser Angebote nur per Textsuche schwärzen

    # 4. Vorgang (vor dem Schwärzen des Protokolls, damit sein Eintrag im Umfang liegt)
    umfang: dict[str, list[int]] = {k: list(v) for k, v in b.items()}
    for tabelle, ids in freitext.items():
        umfang[tabelle] = sorted(set(umfang.get(tabelle, [])) | set(ids))
    vorgaenge_vorher = _vorgaenge(sitzung, person_id)
    anzahl_protokoll = protokoll_anzahl(sitzung, {**umfang, "dsgvo_vorgang": vorgaenge_vorher}) + 1
    teile = [
        "anonymisiert: 1 Person", str(len(b["beschaeftigung"])) + " Beschäftigungen", str(len(b["anruf"])) + " Anrufe",
        str(len(b["email_nachricht"])) + " E-Mails (Adressen)", str(len(b["mailing_empfaenger"])) + " Mailing-Empfänger",
        str(len(b["freigabe"])) + " Freigaben",
        str(sum(len(v) for k, v in freitext.items() if k != "angebot")) + " Freitexte",
        str(len(nachrichten)) + " Benachrichtigungen", str(len(angebote)) + " Angebote (Name bei Annahme)",
        str(anzahl_protokoll) + " Protokolleinträge geschwärzt",
    ]
    ergebnis = ", ".join(teile) + (" (" + grund + ")" if grund else "")
    vid = sitzung.execute(
        text(
            "INSERT INTO dsgvo_vorgang (person_id, art, angefordert_am, erledigt_am, erledigt_von, ergebnis, notiz) "
            "VALUES (:p, 'loeschung', now(), now(), :b, :e, :n) RETURNING id"
        ),
        {"p": person_id, "b": benutzer_id, "e": ergebnis, "n": w.schwaerzen(notiz) if notiz else None},
    ).scalar_one()

    # 5. zuletzt: Protokoll schwärzen, auch die Einträge aus 2 bis 4
    protokoll_schwaerzen(sitzung, {**umfang, "dsgvo_vorgang": [*vorgaenge_vorher, vid]}, w, eigene=b)
    return int(vid)


# --------------------------------------------------------------------------- DSGVO-Vorgänge

_SQL_VORGANG = (
    "SELECT v.id, v.person_id, v.art, v.angefordert_am, v.erledigt_am, v.ergebnis, v.notiz, "
    "b.id AS b_id, b.kuerzel, b.vorname AS b_vorname, b.nachname AS b_nachname, p.vorname, p.nachname, p.titel "
    "FROM dsgvo_vorgang v LEFT JOIN benutzer b ON b.id = v.erledigt_von LEFT JOIN person p ON p.id = v.person_id"
)


def _vorgang(z) -> dict[str, Any]:
    return {
        "id": z.id, "person_id": z.person_id, "art": z.art, "angefordert_am": z.angefordert_am, "erledigt_am": z.erledigt_am,
        "erledigt_von": {"id": z.b_id, "kuerzel": z.kuerzel, "name": personenname((z.b_vorname, z.b_nachname))}
        if z.b_id is not None else None,
        "ergebnis": z.ergebnis, "notiz": z.notiz,
        "person_name": personenname((z.titel, z.vorname, z.nachname)) if z.person_id is not None else None,
    }


def vorgang_ausgeben(sitzung: Session, vid: int) -> dict[str, Any]:
    return _vorgang(sitzung.execute(text(_SQL_VORGANG + " WHERE v.id = :i"), {"i": vid}).one())


def vorgang_anlegen(sitzung: Session, person_id: int | None, art: str, benutzer_id: int | None, ergebnis: str,
                    notiz: str | None = None) -> int:
    return int(sitzung.execute(
        text(
            "INSERT INTO dsgvo_vorgang (person_id, art, angefordert_am, erledigt_am, erledigt_von, ergebnis, notiz) "
            "VALUES (:p, :a, now(), now(), :b, :e, :n) RETURNING id"
        ),
        {"p": person_id, "a": art, "b": benutzer_id, "e": ergebnis, "n": notiz},
    ).scalar_one())


def vorgaenge_liste(
    sitzung: Session, angemeldet: Angemeldet, person_id: int | None, art: str | None, seite: int, pro_seite: int,
) -> tuple[list[dict[str, Any]], int]:
    """[T-06] [R-02] Neueste zuerst. Ohne firma.lesen_alle nur Vorgänge sichtbarer Personen und Sammeleinträge."""
    bedingungen, werte = [], {}
    if person_id is not None:
        bedingungen.append("v.person_id = :person_id")
        werte["person_id"] = person_id
    if art is not None:
        bedingungen.append("v.art = :art")
        werte["art"] = art
    if not sieht_alle(angemeldet):
        bedingungen.append("(v.person_id IS NULL OR v.person_id = ANY(:sichtbar))")
        werte["sichtbar"] = list(sitzung.scalars(select(Person.id).where(person_sichtbar(angemeldet))))
    wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
    gesamt = sitzung.execute(text("SELECT count(*) FROM dsgvo_vorgang v" + wo), werte).scalar_one()
    zeilen = sitzung.execute(
        text(_SQL_VORGANG + wo + " ORDER BY v.id DESC LIMIT :limit OFFSET :offset"),
        {**werte, "limit": pro_seite, "offset": (seite - 1) * pro_seite},
    )
    return [_vorgang(z) for z in zeilen], int(gesamt)


# --------------------------------------------------------------------------- Auskunft


def _zeilen(sitzung: Session, sql: str, **p) -> list[dict[str, Any]]:
    return [dict(z._mapping) for z in sitzung.execute(text(sql), p)]


def _json(wert: Any) -> Any:
    if isinstance(wert, (datetime, date)):
        return wert.isoformat()
    if isinstance(wert, dict):
        return {k: _json(v) for k, v in wert.items()}
    if isinstance(wert, (list, tuple)):
        return [_json(v) for v in wert]
    if type(wert).__name__ in ("UUID", "Decimal"):
        return str(wert) if type(wert).__name__ == "UUID" else float(wert)
    return wert


def auskunft(sitzung: Session, angemeldet: Angemeldet, person_id: int, backup_tage: int | None) -> dict[str, Any]:
    """[T-06] [R-02] Alles zur Person. Ohne firma.lesen_alle fehlen Daten nicht sichtbarer Firmen und Projekte;
    `vollstaendig` ist dann false."""
    alle = sieht_alle(angemeldet)
    firmen_sichtbar: set[int] | None = None if alle else set(sitzung.scalars(select(Firma.id).where(firma_sichtbar(angemeldet))))
    weggelassen = 0

    def firma_ok(fid: int | None) -> bool:
        return firmen_sichtbar is None or fid is None or fid in firmen_sichtbar

    def projekte_ok(ids: set[int]) -> set[int]:
        if alle or not ids:
            return ids
        return set(sitzung.scalars(select(projekt_t.c.id).where(projekt_t.c.id.in_(ids), projekt_sichtbar(angemeldet, projekt_t.c.id))))

    def filtern(zeilen: list[dict], ok) -> list[dict]:
        nonlocal weggelassen
        aus = [z for z in zeilen if ok(z)]
        weggelassen += len(zeilen) - len(aus)
        return aus

    w = originalwerte(sitzung, person_id)
    person = _zeilen(
        sitzung,
        "SELECT id, anrede, titel, vorname, nachname, mobil, notiz, werbung_erlaubt, werbung_einwilligung_am, "
        "werbung_widerspruch_am, anonymisiert_am, zusatzfelder, erstellt_am, geaendert_am FROM person WHERE id = :p",
        p=person_id,
    )[0]
    besch = filtern(_zeilen(
        sitzung,
        "SELECT b.id, b.firma_id, f.name AS firma_name, b.funktion, b.abteilung, b.telefon, b.email, b.ist_hauptkontakt, "
        "b.von, b.bis, b.zusatzfelder FROM beschaeftigung b JOIN firma f ON f.id = b.firma_id WHERE b.person_id = :p ORDER BY b.id",
        p=person_id), lambda z: firma_ok(z["firma_id"]))
    verlauf_roh = _zeilen(
        sitzung,
        "SELECT v.id, v.firma_id, v.projekt_id, a.code AS art, v.zeitpunkt, v.betreff, v.text, v.ki_zusammenfassung, v.quelle "
        "FROM verlaufseintrag v JOIN auswahlwert a ON a.id = v.art_id WHERE v.person_id = :p ORDER BY v.zeitpunkt, v.id",
        p=person_id)
    p_ok = projekte_ok({z["projekt_id"] for z in verlauf_roh if z["projekt_id"] and z["firma_id"] is None})
    verlauf = filtern(verlauf_roh, lambda z: firma_ok(z["firma_id"]) if z["firma_id"] else z["projekt_id"] in p_ok)
    aufgaben_roh = _zeilen(
        sitzung,
        "SELECT id, art, titel, beschreibung, faellig_am, beginn, ende, ort, firma_id, projekt_id, erledigt_am "
        "FROM aufgabe WHERE person_id = :p ORDER BY id", p=person_id)
    a_ok = projekte_ok({z["projekt_id"] for z in aufgaben_roh if z["projekt_id"]})
    aufgaben = filtern(aufgaben_roh, lambda z: firma_ok(z["firma_id"]) and (z["projekt_id"] is None or z["projekt_id"] in a_ok))
    projekte_roh = _zeilen(
        sitzung,
        "SELECT pb.id AS beteiligung_id, p.id AS projekt_id, p.nummer, p.name, pb.firma_id, r.code AS rolle, pb.notiz "
        "FROM projekt_beteiligung pb JOIN projekt p ON p.id = pb.projekt_id JOIN auswahlwert r ON r.id = pb.rolle_id "
        "WHERE pb.ansprechpartner_id IN (SELECT id FROM beschaeftigung WHERE person_id = :p) ORDER BY p.id", p=person_id)
    pr_ok = projekte_ok({z["projekt_id"] for z in projekte_roh})
    projekte = filtern(projekte_roh, lambda z: z["projekt_id"] in pr_ok)
    angebote = filtern(_zeilen(
        sitzung,
        "SELECT id, nummer, version, datum, status, firma_id, projekt_id, angenommen_am, angenommen_name "
        "FROM angebot WHERE ansprechpartner_id IN (SELECT id FROM beschaeftigung WHERE person_id = :p) ORDER BY id",
        p=person_id), lambda z: firma_ok(z["firma_id"]))
    b = betroffene(sitzung, person_id, w)
    emails = filtern(_zeilen(
        sitzung,
        "SELECT e.id, e.richtung, e.absender, e.empfaenger, e.betreff, e.inhalt_text, e.gesendet_am, "
        "ARRAY(SELECT DISTINCT v.firma_id FROM verlaufseintrag v WHERE v.email_nachricht_id = e.id AND v.firma_id IS NOT NULL) "
        "AS firmen FROM email_nachricht e WHERE e.id = ANY(:i) ORDER BY e.gesendet_am, e.id", i=b["email_nachricht"]),
        lambda z: firmen_sichtbar is None or any(f in firmen_sichtbar for f in z["firmen"]))
    for e in emails:
        e.pop("firmen")
    anrufe = filtern(_zeilen(
        sitzung,
        "SELECT id, richtung, rufnummer, beginn, dauer_sekunden, angenommen, erkannt_firma_id, erkannt_person_id, benutzer_id "
        "FROM anruf WHERE id = ANY(:i) ORDER BY beginn, id", i=b["anruf"]),
        lambda z: firmen_sichtbar is None or z["benutzer_id"] == angemeldet.benutzer.id
        or (z["erkannt_firma_id"] is not None and z["erkannt_firma_id"] in firmen_sichtbar))
    mailings = _zeilen(
        sitzung,
        "SELECT me.id, me.mailing_id, m.name AS mailing_name, m.betreff, m.versendet_am, me.status, me.beschaeftigung_id "
        "FROM mailing_empfaenger me JOIN mailing m ON m.id = me.mailing_id WHERE me.person_id = :p ORDER BY me.id", p=person_id)
    freigaben = filtern(_zeilen(
        sitzung,
        "SELECT id, typ, status, daten, bezug_tabelle, bezug_id, beantragt_am, entschieden_am FROM freigabe "
        "WHERE id = ANY(:i) ORDER BY id", i=b["freigabe"]),
        lambda z: z["bezug_tabelle"] != "firma" or firma_ok(z["bezug_id"]))
    leads = filtern(_zeilen(
        sitzung,
        "SELECT id, eingang_am, kanal, status, firmenname, kontaktname, email, telefon, nachricht, firma_id, tippgeber_firma_id "
        "FROM lead WHERE tippgeber_person_id = :p ORDER BY id", p=person_id),
        lambda z: firma_ok(z["firma_id"]) and firma_ok(z["tippgeber_firma_id"]))
    veranstaltungen = filtern(_zeilen(
        sitzung,
        "SELECT t.id, t.veranstaltung_id, v.name, v.von, v.bis, v.ort, t.firma_id, t.status, t.notiz "
        "FROM veranstaltung_teilnehmer t JOIN veranstaltung v ON v.id = t.veranstaltung_id WHERE t.person_id = :p ORDER BY t.id",
        p=person_id), lambda z: firma_ok(z["firma_id"]))
    vorgaenge = [vorgang_ausgeben(sitzung, i) for i in _vorgaenge(sitzung, person_id)]

    umfang = {
        "person": [person_id], "beschaeftigung": [z["id"] for z in besch], "verlaufseintrag": [z["id"] for z in verlauf],
        "aufgabe": [z["id"] for z in aufgaben], "projekt_beteiligung": [z["beteiligung_id"] for z in projekte],
        "email_nachricht": [z["id"] for z in emails], "anruf": [z["id"] for z in anrufe],
        "mailing_empfaenger": [z["id"] for z in mailings], "freigabe": [z["id"] for z in freigaben],
        "lead": [z["id"] for z in leads], "veranstaltung_teilnehmer": [z["id"] for z in veranstaltungen],
        "dsgvo_vorgang": [v["id"] for v in vorgaenge],
    }
    hinweis = (
        "Sicherungskopien enthalten diese Daten bis zu " + str(backup_tage) + " Tage (backup_aufbewahrung_tage)."
        if backup_tage else
        "Sicherungskopien enthalten diese Daten, bis sie gelöscht werden; die Aufbewahrungsdauer "
        "(backup_aufbewahrung_tage) ist noch nicht festgelegt."
    )
    return _json({
        "erstellt_am": datetime.now().astimezone(), "person": person, "beschaeftigungen": besch, "verlauf": verlauf,
        "aufgaben": aufgaben, "projekte_als_ansprechpartner": projekte, "angebote_als_ansprechpartner": angebote,
        "emails": emails, "anrufe": anrufe, "mailings": mailings, "freigaben": freigaben, "leads_als_tippgeber": leads,
        "veranstaltungen": veranstaltungen, "dsgvo_vorgaenge": vorgaenge,
        "protokoll": _protokoll_eintraege(sitzung, angemeldet, umfang),
        "hinweis_backups": hinweis, "vollstaendig": weggelassen == 0,
    })


def _protokoll_eintraege(sitzung: Session, angemeldet: Angemeldet, umfang: dict[str, list[int]]) -> list[dict[str, Any]]:
    bedingung, werte = _protokoll_umfang_sql(umfang)
    zeilen = [dict(z._mapping) for z in sitzung.execute(
        text("SELECT id, zeitpunkt, benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu FROM aenderungsprotokoll WHERE "
             + bedingung + " ORDER BY id"), werte)]
    darf_ek = angemeldet.hat(RECHT_PREISE_EK_SEHEN)
    zeilen = [ohne_ek(z, darf_ek) for z in zeilen]
    ids = {z["benutzer_id"] for z in zeilen if z["benutzer_id"] is not None}
    benutzer = {b.id: {"id": b.id, "kuerzel": b.kuerzel, "name": b.name}
                for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(ids)))} if ids else {}
    return [
        {"id": z["id"], "zeitpunkt": z["zeitpunkt"], "benutzer": benutzer.get(z["benutzer_id"]), "kanal": z["kanal"],
         "tabelle": z["tabelle"], "datensatz_id": z["datensatz_id"], "aktion": z["aktion"],
         "geaenderte_felder": geaenderte_felder(z), "alt": z["alt"], "neu": z["neu"]}
        for z in zeilen
    ]


# --------------------------------------------------------------------------- Löschfristen (Worker)

# Ab wann die Frist läuft (loeschregel.bezugsdatum); feste Anweisungen je Regel, :grenze = now() - Frist
_LOESCHFRIST_SQL: dict[str, list[str]] = {
    "lead_verworfen": [
        "DELETE FROM lead WHERE status = 'verworfen' AND geaendert_am < :grenze",
    ],
    "erfassung_entwurf": [
        "UPDATE freigabe SET entwurf_id = NULL WHERE entwurf_id IN (SELECT id FROM erfassung_entwurf WHERE erstellt_am < :grenze)",
        "DELETE FROM erfassung_entwurf WHERE erstellt_am < :grenze",
    ],
    "email_nachricht": [
        "UPDATE verlaufseintrag SET email_nachricht_id = NULL, betreff = CASE WHEN coalesce(text, ki_zusammenfassung, betreff) IS NULL "
        "THEN 'E-Mail (nach Löschfrist gelöscht)' ELSE betreff END WHERE email_nachricht_id IN (SELECT id FROM email_nachricht WHERE gesendet_am < :grenze)",
        "UPDATE mailing_empfaenger SET email_nachricht_id = NULL "
        "WHERE email_nachricht_id IN (SELECT id FROM email_nachricht WHERE gesendet_am < :grenze)",
        "DELETE FROM email_nachricht WHERE gesendet_am < :grenze",
    ],
    "anruf": [
        "UPDATE verlaufseintrag SET anruf_id = NULL, betreff = CASE WHEN coalesce(text, ki_zusammenfassung, betreff) IS NULL "
        "THEN 'Anruf (nach Löschfrist gelöscht)' ELSE betreff END WHERE anruf_id IN (SELECT id FROM anruf WHERE beginn < :grenze)",
        "DELETE FROM anruf WHERE beginn < :grenze",
    ],
    "aenderungsprotokoll": [
        "DELETE FROM aenderungsprotokoll WHERE zeitpunkt < :grenze",
    ],
}

# Personen ohne Beziehung: nicht anonymisiert, keine laufende Beschäftigung, letzte Beschäftigung, letzter Verlaufseintrag
# und Anlage liegen vor der Grenze; nicht Ansprechpartner in einem Angebot oder Projekt, das seit der Grenze geändert wurde.
# ansprechpartner_id zeigt überall auf beschaeftigung.id, nie auf person.id (16.7).
_SQL_PERSONEN_OHNE_BEZIEHUNG = (
    "SELECT p.id FROM person p WHERE p.anonymisiert_am IS NULL AND p.erstellt_am < :grenze "
    "AND NOT EXISTS (SELECT 1 FROM beschaeftigung b WHERE b.person_id = p.id AND (b.bis IS NULL OR b.bis >= CAST(:grenze AS date))) "
    "AND NOT EXISTS (SELECT 1 FROM verlaufseintrag v WHERE v.person_id = p.id AND v.zeitpunkt >= :grenze) "
    "AND NOT EXISTS (SELECT 1 FROM angebot a WHERE a.ansprechpartner_id IN "
    "                (SELECT id FROM beschaeftigung WHERE person_id = p.id) AND a.geaendert_am >= :grenze) "
    "AND NOT EXISTS (SELECT 1 FROM projekt_beteiligung pb JOIN projekt pr ON pr.id = pb.projekt_id "
    "                WHERE pb.ansprechpartner_id IN (SELECT id FROM beschaeftigung WHERE person_id = p.id) AND pr.geaendert_am >= :grenze) "
    "ORDER BY p.id"
)


def loeschfristen_anwenden(neue_sitzung) -> dict[str, int]:
    """[T-06] Nur aktive Regeln mit gesetzter Frist; Frist leer -> nichts. Je Regel eine Transaktion (Kanal job,
    app.dsgvo = 'loeschfrist'). Personen: anonymisieren statt löschen, ein dsgvo_vorgang je Person; sonst ein
    Sammeleintrag je Objekt (person_id NULL), nur wenn etwas gelöscht wurde."""
    ergebnis: dict[str, int] = {}
    with neue_sitzung(kanal="job") as s:
        regeln = s.execute(text(
            "SELECT objekt, frist_monate FROM loeschregel WHERE aktiv AND frist_monate IS NOT NULL ORDER BY objekt"
        )).all()
    for regel in regeln:
        with neue_sitzung(kanal="job") as s:
            s.execute(text("SELECT set_config('app.dsgvo', 'loeschfrist', true)"))
            grenze = s.execute(text("SELECT now() - make_interval(months => :m)"), {"m": regel.frist_monate}).scalar_one()
            anzahl = 0
            if regel.objekt == "person_ohne_beziehung":
                for pid in _ids(s, _SQL_PERSONEN_OHNE_BEZIEHUNG, grenze=grenze):
                    anonymisieren(s, pid, None, [], None, None,
                                  grund="Löschfrist person_ohne_beziehung, " + str(regel.frist_monate) + " Monate")
                    s.execute(text("SELECT set_config('app.dsgvo', 'loeschfrist', true)"))
                    anzahl += 1
            elif regel.objekt in _LOESCHFRIST_SQL:
                for sql in _LOESCHFRIST_SQL[regel.objekt]:
                    r = s.execute(text(sql), {"grenze": grenze})
                    if sql.startswith("DELETE"):
                        anzahl += r.rowcount or 0
                if anzahl:
                    vorgang_anlegen(s, None, "loeschung", None,
                                    "Löschfrist " + regel.objekt + " (" + str(regel.frist_monate) + " Monate): "
                                    + str(anzahl) + " gelöscht")
            s.commit()
            ergebnis[regel.objekt] = anzahl
    return ergebnis
