"""Pydantic-Schemas der API (Phase 3: Anmeldung, Benutzer, Rechte) [R-01] [T-05]."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

KUERZEL_MUSTER = r"^[A-Za-z]{1,6}$"  # wird in Großbuchstaben gespeichert (benutzer.kuerzel ^[A-Z]{1,6}$)


class Fehler(BaseModel):
    """Einheitliches Fehlerformat."""

    code: str = Field(examples=["nicht_angemeldet"])
    meldung: str = Field(examples=["Bitte melden Sie sich an."])
    details: object | None = None


class RollenvorlageKurz(BaseModel):
    code: str
    bezeichnung: str


class BenutzerIch(BaseModel):
    """Angemeldeter Benutzer mit wirksamen Rechten [R-01]."""

    id: int
    name: str = Field(description="vorname + ' ' + nachname")
    kuerzel: str
    email: str | None
    rollenvorlage: RollenvorlageKurz
    rechte: list[str] = Field(description="wirksame Rechte-Codes aus v_benutzer_recht")


class AnmeldenEingabe(BaseModel):
    login: str = Field(min_length=1, description="Kürzel (z. B. ADM) oder E-Mail-Adresse")
    passwort: str = Field(min_length=1)


class AnmeldenAntwort(BaseModel):
    benutzer: BenutzerIch


class TokenEingabe(BaseModel):
    name: str | None = Field(default=None, max_length=200, examples=["Claude Desktop"])
    art: Literal["api", "mcp"] = "api"
    gueltig_tage: int = Field(default=90, ge=1, le=365)


class TokenAntwort(BaseModel):
    id: int
    name: str | None
    art: str
    gueltig_bis: datetime
    token: str = Field(description="Klartext, wird nur dieses eine Mal angezeigt")


class TokenInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str | None
    art: str
    erstellt_am: datetime
    gueltig_bis: datetime
    zuletzt_genutzt_am: datetime | None
    widerrufen_am: datetime | None


class Gesundheit(BaseModel):
    status: str = Field(examples=["ok"])
    datenbank: str = Field(examples=["ok"])


# ---------------------------------------------------------------- Rechte [R-01]


class RechtAusgabe(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    bezeichnung: str
    kennungen: str


class RollenvorlageAusgabe(BaseModel):
    id: int
    code: str
    bezeichnung: str
    rechte: list[str]


class RechtAbweichung(BaseModel):
    recht_code: str
    erlaubt: bool = Field(description="true = zusätzlich zur Vorlage, false = entzogen")


class RechteEingabe(BaseModel):
    """Ersetzt alle Abweichungen einer Person von ihrer Rollenvorlage [R-01] [R-02] [R-03]."""

    abweichungen: list[RechtAbweichung]


class BenutzerAuswahl(BaseModel):
    """[R-02] [K-09] Kurzdaten für Auswahllisten (Betreuer), für alle angemeldeten Personen."""

    id: int
    kuerzel: str
    name: str
    ist_verkaeufer: bool
    aktiv: bool


class RechtDetail(BaseModel):
    """[R-01] Ein Recht aus Sicht einer Person: Vorlage, Abweichung, wirksam (aus v_benutzer_recht)."""

    code: str
    bezeichnung: str
    kennungen: str
    vorlage: bool = Field(description="steht in der Rollenvorlage")
    abweichung: bool | None = Field(description="true = zusätzlich, false = entzogen, null = keine Abweichung")
    wirksam: bool


class PasswortAendern(BaseModel):
    """[R-01] POST /auth/passwort: eigenes Passwort ändern."""

    model_config = ConfigDict(extra="forbid")
    altes_passwort: str = Field(min_length=1)
    neues_passwort: str = Field(min_length=8)


class BenutzerKurzAusgabe(BaseModel):
    id: int
    kuerzel: str
    name: str


class BenutzerAusgabe(BaseModel):
    id: int
    kuerzel: str
    vorname: str
    nachname: str
    name: str
    email: str | None
    rollenvorlage: RollenvorlageKurz
    team_id: int | None
    ist_verkaeufer: bool
    nebenstelle: str | None
    sprache: str
    aktiv: bool
    hat_login: bool = Field(description="false, wenn kein Passwort gesetzt ist")
    abweichungen: list[RechtAbweichung]
    rechte: list[str]
    ist_letzter_admin: bool = Field(
        default=False, description="[R-01] true: Deaktivieren, Login entfernen, Vorlage ohne Recht, Entzug ergeben 409 letzter_admin"
    )
    rechte_detail: list[RechtDetail] = Field(default_factory=list, description="[R-01] alle Rechte aus GET /rechte, sortiert nach code")
    hinweise: list[str] = Field(
        default_factory=list,
        description="[R-01] nur in Antworten auf PATCH/PUT: abweichung_ueberfluessig:<code>, abweichungen_bereinigt:<codes>",
    )


class BenutzerNeu(BaseModel):
    kuerzel: str = Field(pattern=KUERZEL_MUSTER)
    vorname: str = Field(min_length=1)
    nachname: str = Field(min_length=1)
    email: EmailStr | None = None
    passwort: str | None = Field(default=None, min_length=8)
    rollenvorlage: str = Field(description="Code der Rollenvorlage, z. B. verkauf")
    team_id: int | None = None
    ist_verkaeufer: bool = False
    nebenstelle: str | None = None
    sprache: Literal["de", "it"] = "de"
    aktiv: bool = True


class BenutzerAenderung(BaseModel):
    kuerzel: str | None = Field(default=None, pattern=KUERZEL_MUSTER)
    vorname: str | None = Field(default=None, min_length=1)
    nachname: str | None = Field(default=None, min_length=1)
    email: EmailStr | None = None
    passwort: str | None = Field(default=None, min_length=8)
    rollenvorlage: str | None = None
    team_id: int | None = None
    ist_verkaeufer: bool | None = None
    nebenstelle: str | None = None
    sprache: Literal["de", "it"] | None = None
    aktiv: bool | None = None
