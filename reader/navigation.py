"""URL construction for series navigation in the web reader."""

from __future__ import annotations

from fastapi import Request

from . import series


def comic_reader_path(
    request: Request,
    comic: dict,
    folder_id: int,
    *,
    start_from_beginning: bool = False,
) -> str:
    path = request.url_for("reader_view", comic_uuid=comic["uuid"]).path
    query = f"series={folder_id}"
    if start_from_beginning or comic.get("is_completed"):
        query += "&start=1"
    return f"{path}?{query}"


def series_navigation_context(request: Request, conn, comic_uuid: str) -> dict | None:
    navigation = series.get_series_navigation(conn, comic_uuid)
    if navigation is None:
        return None
    folder_id = navigation["folder_id"]
    navigation["return_url"] = request.url_for("browse_folder", folder_id=folder_id).path
    for direction in ("previous", "next"):
        comic = navigation[direction]
        if comic:
            comic["reader_url"] = comic_reader_path(request, comic, folder_id)
            comic["thumbnail_url"] = request.url_for("get_thumbnail", comic_uuid=comic["uuid"]).path
    return navigation
