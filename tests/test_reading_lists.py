"""Reading list editing, navigation, persistence, and OPDS integration."""

from datetime import datetime, timezone
import sqlite3
import xml.etree.ElementTree as ET

import pytest
from sqlmodel import Session

from server.models import Comic, ComicMetadata, ComicTag, Folder, Tag
from server.repository import Repository
from tests.test_reader_ui import reader_ui_app  # noqa: F401


API = "/reader/api/reading-lists"
ATOM = {"atom": "http://www.w3.org/2005/Atom"}


@pytest.fixture
def library(reader_ui_app, monkeypatch):
    config, db_file, engine, client = reader_ui_app
    monkeypatch.setattr("reader.services.get_config", lambda: config)
    with Session(engine) as session:
        for series in ("A", "B"):
            folder = Folder(name=series, path=series)
            session.add(folder)
            session.flush()
            (config.library_path / series).mkdir()
            for number in (1, 2, 4):
                filename = f"{series} {number:02d}.cbz"
                path = f"{series}/{filename}"
                (config.library_path / path).touch()
                comic = Comic(
                    uuid=f"{series}-{number}", filename=filename, path=path,
                    format="cbz", file_size=10, page_count=20,
                    file_modified_at=datetime.now(timezone.utc), folder_id=folder.id,
                )
                session.add(comic)
                session.flush()
                session.add(ComicMetadata(comic_id=comic.id, title=f"{series} #{number}"))
        session.commit()
    return config, db_file, engine, client


def create_list(client, name="Crossover"):
    response = client.post(API, json={"name": name})
    assert response.status_code == 201
    return response.json()


def edit(client, reading_list, path, method, **fields):
    response = client.request(
        method, f"{API}/{reading_list['id']}{path}",
        json={"revision": reading_list["revision"], **fields},
    )
    assert response.status_code == 200, response.text
    return response.json()


def add(client, reading_list, comic_uuid, chapter, position=None):
    return edit(
        client, reading_list, "/items", "POST", comic_uuid=comic_uuid,
        chapter_id=chapter, position=position or len(reading_list["items"]) + 1,
    )


def nav(client, item):
    return client.get(
        f"/reader/api/comic/{item['uuid']}/navigation",
        params={"context": "reading_list", "reading_list_item": item["id"]},
    ).json()


def feed_entries(client, path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    return ET.fromstring(response.content).findall("atom:entry", ATOM)


def test_arbitrary_order_chapter_changes_and_opds(library):
    _, _, _, client = library
    reading_list = create_list(client, "A & B")
    first = reading_list["chapters"][0]["id"]
    reading_list = edit(client, reading_list, "/chapters", "POST", name="Interlude")
    second = reading_list["chapters"][1]["id"]
    for uuid, chapter in (("A-1", first), ("B-1", second), ("A-2", first), ("B-4", first)):
        reading_list = add(client, reading_list, uuid, chapter)
    items = reading_list["items"]
    assert [item["uuid"] for item in items] == ["A-1", "B-1", "A-2", "B-4"]
    assert [section["chapter_id"] for section in reading_list["sections"]] == [first, second, first]
    assert nav(client, items[0])["next"] is None
    assert nav(client, items[2])["previous"] is None
    assert nav(client, items[2])["next"]["uuid"] == "B-4"
    assert nav(client, items[3])["previous"]["uuid"] == "A-2"

    root = feed_entries(client, "/opds/")
    assert any(entry.findtext("atom:title", namespaces=ATOM) == "Reading Lists" for entry in root)
    lists = feed_entries(client, "/opds/reading-lists")
    assert lists[0].findtext("atom:title", namespaces=ATOM) == "A & B"
    sections = feed_entries(client, f"/opds/reading-lists/{reading_list['id']}")
    assert [entry.findtext("atom:title", namespaces=ATOM) for entry in sections] == [
        "0001 - Chapter 1", "0002 - Interlude", "0003 - Chapter 1",
    ]
    titles = []
    for section in sections:
        link = section.find("atom:link[@rel='subsection']", ATOM).attrib["href"]
        titles.extend(entry.findtext("atom:title", namespaces=ATOM) for entry in feed_entries(client, link))
    assert titles == ["0001 - A #1", "0002 - B #1", "0003 - A #2", "0004 - B #4"]

    # Moving an item and assigning a chapter are independent operations.
    order = [{"id": item["id"], "chapter_id": first} for item in reversed(items)]
    reading_list = edit(client, reading_list, "/order", "PUT", items=order)
    assert [item["uuid"] for item in reading_list["items"]] == ["B-4", "A-2", "B-1", "A-1"]
    assert len(reading_list["chapters"]) == 2
    assert reading_list["sections"][-1]["item_ids"] == []
    index = client.get("/reader/reading-lists")
    assert "A &amp; B" in index.text
    assert "stack-0" in index.text and "stack-2" in index.text
    assert client.get(f"/reader/reading-lists/{reading_list['id']}?edit=1").status_code == 200


def test_duplicate_invalid_order_and_revision_are_atomic(library):
    _, _, _, client = library
    reading_list = create_list(client)
    chapter = reading_list["chapters"][0]["id"]
    reading_list = add(client, reading_list, "A-1", chapter)
    base = f"{API}/{reading_list['id']}"
    duplicate = client.post(base + "/items", json={
        "revision": reading_list["revision"], "comic_uuid": "A-1",
        "chapter_id": chapter, "position": 2,
    })
    assert duplicate.status_code == 409
    stale = client.patch(base, json={"revision": 0, "name": "Lost update"})
    assert stale.status_code == 409
    invalid = client.put(base + "/order", json={"revision": reading_list["revision"], "items": []})
    assert invalid.status_code == 400
    assert client.get(base).json()["revision"] == reading_list["revision"]

    other = create_list(client, "Other")
    other_chapter = other["chapters"][0]["id"]
    other = add(client, other, "A-1", other_chapter)
    assert other["items"][0]["uuid"] == "A-1"
    foreign = client.put(base + "/order", json={
        "revision": reading_list["revision"],
        "items": [{"id": reading_list["items"][0]["id"], "chapter_id": other_chapter}],
    })
    assert foreign.status_code == 404
    assert client.request("DELETE", base + f"/chapters/{chapter}", json={
        "revision": reading_list["revision"],
    }).status_code == 400


def test_missing_comics_are_kept_skipped_and_manually_relinked(library):
    config, db_file, engine, client = library
    reading_list = create_list(client)
    chapter = reading_list["chapters"][0]["id"]
    for uuid in ("A-1", "A-2", "B-1"):
        reading_list = add(client, reading_list, uuid, chapter)
    first, missing, last = reading_list["items"]
    assert missing["title"] == "A 02.cbz"
    with Session(engine) as session:
        comic = Repository(session, config.library_path).get_comic_by_uuid("A-2")
        tag = Tag(name="Example")
        session.add(tag)
        session.flush()
        session.add(ComicTag(comic_id=comic.id, tag_id=tag.id))
        session.commit()
        repo = Repository(session, config.library_path)
        assert repo.delete_comic_by_path(config.library_path / "A/A 02.cbz") == ["A-2"]
        repo.commit()
    base = f"{API}/{reading_list['id']}"
    reading_list = client.get(base).json()
    assert reading_list["items"][1]["uuid"] is None
    assert reading_list["items"][1]["title"] == "A 02.cbz"
    assert nav(client, first)["next"]["id"] == last["id"]
    section = reading_list["sections"][0]["section_id"]
    feed = f"/opds/reading-lists/{reading_list['id']}/section/{section}"
    assert [entry.findtext("atom:title", namespaces=ATOM) for entry in feed_entries(client, feed)] == [
        "0001 - A #1", "0003 - B #1",
    ]
    duplicate = client.patch(base + f"/items/{missing['id']}", json={
        "revision": reading_list["revision"], "comic_uuid": "B-1",
    })
    assert duplicate.status_code == 409
    reading_list = edit(client, reading_list, f"/items/{missing['id']}", "PATCH", comic_uuid="B-2")
    assert reading_list["items"][1]["id"] == missing["id"]
    assert reading_list["items"][1]["position"] == 2
    assert [entry.findtext("atom:title", namespaces=ATOM) for entry in feed_entries(client, feed)] == [
        "0001 - A #1", "0002 - B #2", "0003 - B #1",
    ]
    with sqlite3.connect(db_file) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_progress_is_shared_and_continue_resolves_current_context(library):
    _, _, _, client = library
    reading_list = create_list(client)
    first = reading_list["chapters"][0]["id"]
    reading_list = add(client, reading_list, "A-1", first)
    reading_list = add(client, reading_list, "B-1", first)
    item = reading_list["items"][0]
    opened = client.get(item["reader_url"])
    assert opened.status_code == 200
    assert f'data-reading-list-item-id="{item["id"]}"' in opened.text
    progress_url = "/reader/api/comic/A-1/progress"
    assert client.patch(progress_url, json={
        "current_page": 9, "reading_list_item_id": item["id"],
    }).status_code == 200
    assert client.get(progress_url).json()["current_page"] == 9
    assert client.get(f"{API}/{reading_list['id']}").json()["items"][0]["current_page"] == 9
    assert "?resume=1" in client.get("/reader/continue").text

    reading_list = edit(client, reading_list, "/chapters", "POST", name="Later")
    second = reading_list["chapters"][1]["id"]
    reading_list = edit(client, reading_list, "/order", "PUT", items=[
        {"id": reading_list["items"][1]["id"], "chapter_id": first},
        {"id": item["id"], "chapter_id": second},
    ])
    resumed = client.get("/reader/comic/A-1?resume=1")
    assert 'data-initial-page="9"' in resumed.text
    assert "End of chapter" in resumed.text and "Later" in resumed.text
    assert 'data-reading-list-item-id=' in resumed.text

    # Deleting a populated chapter moves its comics without changing position.
    reading_list = edit(client, reading_list, f"/chapters/{second}", "DELETE", destination_id=first)
    assert [entry["chapter_id"] for entry in reading_list["items"]] == [first, first]
    edit(client, reading_list, f"/items/{item['id']}", "DELETE")
    resumed = client.get("/reader/comic/A-1?resume=1")
    assert 'data-initial-page="9"' in resumed.text
    assert 'data-reading-list-item-id=' not in resumed.text
    assert client.get(progress_url).json()["current_page"] == 9


def test_search_returns_grouped_library_comics(library):
    _, _, _, client = library
    groups = client.get(API + "/search?q=A").json()
    assert len(groups) == 1
    assert groups[0]["series"] == "A"
    assert all(comic["thumbnail_url"] for comic in groups[0]["comics"])
    remaining = client.get(API + "/search?q=A&offset=2").json()
    assert remaining[0]["comics"][0]["uuid"] == "A-4"
