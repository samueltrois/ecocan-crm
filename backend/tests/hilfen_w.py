"""Hilfen für Block W: Testdaten per SQL (wie Import/Lexware sie anlegen würden), nur erfundene Namen [T-07]."""

from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, als_admin, benutzer_id  # noqa: F401

_zaehler = {"b": 0, "r": 0, "p": 0}


def sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        try:
            w = e.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            w = None
        s.commit()
        return w


def konzern(name: str) -> int:
    return sql("INSERT INTO konzern (name) VALUES (:n) RETURNING id", n=name)


def firma(name: str, konzern_id: int | None = None, betreuer: str | None = None) -> int:
    return sql(
        "INSERT INTO firma (name, status_id, naechster_kontakt, konzern_id, betreuer_id) VALUES (:n, "
        "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date, :k, "
        "(SELECT id FROM benutzer WHERE kuerzel = :b)) RETURNING id",
        n=name, k=konzern_id, b=betreuer,
    )


def projekt(name: str, verantwortlich: str | None, kunde_id: int | None = None, phase: str = "abgeschlossen") -> int:
    _zaehler["p"] += 1
    pid = sql(
        "INSERT INTO projekt (nummer, name, phase_id, verantwortlich_id) VALUES (:nr, :n, "
        "(SELECT id FROM auswahlwert WHERE liste = 'projektphase' AND code = :ph), (SELECT id FROM benutzer WHERE kuerzel = :v)) RETURNING id",
        nr=f"W{_zaehler['p']:04d}", n=name, ph=phase, v=verantwortlich,
    )
    if kunde_id is not None:
        sql("INSERT INTO projekt_beteiligung (projekt_id, firma_id, rolle_id) VALUES (:p, :f, "
            "(SELECT id FROM auswahlwert WHERE liste = 'projektrolle' AND code = 'auftraggeber'))", p=pid, f=kunde_id)
    return pid


def provision(projekt_id: int, anteile: list[tuple[str | int, float]]) -> None:
    """anteile: (Kürzel oder partner_firma_id, Prozent)."""
    with neue_sitzung(kanal="job") as s:
        for wer, pct in anteile:
            if isinstance(wer, str):
                s.execute(text("INSERT INTO projekt_provision (projekt_id, benutzer_id, anteil_pct) VALUES (:p, "
                               "(SELECT id FROM benutzer WHERE kuerzel = :k), :a)"), {"p": projekt_id, "k": wer, "a": pct})
            else:
                s.execute(text("INSERT INTO projekt_provision (projekt_id, partner_firma_id, anteil_pct) VALUES (:p, :f, :a)"),
                          {"p": projekt_id, "f": wer, "a": pct})
        s.commit()


def bestellung(kunde_id: int, lieferant_id: int, datum: str, vk: float | None, ek: float | None = None, verkaeufer: str | None = None,
               projekt_id: int | None = None, storniert: bool = False) -> int:
    _zaehler["b"] += 1
    bid = sql(
        "INSERT INTO bestellung (nummer, kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto, ek_netto, verkaeufer_id, projekt_id) "
        "VALUES (:nr, :k, :l, :d, :vk, :ek, (SELECT id FROM benutzer WHERE kuerzel = :v), :p) RETURNING id",
        nr=f"B-{datum[:4]}-{_zaehler['b']:03d}", k=kunde_id, l=lieferant_id, d=datum, vk=vk, ek=ek, v=verkaeufer, p=projekt_id,
    )
    if storniert:
        sql("UPDATE bestellung SET status = 'storniert', storno_grund = 'Fehleingabe' WHERE id = :i", i=bid)
    return bid


def rechnung(art: str, firma_id: int, datum: str, betrag: float, projekt_id: int | None = None, bestellung_id: int | None = None) -> int:
    _zaehler["r"] += 1
    return sql(
        "INSERT INTO rechnung (art, nummer, firma_id, projekt_id, bestellung_id, rechnungsdatum, betrag_netto) "
        "VALUES (:a, :nr, :f, :p, :b, :d, :betrag) RETURNING id",
        a=art, nr=f"R-{_zaehler['r']:05d}", f=firma_id, p=projekt_id, b=bestellung_id, d=datum, betrag=betrag,
    )


def team(name: str, *mitglieder: str) -> int:
    tid = sql("INSERT INTO team (name) VALUES (:n) RETURNING id", n=name)
    for k in mitglieder:
        sql("UPDATE benutzer SET team_id = :t WHERE kuerzel = :k", t=tid, k=k)
    return tid


def soll(gj: int, monat: int, betrag: float, benutzer: str | None = None, team_id: int | None = None) -> None:
    sql("INSERT INTO soll_wert (geschaeftsjahr, monat, benutzer_id, team_id, betrag) VALUES (:g, :m, "
        "(SELECT id FROM benutzer WHERE kuerzel = :b), :t, :betrag)", g=gj, m=monat, b=benutzer, t=team_id, betrag=betrag)


def rechte(client, kuerzel: str, **abw: bool) -> None:
    """Abweichungen setzen, z. B. rechte(client, "TVK", **{"firma.lesen_alle": False})."""
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte",
                   json={"abweichungen": [{"recht_code": k, "erlaubt": v} for k, v in abw.items()]})
    assert r.status_code == 200, r.text


def get(client, pfad: str, erwartet: int = 200, **params):
    r = client.get(f"{API}{pfad}", params=params)
    assert r.status_code == erwartet, r.text
    return r.json()


# ---------------------------------------------------------------- Teil 2 [W-03] [W-04]


def _wert_id(liste: str) -> str:
    return f"(SELECT id FROM auswahlwert WHERE liste = '{liste}' AND code = :{liste})"


def projekt_w(name: str, verantwortlich: str = "TVK", phase: str = "anfrage", budget: float | None = None, chance: int | None = None,
              marge: float | None = None, monat: str | None = None, wv: str = "2099-01-01", quelle: str | None = None,
              grund: str | None = None, mitbewerber: str | None = None, vergabepreis: float | None = None, seit: str | None = None,
              erstellt: str | None = None, kunde_id: int | None = None) -> int:
    """Projekt mit Planwerten (Forecast), Lead-Quelle oder Verlustangaben; `monat` = 'JJJJ-MM', `seit`/`erstellt` = Datum."""
    _zaehler["p"] += 1
    pid = sql(
        "INSERT INTO projekt (nummer, name, phase_id, verantwortlich_id, budgetpreis, wahrscheinlichkeit_pct, marge_pct, vergabemonat, "
        "wiedervorlage_am, lead_quelle_id, verlustgrund_id, mitbewerber_id, vergabepreis, phase_seit, erstellt_am) VALUES (:nr, :n, "
        f"{_wert_id('projektphase')}, (SELECT id FROM benutzer WHERE kuerzel = :v), :b, :c, :m, CAST(:vm AS date), :wv, "
        f"{_wert_id('lead_quelle')}, {_wert_id('verlustgrund')}, {_wert_id('mitbewerber')}, :vp, "
        "coalesce(CAST(:seit AS date), current_date), coalesce(CAST(:erst AS timestamptz), now())) RETURNING id",
        nr=f"WF{_zaehler['p']:04d}", n=name, projektphase=phase, v=verantwortlich, b=budget, c=chance, m=marge,
        vm=f"{monat}-01" if monat else None, wv=wv, lead_quelle=quelle, verlustgrund=grund, mitbewerber=mitbewerber, vp=vergabepreis,
        seit=seit, erst=erstellt,
    )
    if kunde_id is not None:
        sql("INSERT INTO projekt_beteiligung (projekt_id, firma_id, rolle_id) VALUES (:p, :f, "
            "(SELECT id FROM auswahlwert WHERE liste = 'projektrolle' AND code = 'auftraggeber'))", p=pid, f=kunde_id)
    return pid


def lead(quelle: str, eingang: str, status: str = "neu", firma_id: int | None = None) -> int:
    return sql("INSERT INTO lead (kanal, quelle_id, eingang_am, status, firmenname, firma_id) VALUES ('manuell', "
               f"{_wert_id('lead_quelle')}, CAST(:e AS timestamptz), :s, 'Erfundener Interessent', :f) RETURNING id",
               lead_quelle=quelle, e=eingang, s=status, f=firma_id)


def mitbewerber(code: str, bezeichnung: str) -> None:
    sql("INSERT INTO auswahlwert (liste, code, bezeichnung) VALUES ('mitbewerber', :c, :b)", c=code, b=bezeichnung)


def nur_sichtbare(client, kuerzel: str = "TVK", **weitere: bool) -> None:
    """Prüfperson: alle Auswertungen, aber nur eigene Firmen und keine Einkaufspreise [R-02]."""
    rechte(client, kuerzel, **{"auswertung.alle": True, "firma.lesen_alle": False, "preise.ek_sehen": False, **weitere})
    als(client, kuerzel)


def xlsx_blaetter(inhalt: bytes) -> dict[str, list[list]]:
    import io

    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(inhalt))
    return {ws.title: [[c.value for c in z] for z in ws.iter_rows()] for ws in wb}


def csv_zeilen(inhalt: bytes) -> list[list[str]]:
    import csv
    import io

    assert inhalt.startswith(b"\xef\xbb\xbf")   # BOM
    return list(csv.reader(io.StringIO(inhalt.decode("utf-8-sig")), delimiter=";"))
