"""Passwörter (Argon2) und Token (nur SHA-256-Hash gespeichert) [R-01] [T-05] [T-08]."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
# Vergleichshash, damit eine Anmeldung mit unbekanntem Login gleich lange dauert
_DUMMY_HASH = _hasher.hash("ecocan-dummy-passwort")


def passwort_hashen(passwort: str) -> str:
    return _hasher.hash(passwort)


def passwort_pruefen(passwort_hash: str | None, passwort: str) -> bool:
    try:
        return _hasher.verify(passwort_hash or _DUMMY_HASH, passwort) and passwort_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def token_erzeugen() -> str:
    """Zufälliges Token (Klartext wird nur einmal an den Nutzer ausgegeben)."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Deterministischer Hash für die Suche über zugangstoken.token_hash (UK)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
