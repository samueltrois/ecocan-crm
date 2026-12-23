"""Schutz gegen Passwort-Raten bei POST /auth/anmelden [T-02] [T-06] [R-01] (Art. 32 DSGVO), ohne Datenmodelländerung.

* In-Memory-Zähler der Fehlversuche je normalisiertem Login (getrimmt, klein) und je Client-IP, gleitendes Fenster.
* Ab ANMELDUNG_MAX_VERSUCHE Fehlversuchen innerhalb von ANMELDUNG_SPERRE_MINUTEN: 429 `zu_viele_versuche` mit
  Retry-After, auch bei richtigem Passwort. Die Prüfung läuft vor der Passwortprüfung.
* Erfolgreiche Anmeldung setzt den Login-Zähler zurück (der IP-Zähler läuft ab).
* Kein Hinweis, ob der Login existiert: Zähler und Antwort sind für bekannte und unbekannte Logins gleich.
* Client-IP: `request.client.host`; X-Forwarded-For nur, wenn die Verbindung von einem vertrauten Proxy kommt
  (ANMELDUNG_VERTRAUTE_PROXIES, kommagetrennt), dann der rechte Eintrag. Hinweis: uvicorn mit --proxy-headers setzt
  client.host im Container bereits aus dem Kopf des Proxys (Caddy).
* Der Zähler gilt je Prozess; bei mehreren API-Prozessen zählt jeder für sich.
"""

import math
import threading
import time
from collections import deque

from fastapi import Request

from app.config import einstellungen
from app.fehler import ApiFehler

_sperre = threading.Lock()
_login: dict[str, deque[float]] = {}
_ip: dict[str, deque[float]] = {}


def zuruecksetzen() -> None:
    with _sperre:
        _login.clear()
        _ip.clear()


def login_schluessel(login: str) -> str:
    return (login or "").strip().lower()


def client_ip(request: Request) -> str:
    host = request.client.host if request.client else "unbekannt"
    vertraut = {p.strip() for p in (einstellungen().anmeldung_vertraute_proxies or "").split(",") if p.strip()}
    weiter = request.headers.get("x-forwarded-for")
    if host in vertraut and weiter:
        letzte = [t.strip() for t in weiter.split(",") if t.strip()]
        if letzte:
            return letzte[-1]
    return host


def _fenster() -> float:
    return einstellungen().anmeldung_sperre_minuten * 60.0


def _aufraeumen(liste: deque[float], jetzt: float) -> None:
    while liste and liste[0] <= jetzt - _fenster():
        liste.popleft()


def pruefen(login: str, ip: str) -> None:
    """429, wenn Login oder IP die Grenze erreicht haben (vor der Passwortprüfung)."""
    e = einstellungen()
    jetzt = time.monotonic()
    warten = 0.0
    with _sperre:
        for tabelle, schluessel in ((_login, login_schluessel(login)), (_ip, ip)):
            liste = tabelle.get(schluessel)
            if not liste:
                continue
            _aufraeumen(liste, jetzt)
            if len(liste) >= e.anmeldung_max_versuche:
                warten = max(warten, liste[len(liste) - e.anmeldung_max_versuche] + _fenster() - jetzt)
    if warten > 0:
        sekunden = max(1, math.ceil(warten))
        raise ApiFehler(429, "zu_viele_versuche", "Zu viele fehlgeschlagene Anmeldeversuche. Bitte später erneut versuchen.",
                        {"retry_after": sekunden}, headers={"Retry-After": str(sekunden)})


def fehlschlag(login: str, ip: str) -> None:
    jetzt = time.monotonic()
    with _sperre:
        for tabelle, schluessel in ((_login, login_schluessel(login)), (_ip, ip)):
            liste = tabelle.setdefault(schluessel, deque())
            _aufraeumen(liste, jetzt)
            liste.append(jetzt)


def erfolg(login: str) -> None:
    with _sperre:
        _login.pop(login_schluessel(login), None)
