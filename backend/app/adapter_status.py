"""Welche Adapter sind aktiv, und laufen sie im Testmodus? [T-03] [K-14] bis [K-20] [P-15] [P-19].

Liest nur die gewählten Adapter-Namen aus der Konfiguration. Zugangsdaten, Schlüssel, Tokens und URLs
werden nie ausgegeben. Die Adapter selbst werden nicht erzeugt (kein Netz, keine 503).
"""

from app.config import einstellungen

# dienst -> (Bezeichnung, Kennungen, Attribut in der Konfiguration, {wahl: (testmodus, bereit)})
DIENSTE: list[tuple[str, str, str, str, dict[str, tuple[bool, bool]]]] = [
    ("m365", "Outlook / Microsoft 365 (E-Mail, Kalender)", "K-14, P-15", "m365_adapter", {"test": (True, True), "graph": (False, False)}),
    ("mailversand", "E-Mail-Versand", "K-19, P-08", "mail_adapter", {"test": (True, True), "smtp": (False, True), "graph": (False, False)}),
    ("ki", "KI-Dienst", "K-15, K-21, P-19, A-06", "ki_adapter",
     {"test": (True, True), "ollama": (False, False), "anthropic": (False, False), "claude": (False, False)}),
    ("transkription", "Spracherkennung", "K-21", "transkription_adapter", {"test": (True, True), "whisper_lokal": (False, False), "whisper": (False, False)}),
    ("telefon", "Telefonanlage", "K-17", "telefon_adapter", {"test": (True, True), "tel_link": (False, True)}),
    ("website", "Website-Formular", "K-20", "", {}),
    ("vies", "EU-UID-Prüfung (VIES)", "K-16", "vies_adapter", {"test": (True, True), "vies": (False, False)}),
    ("recherche", "Firmenrecherche im Internet", "K-16", "recherche_adapter", {"test": (True, True), "web": (False, False)}),
    ("geo", "Geocoding", "K-18", "geo_adapter", {"test": (True, True), "nominatim": (False, False)}),
    ("routing", "Routenplanung", "K-18", "routing_adapter", {"test": (True, True), "osrm": (False, False)}),
]


def adapter_status() -> list[dict]:
    e = einstellungen()
    aus = []
    for dienst, bezeichnung, kennungen, attribut, bekannt in DIENSTE:
        if dienst == "website":
            bereit = bool(e.website_secret)
            aus.append({"dienst": dienst, "bezeichnung": bezeichnung, "adapter": "hmac" if bereit else "nicht_konfiguriert",
                        "testmodus": False, "bereit": bereit, "kennungen": kennungen})
            continue
        wahl = (getattr(e, attribut) or "test").strip().lower()
        if dienst == "telefon" and wahl not in bekannt:
            testmodus, bereit = False, False  # konkrete Anlage: Anbindung folgt in Phase 6
        else:
            testmodus, bereit = bekannt.get(wahl, (False, False))
        eintrag = {"dienst": dienst, "bezeichnung": bezeichnung, "adapter": wahl, "testmodus": testmodus, "bereit": bereit, "kennungen": kennungen}
        if dienst == "ki":
            # [A-06] (12.8) Datenschutz: Lieferanten-PDFs gehen nur mit KI_DOKUMENTE_EXTERN=true an einen externen Dienst
            eintrag["dokumente_extern"] = bool(e.ki_dokumente_extern)
        aus.append(eintrag)
    return aus
