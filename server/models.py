"""SQLModel database models for Issued."""

import uuid
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import ForeignKeyConstraint, Text, UniqueConstraint
from sqlmodel import Field, SQLModel, Relationship

class FolderBase(SQLModel):
    name: str
    path: str = Field(unique=True, index=True)
    parent_id: Optional[int] = Field(default=None, foreign_key="folders.id")

class Folder(FolderBase, table=True):
    __tablename__ = "folders"
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    # Relationships
    parent: Optional["Folder"] = Relationship(
        back_populates="children", 
        sa_relationship_kwargs={"remote_side": "Folder.id"}
    )
    children: List["Folder"] = Relationship(back_populates="parent")
    comics: List["Comic"] = Relationship(back_populates="folder")


class ComicBase(SQLModel):
    filename: str
    path: str = Field(unique=True, index=True)
    format: str
    file_size: int
    page_count: int = 0
    file_modified_at: datetime
    last_scanned_at: Optional[datetime] = None
    thumbnail_generated: bool = False
    folder_id: Optional[int] = Field(default=None, foreign_key="folders.id")

class Comic(ComicBase, table=True):
    __tablename__ = "comics"
    id: Optional[int] = Field(default=None, primary_key=True)
    uuid: str = Field(unique=True, index=True, default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    # Relationships
    folder: Optional[Folder] = Relationship(back_populates="comics")
    metadata_rel: Optional["ComicMetadata"] = Relationship(
        back_populates="comic",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )


class ComicMetadataBase(SQLModel):
    title: Optional[str] = None
    series: Optional[str] = None  # Set from folder name when leaf, never from ComicInfo <Series>
    issue_number: Optional[int] = None
    collects: Optional[str] = Field(default=None, sa_type=Text)
    publisher: Optional[str] = None
    year: Optional[int] = None
    month: Optional[int] = None
    writer: Optional[str] = None
    penciller: Optional[str] = None
    artist: Optional[str] = None
    summary: Optional[str] = None
    notes: Optional[str] = None
    web: Optional[str] = None
    language_iso: Optional[str] = None
    genre: Optional[str] = None
    score: Optional[int] = None
    # Reading progress (continue reading)
    is_completed: bool = False
    current_page: Optional[int] = None  # 1-based page last viewed
    last_read_at: Optional[datetime] = None

class ComicMetadata(ComicMetadataBase, table=True):
    __tablename__ = "metadata"  # Override default table name to match legacy schema
    
    id: Optional[int] = Field(default=None, primary_key=True)
    comic_id: int = Field(foreign_key="comics.id", unique=True)
    
    # Relationships
    comic: Optional[Comic] = Relationship(back_populates="metadata_rel")


class ArchiveIssue(SQLModel, table=True):
    __tablename__ = "archive_issues"

    id: str = Field(primary_key=True, default_factory=lambda: str(uuid.uuid4()))
    path: str = Field(unique=True, index=True)
    error: str


class TitleOverride(SQLModel, table=True):
    __tablename__ = "title_overrides"

    path: str = Field(primary_key=True)
    title: str


class Tag(SQLModel, table=True):
    __tablename__ = "tags"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)


class ComicTag(SQLModel, table=True):
    __tablename__ = "comic_tags"

    comic_id: int = Field(foreign_key="comics.id", ondelete="CASCADE", primary_key=True)
    tag_id: int = Field(foreign_key="tags.id", ondelete="CASCADE", primary_key=True)


class ReadingList(SQLModel, table=True):
    __tablename__ = "reading_lists"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    revision: int = 0


class ReadingListChapter(SQLModel, table=True):
    __tablename__ = "reading_list_chapters"
    __table_args__ = (
        UniqueConstraint("list_id", "id"),
        {"sqlite_autoincrement": True},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    list_id: int = Field(foreign_key="reading_lists.id", ondelete="CASCADE", index=True)
    name: str
    position: int


class ReadingListItem(SQLModel, table=True):
    __tablename__ = "reading_list_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["list_id", "chapter_id"],
            ["reading_list_chapters.list_id", "reading_list_chapters.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("list_id", "position"),
        UniqueConstraint("list_id", "comic_id"),
        {"sqlite_autoincrement": True},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    list_id: int = Field(foreign_key="reading_lists.id", ondelete="CASCADE")
    chapter_id: int
    position: int
    comic_id: Optional[int] = Field(
        default=None, foreign_key="comics.id", ondelete="SET NULL", index=True
    )
    saved_title: str


class ComicReadingContext(SQLModel, table=True):
    __tablename__ = "comic_reading_contexts"

    comic_id: int = Field(foreign_key="comics.id", ondelete="CASCADE", primary_key=True)
    item_id: int = Field(foreign_key="reading_list_items.id", ondelete="CASCADE", index=True)
