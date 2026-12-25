"""Schemas Block W: Teams, Soll-Werte, Ist-Soll, Umsatz und Marge, Forecast, Pipeline, Lead-Quellen, Verlust
[W-01] [W-02] [W-03] [W-04] [K-06] [R-02] (Vertrag W1–W7).

EK-/Margenfelder sind optional und werden nur gesetzt, wenn die Person preise.ek_sehen hat; die Endpunkte geben mit
response_model_exclude_unset=True aus, sodass sie ohne Recht ganz fehlen (nicht null).
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas_firmen import BenutzerKurz, WertKurz


class IdName(BaseModel):
    id: int
    name: str


class LieferantKurz(BaseModel):
    id: int
    name: str
    sichtbar: bool


class Zeitraum(BaseModel):
    von: date
    bis: date


# ---------------------------------------------------------------- Teams (W1)


class TeamNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100, description="1–100 Zeichen, getrimmt")

    @field_validator("name")
    @classmethod
    def _trim(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name darf nicht leer sein")
        return v


class TeamAenderung(TeamNeu):
    pass


class TeamAusgabe(BaseModel):
    id: int
    name: str
    mitglieder: list[BenutzerKurz]


# ---------------------------------------------------------------- Soll-Werte (W2)


class SollMonatEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monat: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="JJJJ-MM")
    betrag: float | None = Field(default=None, ge=0, description="null löscht den Monat; höchstens zwei Nachkommastellen")


class SollEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gj: int = Field(ge=2000, le=2098)
    benutzer_id: int | None = None
    team_id: int | None = None
    monate: list[SollMonatEingabe] = Field(min_length=1)


class SollMonat(BaseModel):
    monat: str
    betrag: float | None


class SollZeile(BaseModel):
    gj: int
    ebene: Literal["gesamt", "team", "verkaeufer"]
    benutzer: BenutzerKurz | None
    team: IdName | None
    monate: list[SollMonat]
    summe: float


class SollUebersicht(BaseModel):
    gj: int
    zeilen: list[SollZeile]
    summe_verkaeufer: float
    summe_teams: float


# ---------------------------------------------------------------- Kopf (W0)


class Kopf(BaseModel):
    ist_basis: Literal["auftragseingang", "rechnung"]
    nur_sichtbare_firmen: bool
    ek_sichtbar: bool
    nur_eigene: bool
    stichtag: date


# ---------------------------------------------------------------- Ist-Soll (W3)


class IstSollSumme(BaseModel):
    soll: float | None
    soll_bis_stichtag: float | None
    ist: float
    auftragseingang: float
    umsatz_rechnung: float
    vorjahr_ist: float
    vorjahr_auftragseingang: float
    vorjahr_umsatz_rechnung: float
    erreichung_pct: float | None
    veraenderung_pct: float | None


class IstSollMonat(BaseModel):
    monat: str
    abgeschlossen: bool
    soll: float | None
    ist: float
    auftragseingang: float
    umsatz_rechnung: float
    vorjahr_ist: float
    vorjahr_auftragseingang: float
    vorjahr_umsatz_rechnung: float
    erreichung_pct: float | None


class IstSollZeile(BaseModel):
    benutzer: BenutzerKurz | None = None
    team: IdName | None = None
    summe: IstSollSumme


class IstSoll(Kopf):
    gj: int
    vorjahr: int
    vergleich: Literal["zeitraum", "ganzes_jahr"]
    zeitraum: Zeitraum
    vorjahr_zeitraum: Zeitraum
    ebene: Literal["gesamt", "team", "verkaeufer"]
    benutzer: BenutzerKurz | None
    team: IdName | None
    summe: IstSollSumme | None
    monate: list[IstSollMonat] | None
    zeilen: list[IstSollZeile] | None


# ---------------------------------------------------------------- Umsatz und Marge (W4)


class Werte(BaseModel):
    ist: float
    auftragseingang: float
    anzahl_bestellungen: int
    umsatz_rechnung: float
    anzahl_rechnungen: int
    # nur mit preise.ek_sehen (sonst fehlen die Schlüssel ganz, auswertung_dienst.EK_SCHLUESSEL)
    ek_bestellung: float | None = None
    marge_bestellung_eur: float | None = None
    marge_bestellung_pct: float | None = None
    anzahl_ohne_ek: int | None = None
    ek_rechnung: float | None = None
    marge_rechnung_eur: float | None = Field(default=None, description="nur Rechnungen mit Gegenstück (§15.14), nicht umsatz_rechnung - ek_rechnung")
    marge_rechnung_pct: float | None = Field(default=None, description="null, wenn Umsatz oder EK mit Gegenstück <= 0")
    marge_rechnung_anzahl_ohne_ek: int | None = Field(default=None, description="Ausgangsrechnungen ohne Gegenstück")
    marge_rechnung_anzahl_ohne_umsatz: int | None = Field(default=None, description="Eingangsrechnungen ohne Gegenstück")


class UmsatzZeile(Werte):
    art: Literal["eintrag", "partneranteile", "nicht_zugeordnet", "ohne_team", "ohne_konzern", "ohne_kunde", "ohne_lieferant"]
    verkaeufer: BenutzerKurz | None = None
    team: IdName | None = None
    kunde: IdName | None = None
    konzern: IdName | None = None
    lieferant: LieferantKurz | None = None
    monat: str | None = None


class UmsatzMarge(Kopf):
    gruppe: Literal["verkaeufer", "team", "kunde", "konzern", "lieferant", "monat"]
    zeitraum: Zeitraum
    summe: Werte
    eintraege: list[UmsatzZeile]
    gesamt: int
    seite: int
    pro_seite: int


# ---------------------------------------------------------------- Forecast und Pipeline (W5) [W-03]


class PlanWerte(BaseModel):
    """Planwerte des Verkäufers (Frage 41, Startwert: für alle sichtbar), keine Einkaufspreise. Darum nicht in EK_SCHLUESSEL."""

    anzahl: int
    budget: float
    gewichteter_umsatz: float
    erwartete_marge: float | None = None
    erwartete_marge_gewichtet: float | None = None


class ForecastZeile(PlanWerte):
    art: Literal["eintrag", "ueberfaellig", "spaeter", "ohne_monat", "ohne_team", "nicht_zugeordnet"]
    monat: str | None = None
    verkaeufer: BenutzerKurz | None = None
    team: IdName | None = None


class Forecast(Kopf):
    gruppe: Literal["monat", "verkaeufer", "team", "gesamt"]
    umfang: Literal["pipeline", "offen"]
    von: str | None
    bis: str | None
    summe: PlanWerte
    zeilen: list[ForecastZeile]


class PipelineSumme(PlanWerte):
    anzahl_ueberfaellig: int


class PipelinePhase(PipelineSumme):
    phase: WertKurz
    ist_pipeline: bool


class Pipeline(Kopf):
    phasen: list[PipelinePhase]
    summe_pipeline: PipelineSumme
    summe_offen: PipelineSumme


# ---------------------------------------------------------------- Lead-Quellen (W6), Verlust (W7) [W-04]


class QuelleWert(WertKurz):
    aktiv: bool


class QuelleWerte(BaseModel):
    leads: int
    leads_umgewandelt: int
    leads_verworfen: int
    leads_offen: int
    firmen_neu: int
    projekte_neu: int
    projekte_gewonnen: int
    projekte_verloren: int
    projekte_offen: int
    gewinnquote_pct: float | None
    ist: float
    auftragseingang: float
    umsatz_rechnung: float


class QuelleZeile(QuelleWerte):
    art: Literal["eintrag", "ohne_quelle"]
    quelle: QuelleWert | None = None


class LeadQuellen(Kopf):
    zeitraum: Zeitraum
    zeilen: list[QuelleZeile]
    summe: QuelleWerte


class VerlustWerte(BaseModel):
    anzahl: int
    budget: float
    vergabepreis_summe: float
    anzahl_mit_vergabepreis: int


class VerlustGrundZeile(VerlustWerte):
    art: Literal["eintrag", "ohne_grund"]
    grund: WertKurz | None = None
    anteil_pct: float | None


class VerlustMitbewerberZeile(VerlustWerte):
    art: Literal["eintrag", "unbekannt"]
    mitbewerber: WertKurz | None = None


class Verlust(Kopf):
    zeitraum: Zeitraum
    summe: VerlustWerte
    je_grund: list[VerlustGrundZeile]
    je_mitbewerber: list[VerlustMitbewerberZeile]
