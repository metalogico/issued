"""Presentation and navigation for reading lists in the web reader."""

from __future__ import annotations

from fastapi import Request

from server import reading_lists


def saved_item_id(conn, comic_uuid: str) -> int | None:
    row = conn.execute(
        """
        SELECT context.item_id FROM comic_reading_contexts context
        JOIN comics c ON c.id = context.comic_id
        JOIN reading_list_items i ON i.id = context.item_id AND i.comic_id = c.id
        WHERE c.uuid = ?
        """,
        (comic_uuid,),
    ).fetchone()
    return row["item_id"] if row else None


def comic_reader_url(request: Request, item: dict) -> str:
    path = request.url_for("reader_view", comic_uuid=item["uuid"]).path
    query = f"reading_list_item={item['id']}"
    if item.get("is_completed"):
        query += "&start=1"
    return f"{path}?{query}"


def present_list(request: Request, reading_list: dict) -> dict:
    for item in reading_list["items"]:
        if item["uuid"]:
            item["title"] = item["filename"]
            item["reader_url"] = comic_reader_url(request, item)
            item["thumbnail_url"] = request.url_for("get_thumbnail", comic_uuid=item["uuid"]).path
    reading_list["sections"] = [
        {
            "chapter_id": section["chapter_id"],
            "name": section["name"],
            "section_id": section["section_id"],
            "item_ids": [item["id"] for item in section["items"]],
        }
        for section in reading_lists.chapter_sections(reading_list)
    ]
    return reading_list


def navigation_context(request: Request, conn, comic_uuid: str, item_id: int) -> dict | None:
    navigation = reading_lists.get_navigation(conn, comic_uuid, item_id)
    if navigation is None:
        return None
    path = request.url_for("browse_reading_list", list_id=navigation["list_id"]).path
    navigation["return_url"] = f"{path}#{navigation['section_id']}"
    for direction in ("previous", "next"):
        item = navigation[direction]
        if item:
            item["reader_url"] = comic_reader_url(request, item)
            item["thumbnail_url"] = request.url_for("get_thumbnail", comic_uuid=item["uuid"]).path
    return navigation
