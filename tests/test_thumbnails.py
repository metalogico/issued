from sqlmodel import Session, select

from server.database import get_engine
from server.models import Comic
from server.thumbnails import generate_thumbnails
from tests.test_scanner import _create_minimal_cbz, _make_config, _patch_db
from server import scanner
from server.thumbnails import generate_thumbnail_for_comic


def test_generate_thumbnails_rebuilds_missing_webp(tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    lib.mkdir()
    _create_minimal_cbz(lib / "issue01.cbz")
    _patch_db(tmp_path, monkeypatch)
    monkeypatch.setattr("server.config.DATA_DIR", tmp_path, raising=True)

    config = _make_config(lib)
    scanner.scan_library(config, force=True)

    with Session(get_engine()) as session:
        comic = session.exec(select(Comic)).one()
        comic_uuid = comic.uuid
        assert comic.thumbnail_generated is True

    thumb = tmp_path / "thumbnails" / f"{comic_uuid}.webp"
    assert thumb.exists()
    thumb.unlink()

    generate_thumbnails(config, regenerate=False)
    assert thumb.exists()


def test_failed_thumbnail_generation_does_not_leave_partial_webp(tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    lib.mkdir()
    comic_path = lib / "issue01.cbz"
    _create_minimal_cbz(comic_path)
    _patch_db(tmp_path, monkeypatch)
    monkeypatch.setattr("server.config.DATA_DIR", tmp_path)
    config = _make_config(lib)
    scanner.scan_library(config)
    with Session(get_engine()) as session:
        comic_uuid = session.exec(select(Comic)).one().uuid
    thumb = config.thumbnails_dir / f"{comic_uuid}.webp"
    thumb.unlink()

    def failed_save(self, path, **kwargs):
        path.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr("PIL.Image.Image.save", failed_save)
    assert generate_thumbnail_for_comic(comic_uuid, comic_path, config) is False
    assert not thumb.exists()
    assert list(config.thumbnails_dir.iterdir()) == []
