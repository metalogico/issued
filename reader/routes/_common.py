"""Shared templates instance and helper functions for all reader routes."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import quote

from fastapi import Request
from fastapi.templating import Jinja2Templates

from server import __version__
from server.config import get_config
from .. import repo
from ..repo.folders import get_folder
from ..repo.ongoing import folder_is_leaf, is_ongoing_series


# Support PyInstaller bundle (sys._MEIPASS) and normal execution
if getattr(sys, "frozen", False):
    _base = Path(sys._MEIPASS) / "reader"
else:
    _base = Path(__file__).resolve().parent.parent  # reader/routes/ → reader/

TEMPLATES_DIR = _base / "templates"
STATIC_DIR = _base / "static"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def url_path(request: Request, route_name: str, **path_params) -> str:
    """Build an application route without coupling it to the request host."""
    return request.url_for(route_name, **path_params).path


templates.env.globals["url_path"] = url_path
templates.env.globals["app_version"] = __version__


def path_segment(value: object) -> str:
    """Quote a value as a single URL path segment, ``/``, ``#`` and ``?`` included.

    ``url_for`` inserts path parameters as is: a ``/`` trips Starlette's
    default convertor, and ``#`` or ``?`` cut the link short.
    """
    return quote(str(value), safe="")


templates.env.filters["path_segment"] = path_segment


def _library_title() -> str:
    try:
        return get_config().library.name
    except FileNotFoundError:
        return "Comic Library"


def _reader_auth_enabled() -> bool:
    try:
        return get_config().reader_auth.enabled
    except FileNotFoundError:
        return False


def _folder_ongoing_context(conn, folder_id: int | None) -> dict:
    """Leaf folder + ongoing flag for series browse UI."""
    if folder_id is None:
        return {"is_leaf": False, "is_ongoing": False}
    if not get_folder(conn, folder_id):
        return {"is_leaf": False, "is_ongoing": False}
    is_leaf = folder_is_leaf(conn, folder_id)
    is_ongoing = is_ongoing_series(conn, folder_id) if is_leaf else False
    return {"is_leaf": is_leaf, "is_ongoing": is_ongoing}


def _sidebar_context(
    conn,
    active_nav: str,
    active_folder_id: int | None = None,
) -> dict:
    """Shared sidebar navigation tree, active path, counts, and auth flag."""
    folder_tree = repo.get_folder_tree(conn)
    if len(folder_tree) == 1:
        root = folder_tree[0]
        folder_tree = root["children"]
        if active_folder_id == root["id"]:
            active_folder_id = None

    return {
        "folder_tree": folder_tree,
        "active_folder_ancestors": repo.get_folder_ancestor_ids(conn, active_folder_id),
        "active_folder_id": active_folder_id,
        "active_nav": active_nav,
        "sidebar_counts": repo.get_sidebar_counts(conn),
        "library_title": _library_title(),
        "reader_auth_enabled": _reader_auth_enabled(),
    }


def _series_summary_context(comics: list[dict]) -> dict | None:
    """Header summary stats for a leaf series folder with comics."""
    if not comics:
        return None
    return {
        "cover_uuid": comics[0]["uuid"],
        "issue_count": len(comics),
        "completed_count": sum(1 for c in comics if c.get("is_completed")),
        "year": next((c.get("year") for c in comics if c.get("year")), None),
    }
