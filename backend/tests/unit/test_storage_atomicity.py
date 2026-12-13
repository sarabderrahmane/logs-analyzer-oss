"""Audit P0.2 — atomicité de ``storage.insert_hits``.

Un flux qui échoue en cours d'ingestion (fichier corrompu tardivement,
générateur qui lève) ne doit laisser AUCUNE trace : en mode ``replace``,
les anciennes données restent intactes ; en ``append``/``dedup``, aucun
lot partiel n'est conservé. Les scénarios dépassent ``batch_size`` pour
garantir que plusieurs flushes COPY ont déjà eu lieu avant l'échec —
c'est précisément le cas qui laissait des données partielles avant la
transaction englobante.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from logs_analyzer.schema import LogHit
from logs_analyzer.storage import insert_hits, query

pytestmark = pytest.mark.usefixtures("tmp_data_dir")

SID = "11111111-1111-1111-1111-111111111111"


class _MidStreamError(RuntimeError):
    pass


def _hit(i: int, *, path_prefix: str = "/page") -> LogHit:
    return LogHit(
        ts=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        url_path=f"{path_prefix}-{i}",
        status=200,
        client_ip="66.249.66.1",
        user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)",
    )


def _failing_stream(n_before_failure: int) -> Iterator[LogHit]:
    """Yield ``n_before_failure`` hits valides puis lève (erreur tardive)."""
    for i in range(n_before_failure):
        yield _hit(i, path_prefix="/partial")
    raise _MidStreamError("flux invalide après plusieurs batches")


def _count(session_id: str) -> int:
    return int(query(session_id, "SELECT COUNT(*) FROM log_hits")[0][0])


def test_replace_failure_keeps_previous_data(tmp_data_dir: Path) -> None:
    """Échec tardif en mode replace → l'ancien jeu de données est intact."""
    inserted = insert_hits(SID, (_hit(i) for i in range(10)), mode="replace")
    assert inserted == 10

    # 2.5 batches (batch_size=1000) déjà flushés avant l'échec.
    with pytest.raises(_MidStreamError):
        insert_hits(SID, _failing_stream(2_500), batch_size=1_000, mode="replace")

    assert _count(SID) == 10
    rows = query(SID, "SELECT COUNT(*) FROM log_hits WHERE url_path LIKE '/partial%'")
    assert int(rows[0][0]) == 0, "aucune ligne du flux échoué ne doit subsister"


def test_append_failure_leaves_no_partial_batches(tmp_data_dir: Path) -> None:
    """Échec tardif en mode append → aucun lot partiel conservé."""
    insert_hits(SID, (_hit(i) for i in range(10)), mode="replace")

    with pytest.raises(_MidStreamError):
        insert_hits(SID, _failing_stream(2_500), batch_size=1_000, mode="append")

    assert _count(SID) == 10


def test_dedup_failure_leaves_no_partial_batches(tmp_data_dir: Path) -> None:
    """Échec tardif en mode dedup → aucun lot partiel conservé."""
    insert_hits(SID, (_hit(i) for i in range(10)), mode="replace")

    with pytest.raises(_MidStreamError):
        insert_hits(SID, _failing_stream(2_500), batch_size=1_000, mode="dedup")

    assert _count(SID) == 10


def test_replace_success_still_replaces(tmp_data_dir: Path) -> None:
    """Le happy path replace n'est pas cassé par la transaction."""
    insert_hits(SID, (_hit(i) for i in range(10)), mode="replace")
    inserted = insert_hits(
        SID,
        (_hit(i, path_prefix="/v2") for i in range(2_500)),
        batch_size=1_000,
        mode="replace",
    )
    assert inserted == 2_500
    assert _count(SID) == 2_500
    rows = query(SID, "SELECT COUNT(*) FROM log_hits WHERE url_path LIKE '/v2%'")
    assert int(rows[0][0]) == 2_500
