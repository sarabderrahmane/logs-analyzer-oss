"""Phase 2 / 3 — Acces Google APIs via Service Account.

Charge le JSON Service Account configure via ``Settings.google_service_account_file``
(monte en read-only depuis l'hote dans le compose dev). Expose un helper
``get_credentials(scopes)`` qui retourne un objet Credentials valide pour les
APIs Google (Search Console, Analytics Data, ...).

Le SA doit etre **explicitement autorise** sur chaque propriete cote Google :
- GSC : Settings > Users > Add user (email du SA, "Restricted").
- GA4 : Admin > Property Access > Add user (email du SA, "Viewer").

Si le SA n'est pas autorise, les appels API retournent 403 — on relaye un
message clair via ``GoogleNotAuthorizedError``.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import structlog

from logs_analyzer.config import get_settings

log = structlog.get_logger()


# Scopes utilises a travers le service.
SCOPE_GSC = "https://www.googleapis.com/auth/webmasters.readonly"
SCOPE_GA4 = "https://www.googleapis.com/auth/analytics.readonly"
SCOPE_BIGQUERY = "https://www.googleapis.com/auth/bigquery.readonly"


class GoogleNotConfiguredError(RuntimeError):
    """Le fichier SA n'existe pas ou n'est pas un JSON Service Account valide."""


class GoogleNotAuthorizedError(RuntimeError):
    """Le SA n'a pas acces a la ressource demandee (GSC property / GA4 property)."""


@lru_cache(maxsize=4)
def get_credentials(*scopes: str) -> Any:
    """Charge les credentials SA pour la liste de scopes donnee.

    Cache via ``lru_cache`` : un Credentials object par tuple de scopes.
    """
    if not scopes:
        raise ValueError("at least one scope required")

    settings = get_settings()
    path = Path(settings.google_service_account_file)
    if not path.exists():
        raise GoogleNotConfiguredError(
            f"Service Account JSON introuvable : {path}. "
            "Voir docker-compose.yml `volumes:` pour le mount /secrets."
        )

    # Validation legere du JSON pour donner un message clair en cas d'erreur.
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GoogleNotConfiguredError(f"SA JSON illisible : {exc}") from exc
    if payload.get("type") != "service_account":
        raise GoogleNotConfiguredError(
            f"Le fichier {path} n'est pas un Service Account "
            f"(type='{payload.get('type')}'). "
            "Telecharge un nouveau JSON depuis Google Cloud Console > "
            "IAM & Admin > Service Accounts > Keys."
        )

    # Import paresseux : la lib n'est requise que si la fonctionnalite est
    # activee, et n'est pas dans le requirements de base des tests qui ne
    # touchent pas aux integrations Google.
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_info(  # type: ignore[no-untyped-call]
        payload, scopes=list(scopes)
    )
    log.info(
        "google.credentials_loaded",
        client_email=payload.get("client_email"),
        scopes=list(scopes),
    )
    return creds


def get_service_account_email() -> str | None:
    """Email du SA, utile pour expliquer a l'utilisateur quoi autoriser."""
    settings = get_settings()
    path = Path(settings.google_service_account_file)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    email = payload.get("client_email")
    return str(email) if email else None
