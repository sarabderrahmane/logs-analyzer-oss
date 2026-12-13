"""EXT-4 / Bug #2 — tests unit de la normalisation des query strings + hash canonique."""

from __future__ import annotations

import pytest

from logs_analyzer.services.url_normalize import (
    DEFAULT_TRACKING_PARAMS,
    canonicalize_for_hash,
    normalize_url_query,
)
from logs_analyzer.storage import url_full_hash


def test_normalize_strips_utm_keeps_others() -> None:
    assert normalize_url_query("page=2&utm_source=newsletter", DEFAULT_TRACKING_PARAMS) == "page=2"


def test_normalize_empty_query() -> None:
    assert normalize_url_query("", DEFAULT_TRACKING_PARAMS) == ""


def test_normalize_no_strip_keys_returns_identity() -> None:
    assert normalize_url_query("a=1&b=2", []) == "a=1&b=2"


def test_normalize_case_insensitive() -> None:
    assert normalize_url_query("page=1&UTM_SOURCE=x", ["utm_source"]) == "page=1"


def test_normalize_preserves_order() -> None:
    assert normalize_url_query("z=1&utm_source=x&a=2&b=3", ["utm_source"]) == "z=1&a=2&b=3"


def test_normalize_handles_flag_no_equals() -> None:
    # Token sans '=' (rare mais légal) → conservé tel quel
    assert normalize_url_query("flag&utm_source=x", DEFAULT_TRACKING_PARAMS) == "flag"


def test_normalize_strips_all_params_returns_empty() -> None:
    assert normalize_url_query("utm_source=a&utm_medium=b&fbclid=c", DEFAULT_TRACKING_PARAMS) == ""


# ---------------------------------------------------------------------------
# Bug #2 (2026-05-25) — canonicalize_for_hash + url_full_hash idempotence
# ---------------------------------------------------------------------------


def test_canonicalize_trailing_slash_removed() -> None:
    assert canonicalize_for_hash("/foo/", "") == ("/foo", "")


def test_canonicalize_root_slash_kept() -> None:
    assert canonicalize_for_hash("/", "") == ("/", "")


def test_canonicalize_multi_trailing_slash() -> None:
    assert canonicalize_for_hash("/foo///", "") == ("/foo", "")


def test_canonicalize_empty_path_becomes_root() -> None:
    assert canonicalize_for_hash("", "") == ("/", "")


def test_canonicalize_query_keys_sorted() -> None:
    assert canonicalize_for_hash("/x", "b=2&a=1")[1] == "a=1&b=2"


def test_canonicalize_strips_tracking_params() -> None:
    assert canonicalize_for_hash("/x", "id=42&utm_source=newsletter")[1] == "id=42"


def test_canonicalize_is_idempotent() -> None:
    once = canonicalize_for_hash("/foo/", "utm_source=x&b=2&a=1")
    twice = canonicalize_for_hash(*once)
    assert once == twice


@pytest.mark.parametrize(
    ("p1", "q1", "p2", "q2"),
    [
        ("/foo/", "", "/foo", ""),  # trailing slash
        ("/foo", "a=1&b=2", "/foo", "b=2&a=1"),  # param order
        ("/foo", "utm_source=x", "/foo", ""),  # tracking strip
        ("/foo", "id=42&utm_medium=email", "/foo", "id=42"),  # mixed
        ("/foo/", "b=2&a=1&utm_id=z", "/foo", "a=1&b=2"),  # all combined
    ],
)
def test_url_full_hash_canonical_form_matches(p1: str, q1: str, p2: str, q2: str) -> None:
    """Acceptance bug #2 (report 2026-05-25) : variantes superficielles
    d'une même URL doivent produire le même hash → cross-overlap logs↔GSC
    fonctionne."""
    assert url_full_hash(p1, q1) == url_full_hash(p2, q2)


def test_url_full_hash_distinguishes_genuinely_different_paths() -> None:
    """Sanity : on n'écrase pas tout ; deux URLs vraiment différentes
    gardent des hashes distincts."""
    assert url_full_hash("/foo", "") != url_full_hash("/bar", "")
    assert url_full_hash("/foo", "a=1") != url_full_hash("/foo", "a=2")
