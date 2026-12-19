"""Transactional edits to reading lists."""

from __future__ import annotations

from contextlib import contextmanager


class ReadingListNotFound(LookupError):
    pass


class ReadingListConflict(ValueError):
    pass


@contextmanager
def edit_list(conn, list_id: int, revision: int):
    """Serialize writes and reject changes based on an outdated list."""
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        result = conn.execute(
            "UPDATE reading_lists SET revision = revision + 1 WHERE id = ? AND revision = ?",
            (list_id, revision),
        )
        if result.rowcount == 0:
            if not conn.execute("SELECT 1 FROM reading_lists WHERE id = ?", (list_id,)).fetchone():
                raise ReadingListNotFound("Reading list not found.")
            raise ReadingListConflict("This reading list has changed. Reload it and try again.")
        yield


def create_list(conn, name: str) -> int:
    with conn:
        cursor = conn.execute(
            "INSERT INTO reading_lists (name, revision) VALUES (?, 0)", (name,)
        )
        list_id = cursor.lastrowid
        add_chapter(conn, list_id, "Chapter 1")
    return list_id


def rename_list(conn, list_id: int, name: str) -> None:
    conn.execute("UPDATE reading_lists SET name = ? WHERE id = ?", (name, list_id))


def delete_list(conn, list_id: int) -> None:
    conn.execute("DELETE FROM reading_lists WHERE id = ?", (list_id,))


def add_chapter(conn, list_id: int, name: str) -> None:
    conn.execute(
        """
        INSERT INTO reading_list_chapters (list_id, name, position)
        SELECT ?, ?, COALESCE(MAX(position), 0) + 1
        FROM reading_list_chapters WHERE list_id = ?
        """,
        (list_id, name, list_id),
    )


def _require_chapter(conn, list_id: int, chapter_id: int) -> None:
    if not conn.execute(
        "SELECT 1 FROM reading_list_chapters WHERE list_id = ? AND id = ?",
        (list_id, chapter_id),
    ).fetchone():
        raise ReadingListNotFound("Chapter not found in this reading list.")


def rename_chapter(conn, list_id: int, chapter_id: int, name: str) -> None:
    _require_chapter(conn, list_id, chapter_id)
    conn.execute("UPDATE reading_list_chapters SET name = ? WHERE id = ?", (name, chapter_id))


def delete_chapter(conn, list_id: int, chapter_id: int, destination_id: int | None) -> None:
    _require_chapter(conn, list_id, chapter_id)
    count = conn.execute(
        "SELECT COUNT(*) FROM reading_list_chapters WHERE list_id = ?", (list_id,)
    ).fetchone()[0]
    if count == 1:
        raise ValueError("A reading list must have at least one chapter.")
    if conn.execute(
        "SELECT 1 FROM reading_list_items WHERE chapter_id = ?", (chapter_id,)
    ).fetchone():
        if destination_id is None or destination_id == chapter_id:
            raise ValueError("Choose another chapter for the comics first.")
        _require_chapter(conn, list_id, destination_id)
        conn.execute(
            "UPDATE reading_list_items SET chapter_id = ? WHERE chapter_id = ?",
            (destination_id, chapter_id),
        )
    conn.execute("DELETE FROM reading_list_chapters WHERE id = ?", (chapter_id,))


def _comic_for_list(conn, list_id: int, comic_uuid: str) -> tuple[int, str]:
    row = conn.execute(
        """
        SELECT c.id, COALESCE(NULLIF(m.title, ''), c.filename) AS title
        FROM comics c LEFT JOIN metadata m ON m.comic_id = c.id
        WHERE c.uuid = ?
        """,
        (comic_uuid,),
    ).fetchone()
    if row is None:
        raise ReadingListNotFound("Comic not found in the library.")
    if conn.execute(
        "SELECT 1 FROM reading_list_items WHERE list_id = ? AND comic_id = ?",
        (list_id, row["id"]),
    ).fetchone():
        raise ReadingListConflict("This comic is already in the reading list.")
    return row["id"], row["title"]


def _ordered_items(conn, list_id: int) -> list[tuple[int, int]]:
    return [
        (row["id"], row["chapter_id"])
        for row in conn.execute(
            "SELECT id, chapter_id FROM reading_list_items WHERE list_id = ? ORDER BY position",
            (list_id,),
        )
    ]


def _write_order(conn, list_id: int, items: list[tuple[int, int]]) -> None:
    # Move the existing positions out of the way before writing the new order.
    # This avoids transient collisions with the unique (list_id, position) key.
    conn.execute(
        "UPDATE reading_list_items SET position = -position WHERE list_id = ?", (list_id,)
    )
    conn.executemany(
        "UPDATE reading_list_items SET position = ?, chapter_id = ? WHERE list_id = ? AND id = ?",
        ((index, chapter_id, list_id, item_id)
         for index, (item_id, chapter_id) in enumerate(items, start=1)),
    )


def replace_order(conn, list_id: int, items: list[tuple[int, int]]) -> None:
    existing = _ordered_items(conn, list_id)
    supplied_ids = {item_id for item_id, _ in items}
    if len(supplied_ids) != len(items) or supplied_ids != {item_id for item_id, _ in existing}:
        raise ValueError("The order must include every list item exactly once.")
    for chapter_id in {chapter_id for _, chapter_id in items}:
        _require_chapter(conn, list_id, chapter_id)
    _write_order(conn, list_id, items)


def add_item(conn, list_id: int, comic_uuid: str, chapter_id: int, position: int) -> None:
    _require_chapter(conn, list_id, chapter_id)
    comic_id, title = _comic_for_list(conn, list_id, comic_uuid)
    items = _ordered_items(conn, list_id)
    if not 1 <= position <= len(items) + 1:
        raise ValueError("Position is outside the reading list.")
    cursor = conn.execute(
        """
        INSERT INTO reading_list_items (list_id, chapter_id, position, comic_id, saved_title)
        VALUES (?, ?, ?, ?, ?)
        """,
        (list_id, chapter_id, len(items) + 1, comic_id, title),
    )
    items.insert(position - 1, (cursor.lastrowid, chapter_id))
    _write_order(conn, list_id, items)


def remove_item(conn, list_id: int, item_id: int) -> None:
    result = conn.execute(
        "DELETE FROM reading_list_items WHERE list_id = ? AND id = ?", (list_id, item_id)
    )
    if result.rowcount == 0:
        raise ReadingListNotFound("Item not found in this reading list.")
    _write_order(conn, list_id, _ordered_items(conn, list_id))


def relink_item(conn, list_id: int, item_id: int, comic_uuid: str) -> None:
    row = conn.execute(
        "SELECT comic_id FROM reading_list_items WHERE list_id = ? AND id = ?",
        (list_id, item_id),
    ).fetchone()
    if row is None:
        raise ReadingListNotFound("Item not found in this reading list.")
    if row["comic_id"] is not None:
        raise ValueError("Only missing comics can be relinked.")
    comic_id, title = _comic_for_list(conn, list_id, comic_uuid)
    conn.execute("DELETE FROM comic_reading_contexts WHERE item_id = ?", (item_id,))
    conn.execute(
        "UPDATE reading_list_items SET comic_id = ?, saved_title = ? WHERE id = ?",
        (comic_id, title, item_id),
    )
