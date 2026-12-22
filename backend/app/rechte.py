"""Rechteprüfung serverseitig [R-01] [R-02] [R-03].

Wirksame Rechte = Rechte der Rollenvorlage + Zusätze (benutzer_recht.erlaubt = true)
− Entzüge (benutzer_recht.erlaubt = false). Quelle ist die Sicht v_benutzer_recht.

R-02: firma.lesen_alle und preise.ek_sehen stehen in allen Vorlagen und lassen sich je
Person entziehen. R-03: felder.verwalten steht in keiner Vorlage.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.fehler import ApiFehler
from app.modelle import Benutzer

# Rechte mit Sonderrolle (Konstanten für spätere Phasen)
RECHT_FIRMA_LESEN_ALLE = "firma.lesen_alle"   # R-02 Zeilenfilter
RECHT_PREISE_EK_SEHEN = "preise.ek_sehen"     # R-02 Feldfilter
RECHT_FELDER_VERWALTEN = "felder.verwalten"   # R-03
RECHT_BENUTZER_VERWALTEN = "benutzer.verwalten"  # R-01
RECHT_PROJEKT_BEARBEITEN = "projekt.bearbeiten"  # P-01 bis P-18
RECHT_RECHNUNG_BEARBEITEN = "rechnung.bearbeiten"  # P-10, W-01, W-02 (ab 0003)
RECHT_PROVISION_BEARBEITEN = "provision.bearbeiten"  # P-11, W-02 (ab 0003)
RECHT_ANGEBOT_BEARBEITEN = "angebot.bearbeiten"  # A-01 bis A-08
RECHT_MARGE_FREIGEBEN = "angebot.marge_freigeben"  # A-03
RECHT_EINSTELLUNGEN_VERWALTEN = "einstellungen.verwalten"  # A-01, A-02, A-03, P-09
RECHT_TEXTVORLAGEN_VERWALTEN = "textvorlagen.verwalten"  # A-07, A-08, K-19 (ab 0005, 12.1)


def wirksame_rechte(sitzung: Session, benutzer_id: int) -> list[str]:
    zeilen = sitzung.execute(
        text("SELECT recht_code FROM v_benutzer_recht WHERE benutzer_id = :b ORDER BY recht_code"),
        {"b": benutzer_id},
    )
    return [z[0] for z in zeilen]


@dataclass
class Angemeldet:
    """Angemeldeter Benutzer mit wirksamen Rechten und Kanal (web, api, mcp)."""

    benutzer: Benutzer
    rechte: set[str] = field(default_factory=set)
    kanal: str = "web"
    token_id: int | None = None

    def hat(self, recht: str) -> bool:
        return recht in self.rechte


def recht_erforderlich(code: str) -> Callable[..., Angemeldet]:
    """FastAPI-Abhängigkeit: 403, wenn dem angemeldeten Benutzer das Recht fehlt [R-01]."""
    from app.auth import angemeldeter_benutzer  # zyklischen Import vermeiden

    def _pruefen(angemeldet: Angemeldet = Depends(angemeldeter_benutzer)) -> Angemeldet:
        if not angemeldet.hat(code):
            raise ApiFehler(
                403,
                "keine_berechtigung",
                "Dafür fehlt Ihnen die Berechtigung.",
                {"recht": code},
            )
        return angemeldet

    _pruefen.__name__ = f"recht_{code.replace('.', '_')}"
    return _pruefen
