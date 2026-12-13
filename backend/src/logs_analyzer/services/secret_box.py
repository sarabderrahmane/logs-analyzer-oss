"""T-B-57 — Chiffrement symétrique des secrets de log sources.

On ne veut **pas** stocker des AWS access keys / SFTP passwords en clair
dans la DB metadata. Fernet (AES-128-CBC + HMAC-SHA256) est le minimum
standard pour ce besoin : clé symétrique, message auth intégré, format
URL-safe.

La clé vit dans ``Settings.log_sources_encryption_key`` (base64 32 bytes).
Si elle est absente :

- les **opérations admin** (créer une source, lire les credentials côté
  worker) lèvent :exc:`EncryptionUnavailableError` — refuse plutôt que
  de stocker en clair par défaut.
- les **endpoints de listing** restent fonctionnels (on n'a pas besoin
  de la clé pour énumérer un row), ce qui permet de diagnostiquer une
  config oubliée sans 500.

Rotation : pas implémentée en V1. À l'avenir, ``MultiFernet([new, old])``
permettra de rotater sans réindexer tout l'historique. Le format des
ciphertexts produits par V1 reste lisible par toute version Fernet ≥ 0.

Pourquoi pas la lib ``keyring`` / un KMS ? Le service est mono-binaire
self-hostable ; ajouter une dépendance OS externe pour la clé serait
dissonant avec le reste de la stack. L'opérateur peut toujours injecter
la clé via env var depuis un secret manager (HashiCorp, AWS SM, etc.).
"""

from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from logs_analyzer.config import get_settings


class EncryptionUnavailableError(RuntimeError):
    """``log_sources_encryption_key`` non configurée."""


class SecretDecryptError(ValueError):
    """Ciphertext invalide : clé erronée ou data corrompue."""


def _fernet() -> Fernet:
    key = get_settings().log_sources_encryption_key
    if not key:
        raise EncryptionUnavailableError(
            "log_sources_encryption_key is not set. Generate one with: "
            "python -c 'from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())'"
        )
    # Fernet exige exactement 32 bytes encodés url-safe-base64. On laisse
    # remonter l'erreur native si la clé est mal formatée — message clair
    # côté ``cryptography``.
    return Fernet(key.encode("ascii"))


def encrypt_json(payload: dict[str, Any]) -> str:
    """Sérialise puis chiffre un dict. Retourne le ciphertext (str ASCII)."""
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _fernet().encrypt(raw).decode("ascii")


def decrypt_json(ciphertext: str) -> dict[str, Any]:
    """Déchiffre puis désérialise. Lève :exc:`SecretDecryptError` si la clé
    courante ne déchiffre pas le ciphertext (clé rotée sans MultiFernet,
    typo, etc.)."""
    try:
        raw = _fernet().decrypt(ciphertext.encode("ascii"))
    except InvalidToken as exc:
        raise SecretDecryptError("invalid ciphertext or wrong key") from exc
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise SecretDecryptError("decrypted payload is not a JSON object")
    return data


def generate_key() -> str:
    """Utilitaire pour les tests / setup initial : retourne une clé Fernet
    fraîche en ASCII (44 chars base64-urlsafe)."""
    return Fernet.generate_key().decode("ascii")
