"""Abnahme K-01 bis K-04: Firmentypen, Dublettenschutz, Ähnlichkeitssuche, Anlage nur durch Berechtigte.

Abgeleitet aus dem Wortlaut von ANFORDERUNGEN.md, nur synthetische Daten.
"""

from tests.abnahme._basis import API, als, fehlercode, firma_daten, neue_firma


# ---------------------------------------------------------------- K-01


def test_abnahme_k01_alle_firmentypen_auswaehlbar(client, testnutzer):
    """K-01: Kunde, Interessent, Lieferant, Partner (Planer, Architekt, Elektriker) gibt es als Firmentyp."""
    als(client, "TID")
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    werte = {w["code"]: w for w in listen["firmentyp"]["werte"]}
    bez = " ".join(w["bezeichnung"].lower() for w in werte.values())
    for wort in ("kunde", "interessent", "lieferant", "planer", "architekt", "elektriker"):
        assert wort in bez, f"Firmentyp {wort} fehlt: {bez}"


def test_abnahme_k01_firma_mit_jedem_typ_anlegbar(client, testnutzer):
    """K-01: Jeder Typ ist an einer Firma speicherbar, auch mehrere zugleich."""
    typen = ["kunde", "interessent", "lieferant", "partner_planer", "partner_architekt", "partner_elektriker"]
    for i, t in enumerate(typen):
        f = neue_firma(client, f"Abnahme Typfirma {i} Zeta{i}", typen=[t])
        assert [x["code"] for x in f["typen"]] == [t]
    f = neue_firma(client, "Abnahme Mehrfachtyp Omega", typen=["kunde", "lieferant", "partner_elektriker"])
    assert {x["code"] for x in f["typen"]} == {"kunde", "lieferant", "partner_elektriker"}


def test_abnahme_k01_unbekannter_typ_abgelehnt(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Abnahme Falschtyp", typen=["gibtsnicht"], aehnliche_bestaetigt=True))
    assert r.status_code == 422
    assert fehlercode(r) == "auswahlwert_unbekannt"


def test_abnahme_k01_filter_nach_typ(client, testnutzer):
    neue_firma(client, "Abnahme Lieferant Alpha", typen=["lieferant"])
    neue_firma(client, "Abnahme Kunde Beta", typen=["kunde"])
    r = client.get(f"{API}/firmen", params={"typ": "lieferant"})
    namen = [f["name"] for f in r.json()["eintraege"]]
    assert namen == ["Abnahme Lieferant Alpha"]


# ---------------------------------------------------------------- K-02


def test_abnahme_k02_doppelte_uid_sperrt_auch_in_anderer_schreibweise(client, testnutzer):
    neue_firma(client, "Abnahme Uidfirma Eins", uid="ATU12345678")
    r = client.post(
        f"{API}/firmen",
        json=firma_daten("Völlig Anderer Name Xyz", uid="atu 123 456 78", aehnliche_bestaetigt=True),
    )
    assert r.status_code == 409, r.text
    assert fehlercode(r) == "dublette_uid"
    assert client.get(f"{API}/firmen", params={"suche": "Völlig Anderer"}).json()["gesamt"] == 0


def test_abnahme_k02_doppelte_firmenbuchnummer_sperrt(client, testnutzer):
    neue_firma(client, "Abnahme Fnfirma Eins", firmenbuchnummer="FN 123456 a")
    r = client.post(
        f"{API}/firmen",
        json=firma_daten("Ganz Fremde Bezeichnung Qrs", firmenbuchnummer="123456a", aehnliche_bestaetigt=True),
    )
    assert r.status_code == 409, r.text
    assert fehlercode(r) == "dublette_firmenbuchnummer"


def test_abnahme_k02_bestaetigung_hebt_harte_sperre_nicht_auf(client, testnutzer):
    """'eine doppelte Nummer sperrt die Anlage' – auch nicht mit Bestätigung der Ähnlichkeit."""
    neue_firma(client, "Abnahme Sperre Eins", uid="ATU87654321")
    r = client.post(f"{API}/firmen", json=firma_daten("Abnahme Sperre Eins", uid="ATU87654321", aehnliche_bestaetigt=True))
    assert r.status_code == 409 and fehlercode(r) == "dublette_uid"


def test_abnahme_k02_doppelte_nummer_auch_bei_aenderung_gesperrt(client, testnutzer):
    neue_firma(client, "Abnahme Patch Eins", uid="ATU11111111")
    zweite = neue_firma(client, "Abnahme Patch Zwei Andere", uid="ATU22222222")
    r = client.patch(f"{API}/firmen/{zweite['id']}", json={"uid": "ATU11111111"})
    assert r.status_code == 409 and fehlercode(r) == "dublette_uid"


def test_abnahme_k02_doppelte_nummer_auch_beim_vorschlag_gesperrt(client, testnutzer):
    neue_firma(client, "Abnahme Vorschlag Uid", uid="ATU33333333")
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Ganz Neuer Vorschlag Klm", uid="ATU33333333", aehnliche_bestaetigt=True))
    assert r.status_code == 409 and fehlercode(r) == "dublette_uid"


def test_abnahme_k02_gemeinde_ohne_nummer_nach_name_und_plz(client, testnutzer):
    neue_firma(client, "Gemeinde Abnahmedorf", ist_gemeinde=True, plz="8999", ort="Abnahmedorf")
    r = client.post(
        f"{API}/firmen",
        json=firma_daten("Gemeinde Abnahmedorf", ist_gemeinde=True, plz="8999", aehnliche_bestaetigt=True),
    )
    assert r.status_code == 409, r.text
    assert fehlercode(r) == "dublette_gemeinde"
    # gleicher Name, andere PLZ ist eine andere Gemeinde
    r = client.post(
        f"{API}/firmen",
        json=firma_daten("Gemeinde Abnahmedorf", ist_gemeinde=True, plz="8998", aehnliche_bestaetigt=True),
    )
    assert r.status_code == 201, r.text


def test_abnahme_k02_ohne_nummer_keine_harte_sperre_fuer_firmen(client, testnutzer):
    """Firmen ohne UID/FN (keine Gemeinde) werden nicht hart gesperrt; zwei Firmen mit verschiedenen UIDs sind erlaubt."""
    neue_firma(client, "Abnahme Ohne Nummer", uid="ATU44444444")
    neue_firma(client, "Abnahme Ohne Nummer Zwei", uid="ATU55555555")


# ---------------------------------------------------------------- K-03


def test_abnahme_k03_aehnliche_beim_tippen_ohne_rechtsform(client, testnutzer):
    neue_firma(client, "Lichtwerk Abnahme GmbH")
    als(client, "TVK")
    for eingabe in ("Lichtwerk Abnahme AG", "Lichtwerk Abnahme", "lichtwerk abnahme kg", "Lichtwerk Abn"):
        r = client.get(f"{API}/firmen/aehnliche", params={"name": eingabe})
        assert r.status_code == 200
        namen = [t["name"] for t in r.json()["treffer"]]
        assert "Lichtwerk Abnahme GmbH" in namen, (eingabe, namen)
    norm = client.get(f"{API}/firmen/aehnliche", params={"name": "Lichtwerk Abnahme GmbH"}).json()["suchbegriff_normalisiert"]
    assert "gmbh" not in norm.lower()


def test_abnahme_k03_neuanlage_bei_treffern_nur_mit_bestaetigung(client, testnutzer):
    neue_firma(client, "Sonnenlicht Abnahme GmbH")
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Sonnenlicht Abnahme AG"))
    assert r.status_code == 409 and fehlercode(r) == "aehnliche_firmen"
    assert any(t["name"] == "Sonnenlicht Abnahme GmbH" for t in r.json()["details"]["treffer"])
    r = client.post(f"{API}/firmen", json=firma_daten("Sonnenlicht Abnahme AG", aehnliche_bestaetigt=True))
    assert r.status_code == 201
    f = r.json()
    assert f["aehnliche_bestaetigt_von"] is not None and f["aehnliche_bestaetigt_am"] is not None


def test_abnahme_k03_ohne_treffer_keine_bestaetigung_noetig(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Quxwerk Einzigartig"))
    assert r.status_code == 201, r.text
    assert r.json()["aehnliche_bestaetigt_von"] is None


# ---------------------------------------------------------------- K-04


def test_abnahme_k04_verkauf_und_akquise_duerfen_nicht_direkt_anlegen(client, testnutzer):
    for k in ("TVK", "TEA"):
        als(client, k)
        r = client.post(f"{API}/firmen", json=firma_daten(f"Abnahme Direkt {k}", aehnliche_bestaetigt=True))
        assert r.status_code == 403, (k, r.text)
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Abnahme Direkt Innendienst", aehnliche_bestaetigt=True))
    assert r.status_code == 201


def test_abnahme_k04_vorschlag_wird_vom_innendienst_freigegeben(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Abnahme Vorschlagsfirma Nord", aehnliche_bestaetigt=True))
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    assert r.json()["status"] == "offen"
    # noch keine Firma
    als(client, "TID")
    assert client.get(f"{API}/firmen", params={"suche": "Vorschlagsfirma Nord"}).json()["gesamt"] == 0
    # Verkäufer darf nicht selbst freigeben
    als(client, "TVK")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code in (403, 404)
    # Innendienst sieht offene Freigabe und gibt frei
    als(client, "TID")
    offen = client.get(f"{API}/freigaben", params={"status": "offen", "typ": "firma_anlage"}).json()["eintraege"]
    assert any(f["id"] == fid for f in offen)
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "freigegeben"
    firma_id = r.json()["ergebnis_id"]
    f = client.get(f"{API}/firmen/{firma_id}").json()
    assert f["name"] == "Abnahme Vorschlagsfirma Nord"
    ich = client.get(f"{API}/auth/ich").json()
    assert f["erstellt_von"] == ich["id"]


def test_abnahme_k04_abgelehnter_vorschlag_legt_keine_firma_an(client, testnutzer):
    als(client, "TEA")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Abnahme Ablehnfirma Sued", aehnliche_bestaetigt=True))
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "gibt es schon"})
    assert r.status_code == 200 and r.json()["status"] == "abgelehnt"
    assert client.get(f"{API}/firmen", params={"suche": "Ablehnfirma"}).json()["gesamt"] == 0
    # Antragsteller sieht das Ergebnis
    als(client, "TEA")
    meine = client.get(f"{API}/freigaben", params={"meine": "true"}).json()["eintraege"]
    assert any(f["id"] == fid and f["status"] == "abgelehnt" and f["kommentar"] == "gibt es schon" for f in meine)


def test_abnahme_k04_innendienst_wird_benachrichtigt(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Abnahme Benachrichtigung Ost", aehnliche_bestaetigt=True))
    assert r.status_code == 201
    als(client, "TID")
    arten = [b["art"] for b in client.get(f"{API}/benachrichtigungen").json()["eintraege"]]
    assert "freigabe_offen" in arten


def test_abnahme_k04_nur_wenige_personen_mit_anlagerecht(client, testnutzer):
    """'nur berechtigte Personen (1–2 im Innendienst)': das Recht ist je Person steuerbar (R-01)."""
    als(client, "TID")
    ich = client.get(f"{API}/auth/ich").json()
    assert "firma.anlegen" in ich["rechte"]
    from tests.hilfen import recht_entziehen

    recht_entziehen(client, "TID", "firma.anlegen")
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Abnahme Ohne Recht", aehnliche_bestaetigt=True))
    assert r.status_code == 403
