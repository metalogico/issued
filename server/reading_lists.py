"""Reading list queries and the shared ordering for web and OPDS."""

from __future__ import annotations

from itertools import groupby


def get_lists(conn) -> list[dict]:
    rows = conn.execute(
        """
        SELECT l.id, l.name, l.revision,
               (SELECT COUNT(*) FROM reading_list_chapters WHERE list_id = l.id) AS chapter_count,
               (SELECT COUNT(*) FROM reading_list_items WHERE list_id = l.id) AS item_count
        FROM reading_lists l
        ORDER BY l.name COLLATE NOCASE, l.id
        """
    )
    lists = [dict(row) for row in rows]
    covers = conn.execute(
        """
        SELECT i.list_id, c.uuid
        FROM reading_list_items i
        LEFT JOIN comics c ON c.id = i.comic_id
        WHERE i.position <= 3
        ORDER BY i.list_id, i.position
        """
    )
    by_list = {reading_list["id"]: [] for reading_list in lists}
    for row in covers:
        by_list[row["list_id"]].append(row["uuid"])
    for reading_list in lists:
        reading_list["covers"] = by_list[reading_list["id"]]
    return lists


def get_list(conn, list_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, name, revision FROM reading_lists WHERE id = ?", (list_id,)
    ).fetchone()
    if row is None:
        return None
    chapters = conn.execute(
        """
        SELECT id, name FROM reading_list_chapters
        WHERE list_id = ? ORDER BY position, id
        """,
        (list_id,),
    )
    items = conn.execute(
        """
        SELECT i.id, i.chapter_id, i.position, c.uuid, c.filename,
               COALESCE(NULLIF(m.title, ''), c.filename, i.saved_title) AS title,
               c.format, c.page_count, c.last_scanned_at,
               m.current_page, m.last_read_at, COALESCE(m.is_completed, 0) AS is_completed
        FROM reading_list_items i
        LEFT JOIN comics c ON c.id = i.comic_id
        LEFT JOIN metadata m ON m.comic_id = c.id
        WHERE i.list_id = ?
        ORDER BY i.position
        """,
        (list_id,),
    )
    return {
        **dict(row),
        "chapters": [dict(chapter) for chapter in chapters],
        "items": [dict(item) for item in items],
    }


def chapter_sections(reading_list: dict) -> list[dict]:
    """Split at chapter changes without changing the user-defined sequence.

    The same chapter can appear in several sections. Empty chapters follow the
    populated sections so they remain available for editing.
    """
    chapters = {chapter["id"]: chapter for chapter in reading_list["chapters"]}
    sections = []
    populated = set()
    for chapter_id, group in groupby(reading_list["items"], key=lambda item: item["chapter_id"]):
        items = list(group)
        populated.add(chapter_id)
        sections.append({
            "chapter_id": chapter_id,
            "name": chapters[chapter_id]["name"],
            "section_id": f"item-{items[0]['id']}",
            "items": items,
        })
    for chapter_id, chapter in chapters.items():
        if chapter_id not in populated:
            sections.append({
                "chapter_id": chapter_id,
                "name": chapter["name"],
                "section_id": f"chapter-{chapter_id}",
                "items": [],
            })
    return sections


def format_position(position: int) -> str:
    return f"{position:04d}"


def get_navigation(conn, comic_uuid: str, item_id: int) -> dict | None:
    row = conn.execute(
        "SELECT list_id FROM reading_list_items WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        return None
    reading_list = get_list(conn, row["list_id"])
    if reading_list is None:
        return None
    for section in chapter_sections(reading_list):
        items = section["items"]
        for index, item in enumerate(items):
            if item["id"] != item_id or item["uuid"] != comic_uuid:
                continue
            previous = next((entry for entry in reversed(items[:index]) if entry["uuid"]), None)
            following = next((entry for entry in items[index + 1:] if entry["uuid"]), None)
            return {
                "context": "reading_list",
                "list_id": reading_list["id"],
                "list_name": reading_list["name"],
                "chapter_name": section["name"],
                "section_id": section["section_id"],
                "item_id": item_id,
                "position": item["position"],
                "total": len(reading_list["items"]),
                "previous": previous,
                "next": following,
                "missing_issues_to_next": [],
            }
    return None
