from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from logs_analyzer.services.archive_extract import ArchiveError, extract_archive


def _write_zip(path: Path, names: list[str]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            zf.writestr(name, '127.0.0.1 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 1\n')


def test_zip_rejects_too_many_members(tmp_path: Path) -> None:
    archive = tmp_path / "many.zip"
    _write_zip(archive, ["a.log", "b.log", "c.log"])

    with pytest.raises(ArchiveError, match="trop d'entrees"):
        extract_archive(
            archive,
            tmp_path / "out",
            max_total_bytes=10_000,
            max_members=2,
            max_extracted_files=10,
        )


def test_zip_rejects_too_many_extracted_candidates(tmp_path: Path) -> None:
    archive = tmp_path / "many-logs.zip"
    _write_zip(archive, ["a.log", "b.log"])

    with pytest.raises(ArchiveError, match="trop de fichiers logs candidats"):
        extract_archive(
            archive,
            tmp_path / "out",
            max_total_bytes=10_000,
            max_members=10,
            max_extracted_files=1,
        )


def test_zip_ignores_non_log_files_for_extracted_cap(tmp_path: Path) -> None:
    archive = tmp_path / "mixed.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ignored.png", b"fake")
        zf.writestr(
            "logs/access.log", '127.0.0.1 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 1\n'
        )

    extracted = extract_archive(
        archive,
        tmp_path / "out",
        max_total_bytes=10_000,
        max_members=10,
        max_extracted_files=1,
    )

    assert [path.name for path in extracted] == ["access.log"]
