"""Tests protection bombe gzip (T-B-06).

Trois scénarios :
- Gzip légitime (faible ratio) → passe
- Bombe gzip (ratio énorme) → GzipBombError dès qu'on dépasse la grace
- Plafond `max_decompressed_bytes` → GzipBombError indépendamment du ratio
"""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from logs_analyzer.parsers.dispatcher import (
    GzipBombError,
    _GzipBombGuard,
    _open_log_file,
)


def _write_gz(path: Path, payload: bytes) -> None:
    with gzip.open(path, "wb") as fh:
        fh.write(payload)


def test_legitimate_gzip_passes(tmp_path: Path) -> None:
    """Un fichier de logs Apache compressé naturellement (ratio ~5-15)."""
    payload = (
        b"1.2.3.4 - - [10/Apr/2026:14:00:00 +0000] "
        b'"GET /unique-path-' + b"x" * 50 + b' HTTP/1.1" 200 100 "-" "ua"\n'
    ) * 100  # texte modérément répétitif
    gz = tmp_path / "ok.log.gz"
    _write_gz(gz, payload)

    with _open_log_file(gz) as fh:
        content = fh.read()
    assert b"1.2.3.4" in content.encode()


def test_gzip_bomb_ratio_blows_up(tmp_path: Path) -> None:
    """Gzip d'un payload trivialement répétitif → ratio énorme → erreur."""
    # 10 MB de zéros se compressent en quelques KB → ratio 1000:1+
    payload = b"\x00" * (10 * 1024 * 1024)
    gz = tmp_path / "bomb.log.gz"
    _write_gz(gz, payload)

    # On accepte un ratio max de 50 — la bombe à 1000:1 dépasse largement
    guard = _GzipBombGuard(gz, max_decompressed_bytes=10**12, max_ratio=50.0)
    with pytest.raises(GzipBombError, match="Ratio de décompression"):
        # Force la lecture jusqu'à dépasser la grace de 1 MB
        while True:
            chunk = guard.read(64 * 1024)
            if not chunk:
                break


def test_max_decompressed_bytes_cap(tmp_path: Path) -> None:
    """Plafond absolu : on coupe même si ratio est sain."""
    payload = b"X" * (5 * 1024 * 1024)  # 5 MB de X (ratio modéré)
    gz = tmp_path / "big.log.gz"
    _write_gz(gz, payload)

    guard = _GzipBombGuard(gz, max_decompressed_bytes=1 * 1024 * 1024, max_ratio=10000.0)
    with pytest.raises(GzipBombError, match="dépasse le plafond"):
        while True:
            chunk = guard.read(64 * 1024)
            if not chunk:
                break


def test_open_log_file_uses_guard_for_gz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`_open_log_file` applique le guard avec les settings du process."""
    from logs_analyzer import config as config_mod

    payload = b"\x00" * (5 * 1024 * 1024)
    gz = tmp_path / "bomb.log.gz"
    _write_gz(gz, payload)

    # Force un plafond très bas pour déclencher l'erreur
    monkeypatch.setenv("MAX_DECOMPRESSED_BYTES", str(512 * 1024))
    monkeypatch.setenv("MAX_COMPRESSION_RATIO", "10000")
    config_mod.get_settings.cache_clear()
    try:
        with pytest.raises(GzipBombError), _open_log_file(gz) as fh:
            fh.read()
    finally:
        config_mod.get_settings.cache_clear()


def test_open_log_file_plain_passthrough(tmp_path: Path) -> None:
    """Les fichiers texte simples ne sont pas wrappés (pas de guard)."""
    f = tmp_path / "plain.log"
    f.write_text("hello\n", encoding="utf-8")
    with _open_log_file(f) as fh:
        assert fh.read() == "hello\n"
