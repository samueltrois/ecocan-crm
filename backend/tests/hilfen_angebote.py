"""Hilfen für die Angebots-Tests [A-01] bis [A-05] [R-02] (nur synthetische Testdaten) [T-07]."""

from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen

DATUM = "2026-12-22"   # fest, damit die Nummer nicht vom Testtag abhängt

# R-02: diese Schlüssel dürfen ohne preise.ek_sehen nirgends in einer Antwort stehen
EK_SCHLUESSEL = {"ek_einzel", "ek_gesamt", "ek_netto", "faktor", "faktor_quelle", "marge_eur", "marge_pct",
                 "min_marge_pct_optional", "mindestmarge_pct", "unter_mindestmarge", "gruende", "ek_listenpreis", "stand",
                 "anzahl_ohne_ek"}  # [R-02] §14.13 E2


def ek_schluessel_in(daten, pfad="") -> list[str]:
    """Alle Pfade mit verbotenen Schlüsseln in einer JSON-Antwort (rekursiv)."""
    gefunden = []
    if isinstance(daten, dict):
        for k, v in daten.items():
            if k in EK_SCHLUESSEL:
                gefunden.append(f"{pfad}.{k}")
            gefunden += ek_schluessel_in(v, f"{pfad}.{k}")
    elif isinstance(daten, list):
        for i, v in enumerate(daten):
            gefunden += ek_schluessel_in(v, f"{pfad}[{i}]")
    return gefunden


def gj_kurz(datum: str = DATUM) -> str:
    with neue_sitzung() as s:
        return s.execute(text("SELECT geschaeftsjahr_kurz(geschaeftsjahr(CAST(:d AS date)))"), {"d": datum}).scalar_one()


def gruppen_und_faktoren(client) -> None:
    """Beispiel-Produktgruppen mit Standardfaktoren (12.3, Frage 24) als Geschäftsführung."""
    als(client, "TGF")
    for code, name, direkt, elektriker in (("leuchten", "Leuchten", 1.45, 1.30), ("lichtsteuerung", "Lichtsteuerung", 1.40, 1.25),
                                           ("zubehoer", "Zubehör", 1.50, 1.35)):
        r = client.post(f"{API}/produktgruppen", json={"code": code, "name": name})
        assert r.status_code == 201, r.text
        r = client.put(f"{API}/produktgruppen/{r.json()['id']}/faktoren",
                       json=[{"vertriebsweg": "direkt", "faktor": direkt}, {"vertriebsweg": "elektriker", "faktor": elektriker}])
        assert r.status_code == 200, r.text


def angebot_anlegen(client, firma_id: int, kuerzel: str = "TVK", **weitere) -> dict:
    als(client, kuerzel)
    daten = {"firma_id": firma_id, "vertriebsweg": "direkt", "datum": DATUM}
    daten.update(weitere)
    r = client.post(f"{API}/angebote", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def positionen(client, angebot_id: int, liste: list[dict], status: int = 200) -> dict:
    r = client.put(f"{API}/angebote/{angebot_id}/positionen", json={"positionen": liste})
    assert r.status_code == status, r.text
    return r.json()


def pos(text_: str = "LED-Panel 60x60", menge=10, **weitere) -> dict:
    daten = {"text": text_, "menge": menge}
    daten.update(weitere)
    return daten


def grunddaten(client) -> dict:
    """Firma (sichtbar für alle mit firma.lesen_alle), Gruppen und Faktoren."""
    firma = firma_anlegen(client, "Angebot Kunde GmbH")
    gruppen_und_faktoren(client)
    return {"firma": firma}


def sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        ergebnis = s.execute(text(befehl), p)
        try:
            wert = ergebnis.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            wert = None
        s.commit()
        return wert


def als_versendet(angebot_id: int) -> None:
    """Abkürzung für Tests, die nur den Status „versendet“ brauchen: Status und annahme_token direkt in der DB setzen
    (der Trigger prüft die Mindestmarge). Ohne Mail, Tracking-Token und Nachfass-Plan. Den echten Ablauf
    (POST /angebote/{id}/versenden, Scheibe B) nutzen test_a07_versand.py und test_a08_*.py (Hilfe `versendet`)."""
    sql("UPDATE angebot SET status = 'versendet', annahme_token = gen_random_uuid() WHERE id = :a", a=angebot_id)


def artikel_anlegen(bezeichnung: str, ek=None, gruppe: str | None = None, nummer: str | None = None, einheit: str = "Stk") -> int:
    return sql(
        "INSERT INTO artikel (artikelnummer, bezeichnung, ek_listenpreis, einheit, produktgruppe_id) VALUES "
        "(:n, :b, :e, :einheit, (SELECT id FROM produktgruppe WHERE code = :g)) RETURNING id",
        n=nummer, b=bezeichnung, e=ek, einheit=einheit, g=gruppe,
    )


def rechte_entziehen(client, kuerzel: str, *rechte: str) -> None:
    """Mehrere Rechte in EINEM Aufruf entziehen (PUT /benutzer/{id}/rechte ersetzt die Abweichungen)."""
    from tests.hilfen import als_admin, benutzer_id

    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte",
                   json={"abweichungen": [{"recht_code": c, "erlaubt": False} for c in rechte]})
    assert r.status_code == 200, r.text
