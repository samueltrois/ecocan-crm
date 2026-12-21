"""Alembic-Umgebung [T-02]. URL aus DATABASE_URL; Migrationen laufen mit app.kanal = 'job'."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, text

from app.config import einstellungen

config = context.config
if config.config_file_name is not None and config.attributes.get("logging", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def run_migrations_offline() -> None:
    context.configure(url=einstellungen().database_url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    verbindung_extern = config.attributes.get("connection")
    if verbindung_extern is not None:
        _migrieren(verbindung_extern)
        return
    engine = create_engine(einstellungen().database_url)
    with engine.connect() as verbindung:
        _migrieren(verbindung)
    engine.dispose()


def _migrieren(verbindung) -> None:
    context.configure(connection=verbindung, transaction_per_migration=False)
    with context.begin_transaction():
        # [T-06] Protokoll-Kontext für Startwerte aus Migrationen
        verbindung.execute(text("SELECT set_config('app.kanal', 'job', true)"))
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
