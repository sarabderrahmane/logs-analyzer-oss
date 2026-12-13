"""T-B-55 — Endpoints debug réservés à l'admin (verifier bot LRU).

``GET /debug/verify?ua=&ip=`` — résout (ua, ip) via le bot_service
singleton et retourne ``family/subtype/verified/spoofed``.

Accès :
- En mode dev (``auth_required=False``) : public (``require_role`` passe-plat).
- En mode prod (``auth_required=True``) : ``require_role("admin")`` —
  refuse les JWT viewer/editor ; les X-API-Key statiques (scope ``*``)
  restent admin-equivalent par design T-B-50.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from logs_analyzer.api._rbac import require_role
from logs_analyzer.services.bot_service import get_bot_service

router = APIRouter(prefix="/debug", tags=["meta"])


class BotVerifyResponse(BaseModel):
    user_agent: str
    client_ip: str
    family: str
    subtype: str
    verified: bool
    spoofed: bool
    # Phase 3.1 — état tri-valué + explication.
    verification: str
    reason: str
    source: str


@router.get(
    "/verify",
    response_model=BotVerifyResponse,
    summary="Résout (ua, ip) via le bot_service (T-B-55).",
    dependencies=[Depends(require_role("admin"))],
)
async def verify(
    ua: str = Query(..., min_length=1, max_length=2000),
    ip: str = Query(..., min_length=1, max_length=64),
) -> BotVerifyResponse:
    svc = get_bot_service()
    res = svc.verify_cached(user_agent=ua, client_ip=ip)
    return BotVerifyResponse(
        user_agent=ua,
        client_ip=ip,
        family=res.family,
        subtype=res.subtype,
        verified=res.verified,
        spoofed=res.spoofed,
        verification=res.status,
        reason=res.reason,
        source=res.source,
    )
