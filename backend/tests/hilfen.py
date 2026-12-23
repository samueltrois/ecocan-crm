"""Gemeinsame Hilfen für die Fachtests (nur synthetische Testdaten) [T-07]."""

from datetime import date

from sqlalchemy import text

from app.db import neue_sitzung
from tests.conftest import ADMIN, anmelden

API = "/api/v1"


def heute() -> str:
    return date.today().isoformat()


def firma_daten(name: str, **weitere) -> dict:
    daten = {"name": name, "status": "interesse", "naechster_kontakt": heute()}
    daten.update(weitere)
    return daten


def als(client, kuerzel: str) -> dict:
    """Als Testnutzer anmelden (TGF, TVK, TID, TEA) und dessen Daten liefern."""
    return anmelden(client, kuerzel)


def als_admin(client) -> dict:
    return anmelden(client, ADMIN["login"], ADMIN["passwort"])


def benutzer_id(kuerzel: str) -> int:
    with neue_sitzung() as s:
        return s.execute(text("SELECT id FROM benutzer WHERE kuerzel = :k"), {"k": kuerzel}).scalar_one()


def recht_entziehen(client, kuerzel: str, recht: str) -> None:
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte", json={"abweichungen": [{"recht_code": recht, "erlaubt": False}]})
    assert r.status_code == 200, r.text


def firma_anlegen(client, name: str, kuerzel: str = "TID", **weitere) -> dict:
    """Firma über die API anlegen (Standard: als Innendienst mit Recht firma.anlegen)."""
    als(client, kuerzel)
    r = client.post(f"{API}/firmen", json=firma_daten(name, aehnliche_bestaetigt=True, **weitere))
    assert r.status_code == 201, r.text
    return r.json()


def projekt_mit_beteiligung(firma_id: int, verantwortlich_kuerzel: str, nummer: str = "900") -> int:
    """Abgeschlossenes Projekt mit Beteiligung der Firma direkt in der DB (Projekt-API folgt in Block P)."""
    with neue_sitzung(kanal="job") as s:
        pid = s.execute(
            text(
                "INSERT INTO projekt (nummer, name, phase_id, verantwortlich_id) VALUES (:n, 'Testprojekt', "
                "(SELECT id FROM auswahlwert WHERE liste = 'projektphase' AND code = 'abgeschlossen'), "
                "(SELECT id FROM benutzer WHERE kuerzel = :k)) RETURNING id"
            ),
            {"n": nummer, "k": verantwortlich_kuerzel},
        ).scalar_one()
        s.execute(
            text(
                "INSERT INTO projekt_beteiligung (projekt_id, firma_id, rolle_id) VALUES (:p, :f, "
                "(SELECT id FROM auswahlwert WHERE liste = 'projektrolle' AND code = 'auftraggeber'))"
            ),
            {"p": pid, "f": firma_id},
        )
        s.commit()
        return pid


def alembic_head() -> str:
    """Aktuelle Kopf-Revision der Migrationen [T-02]."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from app.config import BACKEND_DIR

    return ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()


def tag(delta: int) -> str:
    from datetime import timedelta

    return (date.today() + timedelta(days=delta)).isoformat()


def projekt_daten(name: str, verantwortlich_kuerzel: str | None = "TVK", **weitere) -> dict:
    """Gültiges offenes Projekt [P-03] [P-08]: Phase anfrage, Verantwortlicher, Wiedervorlage in 7 Tagen."""
    daten = {"name": name, "phase": "anfrage", "wiedervorlage_am": tag(7)}
    if verantwortlich_kuerzel:
        daten["verantwortlich_id"] = benutzer_id(verantwortlich_kuerzel)
    daten.update(weitere)
    return daten


def projekt_anlegen_api(client, name: str, kuerzel: str = "TVK", **weitere) -> dict:
    """Projekt über POST /projekte anlegen (Standard: als Verkauf, selbst verantwortlich)."""
    als(client, kuerzel)
    r = client.post(f"{API}/projekte", json=projekt_daten(name, **weitere))
    assert r.status_code == 201, r.text
    return r.json()


def feld_anlegen(objekt: str, code: str, datentyp: str = "text", auswahlliste: str | None = None, pflicht: bool = False,
                 aktiv: bool = True, bezeichnung: str | None = None) -> int:
    """[R-03] Felddefinition direkt in der DB anlegen (ohne API), z. B. für Tests anderer Blöcke mit Zusatzfeldern."""
    with neue_sitzung(kanal="job") as s:
        fid = s.execute(
            text(
                "INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp, auswahlliste, pflicht, aktiv) "
                "VALUES (:o, :c, :b, :d, :l, :p, :a) RETURNING id"
            ),
            {"o": objekt, "c": code, "b": bezeichnung or code.capitalize(), "d": datentyp, "l": auswahlliste, "p": pflicht, "a": aktiv},
        ).scalar_one()
        s.commit()
        return fid


def oeffnungsverfolgung_an() -> None:
    """[A-08] Startwert ist ab 0010 false (Art. 25 DSGVO); Tests zum Pixel schalten die Verfolgung selbst ein."""
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = 'true' WHERE schluessel = 'angebot_oeffnung_verfolgen'"))
        s.commit()
