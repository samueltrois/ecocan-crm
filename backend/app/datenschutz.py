"""Datenschutz bei der Erfassung per Sprache [K-21] (Art. 9 DSGVO).

Private Angaben werden nur gespeichert, wenn sie geschäftlich relevant sind (z. B. Pensionierung,
Nachfolger, Elternkarenz als Abwesenheit). Gesundheit und andere besondere Kategorien
(Art. 9 DSGVO: Gesundheit, Religion/Weltanschauung, politische Meinung, Gewerkschaft, sexuelle
Orientierung/Sexualleben, ethnische Herkunft, genetische/biometrische Daten; dazu Straftaten nach
Art. 10) werden per Begriffsliste erkannt und **vor dem Speichern** entfernt – auch vor der
Auswertung durch den KI-Adapter. Entfernt wird der ganze Satzteil (zwischen Satzzeichen bzw. Kommas).
Gemerkt wird nur die Kategorie, nie der entfernte Text.
"""

import re
from dataclasses import dataclass

# (Kategorie, Hinweis, Muster) – Muster auf Kleinschreibung; bewusst eng gefasst, damit geschäftliche
# Angaben (z. B. „Neubau Spital“, „OP-Beleuchtung“, „Gläubiger“, „katholische Pfarre“, „politische Gemeinde“,
# „Firma sucht Leuchten“, Nachname „Krebs“) bleiben. Die Liste ist eine Heuristik und wird mit Samuel abgestimmt.
SENSIBLE_BEGRIFFE: list[tuple[str, str, str]] = [
    # Gesundheit – nur auf Personen bezogen; Einrichtungen (Krankenhaus, Klinikum, OP-Saal, Psychiatrie,
    # Demenzstation, behindertengerecht) sind Kunden bzw. Projekte und bleiben.
    ("gesundheit", G := "Angabe zur Gesundheit",
     r"\bkrank(?!en(?:haus|häuser|hauses|kasse|kassen|anstalt|pflege|versicherung|transport|zimmer|station|trage))|erkrank"),
    ("gesundheit", G, r"\b(?:liegt|lag|musste|kam|kommt)\s+(?:\w+\s+){0,2}?(?:im|ins|aus dem)\s+(?:spital|krankenhaus|klinik)\b"),
    ("gesundheit", G, r"\b(?:im|ins)\s+(?:spital|krankenhaus)$|\b(?:auf|in)\s+(?:der\s+)?reha\b|\bkur\s+(?:in|im)\b"),
    ("gesundheit", G, r"\boperation\b|\boperiert|\b(?:eine|einer|der|seiner|ihrer)\s+op\b(?!-)|\b(?:knie|hüft|herz|augen|rücken|bandscheiben)-?op\b(?!-)"),
    ("gesundheit", G, r"\bdiagnostiziert|\bdiagnose\s+\w*(?:krebs|krankheit)|\b(?:in|eine|seine|ihre)\s+therapie\b|\bchemo|\b(?:an|hat|hatte|mit)\s+krebs\b"),
    ("gesundheit", G, r"herzinfarkt|schlaganfall|burn-?out|depressi|\bpsychisch|\bpsychiatrisch\s+(?:behandelt|in behandlung)"),
    ("gesundheit", G, r"\bdement\b|\b(?:an|hat|hatte)\s+(?:demenz|alzheimer|diabetes)|\bdiabetiker|\ballergisch|\ballergie\b"),
    ("gesundheit", G, r"\bverletzt\b|\bverletzung(?!sgefahr)|\bunfall\b|bandscheib|\bschwanger|fehlgeburt"),
    ("gesundheit", G, r"\b(?:bein|arm|hand|fuß|fuss|hüfte|rippe|knöchel|schulter)\w*\s+(?:ist\s+|war\s+)?gebrochen|\bhat sich\s+\w+\s+gebrochen"),
    ("gesundheit", G, r"\bmedikament(?:e|en)?\b|\b(?:zum|beim|vom)\s+(?:arzt|ärztin)\b|\barzttermin|\barztbesuch"),
    ("gesundheit", G, r"\b(?:ist|sind|wurde)\s+(?:\w+\s+)?behindert\b|\bbehinderung\b|\bbehindertenausweis|gesundheitlich\w*\s+(?:probleme|gründe|gründen|beschwerden)"),
    ("gesundheit", G, r"(?:alkohol|drogen|spiel)sucht|\bsüchtig|alkoholiker|\b(?:covid|corona)[\s-]?(?:positiv|erkrank|infiz)|\b(?:hat|hatte)\s+(?:covid|corona)\b"),
    # Religion / Weltanschauung – nur als Eigenschaft einer Person („ist katholisch“), nicht „katholische Pfarre“
    ("religion", R := "Angabe zu Religion oder Weltanschauung",
     r"\b(?:ist|sind|war|lebt)\s+(?:\w+\s+)?(?:katholisch|evangelisch|protestantisch|muslim\w*|moslem\w*|jüdisch|jude|jüdin|"
     r"gläubig(?!er)|religiös|atheist\w*|orthodox|konfessionslos)\b"),
    ("religion", R, r"\breligion\b|\bkonfession\b|\bramadan\b|\bbetet\b"),
    # Politik – nicht „politische Gemeinde“, nicht „der Kunde wählt Variante B“
    ("politik", P := "Angabe zur politischen Meinung",
     r"\bpartei(?:mitglied|buch|zugehörig|freund)|\b(?:övp|spö|fpö|kpö|neos)\b|\bwählt\s+(?:övp|spö|fpö|grün\w*|neos|kpö|rechts|links)"),
    ("politik", P, r"\bpolitische\s+(?:einstellung|meinung|ansicht|gesinnung)|\bpolitisch\s+(?:aktiv|engagiert|links|rechts)"),
    ("gewerkschaft", "Angabe zur Gewerkschaftszugehörigkeit", r"gewerkschaft(?!shaus)|\bögb\b(?!-)"),
    ("sexualleben", "Angabe zu Sexualleben oder sexueller Orientierung",
     r"\bschwul|\blesbisch|homosexu|\bbisexu|transgender|transsexu|\bqueer|\bsexuell|sexualleben"),
    ("herkunft", "Angabe zur ethnischen Herkunft", r"\bethnisch|\brasse\b|\bhautfarbe|migrationshintergrund"),
    ("genetik", "Genetische Angabe", r"\bgenetisch|\berbkrank"),
    ("strafrecht", "Angabe zu Straftaten", r"\bvorstrafe|\bvorbestraft|\bverurteilt\b|\bin\s+haft\b|\bsaß\s+(?:\w+\s+)?im\s+gefängnis"),
]
_MUSTER = [(k, h, re.compile(m)) for k, h, m in SENSIBLE_BEGRIFFE]

# Abkürzungen, nach denen ein Punkt keinen Satz beendet
_ABKUERZUNGEN = {"dr", "mag", "ing", "dipl", "prof", "hr", "fr", "bzw", "z", "b", "ca", "nr", "st", "str", "usw", "di"}


@dataclass
class Satzteil:
    text: str
    trenner: str  # folgendes Satzzeichen samt Leerraum ("" am Ende)


def satzteile(text: str) -> list[Satzteil]:
    """Text in Satzteile zerlegen: an . ! ? ; , und Gedankenstrich. Ein Punkt nach einer Ziffer
    („15.3.“) oder einer Abkürzung („Dr.“) trennt nicht."""
    teile: list[Satzteil] = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        z = text[i]
        ende = None
        if z in "!?;,":
            ende = i + 1
        elif z == "." and (i + 1 == n or text[i + 1].isspace()):
            vorher = re.search(r"(\S+)$", text[start:i])
            wort = vorher.group(1).lower().strip("(\"'„") if vorher else ""
            letzt = wort.split(".")[-1]
            danach = text[i + 1 :].lstrip()[:1]
            datum = bool(re.fullmatch(r"\d{1,2}", letzt))  # „15.“, „15.3.“
            if not (datum or letzt in _ABKUERZUNGEN or (danach and danach.islower())):
                ende = i + 1
        elif z in "–-" and 0 < i < n - 1 and text[i - 1] == " " and text[i + 1] == " ":
            ende = i + 1
        if ende is not None:
            j = ende
            while j < n and text[j].isspace():
                j += 1
            stueck = text[start:i].strip()
            if stueck:
                teile.append(Satzteil(stueck, text[i:j]))
            start = i = j
            continue
        i += 1
    rest = text[start:].strip()
    if rest:
        teile.append(Satzteil(rest, ""))
    return teile


def zusammensetzen(teile: list[Satzteil]) -> str:
    aus = "".join(t.text + t.trenner for t in teile).strip()
    return re.sub(r"\s+", " ", aus)


def sensible_kategorien(text: str) -> list[tuple[str, str]]:
    """Gefundene Kategorien (kategorie, hinweis) in einem Text, ohne Doppelte."""
    t = text.lower()
    gefunden: dict[str, str] = {}
    for kategorie, hinweis, muster in _MUSTER:
        if kategorie not in gefunden and muster.search(t):
            gefunden[kategorie] = hinweis
    return list(gefunden.items())


@dataclass
class Bereinigt:
    text: str
    entfernt: list[dict]  # [{"kategorie", "hinweis", "anzahl"}] – ohne den entfernten Text


def bereinigen(text: str | None) -> Bereinigt:
    """Satzteile mit sensiblen Angaben entfernen [K-21]. Ein entfernter Satzschluss geht auf den
    vorherigen Satzteil über, damit der Rest lesbar bleibt."""
    if not text:
        return Bereinigt(text or "", [])
    behalten: list[Satzteil] = []
    zaehler: dict[str, dict] = {}
    for teil in satzteile(text):
        kategorien = sensible_kategorien(teil.text)
        if not kategorien:
            behalten.append(teil)
            continue
        for kategorie, hinweis in kategorien:
            eintrag = zaehler.setdefault(kategorie, {"kategorie": kategorie, "hinweis": hinweis, "anzahl": 0})
            eintrag["anzahl"] += 1
        if behalten and teil.trenner.strip() in (".", "!", "?", "") and behalten[-1].trenner.strip() in (",", "–", "-", ";"):
            behalten[-1] = Satzteil(behalten[-1].text, teil.trenner)
    return Bereinigt(zusammensetzen(behalten), list(zaehler.values()))


def entfernt_zusammenfuehren(*listen: list[dict]) -> list[dict]:
    summe: dict[str, dict] = {}
    for liste in listen:
        for e in liste or []:
            ziel = summe.setdefault(e["kategorie"], {"kategorie": e["kategorie"], "hinweis": e["hinweis"], "anzahl": 0})
            ziel["anzahl"] += int(e.get("anzahl", 1))
    return list(summe.values())
