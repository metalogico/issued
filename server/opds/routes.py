"""OPDS and misc FastAPI routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from ..config import get_config
from ..database import db_connection
from .. import reading_lists
from ..logging_config import get_logger
from .feeds import (
    PSE_NAMESPACE,
    _absolute_href,
    _catalog_links_xml,
    _comic_entry_xml,
    _comic_media_type,
    _escape_xml,
    _folder_entry_xml,
    _folder_href,
    _get_library_title,
    _navigation_entry_xml,
    _now_iso,
    _opensearch_description_xml,
    _opensearch_response,
    _recent_href,
    _root_href,
    _search_href,
    _xml_response,
)

logger = get_logger(__name__)

router = APIRouter()


def _folder_preview_uuids(conn, folder_ids: list[int]) -> dict[int, str]:
    """Return the newest generated cover for each requested folder subtree."""
    if not folder_ids:
        return {}

    placeholders = ",".join("?" for _ in folder_ids)
    cur = conn.execute(
        f"""
        WITH RECURSIVE folder_tree(root_id, id) AS (
            SELECT id, id FROM folders WHERE id IN ({placeholders})
            UNION ALL
            SELECT ft.root_id, f.id
            FROM folders f
            INNER JOIN folder_tree ft ON f.parent_id = ft.id
        ),
        ranked_previews AS (
            SELECT
                ft.root_id,
                c.uuid,
                ROW_NUMBER() OVER (
                    PARTITION BY ft.root_id
                    ORDER BY COALESCE(c.last_scanned_at, c.created_at) DESC, c.id DESC
                ) AS preview_rank
            FROM comics c
            INNER JOIN folder_tree ft ON c.folder_id = ft.id
            WHERE c.thumbnail_generated = 1
        )
        SELECT root_id, uuid
        FROM ranked_previews
        WHERE preview_rank = 1
        """,
        folder_ids,
    )
    return {row["root_id"]: row["uuid"] for row in cur.fetchall()}


def _recent_preview_uuid(conn) -> str | None:
    """Return the cover used by the first item in the Recent feed."""
    cur = conn.execute(
        """
        SELECT uuid
        FROM comics
        WHERE thumbnail_generated = 1
        ORDER BY last_scanned_at DESC, id DESC
        LIMIT 1
        """
    )
    row = cur.fetchone()
    return row["uuid"] if row else None


@router.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@router.get("/.well-known/appspecific/com.chrome.devtools.json", include_in_schema=False)
def chrome_devtools_well_known() -> Response:
    return Response(content="{}", media_type="application/json")


@router.get("/opds")
def opds_root_no_slash(request: Request) -> Response:
    return opds_root(request)


@router.get("/opds/")
def opds_root(request: Request) -> Response:
    """Root navigation feed: top-level folders + recent link."""
    try:
        config = get_config()
    except FileNotFoundError:
        logger.error("config.ini not found while serving OPDS root")
        raise HTTPException(status_code=500, detail="Server not configured")

    with db_connection() as conn:
        cur = conn.execute(
            "SELECT id, name FROM folders WHERE parent_id IS NULL ORDER BY name"
        )
        folders = cur.fetchall()
        folder_previews = _folder_preview_uuids(
            conn,
            [folder["id"] for folder in folders],
        )
        recent_preview = _recent_preview_uuid(conn)

    updated = _now_iso()
    base_url = str(request.base_url)
    self_href = _absolute_href(base_url, _root_href())
    title = _get_library_title(config)

    entries = []
    for folder in folders:
        entries.append(
            _folder_entry_xml(
                folder["id"],
                folder["name"],
                updated,
                base_url,
                thumbnail_uuid=folder_previews.get(folder["id"]),
            )
        )

    entries.append(
        _navigation_entry_xml(
            "urn:recent",
            "Recent",
            _recent_href(50),
            updated,
            base_url,
            thumbnail_uuid=recent_preview,
        )
    )
    entries.append(
        _navigation_entry_xml(
            "urn:reading-lists", "Reading Lists", "/opds/reading-lists", updated, base_url
        )
    )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:pse="{PSE_NAMESPACE}">\n'
        f"  <id>urn:uuid:root</id>\n"
        f"  <title>{title}</title>\n"
        f"  <updated>{updated}</updated>\n"
        f"{_catalog_links_xml(base_url, self_href)}\n"
        f"{''.join(entries)}\n"
        "</feed>"
    )
    return _xml_response(xml)


def _reading_list_feed(request: Request, path: str, entry_id: str, title: str, entries: list[str], updated: str) -> Response:
    base_url = str(request.base_url)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:pse="{PSE_NAMESPACE}">\n'
        f"  <id>{_escape_xml(entry_id)}</id>\n"
        f"  <title>{_escape_xml(title)}</title>\n"
        f"  <updated>{updated}</updated>\n"
        f"{_catalog_links_xml(base_url, _absolute_href(base_url, path))}\n"
        f"{''.join(entries)}\n"
        "</feed>"
    )
    return _xml_response(xml)


@router.get("/opds/reading-lists")
def opds_reading_lists(request: Request) -> Response:
    with db_connection() as conn:
        conn.execute("BEGIN")
        lists = reading_lists.get_lists(conn)
    updated = _now_iso()
    base_url = str(request.base_url)
    entries = [
        _navigation_entry_xml(
            f"urn:reading-list:{row['id']}", row["name"],
            f"/opds/reading-lists/{row['id']}", updated, base_url,
            thumbnail_uuid=row["covers"][0] if row["covers"] else None,
        )
        for row in lists
    ]
    return _reading_list_feed(
        request, "/opds/reading-lists", "urn:reading-lists", "Reading Lists", entries, updated
    )


def _get_reading_list(list_id: int) -> dict:
    with db_connection() as conn:
        conn.execute("BEGIN")
        reading_list = reading_lists.get_list(conn, list_id)
    if reading_list is None:
        raise HTTPException(404, "Reading list not found")
    return reading_list


def _section_title(section: dict, fallback_position: int) -> str:
    items = section["items"]
    position = items[0]["position"] if items else fallback_position
    return f"{reading_lists.format_position(position)} - {section['name']}"


@router.get("/opds/reading-lists/{list_id:int}")
def opds_reading_list(request: Request, list_id: int) -> Response:
    reading_list = _get_reading_list(list_id)
    updated = _now_iso()
    base_url = str(request.base_url)
    path = f"/opds/reading-lists/{list_id}"
    entries = []
    empty_position = len(reading_list["items"]) + 1
    for section in reading_lists.chapter_sections(reading_list):
        section_id = section["section_id"]
        items = section["items"]
        entries.append(_navigation_entry_xml(
            f"urn:reading-list:{list_id}:{section_id}", _section_title(section, empty_position),
            f"{path}/section/{section_id}", updated, base_url,
            thumbnail_uuid=next((item["uuid"] for item in items if item["uuid"]), None),
        ))
        if not items:
            empty_position += 1
    return _reading_list_feed(
        request, path, f"urn:reading-list:{list_id}", reading_list["name"], entries, updated
    )


@router.get("/opds/reading-lists/{list_id:int}/section/{section_id}")
def opds_reading_list_section(request: Request, list_id: int, section_id: str) -> Response:
    reading_list = _get_reading_list(list_id)
    section = next(
        (section for section in reading_lists.chapter_sections(reading_list)
         if section["section_id"] == section_id),
        None,
    )
    if section is None:
        raise HTTPException(404, "Reading list chapter not found")
    updated = _now_iso()
    base_url = str(request.base_url)
    entries = [
        _comic_entry_xml(
            item["uuid"], f"{reading_lists.format_position(item['position'])} - {item['title']}",
            item["last_scanned_at"] or updated, _comic_media_type(item["format"]), base_url,
            page_count=item["page_count"], entry_id=f"urn:reading-list-item:{item['id']}",
        )
        for item in section["items"] if item["uuid"]
    ]
    path = f"/opds/reading-lists/{list_id}/section/{section_id}"
    return _reading_list_feed(
        request, path, f"urn:reading-list:{list_id}:{section_id}",
        section["name"], entries, updated,
    )


@router.get("/opds/folder/{folder_id}")
def opds_folder(folder_id: int, request: Request) -> Response:
    """Acquisition feed for a folder: subfolders + comics."""
    with db_connection() as conn:
        cur = conn.execute(
            "SELECT id, name, path FROM folders WHERE id = ?",
            (folder_id,),
        )
        folder = cur.fetchone()
        if not folder:
            raise HTTPException(status_code=404, detail="Folder not found")

        cur = conn.execute(
            "SELECT id, name FROM folders WHERE parent_id = ? ORDER BY name",
            (folder_id,),
        )
        subfolders = cur.fetchall()

        cur = conn.execute(
            "SELECT c.id, c.uuid, c.filename, c.format, c.last_scanned_at, c.page_count, "
            "       COALESCE(m.title, c.filename) AS display_title "
            "FROM comics c "
            "LEFT JOIN metadata m ON m.comic_id = c.id "
            "WHERE c.folder_id = ? ORDER BY c.filename",
            (folder_id,),
        )
        comics = cur.fetchall()
        subfolder_previews = _folder_preview_uuids(
            conn,
            [subfolder["id"] for subfolder in subfolders],
        )

    updated = _now_iso()
    base_url = str(request.base_url)
    self_href = _absolute_href(base_url, _folder_href(folder_id))
    entries = []
    for sub in subfolders:
        entries.append(
            _folder_entry_xml(
                sub["id"],
                sub["name"],
                updated,
                base_url,
                thumbnail_uuid=subfolder_previews.get(sub["id"]),
            )
        )

    is_series = len(subfolders) == 0
    series_folder_id = folder_id if is_series else None
    series_name = folder["name"] if is_series else None

    for comic in comics:
        updated_ts = comic["last_scanned_at"] or updated
        media_type = _comic_media_type(comic["format"])
        comic_uuid = comic["uuid"]
        title = comic["display_title"] or comic["filename"]
        entries.append(
            _comic_entry_xml(
                comic_uuid,
                title,
                updated_ts,
                media_type,
                base_url,
                series_folder_id=series_folder_id,
                series_name=series_name,
                page_count=comic["page_count"],
            )
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:pse="{PSE_NAMESPACE}">\n'
        f"  <id>urn:folder:{folder_id}</id>\n"
        f"  <title>{_escape_xml(folder['name'])}</title>\n"
        f"  <updated>{updated}</updated>\n"
        f"{_catalog_links_xml(base_url, self_href)}\n"
        f"{''.join(entries)}\n"
        "</feed>"
    )
    return _xml_response(xml)


@router.get("/opds/recent")
def opds_recent(request: Request, limit: int = Query(50, ge=1, le=200)) -> Response:
    """Acquisition feed of recent comics."""
    with db_connection() as conn:
        cur = conn.execute(
            "SELECT c.id, c.uuid, c.filename, c.format, c.last_scanned_at, c.page_count, "
            "       c.folder_id, f.name AS folder_name, "
            "       COALESCE(m.title, c.filename) AS display_title "
            "FROM comics c "
            "JOIN folders f ON c.folder_id = f.id "
            "LEFT JOIN metadata m ON m.comic_id = c.id "
            "ORDER BY c.last_scanned_at DESC, c.id DESC LIMIT ?",
            (limit,),
        )
        comics = cur.fetchall()
        folder_ids = [c["folder_id"] for c in comics]
        non_leaf_ids = set()
        if folder_ids:
            placeholders = ",".join("?" * len(folder_ids))
            cur = conn.execute(
                f"SELECT parent_id FROM folders WHERE parent_id IN ({placeholders})",
                folder_ids,
            )
            non_leaf_ids = {row["parent_id"] for row in cur.fetchall()}

    updated = _now_iso()
    base_url = str(request.base_url)
    self_href = _absolute_href(base_url, _recent_href(limit))

    entries = []
    for comic in comics:
        updated_ts = comic["last_scanned_at"] or updated
        media_type = _comic_media_type(comic["format"])
        comic_uuid = comic["uuid"]
        title = comic["display_title"] or comic["filename"]
        is_series = comic["folder_id"] not in non_leaf_ids
        entries.append(
            _comic_entry_xml(
                comic_uuid,
                title,
                updated_ts,
                media_type,
                base_url,
                series_folder_id=comic["folder_id"] if is_series else None,
                series_name=comic["folder_name"] if is_series else None,
                page_count=comic["page_count"],
            )
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:pse="{PSE_NAMESPACE}">\n'
        "  <id>urn:recent</id>\n"
        "  <title>Recent</title>\n"
        f"  <updated>{updated}</updated>\n"
        f"{_catalog_links_xml(base_url, self_href)}\n"
        f"{''.join(entries)}\n"
        "</feed>"
    )
    return _xml_response(xml)


@router.get("/opds/search.xml")
def opds_opensearch(request: Request) -> Response:
    """OpenSearch description document for OPDS search autodiscovery."""
    try:
        config = get_config()
    except FileNotFoundError:
        logger.error("config.ini not found while serving OpenSearch description")
        raise HTTPException(status_code=500, detail="Server not configured")

    title = _get_library_title(config)
    xml = _opensearch_description_xml(str(request.base_url), title)
    return _opensearch_response(xml)


@router.get("/opds/search")
def opds_search(request: Request, q: str = Query(..., min_length=1)) -> Response:
    """Search by filename and metadata (title, series, writer, notes, summary, etc.)."""
    like = f"%{q}%"

    with db_connection() as conn:
        cur = conn.execute(
            "SELECT c.id, c.uuid, c.filename, c.format, c.last_scanned_at, c.page_count, "
            "       c.folder_id, f.name AS folder_name, "
            "       COALESCE(m.title, c.filename) AS display_title "
            "FROM comics c "
            "JOIN folders f ON c.folder_id = f.id "
            "LEFT JOIN metadata m ON m.comic_id = c.id "
            "WHERE c.filename LIKE ? OR m.title LIKE ? OR m.series LIKE ? "
            "   OR m.writer LIKE ? OR m.penciller LIKE ? OR m.notes LIKE ? "
            "   OR m.summary LIKE ? OR m.genre LIKE ? OR m.publisher LIKE ? "
            "ORDER BY c.filename",
            (like, like, like, like, like, like, like, like, like),
        )
        comics = cur.fetchall()
        folder_ids = list({c["folder_id"] for c in comics})
        non_leaf_ids = set()
        if folder_ids:
            placeholders = ",".join("?" * len(folder_ids))
            cur = conn.execute(
                f"SELECT parent_id FROM folders WHERE parent_id IN ({placeholders})",
                folder_ids,
            )
            non_leaf_ids = {row["parent_id"] for row in cur.fetchall()}

    updated = _now_iso()
    base_url = str(request.base_url)
    self_href = _absolute_href(base_url, _search_href(q))
    entries = []
    for comic in comics:
        updated_ts = comic["last_scanned_at"] or updated
        media_type = _comic_media_type(comic["format"])
        comic_uuid = comic["uuid"]
        title = comic["display_title"] or comic["filename"]
        is_series = comic["folder_id"] not in non_leaf_ids
        entries.append(
            _comic_entry_xml(
                comic_uuid,
                title,
                updated_ts,
                media_type,
                base_url,
                series_folder_id=comic["folder_id"] if is_series else None,
                series_name=comic["folder_name"] if is_series else None,
                page_count=comic["page_count"],
            )
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:pse="{PSE_NAMESPACE}">\n'
        "  <id>urn:search</id>\n"
        f"  <title>Search: {_escape_xml(q)}</title>\n"
        f"  <updated>{updated}</updated>\n"
        f"{_catalog_links_xml(base_url, self_href)}\n"
        f"{''.join(entries)}\n"
        "</feed>"
    )
    return _xml_response(xml)


@router.get("/opds/comic/{comic_uuid}/file")
def download_comic(comic_uuid: str):
    """Return original comic archive."""
    from ..path_utils import to_absolute

    with db_connection() as conn:
        cur = conn.execute(
            "SELECT path, format FROM comics WHERE uuid = ?",
            (comic_uuid,),
        )
        comic = cur.fetchone()

    if not comic:
        raise HTTPException(status_code=404, detail="Comic not found")

    try:
        config = get_config()
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="Server not configured")

    path = to_absolute(comic["path"], config.library_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")

    media_type = _comic_media_type(comic["format"])
    detected_suffix = f".{comic['format'].lower()}"
    download_name = (
        path.name
        if path.suffix.lower() == detected_suffix
        else f"{path.stem}{detected_suffix}"
    )
    return FileResponse(path, media_type=media_type, filename=download_name)


@router.get("/opds/comic/{comic_uuid}/thumbnail")
def get_thumbnail(comic_uuid: str):
    """Return WebP thumbnail for comic."""
    try:
        config = get_config()
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="Server not configured")

    thumb_path = config.thumbnails_dir / f"{comic_uuid}.webp"
    if not thumb_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(thumb_path, media_type="image/webp")


@router.get("/opds/comic/{comic_uuid}/page/{page_number}")
def stream_comic_page(comic_uuid: str, page_number: int) -> Response:
    """OPDS-PSE 1.2: public 0-based JPEG pages; never persist reading progress."""
    from reader import services
    from .images import page_as_jpeg

    try:
        data, _ = services.extract_page_image(comic_uuid, page_number)
        jpeg = page_as_jpeg(data)
    except services.PageNotFoundError:
        raise HTTPException(status_code=404, detail="Page not found") from None
    except services.PageDependencyError:
        logger.exception("Page extraction backend unavailable for comic %s", comic_uuid)
        raise HTTPException(status_code=503, detail="Page extraction unavailable") from None
    except Exception:
        logger.exception("Cannot stream page %s of comic %s", page_number, comic_uuid)
        raise HTTPException(status_code=500, detail="Unable to read page") from None
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )
