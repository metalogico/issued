"""Web reader API for creating and editing reading lists."""

from __future__ import annotations

from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from server.database import db_connection
from server import reading_lists
from .. import reading_lists as presentation
from ..repo import reading_lists as edits
from ..repo.comics import search_comics_grouped

router = APIRouter(prefix="/api/reading-lists", tags=["reader"])


class NameInput(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, name: str) -> str:
        name = name.strip()
        if not name or len(name) > 200 or any(ord(char) < 32 for char in name):
            raise ValueError("Enter a name between 1 and 200 characters.")
        return name


class EditInput(BaseModel):
    revision: int = Field(ge=0)


class NameEdit(NameInput, EditInput):
    pass


class ChapterDelete(EditInput):
    destination_id: int | None = None


class ItemAdd(EditInput):
    comic_uuid: str
    chapter_id: int
    position: int = Field(ge=1)


class ItemRelink(EditInput):
    comic_uuid: str


class OrderEntry(BaseModel):
    id: int
    chapter_id: int


class OrderEdit(EditInput):
    items: list[OrderEntry]


def _detail(request: Request, conn, list_id: int) -> dict:
    reading_list = reading_lists.get_list(conn, list_id)
    if reading_list is None:
        raise HTTPException(404, "Reading list not found.")
    return presentation.present_list(request, reading_list)


@contextmanager
def _edit(list_id: int, revision: int):
    try:
        with db_connection() as conn, edits.edit_list(conn, list_id, revision):
            yield conn
    except edits.ReadingListNotFound as error:
        raise HTTPException(404, str(error)) from error
    except edits.ReadingListConflict as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("")
def api_reading_lists():
    with db_connection() as conn:
        conn.execute("BEGIN")
        return reading_lists.get_lists(conn)


@router.post("", status_code=201)
def api_create_reading_list(request: Request, body: NameInput):
    with db_connection() as conn:
        list_id = edits.create_list(conn, body.name)
        return _detail(request, conn, list_id)


@router.get("/search")
def api_reading_list_search(
    request: Request,
    q: str = Query("", max_length=200),
    offset: int = Query(0, ge=0),
):
    with db_connection() as conn:
        groups = search_comics_grouped(conn, q, limit=100, offset=offset)
    for group in groups:
        for comic in group["comics"]:
            comic["thumbnail_url"] = request.url_for("get_thumbnail", comic_uuid=comic["uuid"]).path
    return groups


@router.get("/{list_id:int}")
def api_reading_list(request: Request, list_id: int):
    with db_connection() as conn:
        conn.execute("BEGIN")
        return _detail(request, conn, list_id)


@router.patch("/{list_id:int}")
def api_rename_reading_list(request: Request, list_id: int, body: NameEdit):
    with _edit(list_id, body.revision) as conn:
        edits.rename_list(conn, list_id, body.name)
        return _detail(request, conn, list_id)


@router.delete("/{list_id:int}")
def api_delete_reading_list(list_id: int, body: EditInput):
    with _edit(list_id, body.revision) as conn:
        edits.delete_list(conn, list_id)
        return {"ok": True}


@router.post("/{list_id:int}/chapters")
def api_add_reading_list_chapter(request: Request, list_id: int, body: NameEdit):
    with _edit(list_id, body.revision) as conn:
        edits.add_chapter(conn, list_id, body.name)
        return _detail(request, conn, list_id)


@router.patch("/{list_id:int}/chapters/{chapter_id:int}")
def api_rename_reading_list_chapter(request: Request, list_id: int, chapter_id: int, body: NameEdit):
    with _edit(list_id, body.revision) as conn:
        edits.rename_chapter(conn, list_id, chapter_id, body.name)
        return _detail(request, conn, list_id)


@router.delete("/{list_id:int}/chapters/{chapter_id:int}")
def api_delete_reading_list_chapter(request: Request, list_id: int, chapter_id: int, body: ChapterDelete):
    with _edit(list_id, body.revision) as conn:
        edits.delete_chapter(conn, list_id, chapter_id, body.destination_id)
        return _detail(request, conn, list_id)


@router.post("/{list_id:int}/items")
def api_add_reading_list_item(request: Request, list_id: int, body: ItemAdd):
    with _edit(list_id, body.revision) as conn:
        edits.add_item(conn, list_id, body.comic_uuid, body.chapter_id, body.position)
        return _detail(request, conn, list_id)


@router.delete("/{list_id:int}/items/{item_id:int}")
def api_delete_reading_list_item(request: Request, list_id: int, item_id: int, body: EditInput):
    with _edit(list_id, body.revision) as conn:
        edits.remove_item(conn, list_id, item_id)
        return _detail(request, conn, list_id)


@router.patch("/{list_id:int}/items/{item_id:int}")
def api_relink_reading_list_item(request: Request, list_id: int, item_id: int, body: ItemRelink):
    with _edit(list_id, body.revision) as conn:
        edits.relink_item(conn, list_id, item_id, body.comic_uuid)
        return _detail(request, conn, list_id)


@router.put("/{list_id:int}/order")
def api_order_reading_list(request: Request, list_id: int, body: OrderEdit):
    with _edit(list_id, body.revision) as conn:
        edits.replace_order(conn, list_id, [(item.id, item.chapter_id) for item in body.items])
        return _detail(request, conn, list_id)
