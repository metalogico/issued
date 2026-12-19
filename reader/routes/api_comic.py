"""Comic-level API routes: info, page, metadata, tags, progress."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, field_validator

from server.config import get_config
from server.database import db_connection
from server.path_utils import to_absolute
from .. import repo
from .. import services
from .. import series
from ..gaps import parse_collects

router = APIRouter(tags=["reader"])

_DOWNLOAD_MEDIA_TYPES = {
    "cbz": "application/x-cbz",
    "cbr": "application/x-cbr",
    "cb7": "application/x-7z-compressed",
    "pdf": "application/pdf",
}


# --- Pydantic models ---


class TagsUpdate(BaseModel):
    tags: list[str]


class MetadataUpdate(BaseModel):
    title: str | None = None
    series: str | None = None
    issue_number: int | None = None
    collects: str | None = None
    publisher: str | None = None
    year: int | None = None
    month: int | None = None
    writer: str | None = None
    penciller: str | None = None
    artist: str | None = None
    summary: str | None = None
    notes: str | None = None
    web: str | None = None
    language_iso: str | None = None
    score: int | None = None
    genre: str | None = None

    @field_validator("collects")
    @classmethod
    def normalize_collects(cls, value: str | None) -> str | None:
        numbers = parse_collects(value)
        return ",".join(str(number) for number in numbers) if numbers else None


class ProgressUpdate(BaseModel):
    current_page: int
    is_completed: bool | None = None


# --- Comic info and page ---


@router.get("/api/comic/{comic_uuid}")
def api_comic_info(comic_uuid: str):
    """JSON: comic title and page count."""
    comic = services.get_comic_by_uuid(comic_uuid)
    if not comic:
        raise HTTPException(status_code=404, detail="Comic not found")
    return {"title": comic["filename"], "page_count": comic["page_count"]}


@router.get("/api/comic/{comic_uuid}/navigation")
def api_comic_navigation(request: Request, comic_uuid: str, context: str = "series"):
    """Return reader navigation independently from progress persistence."""
    if context != "series":
        raise HTTPException(status_code=400, detail="Unsupported reading context")
    with db_connection() as conn:
        navigation = series.get_series_navigation(conn, comic_uuid)
    if navigation is None:
        raise HTTPException(status_code=404, detail="Comic not found in a series")

    folder_id = navigation["folder_id"]
    navigation["return_url"] = request.url_for("browse_folder", folder_id=folder_id).path
    for direction in ("previous", "next"):
        comic = navigation[direction]
        if comic:
            path = request.url_for("reader_view", comic_uuid=comic["uuid"]).path
            query = f"series={folder_id}"
            if comic["is_completed"]:
                query += "&start=1"
            comic["reader_url"] = f"{path}?{query}"
            comic["thumbnail_url"] = request.url_for(
                "get_thumbnail", comic_uuid=comic["uuid"]
            ).path
    return navigation


@router.get("/api/comic/{comic_uuid}/page/{page_num:int}")
def api_comic_page(comic_uuid: str, page_num: int):
    """Image bytes for one page (1-based)."""
    if page_num < 1:
        raise HTTPException(status_code=404, detail="Page not found")
    result = services.get_page_image(comic_uuid, page_num - 1)
    if not result:
        raise HTTPException(status_code=404, detail="Page not found")
    data, content_type = result
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/api/comic/{comic_uuid}/download")
def api_comic_download(comic_uuid: str):
    """Original comic file as an attachment (covered by reader auth)."""
    with db_connection() as conn:
        row = conn.execute(
            "SELECT path, format FROM comics WHERE uuid = ?",
            (comic_uuid,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Comic not found")

    path = to_absolute(row["path"], get_config().library_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")

    fmt = (row["format"] or path.suffix.lstrip(".")).lower()
    suffix = f".{fmt}"
    download_name = path.name if path.suffix.lower() == suffix else f"{path.stem}{suffix}"
    return FileResponse(
        path,
        media_type=_DOWNLOAD_MEDIA_TYPES.get(fmt, "application/octet-stream"),
        filename=download_name,
    )


# --- Metadata ---


@router.get("/api/comic/{comic_uuid}/metadata")
def api_comic_metadata_get(comic_uuid: str):
    """JSON: comic filename, uuid, editable metadata, and tags."""
    with db_connection() as conn:
        out = repo.get_metadata(conn, comic_uuid)
        if out is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        out["tags"] = repo.get_tags_for_comic(conn, comic_uuid)
        return out


@router.patch("/api/comic/{comic_uuid}/metadata")
def api_comic_metadata_patch(comic_uuid: str, body: MetadataUpdate):
    """Update editable metadata (partial)."""
    with db_connection() as conn:
        if repo.get_comic_id_by_uuid(conn, comic_uuid) is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        payload = body.model_dump(exclude_unset=True)
        repo.update_metadata(conn, comic_uuid, payload)
        return {"ok": True}


# --- Tags ---


@router.get("/api/comic/{comic_uuid}/tags")
def api_comic_tags_get(comic_uuid: str):
    """JSON: list of tags for a comic."""
    with db_connection() as conn:
        if repo.get_comic_id_by_uuid(conn, comic_uuid) is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        tags = repo.get_tags_for_comic(conn, comic_uuid)
        return {"tags": tags}


@router.put("/api/comic/{comic_uuid}/tags")
def api_comic_tags_put(comic_uuid: str, body: TagsUpdate):
    """Replace tag list for a comic."""
    with db_connection() as conn:
        if repo.get_comic_id_by_uuid(conn, comic_uuid) is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        tags = repo.set_tags_for_comic(conn, comic_uuid, body.tags)
        return {"ok": True, "tags": tags}


@router.get("/api/tags")
def api_tags_list():
    """JSON: all tag names in the library (for autocomplete)."""
    with db_connection() as conn:
        return {"tags": repo.get_all_tags(conn)}


@router.delete("/api/tags/{tag_name:path}")
def api_tag_delete(tag_name: str):
    """Delete a tag globally (removes it from all comics)."""
    with db_connection() as conn:
        found = repo.delete_tag(conn, tag_name)
    if not found:
        raise HTTPException(status_code=404, detail="Tag not found")
    return {"ok": True}


# --- Progress ---


@router.get("/api/comic/{comic_uuid}/progress")
def api_comic_progress_get(comic_uuid: str):
    """JSON: current_page, is_completed, last_read_at."""
    with db_connection() as conn:
        out = repo.get_progress(conn, comic_uuid)
        if out is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        return out


@router.patch("/api/comic/{comic_uuid}/progress")
def api_comic_progress_patch(comic_uuid: str, body: ProgressUpdate):
    """Update reading progress."""
    with db_connection() as conn:
        if repo.get_comic_id_by_uuid(conn, comic_uuid) is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        repo.update_progress(conn, comic_uuid, body.current_page, body.is_completed)
        return {"ok": True}


@router.post("/api/comic/{comic_uuid}/progress/clear")
def api_comic_progress_clear(comic_uuid: str):
    """Remove from Continue Reading: reset progress."""
    with db_connection() as conn:
        if repo.get_comic_id_by_uuid(conn, comic_uuid) is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        repo.clear_progress(conn, comic_uuid)
        return Response(content="", status_code=200)


@router.post("/api/comic/{comic_uuid}/completed/toggle")
def api_comic_completed_toggle(comic_uuid: str):
    """Toggle comic completed state."""
    with db_connection() as conn:
        if repo.get_comic_id_by_uuid(conn, comic_uuid) is None:
            raise HTTPException(status_code=404, detail="Comic not found")
        is_completed = repo.toggle_comic_completed(conn, comic_uuid)
        return {"ok": True, "is_completed": bool(is_completed)}
