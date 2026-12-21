"""KI-Adapter `test`, Datumsangaben und Datenschutz-Filter [K-21] (ohne Netz, nur synthetische Sätze)."""

from datetime import date

import pytest

from app.config import einstellungen
from app.datenschutz import bereinigen, satzteile
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.ki import KiKontext, ki_adapter
from app.integrationen.ki.datum import datum_finden
from app.integrationen.ki.test import TestAdapter
from app.integrationen.transkription import TestTranskription, transkription_adapter

pytestmark = pytest.mark.anforderung("K-21")
HEUTE = date(2026, 12, 21)  # Montag


def auswerten(text: str):
    return TestAdapter().sprachnotiz_auswerten(bereinigen(text).text, KiKontext(heute=HEUTE))


@pytest.mark.parametrize(
    ("ausdruck", "erwartet"),
    [
        ("nächster Besuch im März", date(2027, 3, 1)),
        ("im Dezember wieder", HEUTE),
        ("am 15.3. anrufen", date(2027, 3, 15)),
        ("Termin am 2.1.2027", date(2027, 1, 2)),
        ("am 23.12. melden", date(2026, 12, 23)),
        ("Termin am 15. März", date(2027, 3, 15)),
        ("Mitte Februar", date(2027, 2, 15)),
        ("Ende Februar", date(2027, 2, 28)),
        ("Anfang April 2027", date(2027, 4, 1)),
        ("nächste Woche", date(2026, 12, 28)),
        ("übernächste Woche", date(2027, 1, 4)),
        ("morgen", date(2026, 12, 22)),
        ("übermorgen", date(2026, 12, 23)),
        ("in zwei Wochen", date(2027, 1, 4)),
        ("in 10 Tagen", date(2026, 12, 31)),
        ("in drei Monaten", date(2027, 3, 21)),
        ("nächsten Monat", date(2027, 1, 1)),
        ("am Freitag", date(2026, 12, 25)),
        ("am Montag", date(2026, 12, 28)),
        ("im Frühjahr", date(2027, 3, 1)),
        ("kein Datum", None),
    ],
)
def test_k21_datumsangaben(ausdruck, erwartet):
    assert datum_finden(ausdruck, HEUTE) == erwartet


def test_k21_satzteile_trennen_nicht_bei_datum_und_titel():
    teile = [t.text for t in satzteile("Frau Dr. Muster kommt am 15.3. vorbei, sonst Anruf. Danke!")]
    assert teile == ["Frau Dr. Muster kommt am 15.3. vorbei", "sonst Anruf", "Danke"]


@pytest.mark.parametrize(
    ("satz", "kategorie"),
    [
        ("Er hatte übrigens eine Operation am Knie.", "gesundheit"),
        ("Sie ist seit zwei Wochen im Krankenstand.", "gesundheit"),
        ("Er war im Spital.", "gesundheit"),
        ("Er lag zwei Wochen im Krankenhaus.", "gesundheit"),
        ("Sie hatte eine OP an der Hüfte.", "gesundheit"),
        ("Nach seiner Knie-OP ist er zurück.", "gesundheit"),
        ("Er hat sich das Bein gebrochen.", "gesundheit"),
        ("Sie ist gläubig.", "religion"),
        ("Seine Frau ist schwanger.", "gesundheit"),
        ("Er ist sehr katholisch.", "religion"),
        ("Er ist Parteimitglied bei der ÖVP.", "politik"),
        ("Sie ist in der Gewerkschaft aktiv.", "gewerkschaft"),
        ("Er ist schwul.", "sexualleben"),
        ("Er ist vorbestraft.", "strafrecht"),
    ],
)
def test_k21_sensible_angaben_werden_entfernt(satz, kategorie):
    b = bereinigen(f"Besuch bei Firma Testbau Nord. {satz} Nächster Kontakt im März.")
    assert b.text == "Besuch bei Firma Testbau Nord. Nächster Kontakt im März."
    assert [e["kategorie"] for e in b.entfernt] == [kategorie]
    assert all(set(e) == {"kategorie", "hinweis", "anzahl"} for e in b.entfernt)  # kein Originaltext


@pytest.mark.parametrize(
    "satz",
    [
        "Herr Alt geht im Juni in Pension, Nachfolgerin ist Frau Neu.",
        "Frau Klein ist bis Herbst in Elternkarenz.",
        "Das Spital plant einen Neubau.",
        "Die Firma sucht neue Leuchten für die Halle.",
        "Herr Krebs ist neuer Einkaufsleiter.",
        "Die Kooperation mit dem Planer läuft gut.",
        "Die Pfarre will die Kirche neu beleuchten.",
        "Das Krankenhaus Nord plant neue OP-Beleuchtung im OP-Saal.",
        "Die Krankenkasse saniert ihr Bürogebäude.",
        "Wir waren gerade im Krankenhaus Nord bei der Technik.",
        "Das Klinikum hat eine neue Psychiatrie und eine Demenzstation gebaut.",
        "Die katholische Pfarre und das Evangelische Krankenhaus wollen LED.",
        "Der Kunde wählt Variante B.",
        "Die politische Gemeinde Musterdorf plant ein Gemeindeamt.",
        "Die Firma ist insolvent, wir sind als Gläubiger angemeldet.",
        "Das Gewerkschaftshaus bekommt neue Leuchten.",
        "Für die Corona-Förderung ist der Antrag gestellt.",
        "Der Umbau soll behindertengerecht sein, Verletzungsgefahr durch alte Leuchten.",
        "Die Justizanstalt möchte eine biometrische Zutrittskontrolle und neue Leuchten.",
        "Eine Leuchte ist gebrochen, bitte Ersatz schicken.",
    ],
)
def test_k21_geschaeftlich_relevante_angaben_bleiben(satz):
    b = bereinigen(satz)
    assert b.text == satz and b.entfernt == []


def test_k21_teilsatz_mit_gesundheit_wird_entfernt_rest_bleibt():
    b = bereinigen("Herr Beispielmann ist neuer Einkaufsleiter, war aber lange krank, nächster Besuch im März.")
    assert b.text == "Herr Beispielmann ist neuer Einkaufsleiter, nächster Besuch im März."
    assert b.entfernt[0]["kategorie"] == "gesundheit"


def test_k21_testadapter_beispielsatz():
    a = auswerten(
        "War gerade bei Firma Testbau Nord, kein Projekt, aber Tipp: Nachbarfirma Musterhallen GmbH baut neue Halle, "
        "Herr Beispielmann ist neuer Einkaufsleiter, nächster Besuch im März. Er hatte übrigens eine Operation am Knie."
    )
    assert a.firmenname == "Testbau Nord" and a.besuch
    assert [(t.firmenname, t.beschreibung) for t in a.tipps] == [("Musterhallen GmbH", "baut neue Halle")]
    assert [(p.anrede, p.nachname, p.funktion) for p in a.personen] == [("Herr", "Beispielmann", "Einkaufsleiter")]
    assert a.naechster_kontakt == date(2027, 3, 1)
    assert "Operation" not in a.notiz and "Knie" not in a.notiz


def test_k21_testadapter_personen_pension_nachfolger_karenz_kontaktdaten():
    a = auswerten(
        "Telefonat mit Alpenglanz KG: Frau Dr. Anna Muster ist die neue Einkaufsleiterin, Herr Alt geht im Juni in "
        "Pension, Nachfolgerin ist Frau Neu, Frau Klein ist bis Herbst in Elternkarenz, Herr Groß hat eine neue "
        "Durchwahl: 0664 1234567, Herr Weg ist nicht mehr bei der Firma. Wieder melden nächste Woche."
    )
    assert a.firmenname == "Alpenglanz KG" and not a.besuch
    p = {x.nachname: x for x in a.personen}
    assert (p["Muster"].anrede, p["Muster"].titel, p["Muster"].vorname, p["Muster"].funktion) == ("Frau", "Dr.", "Anna", "Einkaufsleiterin")
    assert p["Alt"].hinweis == "geht im Juni in Pension"
    assert p["Neu"].hinweis == "Nachfolgerin"
    assert p["Klein"].hinweis == "ist bis Herbst in Elternkarenz"
    assert p["Groß"].telefon == "+436641234567"
    assert p["Weg"].ausgeschieden
    assert a.naechster_kontakt == date(2026, 12, 28)


def test_k21_testadapter_tipp_mit_tippgeber_und_ohne_firma():
    a = auswerten("Tipp von Herrn Ober: die Gemeinde Musterdorf plant ein neues Gemeindeamt.")
    assert a.firmenname is None and a.hinweise
    assert [(t.firmenname, t.beschreibung, t.tippgeber_name) for t in a.tipps] == [
        ("Gemeinde Musterdorf", "plant ein neues Gemeindeamt", "Ober")
    ]


def test_k21_adapter_auswahl_und_nicht_konfiguriert(monkeypatch):
    assert ki_adapter().name == "test"
    for wahl, name in (("ollama", "ollama"), ("anthropic", "anthropic"), ("claude", "anthropic")):
        monkeypatch.setenv("KI_ADAPTER", wahl)
        einstellungen.cache_clear()
        adapter = ki_adapter()
        assert adapter.name == name
        with pytest.raises(AdapterNichtKonfiguriert, match="nicht konfiguriert"):
            adapter.sprachnotiz_auswerten("Test", KiKontext(heute=HEUTE))
    monkeypatch.setenv("KI_ADAPTER", "gibtsnicht")
    einstellungen.cache_clear()
    with pytest.raises(AdapterNichtKonfiguriert):
        ki_adapter()
    monkeypatch.setenv("TRANSKRIPTION_ADAPTER", "whisper_lokal")
    einstellungen.cache_clear()
    with pytest.raises(AdapterNichtKonfiguriert, match="nicht konfiguriert"):
        transkription_adapter().transkribieren(b"\x00\x01")
    monkeypatch.undo()
    einstellungen.cache_clear()


def test_k21_transkription_testmodus():
    t = TestTranskription()
    assert t.transkribieren("Besuch bei Firma Testbau Nord.".encode()) == "Besuch bei Firma Testbau Nord."
    assert "Firma" in t.transkribieren(bytes(range(256)))  # Audio -> fester Beispielsatz
