"""KI-Adapter `test`: regelbasierte, deterministische Auswertung deutscher Sprachnotizen [K-21].

Erkennt in gesprochenen Sätzen (je Satzteil):
* die besuchte Firma („War gerade bei Firma X“, „Besuch bei X“, „Termin bei X“),
* Tipps auf andere Firmen („Tipp: Nachbarfirma Y baut neue Halle“, „Tipp von Herrn Z: …“),
* neue oder geänderte Ansprechpartner („Herr Z ist neuer Einkaufsleiter“, „neue Einkaufsleiterin ist
  Frau Z“, „Frau Z ist Nachfolgerin“, „Herr Z geht im Juni in Pension“, „Frau Z ist bis Herbst in
  Elternkarenz“, „Herr Z ist nicht mehr bei uns“, „Herr Z hat eine neue Durchwahl: +43 …“),
* den nächsten Kontakt („nächster Besuch im März“, „wieder melden nächste Woche“, „Termin am 15.3.“).
Die Notiz ist der (bereits datenschutzbereinigte) Text.
"""

import re
from collections import deque

from app.integrationen.ki import (
    Abschlusschance,
    Auswertung,
    GruppeAuswahl,
    KiKontext,
    PdfAuswertung,
    PersonAngabe,
    ProjektKennzahlen,
    TippAngabe,
)
from app.datenschutz import satzteile
from app.integrationen.ki.datum import datum_finden

_N = r"[A-ZÄÖÜ][\wäöüßÄÖÜ'\-]*"
_PERSON = rf"(?P<anrede>Herrn?|Frau)\s+(?:(?P<titel>DDr\.|Dr\.|Mag\.|Ing\.|DI|Prof\.)\s+)?(?P<name>{_N}(?:\s+{_N})?)"
_STOPP = re.compile(
    r"\s+(?:wegen|zum|zur|heute|gestern|morgen|in|im|am|um|kein|keine|aber|war|ist|hat|wo|wegen|bzgl\.?)\b.*$"
)
_VERBEN = (
    r"baut|bauen|plant|planen|errichtet|saniert|renoviert|erweitert|sucht|braucht|benötigt|will|möchte|"
    r"bekommt|investiert|modernisiert|übersiedelt|zieht|stellt\s+um|tauscht"
)
_KONTAKT_WORTE = re.compile(
    r"nächste|wieder|erneut|melden|anrufen|nachfassen|wiedervorlage|termin|kontakt|besuch|treffen|vorbeischauen"
)
_KEINE_FUNKTION = {"Nachfolger", "Nachfolgerin", "Nicht"}


def _firmenname(roh: str) -> str | None:
    name = _STOPP.sub("", roh.strip()).strip(" .,:;–-\"„“")
    return name or None


def _person_aus(m: re.Match) -> PersonAngabe:
    teile = m.group("name").split()
    anrede = "Herr" if m.group("anrede").startswith("Herr") else "Frau"
    return PersonAngabe(
        nachname=teile[-1], vorname=" ".join(teile[:-1]) or None, anrede=anrede, titel=m.group("titel")
    )


def _telefon(wert: str) -> str | None:
    ziffern = re.sub(r"[^\d+]", "", wert)
    if ziffern.startswith("00"):
        ziffern = "+" + ziffern[2:]
    elif ziffern.startswith("0"):
        ziffern = "+43" + ziffern[1:]
    return ziffern if re.fullmatch(r"\+[1-9]\d{4,14}", ziffern) else None


class TestAdapter:
    name = "test"

    def sprachnotiz_auswerten(self, text: str, kontext: KiKontext) -> Auswertung:
        a = Auswertung(notiz=text.strip() or None)
        personen: dict[str, PersonAngabe] = {}

        def merken(p: PersonAngabe) -> PersonAngabe:
            schluessel = p.nachname.lower()
            vorhanden = personen.get(schluessel)
            if vorhanden is None:
                personen[schluessel] = p
                return p
            for feld in ("anrede", "titel", "vorname", "funktion", "hinweis", "telefon", "email"):
                if getattr(vorhanden, feld) is None and getattr(p, feld) is not None:
                    setattr(vorhanden, feld, getattr(p, feld))
            vorhanden.ausgeschieden = vorhanden.ausgeschieden or p.ausgeschieden
            return vorhanden

        teile = [t.text for t in satzteile(text)]
        tipp_teile: set[int] = set()

        # Tipps auf andere Firmen
        for i, t in enumerate(teile):
            m = re.search(rf"\bTipp(?:\s+von\s+{_PERSON})?\s*:?\s*(?P<rest>.*)$", t)
            rest = None
            geber = None
            if m:
                rest = m.group("rest")
                if m.group("name"):
                    geber = m.group("name")
            else:
                m2 = re.search(r"\bNachbar(?:firma|betrieb)\b\s*(?P<rest>.*)$", t)
                if m2:
                    rest = "Nachbarfirma " + m2.group("rest")
            if rest is None:
                continue
            tipp_teile.add(i)
            rest = re.sub(r"^(?:die|der|das|eine?)\s+", "", rest.strip())
            m3 = re.search(rf"^(?:Nachbarfirma|Nachbarbetrieb|Firma)?\s*(?P<name>.+?)\s+(?P<was>(?:{_VERBEN})\b.*)$", rest)
            if m3:
                a.tipps.append(TippAngabe(_firmenname(m3.group("name")), m3.group("was").strip(" ."), geber))
            elif rest:
                name = re.sub(r"^(?:Nachbarfirma|Nachbarbetrieb|Firma)\s+", "", rest)
                a.tipps.append(TippAngabe(_firmenname(name), rest.strip(" ."), geber))

        # Besuchte Firma
        normale = [t for i, t in enumerate(teile) if i not in tipp_teile]
        muster = [
            r"\bFirma\s+(?P<name>.+)$",
            r"\b(?:[Ww]ar|[Ww]aren|[Bb]in)\s+(?:\w+\s+){0,3}?bei\s+(?:der\s+|dem\s+)?(?P<name>[A-ZÄÖÜ].*)$",
            r"\b(?:Besuch|Termin|Gespräch|Telefonat|Meeting)\s+(?:bei|mit)\s+(?:der\s+|dem\s+)?(?P<name>[A-ZÄÖÜ].*)$",
        ]
        for mu in muster:
            for t in normale:
                t = t.split(":")[0]  # „Telefonat mit X: Frau Y …“
                if p := re.search(rf"\b{_PERSON}", t):
                    t = t[: p.start()]  # nur der Teil vor der ersten Person
                m = re.search(mu, t)
                if m and (name := _firmenname(m.group("name"))):
                    a.firmenname = name
                    break
            if a.firmenname:
                break
        a.besuch = bool(
            re.search(r"\b(?:war|waren|bin)\s+(?:\w+\s+){0,3}?bei\b|\bbesucht\b|\bbesuch\s+bei\b", text, re.IGNORECASE)
        )

        # Ansprechpartner
        person_teile: set[int] = set()
        for i, t in enumerate(teile):
            if i in tipp_teile:
                continue
            treffer = False
            if m := re.search(rf"{_PERSON}\s+geht\s+(?P<wann>.*?)\s*in\s+(?:Pension|Rente|den\s+Ruhestand)", t):
                p = merken(_person_aus(m))
                wann = m.group("wann").strip()
                p.hinweis = f"geht {wann} in Pension".replace("  ", " ") if wann else "geht in Pension"
                treffer = True
            elif m := re.search(rf"{_PERSON}\s+(?:ist|wurde)\s+(?:jetzt\s+|bereits\s+)?(?:pensioniert|in\s+Pension|im\s+Ruhestand)", t):
                p = merken(_person_aus(m))
                p.hinweis, p.ausgeschieden = "ist in Pension", True
                treffer = True
            if m := re.search(rf"Nachfolger(?P<in>in)?\s+(?:von\s+(?:Herrn?|Frau)\s+{_N}\s+)?(?:ist|wird)\s+{_PERSON}", t):
                p = merken(_person_aus(m))
                p.hinweis = p.hinweis or ("Nachfolgerin" if m.group("in") else "Nachfolger")
                treffer = True
            elif m := re.search(
                rf"{_PERSON}\s+(?:ist|wird)\s+(?:der\s+|die\s+|sein\s+|seine\s+|ihr\s+|ihre\s+)?Nachfolger(?P<in>in)?", t
            ):
                p = merken(_person_aus(m))
                p.hinweis = p.hinweis or ("Nachfolgerin" if m.group("in") else "Nachfolger")
                treffer = True
            if m := re.search(rf"{_PERSON}\s+(?:ist|geht)\s+(?P<rest>.*?(?:[Ee]ltern)?[Kk]arenz.*)$", t):
                p = merken(_person_aus(m))
                p.hinweis = f"ist {m.group('rest').strip(' .')}"
                treffer = True
            if m := re.search(
                rf"{_PERSON}\s+(?:ist\s+nicht\s+mehr\s+(?:bei|im|in|dort|da)\b|hat\s+(?:die\s+Firma\s+|das\s+Unternehmen\s+)?"
                rf"(?:verlassen|gekündigt)|arbeitet\s+nicht\s+mehr)",
                t,
            ):
                p = merken(_person_aus(m))
                p.ausgeschieden = True
                treffer = True
            if m := re.search(
                rf"{_PERSON}\s+(?:ist|wird)\s+(?:jetzt\s+|nun\s+|ab\s+sofort\s+|seit\s+kurzem\s+)?"
                rf"(?:der\s+|die\s+|unser\s+|unsere\s+)?(?:neue[rn]?\s+)?(?P<funktion>{_N})",
                t,
            ):
                if m.group("funktion") not in _KEINE_FUNKTION:
                    p = merken(_person_aus(m))
                    p.funktion = m.group("funktion")
                    treffer = True
            elif m := re.search(rf"\bneue[rn]?\s+(?P<funktion>{_N})\s+(?:ist|wird)\s+{_PERSON}", t):
                p = merken(_person_aus(m))
                p.funktion = m.group("funktion")
                treffer = True
            if m := re.search(
                rf"{_PERSON}\s+hat\s+(?:eine\s+)?neue\s+(?P<was>Durchwahl|Telefonnummer|Nummer|Handynummer|Mobilnummer|"
                rf"E-Mail(?:-Adresse)?|Mailadresse)\s*:?\s*(?P<wert>[^\s,;]+(?:\s+\d+)*)",
                t,
            ):
                p = merken(_person_aus(m))
                if "mail" in m.group("was").lower():
                    p.email = m.group("wert").strip(" .")
                elif tel := _telefon(m.group("wert")):
                    p.telefon = tel
                treffer = True
            if treffer:
                person_teile.add(i)
        a.personen = list(personen.values())

        # Nächster Kontakt
        for i, t in enumerate(teile):
            if i in person_teile or i in tipp_teile:
                continue
            if _KONTAKT_WORTE.search(t.lower()) and (d := datum_finden(t, kontext.heute)):
                a.naechster_kontakt = d
                break

        if not a.firmenname:
            a.hinweise.append("Im Text wurde keine Firma genannt.")
        return a

    def abschlusschance(self, kennzahlen: ProjektKennzahlen, kontext: KiKontext) -> Abschlusschance:
        """[P-19] Regelbasiert und deterministisch (siehe abschlusschance_regeln)."""
        return abschlusschance_regeln(kennzahlen)

    def pdf_auslesen(self, pdf: bytes, kontext: KiKontext) -> PdfAuswertung:
        """[A-06] Textebene mit pypdf, Zeilen per Regel (app/integrationen/ki/pdf.py)."""
        from app.integrationen.ki.pdf import pdf_auslesen_regeln

        return pdf_auslesen_regeln(pdf)

    def texte_glaetten(self, texte: list[str], kontext: KiKontext) -> list[str]:
        """[A-06] Deterministisch: Leerzeichen, Großschrift, feste Abkürzungsliste; gleiche Länge und Reihenfolge."""
        from app.integrationen.ki.pdf import text_glaetten

        return [text_glaetten(t) for t in texte]

    def produktgruppe_vorschlagen(self, texte: list[str], gruppen: list[GruppeAuswahl], kontext: KiKontext) -> list[str | None]:
        """[A-06] (12.16) Regelbasiert über Stichwörter (app/integrationen/ki/pdf.py); nur bei genau einem Treffer."""
        from app.integrationen.ki.pdf import gruppe_vorschlagen_regeln

        return [gruppe_vorschlagen_regeln(t, gruppen) for t in texte]

    def zusammenfassen(self, text: str, kontext: KiKontext) -> str:
        """[K-15] Deterministische Kurzfassung: erster Satz (gekürzt) plus erkannte Fakten
        (Ansprechpartner, Tipps, nächster Kontakt) aus denselben Regeln wie die Sprachnotiz."""
        text = (text or "").strip()
        if not text:
            return ""
        a = self.sprachnotiz_auswerten(text, kontext)
        saetze = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", text) if s.strip()]
        kern = saetze[0] if saetze else text
        if len(kern) > MAX_KERN:
            kern = kern[: MAX_KERN - 1].rsplit(" ", 1)[0] + "…"
        punkte = [kern]
        if a.firmenname and a.besuch:
            punkte.append(f"Besuch bei {a.firmenname}")
        for p in a.personen:
            name = " ".join(x for x in (p.anrede, p.titel, p.vorname, p.nachname) if x)
            details = ", ".join(x for x in (p.funktion, p.hinweis, "nicht mehr dort" if p.ausgeschieden else None) if x)
            punkte.append(f"Ansprechpartner {name}" + (f": {details}" if details else ""))
        for t in a.tipps:
            punkte.append(f"Tipp: {t.firmenname or 'Firma'} – {t.beschreibung}")
        if a.naechster_kontakt:
            punkte.append(f"Nächster Kontakt: {a.naechster_kontakt:%d.%m.%Y}")
        if len(saetze) > 1 and len(punkte) == 1:
            punkte.append(f"(weitere {len(saetze) - 1} Sätze im Text)")
        return "\n".join(f"• {p}" for p in punkte)


    def bericht_hinweise(self, kennzahlen: dict, kontext: KiKontext) -> list[str]:
        """[W-05] Feste Regeln (15.8). Zeichnet die Eingabe auf, damit Tests den Datenschutz prüfen können."""
        BERICHT_EINGABEN.append(kennzahlen)
        return margen_hinweise(kennzahlen) if kennzahlen["teil"] == "margen" else bericht_hinweise_regeln(kennzahlen)


BERICHT_EINGABEN: deque[dict] = deque(maxlen=20)
MAX_KERN = 200


# [P-19] Grundwert je Phase (regelbasiert, deterministisch; kein echtes Modell)
GRUNDWERT_PHASE = {"anfrage": 15, "lichtplanung": 30, "angebot": 45, "verhandlung": 65, "auftrag": 90, "lieferung": 95, "abgeschlossen": 100, "verloren": 0}


def abschlusschance_regeln(k: ProjektKennzahlen) -> Abschlusschance:
    """[P-19] Feste Regeln: Grundwert je Phase, Zu- und Abschläge für Kontakt, Wiedervorlage, Dauer in
    der Phase, Budget und Ausschreibung. Offene Projekte bleiben zwischen 1 und 99 %."""
    pct = GRUNDWERT_PHASE.get(k.phase, 20)
    gruende = [f"Phase {k.phase}: Grundwert {pct} %"]
    if k.phase in ("abgeschlossen", "verloren"):
        return Abschlusschance(pct, "; ".join(gruende) + ".")
    if k.tage_seit_letztem_kontakt is None:
        pct -= 10
        gruende.append("noch kein Kontakt im Verlauf (-10)")
    elif k.tage_seit_letztem_kontakt <= 14:
        pct += 10
        gruende.append(f"Kontakt vor {k.tage_seit_letztem_kontakt} Tagen (+10)")
    elif k.tage_seit_letztem_kontakt > 60:
        pct -= 15
        gruende.append(f"seit {k.tage_seit_letztem_kontakt} Tagen kein Kontakt (-15)")
    if k.kontakte_90_tage >= 3:
        pct += 5
        gruende.append(f"{k.kontakte_90_tage} Kontakte in 90 Tagen (+5)")
    if k.wiedervorlage_ueberfaellig_tage > 14:
        pct -= 10
        gruende.append(f"Wiedervorlage seit {k.wiedervorlage_ueberfaellig_tage} Tagen überfällig (-10)")
    if k.tage_in_phase > 120:
        pct -= 10
        gruende.append(f"seit {k.tage_in_phase} Tagen in derselben Phase (-10)")
    if not k.budget_vorhanden:
        pct -= 5
        gruende.append("kein Budget erfasst (-5)")
    if k.offene_ausschreibung:
        pct -= 5
        gruende.append("offene Ausschreibung, Wettbewerb (-5)")
    pct = max(1, min(99, pct))
    return Abschlusschance(pct, "; ".join(gruende) + f". Ergebnis {pct} % (Testmodus, regelbasiert).")


# ---------------------------------------------------------------- Monatsbericht [W-05]


def _prozent(wert: float) -> str:
    return f"{wert:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " %"


def bericht_hinweise_regeln(k: dict) -> list[str]:
    """[W-05] Regeln 1 bis 5 aus 15.8 (ohne EK-Werte)."""
    aus = []
    gj, monat = k["ist_soll_gj"], k["ist_soll_monat"]
    if gj["erreichung_pct"] is not None and gj["erreichung_pct"] < 90:
        aus.append(f"Das Ist im Geschäftsjahr liegt bei {_prozent(gj['erreichung_pct'])} des Solls bis zum Stichtag.")
    if monat["vorjahr_ist"]:
        diff = (monat["ist"] - monat["vorjahr_ist"]) / abs(monat["vorjahr_ist"]) * 100
        if abs(diff) >= 20:
            aus.append(f"Der Monat liegt {_prozent(abs(diff))} {'über' if diff > 0 else 'unter'} dem Vorjahresmonat.")
    aus += [f"Die Ampel von {z['kuerzel']} steht auf Rot ({z['anzahl_ueberfaellig']} "
            f"{'überfällige Wiedervorlage' if z['anzahl_ueberfaellig'] == 1 else 'überfällige Wiedervorlagen'})." for z in k["ampel"] if z["rot"]]
    groesster = max((z["anzahl"] for z in k["verlust"]), default=0)
    aus += [f"Verlustgrund „{z['grund']}“: {z['anzahl']} im Monat ({_prozent(z['anteil_pct'])} der Verluste)." for z in k["verlust"]
            if z["anzahl"] >= 3 or z["anzahl"] == groesster]
    aus += [f"Lead-Quelle „{z['quelle']}“: {z['leads']} {'Lead' if z['leads'] == 1 else 'Leads'}, noch keine Umwandlung." for z in k["lead_quellen"]
            if z["leads"] and not z["leads_umgewandelt"]]
    return aus


def margen_hinweise(k: dict) -> list[str]:
    """[W-05] [R-02] Regeln 6 und 7 aus 15.8 (nur für Leser mit preise.ek_sehen)."""
    aus, m, grenze = [], k["gesamt_monat"], k["mindestmarge_pct"]
    if grenze is not None and m["marge_bestellung_pct"] is not None and m["marge_bestellung_pct"] < grenze:
        aus.append(f"Die Bestellmarge des Monats ({_prozent(m['marge_bestellung_pct'])}) liegt unter der Mindestmarge von {_prozent(grenze)}.")
    if m["anzahl_ohne_ek"]:
        aus.append(f"Bestellungen ohne Einkaufspreis im Monat: {m['anzahl_ohne_ek']}. Die Marge ist unvollständig.")
    return aus
