"""ORM-Abbildung der in Phase 3 genutzten Tabellen aus backend/schema.sql [R-01] [T-05] [T-08].

Das Schema selbst kommt aus Alembic-Revision 0001 (schema.sql). Diese Klassen bilden
nur ab, sie erzeugen keine Tabellen. Fachtabellen folgen in Phase 4.
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Basis


class Recht(Basis):
    __tablename__ = "recht"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    bezeichnung: Mapped[str] = mapped_column(Text)
    kennungen: Mapped[str] = mapped_column(Text)


class Rollenvorlage(Basis):
    __tablename__ = "rollenvorlage"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    bezeichnung: Mapped[str] = mapped_column(Text)


class RollenvorlageRecht(Basis):
    __tablename__ = "rollenvorlage_recht"
    rollenvorlage_id: Mapped[int] = mapped_column(ForeignKey("rollenvorlage.id"), primary_key=True)
    recht_code: Mapped[str] = mapped_column(ForeignKey("recht.code"), primary_key=True)


class Team(Basis):
    __tablename__ = "team"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)


class Benutzer(Basis):
    __tablename__ = "benutzer"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kuerzel: Mapped[str] = mapped_column(Text)
    vorname: Mapped[str] = mapped_column(Text)
    nachname: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    passwort_hash: Mapped[str | None] = mapped_column(Text)
    rollenvorlage_id: Mapped[int] = mapped_column(ForeignKey("rollenvorlage.id"))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"))
    ist_verkaeufer: Mapped[bool] = mapped_column(Boolean, default=False)
    nebenstelle: Mapped[str | None] = mapped_column(Text)
    sprache: Mapped[str] = mapped_column(Text, default="de")
    aktiv: Mapped[bool] = mapped_column(Boolean, default=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    geaendert_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    geaendert_von: Mapped[int | None] = mapped_column(BigInteger)

    rollenvorlage: Mapped[Rollenvorlage] = relationship(lazy="joined")

    @property
    def name(self) -> str:
        return " ".join(t for t in (self.vorname, self.nachname) if t).strip()


class BenutzerRecht(Basis):
    __tablename__ = "benutzer_recht"
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"), primary_key=True)
    recht_code: Mapped[str] = mapped_column(ForeignKey("recht.code"), primary_key=True)
    erlaubt: Mapped[bool] = mapped_column(Boolean)


class Zugangstoken(Basis):
    __tablename__ = "zugangstoken"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    benutzer_id: Mapped[int] = mapped_column(ForeignKey("benutzer.id"))
    art: Mapped[str] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    gueltig_bis: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    zuletzt_genutzt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    widerrufen_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
