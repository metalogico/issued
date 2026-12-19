"""Browse and reader page routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from server.database import db_connection
from server import reading_lists as list_queries
from .. import repo
from .. import services
from .. import series
from .. import reading_lists
from ..navigation import comic_reader_path, series_navigation_context
from ._common import (
    templates,
    _library_title,
    _folder_ongoing_context,
    _sidebar_context,
    _series_summary_context,
)

router = APIRouter(tags=["reader"])


def _series_continue_context(request: Request, conn, folder_id: int) -> dict:
    state = series.get_continue_series(conn, folder_id)
    target = state.get("target")
    if target:
        state["target_url"] = comic_reader_path(
            request,
            target,
            folder_id,
            start_from_beginning=not state["resume"],
        )
    return state


# --- Browse: root ---


@router.get("/")
def browse_root(request: Request):
    """Browse root: top-level folders (or single folder contents)."""
    with db_connection() as conn:
        top_folders = repo.get_top_folders(conn)

        if len(top_folders) == 1:
            folder_id = top_folders[0]["id"]
            subfolders = repo.get_subfolders_with_item_count(conn, folder_id)
            comics = repo.get_comics_in_folder(conn, folder_id)
            ongoing_ctx = _folder_ongoing_context(conn, folder_id)
            series_continue = (
                _series_continue_context(request, conn, folder_id)
                if ongoing_ctx["is_leaf"]
                else None
            )
            series_summary = (
                _series_summary_context(comics)
                if ongoing_ctx["is_leaf"]
                else None
            )
            sidebar_ctx = _sidebar_context(conn, "library", folder_id)
            return templates.TemplateResponse(
                request,
                "browser.html",
                {
                    "title": _library_title(),
                    "page_title": top_folders[0]["name"],
                    "breadcrumbs": [],
                    "folders": subfolders,
                    "comics": comics,
                    "grouped_comics": [],
                    "is_search": False,
                    "is_continue": False,
                    "show_last_added": False,
                    "last_added_comics": [],
                    "continue_reading_comics": [],
                    "folder_id": folder_id,
                    "series_continue": series_continue,
                    "series_summary": series_summary,
                    **ongoing_ctx,
                    **sidebar_ctx,
                },
            )

        repo.add_folder_item_counts(conn, top_folders)
        sidebar_ctx = _sidebar_context(conn, "library")
        return templates.TemplateResponse(
            request,
            "browser.html",
            {
                "title": _library_title(),
                "page_title": _library_title(),
                "breadcrumbs": [],
                "folders": top_folders,
                "comics": [],
                "grouped_comics": [],
                "is_search": False,
                "is_continue": False,
                "show_last_added": False,
                "last_added_comics": [],
                "continue_reading_comics": [],
                "folder_id": None,
                "series_continue": None,
                "series_summary": None,
                "is_leaf": False,
                "is_ongoing": False,
                **sidebar_ctx,
            },
        )


# --- Browse: continue reading ---


@router.get("/continue")
def browse_continue(request: Request, limit: int = 100):
    """Dedicated page for comics currently in progress."""
    with db_connection() as conn:
        comics = repo.get_continue_reading_comics(conn, min(limit, 200))
        sidebar_ctx = _sidebar_context(conn, "continue")

    return templates.TemplateResponse(
        request,
        "browser.html",
        {
            "title": f"Continue reading — {_library_title()}",
            "page_title": "Continue reading",
            "breadcrumbs": [],
            "folders": [],
            "comics": comics,
            "grouped_comics": [],
            "is_search": False,
            "is_continue": True,
            "sortable": False,
            "show_last_added": False,
            "last_added_comics": [],
            "continue_reading_comics": [],
            "folder_id": None,
            "series_continue": None,
            "series_summary": None,
            "is_leaf": False,
            "is_ongoing": False,
            **sidebar_ctx,
        },
    )


# --- Browse: search ---


@router.get("/search")
def browse_search(request: Request, q: str = ""):
    """Search comics by filename, metadata, or tags."""
    with db_connection() as conn:
        grouped_comics = repo.search_comics_grouped(conn, q)
        sidebar_ctx = _sidebar_context(conn, "search")

    return templates.TemplateResponse(
        request,
        "browser.html",
        {
            "title": f"Search: {q} — {_library_title()}",
            "page_title": "Search results",
            "search_query": q,
            "breadcrumbs": [],
            "folders": [],
            "comics": [],
            "grouped_comics": grouped_comics,
            "is_search": True,
            "is_continue": False,
            "show_last_added": False,
            "last_added_comics": [],
            "continue_reading_comics": [],
            "folder_id": None,
            "series_continue": None,
            "series_summary": None,
            "is_leaf": False,
            "is_ongoing": False,
            **sidebar_ctx,
        },
    )


# --- Browse: last added ---


@router.get("/recent")
@router.get("/last-added")
def browse_last_added(request: Request, limit: int = 50):
    """Browse last added comics."""
    with db_connection() as conn:
        comics = repo.get_last_added_comics(conn, min(limit, 200))
        sidebar_ctx = _sidebar_context(conn, "recent")

    return templates.TemplateResponse(
        request,
        "browser.html",
        {
            "title": f"Recent — {_library_title()}",
            "page_title": "Recent",
            "breadcrumbs": [],
            "folders": [],
            "comics": comics,
            "grouped_comics": [],
            "is_search": False,
            "is_continue": False,
            "sortable": False,
            "show_last_added": False,
            "last_added_comics": [],
            "continue_reading_comics": [],
            "folder_id": None,
            "series_continue": None,
            "series_summary": None,
            "is_leaf": False,
            "is_ongoing": False,
            **sidebar_ctx,
        },
    )


# --- Browse: ongoing series ---


@router.get("/ongoings")
def browse_ongoings(request: Request):
    """List series marked ongoing with counts, last issue, gap hints."""
    with db_connection() as conn:
        ongoing_rows = repo.list_ongoing_series_rows(conn)
        sidebar_ctx = _sidebar_context(conn, "ongoing")
    return templates.TemplateResponse(
        request,
        "ongoings.html",
        {
            "title": _library_title(),
            "ongoing_rows": ongoing_rows,
            **sidebar_ctx,
        },
    )


@router.get("/reading-lists")
def browse_reading_lists(request: Request):
    with db_connection() as conn:
        conn.execute("BEGIN")
        lists = list_queries.get_lists(conn)
        sidebar_ctx = _sidebar_context(conn, "reading_lists")
    return templates.TemplateResponse(
        request, "reading-lists.html",
        {"title": _library_title(), "reading_lists": lists, **sidebar_ctx},
    )


@router.get("/reading-lists/{list_id:int}")
def browse_reading_list(request: Request, list_id: int, edit: bool = False):
    with db_connection() as conn:
        conn.execute("BEGIN")
        reading_list = list_queries.get_list(conn, list_id)
        if reading_list is None:
            raise HTTPException(404, "Reading list not found.")
        detail = reading_lists.present_list(request, reading_list)
        sidebar_ctx = _sidebar_context(conn, "reading_lists")
    return templates.TemplateResponse(
        request, "reading-list.html",
        {
            "title": _library_title(),
            "reading_list": detail,
            "editing": edit,
            **sidebar_ctx,
        },
    )


# --- Browse: folder ---


@router.get("/folder/{folder_id:int}")
def browse_folder(request: Request, folder_id: int):
    """Browse a folder: subfolders and comics."""
    with db_connection() as conn:
        folder = repo.get_folder(conn, folder_id)
        if not folder:
            raise HTTPException(status_code=404, detail="Folder not found")

        subfolders = repo.get_subfolders_with_item_count(conn, folder_id)
        comics = repo.get_comics_in_folder(conn, folder_id)
        breadcrumbs = repo.get_breadcrumbs_for_folder(conn, folder_id)
        ongoing_ctx = _folder_ongoing_context(conn, folder_id)
        series_continue = (
            _series_continue_context(request, conn, folder_id)
            if ongoing_ctx["is_leaf"]
            else None
        )
        series_summary = (
            _series_summary_context(comics)
            if ongoing_ctx["is_leaf"]
            else None
        )
        sidebar_ctx = _sidebar_context(conn, "library", folder_id)

    return templates.TemplateResponse(
        request,
        "browser.html",
        {
            "title": f"{folder['name']} — {_library_title()}",
            "page_title": folder["name"],
            "breadcrumbs": breadcrumbs,
            "folders": subfolders,
            "comics": comics,
            "grouped_comics": [],
            "is_search": False,
            "is_continue": False,
            "show_last_added": False,
            "last_added_comics": [],
            "continue_reading_comics": [],
            "folder_id": folder_id,
            "series_continue": series_continue,
            "series_summary": series_summary,
            **ongoing_ctx,
            **sidebar_ctx,
        },
    )


# --- Reader: single comic view ---


@router.get("/comic/{comic_uuid}")
def reader_view(
    request: Request,
    comic_uuid: str,
    start: bool = False,
    series_id: int | None = Query(default=None, alias="series"),
    reading_list_item: int | None = None,
    resume: bool = False,
):
    """Reader page: open a comic and flip through pages."""
    comic = services.get_comic_by_uuid(comic_uuid)
    if not comic:
        if reading_list_item is not None:
            with db_connection() as conn:
                reading_list = conn.execute(
                    """SELECT l.id, l.name FROM reading_lists l
                       JOIN reading_list_items i ON i.list_id = l.id WHERE i.id = ?""",
                    (reading_list_item,),
                ).fetchone()
                sidebar_ctx = _sidebar_context(conn, "reading_lists")
            if reading_list:
                return templates.TemplateResponse(
                    request, "reader-error.html",
                    {
                        "title": f"Comic unavailable — {_library_title()}",
                        "message": "This comic is no longer available in the library.",
                        "return_url": request.url_for("browse_reading_list", list_id=reading_list["id"]).path,
                        "return_label": f"Back to {reading_list['name']}",
                        **sidebar_ctx,
                    },
                    status_code=404,
                )
        if series_id is not None:
            with db_connection() as conn:
                folder = repo.get_folder(conn, series_id)
                sidebar_ctx = _sidebar_context(conn, "library", series_id) if folder else None
            if folder and sidebar_ctx is not None:
                return templates.TemplateResponse(
                    request,
                    "reader-error.html",
                    {
                        "title": f"Comic unavailable — {_library_title()}",
                        "message": "This comic is no longer available in the library.",
                        "return_url": request.url_for(
                            "browse_folder", folder_id=series_id
                        ).path,
                        "return_label": f"Back to {folder['name']}",
                        **sidebar_ctx,
                    },
                    status_code=404,
                )
        raise HTTPException(status_code=404, detail="Comic not found")

    page_count = comic["page_count"] or 1
    with db_connection() as conn:
        conn.execute("BEGIN")
        initial_page = 1 if start else repo.get_initial_page(conn, comic_uuid, page_count)
        folder_id = repo.get_folder_id_for_comic(conn, comic_uuid)
        breadcrumbs = repo.get_breadcrumbs_for_folder(conn, folder_id) if folder_id else []
        metadata = repo.get_metadata(conn, comic_uuid)
        issue_title = (metadata or {}).get("title")
        progress = repo.get_progress(conn, comic_uuid)
        if resume and reading_list_item is None:
            reading_list_item = reading_lists.saved_item_id(conn, comic_uuid)
        navigation = None
        if reading_list_item is not None:
            navigation = reading_lists.navigation_context(request, conn, comic_uuid, reading_list_item)
        if navigation:
            sidebar_ctx = _sidebar_context(conn, "reading_lists")
        else:
            navigation = series_navigation_context(request, conn, comic_uuid)
            sidebar_ctx = _sidebar_context(conn, "library", folder_id)

    return templates.TemplateResponse(
        request,
        "reader.html",
        {
            "title": f"{comic['filename']} — {_library_title()}",
            "breadcrumbs": breadcrumbs,
            "comic_uuid": comic_uuid,
            "comic_filename": comic["filename"],
            "issue_title": issue_title,
            "page_count": page_count,
            "initial_page": initial_page,
            "was_completed": bool((progress or {}).get("is_completed")),
            "series_navigation": navigation,
            "folder_id": folder_id,
            **sidebar_ctx,
        },
    )


# --- Browse: tags ---


@router.get("/tags")
def browse_tags(request: Request):
    """Tag index: all tags with comic counts."""
    with db_connection() as conn:
        tag_rows = repo.get_all_tags_with_counts(conn)
        sidebar_ctx = _sidebar_context(conn, "tags")
    return templates.TemplateResponse(
        request,
        "tags.html",
        {
            "title": f"Tags — {_library_title()}",
            "tag_rows": tag_rows,
            **sidebar_ctx,
        },
    )


@router.get("/tags/{tag_name:path}")
def browse_tag(request: Request, tag_name: str):
    """Browse all comics with a given tag."""
    with db_connection() as conn:
        grouped_comics = repo.get_comics_for_tag(conn, tag_name)
        sidebar_ctx = _sidebar_context(conn, "tags")
    return templates.TemplateResponse(
        request,
        "browser.html",
        {
            "title": f"Tag: {tag_name} — {_library_title()}",
            "page_title": tag_name,
            "active_tag": tag_name,
            "breadcrumbs": [],
            "folders": [],
            "comics": [],
            "grouped_comics": grouped_comics,
            "is_search": True,
            "is_continue": False,
            "show_last_added": False,
            "last_added_comics": [],
            "continue_reading_comics": [],
            "folder_id": None,
            "series_continue": None,
            "series_summary": None,
            "is_leaf": False,
            "is_ongoing": False,
            **sidebar_ctx,
        },
    )
