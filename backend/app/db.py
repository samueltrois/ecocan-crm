"""Datenbankverbindung und Sitzung je Request [T-06].

Das Änderungsprotokoll schreibt der Trigger protokoll_schreiben() (backend/schema.sql).
Er liest je Transaktion die Einstellungen app.benutzer_id und app.kanal. Diese werden
transaktionslokal gesetzt (set_config(..., true) entspricht SET LOCAL), damit beim
Verbindungs-Pool nie ein Benutzer in den nächsten Request "durchsickert".

Benutzer und Kanal stehen in session.info. Ein after_begin-Ereignis setzt sie zu Beginn
jeder Transaktion, also auch nach einem commit() mitten im Request.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import einstellungen


class Basis(DeclarativeBase):
    pass


_engine: Engine | None = None
_SessionFabrik: sessionmaker[Session] | None = None


def engine() -> Engine:
    global _engine, _SessionFabrik
    if _engine is None:
        _engine = create_engine(einstellungen().database_url, pool_pre_ping=True, future=True)
        _SessionFabrik = sessionmaker(bind=_engine, autoflush=True, expire_on_commit=False)
    return _engine


def engine_schliessen() -> None:
    """Verbindungs-Pool schließen (Tests, Herunterfahren)."""
    global _engine, _SessionFabrik
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionFabrik = None


def neue_sitzung(kanal: str = "web", benutzer_id: int | None = None) -> Session:
    engine()
    assert _SessionFabrik is not None
    sitzung = _SessionFabrik()
    sitzung.info["kanal"] = kanal
    sitzung.info["benutzer_id"] = benutzer_id
    return sitzung


def _kontext_sql(sitzung_oder_verbindung, benutzer_id: int | None, kanal: str | None) -> None:
    sitzung_oder_verbindung.execute(
        text("SELECT set_config('app.benutzer_id', :b, true), set_config('app.kanal', :k, true)"),
        {"b": "" if benutzer_id is None else str(benutzer_id), "k": kanal or ""},
    )


@event.listens_for(Session, "after_begin")
def _nach_transaktionsbeginn(sitzung: Session, _transaktion, verbindung) -> None:
    # [T-06] Protokoll-Kontext in jeder neuen Transaktion setzen
    if "kanal" in sitzung.info:
        _kontext_sql(verbindung, sitzung.info.get("benutzer_id"), sitzung.info.get("kanal"))


def kontext_setzen(sitzung: Session, benutzer_id: int | None, kanal: str) -> None:
    """Benutzer und Kanal für das Änderungsprotokoll setzen [T-06].

    Wirkt sofort in der laufenden Transaktion und in allen folgenden dieser Sitzung.
    """
    sitzung.info["benutzer_id"] = benutzer_id
    sitzung.info["kanal"] = kanal
    if sitzung.in_transaction():
        _kontext_sql(sitzung, benutzer_id, kanal)


def db_sitzung() -> Iterator[Session]:
    """FastAPI-Abhängigkeit: eine Sitzung je Request. Schreibende Endpunkte rufen commit() selbst auf."""
    sitzung = neue_sitzung(kanal="web")
    try:
        yield sitzung
    except Exception:
        sitzung.rollback()
        raise
    finally:
        sitzung.close()
