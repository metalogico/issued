from pathlib import Path
import sqlite3
import zipfile

import pytest

from server import scanner
from server.config import ReaderAuthConfig
from tests.test_reader_ui import reader_ui_app
from tests.test_scanner import _create_minimal_cbz


@pytest.fixture
def library(reader_ui_app, tmp_path, monkeypatch):
    config, db_file, _, client = reader_ui_app
    monkeypatch.setattr("reader.routes.problems.get_config", lambda: config)
    monkeypatch.setattr("server.config.DATA_DIR", tmp_path)
    return config, db_file, client


def _comic_with_metadata(path: Path):
    _create_minimal_cbz(path)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(
            "ComicInfo.xml",
            "<ComicInfo><Title>Original</Title><Publisher>Publisher</Publisher></ComicInfo>",
        )


def test_problems_page_title_and_thumbnail_actions(library):
    config, db_file, client = library
    path = config.library_path / "Comic.001.cbz"
    _comic_with_metadata(path)
    original = path.read_bytes()
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        comic_uuid = conn.execute("SELECT uuid FROM comics").fetchone()[0]
    thumbnail = config.thumbnails_dir / f"{comic_uuid}.webp"
    thumbnail.unlink()

    page = client.get("/reader/problems")
    assert page.status_code == 200
    assert "2 problems" in page.text
    assert "Original" in page.text
    assert "Comic.001" in page.text
    assert "<dt>File name</dt>" in page.text
    assert "<dd>Comic.001.cbz</dd>" in page.text
    assert "<dt>Title</dt>" in page.text
    assert "<dd>Original</dd>" in page.text
    assert "Update title" in page.text
    assert "Update metadata" not in page.text
    assert "Generate thumbnail" in page.text

    endpoint = f"/reader/api/problems/{comic_uuid}"
    path.chmod(0o444)
    config.library_path.chmod(0o555)
    try:
        assert client.post(endpoint + "/update-metadata").json()["title"] == "Comic.001"
        assert "1 problem" in client.get("/reader/problems").text
        assert client.post(endpoint + "/generate-thumbnail").status_code == 200
        assert thumbnail.is_file()
        assert "0 problems" in client.get("/reader/problems").text
        scanner.scan_library(config, force=True)
        assert original == path.read_bytes()
    finally:
        config.library_path.chmod(0o755)
        path.chmod(0o644)
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT title, publisher FROM metadata").fetchone() == (
            "Comic.001", "Publisher",
        )
    # Even losing the catalog record to a corrupt replacement preserves the correction.
    path.write_bytes(b"corrupt")
    scanner.scan_library(config, force=True)
    path.write_bytes(original)
    scanner.scan_library(config, force=True)
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT title, publisher FROM metadata").fetchone() == (
            "Comic.001", "Publisher",
        )
    assert original == path.read_bytes()
    assert "0 problems" in client.get("/reader/problems").text


def test_exact_title_comparison_and_missing_metadata(library):
    config, db_file, client = library
    for filename in (
        "Case.cbz", "Empty.cbz", "Blank.cbz", "Whitespace.cbz", "Null.cbz",
        "Space.cbz", "Exact.cbz", "Dawn of X v01 (2020).cbz",
    ):
        _create_minimal_cbz(config.library_path / filename)
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        for filename, title in (
            ("Case.cbz", "case"), ("Space.cbz", "Space "), ("Exact.cbz", "Exact"),
            ("Blank.cbz", ""), ("Whitespace.cbz", "   "),
            ("Dawn of X v01 (2020).cbz", "v01"),
        ):
            conn.execute("UPDATE metadata SET title = ? WHERE comic_id = (SELECT id FROM comics WHERE filename = ?)", (title, filename))
        conn.execute("DELETE FROM metadata WHERE comic_id = (SELECT id FROM comics WHERE filename = 'Empty.cbz')")
        comic_uuid = conn.execute("SELECT uuid FROM comics WHERE filename = 'Dawn of X v01 (2020).cbz'").fetchone()[0]
    page = client.get("/reader/problems").text
    assert "3 problems" in page
    assert "Dawn of X v01 (2020).cbz" in page
    for filename in ("Empty.cbz", "Blank.cbz", "Whitespace.cbz", "Null.cbz", "Exact.cbz"):
        assert filename not in page
    assert client.post(f"/reader/api/problems/{comic_uuid}/update-metadata").status_code == 200
    assert "2 problems" in client.get("/reader/problems").text


def test_archive_issues_download_resolve_and_prune(library):
    config, db_file, client = library
    healthy = config.library_path / "healthy.cbz"
    _create_minimal_cbz(healthy)
    broken = config.library_path / "broken.cbz"
    broken.write_bytes(b"corrupted archive")
    scanner.scan_library(config)
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        issue_id, = conn.execute("SELECT id FROM archive_issues").fetchone()
        assert conn.execute("SELECT COUNT(*) FROM archive_issues").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM comics").fetchone()[0] == 1
    url = f"/reader/api/problems/archives/{issue_id}/download"
    assert "broken.cbz" in client.get("/reader/problems").text
    response = client.get(url)
    assert response.content == broken.read_bytes()
    assert "broken.cbz" in response.headers["content-disposition"]
    assert client.get(url).status_code == 200
    config.reader_auth = ReaderAuthConfig(user="reader", password="secret")
    assert client.get(url, follow_redirects=False).status_code == 302
    config.reader_auth = ReaderAuthConfig()

    _create_minimal_cbz(broken)
    scanner.scan_library(config)
    assert client.get(url).status_code == 404
    broken.write_bytes(b"corrupt again")
    scanner.scan_library(config, force=True)
    broken.unlink()
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT COUNT(*) FROM archive_issues").fetchone()[0] == 0


def test_archive_issue_move_and_unavailable_library(library):
    config, db_file, client = library
    broken = config.library_path / "broken.cbz"
    broken.write_bytes(b"bad")
    scanner.scan_library(config)
    renamed = config.library_path / "renamed.cbz"
    broken.rename(renamed)
    scanner.move_path(broken, renamed, config)
    with sqlite3.connect(db_file) as conn:
        issue_id, issue_path = conn.execute("SELECT id, path FROM archive_issues").fetchone()
        assert issue_path == "renamed.cbz"
    renamed.unlink()
    with pytest.raises(scanner.LibraryUnavailableError):
        scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT id FROM archive_issues").fetchone()[0] == issue_id
    scanner.scan_library(config, prune=True)
    assert client.get(f"/reader/api/problems/archives/{issue_id}/download").status_code == 404


def test_replacing_corrupt_archive_by_renaming_indexed_file(library):
    config, db_file, client = library
    broken = config.library_path / "broken.cbz"
    _comic_with_metadata(broken)
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        comic_uuid, = conn.execute("SELECT uuid FROM comics").fetchone()
    assert client.post(f"/reader/api/problems/{comic_uuid}/update-metadata").status_code == 200
    broken.write_bytes(b"bad")
    scanner.scan_library(config, force=True)
    replacement = config.library_path / "replacement.cbz"
    _comic_with_metadata(replacement)
    scanner.scan_library(config)

    replacement.replace(broken)
    scanner.move_path(replacement, broken, config)
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("SELECT COUNT(*) FROM archive_issues").fetchone()[0] == 0
        assert conn.execute("SELECT title FROM metadata").fetchone()[0] == "broken"


def test_problem_download_rejects_external_symlink_and_missing_file(library, tmp_path):
    config, db_file, client = library
    broken = config.library_path / "broken.cbz"
    broken.write_bytes(b"bad")
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        issue_id, = conn.execute("SELECT id FROM archive_issues").fetchone()
    url = f"/reader/api/problems/archives/{issue_id}/download"
    broken.unlink()
    assert client.get(url).status_code == 404
    outside = tmp_path / "outside.cbz"
    outside.write_bytes(b"private")
    broken.symlink_to(outside)
    assert client.get(url).status_code == 404


def test_thumbnail_failure_keeps_problem(library):
    config, db_file, client = library
    path = config.library_path / "unreadable-page.cbz"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("cover.png", b"not an image")
    scanner.scan_library(config)
    with sqlite3.connect(db_file) as conn:
        comic_uuid, = conn.execute("SELECT uuid FROM comics").fetchone()
    assert client.post(f"/reader/api/problems/{comic_uuid}/generate-thumbnail").status_code == 422
    assert "Generate thumbnail" in client.get("/reader/problems").text
