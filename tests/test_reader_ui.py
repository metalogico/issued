"""Tests for web reader UI routes, sidebar helpers, metadata drawer, preferences, and login."""

from __future__ import annotations

import importlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine

import main
import server
from reader import repo
from server.config import (
    IssuedConfig,
    LibraryConfig,
    MonitoringConfig,
    ReaderAuthConfig,
    ScannerConfig,
    ServerConfig,
    ThumbnailConfig,
)
from server.database import init_db
from server.models import Comic, ComicMetadata, Folder
from server.opds import app


@pytest.fixture
def reader_ui_app(tmp_path, monkeypatch):
    library_path = tmp_path / "comics"
    library_path.mkdir()
    config = IssuedConfig(
        library=LibraryConfig(path=library_path, name="Test Library"),
        server=ServerConfig(),
        thumbnails=ThumbnailConfig(),
        scanner=ScannerConfig(),
        monitoring=MonitoringConfig(enabled=False),
        reader_auth=ReaderAuthConfig(),
    )

    db_file = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    monkeypatch.setattr("server.database.DB_PATH", db_file, raising=True)
    monkeypatch.setattr("server.database.engine", engine, raising=True)
    init_db()

    for module in (
        "reader.routes._common",
        "reader.routes.auth",
        "server.opds.middleware",
        "server.opds.routes",
        "server.opds",
    ):
        monkeypatch.setattr(importlib.import_module(module), "get_config", lambda: config)

    yield config, db_file, engine, TestClient(app)
    engine.dispose()


def test_continue_route_empty_and_populated(reader_ui_app):
    _, db_file, engine, client = reader_ui_app

    empty_res = client.get("/reader/continue")
    assert empty_res.status_code == 200
    assert "Nothing in progress" in empty_res.text
    assert "Sort by" not in empty_res.text

    with Session(engine) as session:
        folder = Folder(name="Batman (2025)", path="DC/Batman (2025)")
        session.add(folder)
        session.commit()
        session.refresh(folder)

        comic = Comic(
            uuid="cont-1",
            filename="Batman 001 (2025).cbz",
            path="DC/Batman (2025)/Batman 001 (2025).cbz",
            format="cbz",
            file_size=1234,
            page_count=32,
            file_modified_at=datetime.now(timezone.utc),
            folder_id=folder.id,
        )
        session.add(comic)
        session.commit()
        session.refresh(comic)

        session.add(
            ComicMetadata(
                comic_id=comic.id,
                title="Batman",
                current_page=12,
                is_completed=False,
                last_read_at=datetime(2026, 9, 28, tzinfo=timezone.utc),
            )
        )
        session.commit()

    populated_res = client.get("/reader/continue")
    assert populated_res.status_code == 200
    assert 'data-sortable="false"' in populated_res.text
    assert "Sort by" not in populated_res.text
    assert "Batman 001 (2025)" in populated_res.text
    assert "Page 12 of 32" in populated_res.text
    assert "continue-reading-remove" in populated_res.text


def test_sidebar_promotes_only_a_single_root(reader_ui_app):
    _, _, engine, client = reader_ui_app

    def sidebar(path):
        response = client.get(path)
        assert response.status_code == 200
        return response.text.split('<nav aria-label="Main">', 1)[1].split("</nav>", 1)[0]

    assert 'class="tree"' not in sidebar("/reader/")
    with Session(engine) as session:
        root = Folder(name="comics", path="comics")
        session.add(root)
        session.flush()
        child = Folder(name="DC Comics", path="comics/DC Comics", parent_id=root.id)
        session.add(child)
        session.flush()
        child_url = f"/reader/folder/{child.id}"
        session.add(Folder(name="Batman", path="comics/DC Comics/Batman", parent_id=child.id))
        session.commit()

        home = sidebar("/reader/")
        assert "<span>Test Library</span>" in home
        assert ">comics</a>" not in home
        assert ">DC Comics</a>" in home
        assert 'aria-current="page"' in home.split("</a>", 1)[0]
        nested = sidebar(child_url)
        assert 'aria-current="page"' not in nested.split("</a>", 1)[0]
        assert 'aria-current="page">DC Comics</a>' in nested

        session.add(Folder(name="Manga", path="Manga"))
        session.commit()
        multiple = sidebar("/reader/")
        assert ">comics</a>" in multiple
        assert ">Manga</a>" in multiple


def test_folder_tree_and_sidebar_counts_without_ongoing_table(reader_ui_app):
    _, db_file, engine, _ = reader_ui_app

    with Session(engine) as session:
        pub = Folder(name="DC Comics", path="DC Comics")
        session.add(pub)
        session.commit()
        session.refresh(pub)

        series = Folder(name="Batman (2025)", path="DC Comics/Batman (2025)", parent_id=pub.id)
        session.add(series)
        session.commit()
        session.refresh(series)

        comic = Comic(
            uuid="tree-comic-1",
            filename="Batman 001.cbz",
            path="DC Comics/Batman (2025)/Batman 001.cbz",
            format="cbz",
            file_size=500,
            page_count=24,
            file_modified_at=datetime.now(timezone.utc),
            folder_id=series.id,
        )
        session.add(comic)
        session.commit()

    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    try:
        tree = repo.get_folder_tree(conn)
        assert len(tree) == 1
        assert tree[0]["name"] == "DC Comics"
        assert tree[0]["is_leaf"] is False
        assert tree[0]["children"][0]["name"] == "Batman (2025)"
        assert tree[0]["children"][0]["is_leaf"] is True

        ancestors = repo.get_folder_ancestor_ids(conn, tree[0]["children"][0]["id"])
        assert ancestors == {tree[0]["id"], tree[0]["children"][0]["id"]}

        counts = repo.get_sidebar_counts(conn)
        assert counts == {
            "total_comics": 1,
            "continue_count": 0,
            "ongoing_count": 0,
            "tags_count": 0,
        }
    finally:
        conn.close()


def test_metadata_endpoint_exposes_drawer_fields_and_complete_all(reader_ui_app):
    _, _, engine, client = reader_ui_app

    with Session(engine) as session:
        folder = Folder(name="Series", path="Series")
        session.add(folder)
        session.commit()
        session.refresh(folder)
        folder_id = folder.id

        comic = Comic(
            uuid="meta-comic-1",
            filename="Issue 001.cbr",
            path="Series/Issue 001.cbr",
            format="cbr",
            file_size=500,
            page_count=28,
            file_modified_at=datetime.now(timezone.utc),
            folder_id=folder_id,
        )
        session.add(comic)
        session.commit()
        session.refresh(comic)
        session.add(
            ComicMetadata(
                comic_id=comic.id,
                title="Issue One",
                current_page=7,
                is_completed=False,
                last_read_at=datetime(2026, 9, 25, tzinfo=timezone.utc),
            )
        )
        session.commit()

    meta_res = client.get("/reader/api/comic/meta-comic-1/metadata")
    assert meta_res.status_code == 200
    payload = meta_res.json()
    assert payload["format"] == "cbr"
    assert payload["page_count"] == 28
    assert payload["current_page"] == 7
    assert payload["is_completed"] is False
    assert payload["last_read_at"] is not None

    complete_res = client.post(f"/reader/api/folder/{folder_id}/complete-all")
    assert complete_res.status_code == 200
    assert 'id="comics-section"' in complete_res.text
    assert '<span class="cover-status">READ</span>' in complete_res.text
    assert 'aria-pressed="true"' in complete_res.text


def test_collects_metadata_and_ongoing_page(reader_ui_app):
    _, db_file, engine, client = reader_ui_app

    with Session(engine) as session:
        folder = Folder(name="Series", path="Series")
        session.add(folder)
        session.commit()
        folder_id = folder.id
        for uuid, filename, day in (
            ("volume", "Series Vol 099.cbz", 1),
            ("single-6", "Series 006.cbz", 2),
        ):
            session.add(Comic(
                uuid=uuid,
                filename=filename,
                path=f"Series/{filename}",
                format="cbz",
                file_size=500,
                page_count=28,
                file_modified_at=datetime(2026, 9, day, tzinfo=timezone.utc),
                created_at=datetime(2026, 9, day, tzinfo=timezone.utc),
                folder_id=folder_id,
            ))
        session.commit()

    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE ongoing_series (folder_id INTEGER PRIMARY KEY, marked_at DATETIME NOT NULL)")
        repo.set_ongoing_series(conn, folder_id, True)

    url = "/reader/api/comic/volume/metadata"
    assert client.get(url).json()["collects"] is None
    response = client.patch(url, json={
        "issue_number": 1,
        "collects": "1,2,3,4,5,7,7,8",
    })
    assert response.status_code == 200
    saved = client.get(url).json()
    assert saved["collects"] == "1,2,3,4,5,7,8"
    assert saved["issue_number"] == 1

    for invalid in ("1-5", "1, 2", "1,,2", ",1", "1,", "1,a", " ", "-1", "1.5", 123):
        response = client.patch(url, json={"collects": invalid, "issue_number": 2})
        assert response.status_code == 422
        unchanged = client.get(url).json()
        assert unchanged["collects"] == saved["collects"]
        assert unchanged["issue_number"] == 1

    assert client.patch(url, json={"title": "Volume 1"}).status_code == 200
    assert client.get(url).json()["collects"] == saved["collects"]

    page = client.get(f"/reader/folder/{folder_id}")
    assert page.status_code == 200
    assert 'id="meta-collects" name="collects"' in page.text
    assert 'pattern="[0-9]+(,[0-9]+)*"' in page.text

    ongoing = client.get("/reader/ongoings")
    assert ongoing.status_code == 200
    assert "In sequence" in ongoing.text
    assert "Issue #8" in ongoing.text
    assert 'href="/reader/comic/volume" class="text-link"' in ongoing.text

    with Session(engine) as session:
        session.add(Comic(
            uuid="single-8",
            filename="Series 008.cbz",
            path="Series/Series 008.cbz",
            format="cbz",
            file_size=500,
            page_count=28,
            file_modified_at=datetime(2026, 9, 3, tzinfo=timezone.utc),
            folder_id=folder_id,
        ))
        session.commit()
    ongoing = client.get("/reader/ongoings")
    assert "Issue #8" in ongoing.text
    assert 'href="/reader/comic/single-8" class="text-link"' in ongoing.text
    assert "In sequence" in ongoing.text

    for empty in ("", None):
        assert client.patch(url, json={"collects": empty}).status_code == 200
        assert client.get(url).json()["collects"] is None
        assert "Issue #99" in client.get("/reader/ongoings").text
        assert client.patch(url, json={"collects": saved["collects"]}).status_code == 200


def test_login_page_uses_only_local_assets_without_external_cdn(reader_ui_app):
    config, _, _, client = reader_ui_app
    config.reader_auth = ReaderAuthConfig(user="reader", password="secret")

    res = client.get("/reader/login")
    assert res.status_code == 200
    assert "cdn.jsdelivr.net" not in res.text
    assert "tailwindcss" not in res.text
    assert "/reader/static/img/logo.svg" in res.text
    assert "/reader/static/css/style.css" in res.text


def test_preferences_defaults_and_single_sidebar_button(reader_ui_app):
    _, _, _, client = reader_ui_app

    res = client.get("/reader/")
    assert res.status_code == 200
    html = res.text

    # Only a single Preferences button opens the preferences drawer (no duplicate Display button)
    assert html.count('id="display-settings-toggle"') == 1
    assert '<span>Preferences</span>' in html
    assert '<span>Display</span>' not in html
    assert '<h2 id="display-panel-title">Preferences</h2>' in html

    # Default preference states:
    # Full width, Medium cover, Dark theme OFF, Folder tree ON, Borderless OFF, Hide file ext ON
    assert "savedHideFileTypes === 'false' ? 'false' : 'true'" in html
    assert "root.dataset.hideFileTypes = 'true';" in html
    assert 'data-layout-width="full" aria-pressed="true"' in html
    assert '<span id="thumbnail-size-label" class="stepper-value">Medium</span>' in html
    assert 'id="theme-drawer-toggle" type="button" role="switch" aria-checked="false"' in html
    assert 'id="folder-tree-toggle" type="button" role="switch" aria-checked="true"' in html
    assert 'id="borderless-collage-toggle" type="button" role="switch" aria-checked="false"' in html
    assert 'id="hide-file-types-toggle" type="button" role="switch" aria-checked="true"' in html


def test_sidebar_resizer_markup_and_default_width(reader_ui_app):
    _, _, _, client = reader_ui_app
    project_root = Path(__file__).resolve().parents[1]

    res = client.get("/reader/")
    assert res.status_code == 200
    html = res.text
    assert 'id="sidebar-resizer"' in html
    assert 'role="separator"' in html
    assert 'aria-valuenow="272"' in html
    assert "issued-sidebar-width" in html

    styles = (project_root / "reader" / "static" / "css" / "style.css").read_text(encoding="utf-8")
    assert "--sidebar: 272px;" in styles
    assert "left: calc(50% + (var(--sidebar) / 2));" in styles

    script = (project_root / "reader" / "static" / "js" / "layout.js").read_text(encoding="utf-8")
    assert "issued-sidebar-width" in script
