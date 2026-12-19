"""Library problem management pages and single-comic actions."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from server.config import get_config
from server.database import db_connection
from server.scanner import is_comic_file
from server.thumbnails import generate_thumbnail_for_comic

from ._common import _sidebar_context, templates

router = APIRouter(tags=["reader"])


@router.get("/problems")
def browse_problems(request: Request):
    config = get_config()
    with db_connection() as conn:
        comics = conn.execute(
            """SELECT c.uuid, c.filename, c.path, c.thumbnail_generated, m.title
               FROM comics c LEFT JOIN metadata m ON m.comic_id = c.id
               ORDER BY c.path COLLATE NOCASE"""
        ).fetchall()
        titles = []
        thumbnails = []
        for comic in comics:
            expected = Path(comic["filename"]).stem
            if comic["title"] and comic["title"].strip() and comic["title"] != expected:
                titles.append(dict(comic))
            if not comic["thumbnail_generated"] or not (
                config.thumbnails_dir / f'{comic["uuid"]}.webp'
            ).is_file():
                thumbnails.append(dict(comic))
        archives = conn.execute(
            "SELECT id, path, error FROM archive_issues ORDER BY path COLLATE NOCASE"
        ).fetchall()
        return templates.TemplateResponse(request, "problems.html", {
            "titles": titles,
            "thumbnails": thumbnails,
            "archives": archives,
            **_sidebar_context(conn, "problems"),
        })


@router.post("/api/problems/{comic_uuid}/update-metadata")
def update_problem_metadata(comic_uuid: str):
    with db_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        comic = conn.execute(
            "SELECT id, filename, path FROM comics WHERE uuid = ?", (comic_uuid,)
        ).fetchone()
        if comic is None:
            raise HTTPException(404, "Comic not found")
        title = Path(comic["filename"]).stem
        conn.execute(
            """INSERT INTO title_overrides (path, title) VALUES (?, ?)
               ON CONFLICT(path) DO UPDATE SET title = excluded.title""",
            (comic["path"], title),
        )
        conn.execute(
            """INSERT INTO metadata (comic_id, title, is_completed) VALUES (?, ?, 0)
               ON CONFLICT(comic_id) DO UPDATE SET title = excluded.title""",
            (comic["id"], title),
        )
        conn.commit()
    return {"ok": True, "title": title}


def _library_file(relative_path: str, root: Path) -> Path:
    """Resolve a file inside the library, including symlink containment."""
    try:
        root = root.resolve()
        path = (root / relative_path).resolve()
        if not path.is_relative_to(root) or not path.is_file() or not is_comic_file(Path(relative_path)):
            raise HTTPException(404, "File no longer available in the library")
        # Check readability before constructing a streaming response.
        with path.open("rb"):
            pass
        return path
    except (OSError, RuntimeError) as exc:
        raise HTTPException(404, "File no longer available in the library") from exc


@router.post("/api/problems/{comic_uuid}/generate-thumbnail")
def generate_problem_thumbnail(comic_uuid: str):
    config = get_config()
    with db_connection() as conn:
        comic = conn.execute(
            "SELECT path FROM comics WHERE uuid = ?", (comic_uuid,)
        ).fetchone()
    if comic is None:
        raise HTTPException(404, "Comic not found")
    path = _library_file(comic["path"], config.library_path)
    if not generate_thumbnail_for_comic(comic_uuid, path, config):
        raise HTTPException(422, "Could not generate thumbnail")
    return {"ok": True}


@router.get("/api/problems/archives/{issue_id}/download")
def download_archive_issue(issue_id: str):
    with db_connection() as conn:
        issue = conn.execute(
            "SELECT path FROM archive_issues WHERE id = ?", (issue_id,)
        ).fetchone()
    if issue is None:
        raise HTTPException(404, "Archive issue not found")
    path = _library_file(issue["path"], get_config().library_path)
    return FileResponse(path, filename=Path(issue["path"]).name, media_type="application/octet-stream")
