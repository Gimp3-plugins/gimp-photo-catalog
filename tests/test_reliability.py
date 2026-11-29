import io
import json
import sqlite3
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from core.database import get_photo_by_path, init_db, search_photos, set_labels
from core.files import file_hash, managed_path, verified_copy
from core.organizer import organize_photos, plan_organization
from core.scanner import make_thumbnail, read_exif
from core.tasks import backup_catalog, import_files, sync_catalog
from core.trash import move_to_trash, restore_last


@pytest.fixture
def catalog(tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    db = root / ".photo_catalog.db"
    conn = init_db(db)
    yield root, db, conn
    conn.close()


def photo(path, color="red", date="2024:05:01 12:00:00", orientation=1):
    exif = Image.Exif()
    exif[36867] = date
    exif[274] = orientation
    exif[272] = "Test Camera"
    Image.new("RGB", (80, 40), color).save(path, exif=exif)
    return path


@pytest.mark.parametrize("orientation", [5, 6, 7, 8])
def test_thumbnail_orientation(tmp_path, orientation):
    path = photo(tmp_path / "photo.jpg", orientation=orientation)
    with Image.open(io.BytesIO(make_thumbnail(path))) as image:
        assert image.size == (40, 80)


@pytest.mark.parametrize("extension", ["jpg", "tiff", "png"])
def test_exif_date_and_camera(tmp_path, extension):
    result = read_exif(photo(tmp_path / f"photo.{extension}"))
    assert str(result["date_taken"]) == "2024-05-01 12:00:00"
    assert result["exif"]["Model"] == "Test Camera"


def test_trash_restore_preserves_labels_and_other_files(catalog):
    root, db, conn = catalog
    path = photo(root / "photo.jpg")
    document = root / "document.txt"
    document.write_text("keep")
    sync_catalog(root, db)
    set_labels(conn, path, 5, True, "family")
    conn.execute("UPDATE photos SET rotation=90 WHERE path=?", (str(path),))
    conn.commit()
    move_to_trash(root, conn, path)
    assert not path.exists()
    assert document.read_text() == "keep"
    assert get_photo_by_path(conn, path) is None
    assert sync_catalog(root, db) == 0
    assert restore_last(root, conn) == str(path)
    restored = get_photo_by_path(conn, path)
    assert (restored["rating"], restored["favorite"], restored["rotation"], restored["tags"]) == (
        5,
        1,
        90,
        "family",
    )
    assert path.exists()


def test_failed_trash_keeps_record(catalog):
    root, db, conn = catalog
    path = photo(root / "photo.jpg")
    sync_catalog(root, db)
    with patch.object(Path, "rename", side_effect=PermissionError("locked")):
        with pytest.raises(PermissionError):
            move_to_trash(root, conn, path)
    assert path.exists()
    assert get_photo_by_path(conn, path)


def test_restore_never_overwrites(catalog):
    root, db, conn = catalog
    path = photo(root / "photo.jpg")
    sync_catalog(root, db)
    move_to_trash(root, conn, path)
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        restore_last(root, conn)
    assert path.read_bytes() == b"existing"


def test_path_escape_rejected(catalog, tmp_path):
    root, db, conn = catalog
    external = photo(tmp_path / "outside.jpg")
    with pytest.raises(ValueError):
        managed_path(root, external)
    with pytest.raises(ValueError):
        move_to_trash(root, conn, external)
    assert external.exists()


def test_symlink_escape_rejected(catalog, tmp_path):
    root, db, conn = catalog
    external = tmp_path / "external"
    external.mkdir()
    try:
        (root / "escape").symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink privilege unavailable")
    with pytest.raises(ValueError):
        managed_path(root, root / "escape" / "photo.jpg")


def test_rescan_prunes_missing_and_keeps_labels(catalog):
    root, db, conn = catalog
    first = photo(root / "first.jpg")
    second = photo(root / "second.jpg", "blue")
    sync_catalog(root, db)
    set_labels(conn, second, 4, True, "tag")
    first.unlink()
    assert sync_catalog(root, db) == 1
    assert get_photo_by_path(conn, first) is None
    assert get_photo_by_path(conn, second)["rating"] == 4


def test_incremental_scan_does_not_decode_unchanged(catalog):
    root, db, conn = catalog
    photo(root / "photo.jpg")
    sync_catalog(root, db)
    with patch("core.scanner.read_exif", side_effect=AssertionError("must use cache")):
        assert sync_catalog(root, db) == 1


def test_cancelled_scan_does_not_prune(catalog):
    root, db, conn = catalog
    path = photo(root / "photo.jpg")
    sync_catalog(root, db)
    path.unlink()
    with pytest.raises(InterruptedError):
        sync_catalog(root, db, cancelled=lambda: True)
    assert get_photo_by_path(conn, path)


def test_failed_scan_does_not_prune(catalog):
    root, db, conn = catalog
    path = photo(root / "photo.jpg")
    sync_catalog(root, db)
    path.unlink()
    with patch("core.scanner.os.walk", side_effect=PermissionError("unreadable")):
        with pytest.raises(PermissionError):
            sync_catalog(root, db)
    assert get_photo_by_path(conn, path)


def test_import_by_content_and_name_collisions(catalog, tmp_path):
    root, db, conn = catalog
    a = tmp_path / "a"
    a.mkdir()
    b = tmp_path / "b"
    b.mkdir()
    first = photo(a / "same.jpg")
    second = photo(b / "same.jpg", "blue")
    copied = import_files(root, [first, second])
    assert copied == {"copied": 2, "skipped": 0}
    assert import_files(root, [first, second]) == {"copied": 0, "skipped": 2}
    renamed = tmp_path / "renamed.jpg"
    renamed.write_bytes(first.read_bytes())
    assert import_files(root, [renamed])["skipped"] == 1
    assert len(list((root / "Import").glob("*.jpg"))) == 2


def test_import_rejects_overlapping_roots(catalog):
    root, db, conn = catalog
    with pytest.raises(ValueError):
        import_files(root, [root])
    with pytest.raises(ValueError):
        import_files(root, [root.parent])


def test_copy_resumes_and_verifies(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.write_bytes(b"abcdefgh" * 400000)
    stopped = [False]

    def progress(count):
        if count:
            stopped[0] = True

    with pytest.raises(InterruptedError):
        verified_copy(src, dst, lambda: stopped[0], progress)
    assert not dst.exists()
    assert dst.with_name("dst.photo_catalog.part").exists()
    verified_copy(src, dst)
    assert file_hash(src) == file_hash(dst)


def test_copy_restarts_wrong_partial(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.write_bytes(b"correct")
    (tmp_path / "dst.photo_catalog.part").write_bytes(b"wrong")
    verified_copy(src, dst)
    assert dst.read_bytes() == b"correct"


def test_copy_never_overwrites(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.write_bytes(b"new")
    dst.write_bytes(b"old")
    with pytest.raises(FileExistsError):
        verified_copy(src, dst)
    assert dst.read_bytes() == b"old"


def test_copy_disk_failure_does_not_publish_destination(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.write_bytes(b"data")
    with patch("core.files.os.fsync", side_effect=OSError("disk full")):
        with pytest.raises(OSError):
            verified_copy(src, dst)
    assert not dst.exists()
    assert src.read_bytes() == b"data"


def test_organize_idempotent_and_move_updates_database(catalog):
    root, db, conn = catalog
    photo(root / "photo.jpg")
    sync_catalog(root, db)
    assert len(organize_photos(root, conn)) == 1
    assert organize_photos(root, conn) == []
    # The existing identical destination is deliberately left untouched.
    other = photo(root / "other.jpg", "blue")
    sync_catalog(root, db)
    moved = organize_photos(root, conn, mode="move")
    assert len(moved) == 1
    assert get_photo_by_path(conn, other) is None
    assert get_photo_by_path(conn, moved[0][1])
    assert not other.exists()


@pytest.mark.parametrize(
    "scheme,relative",
    [
        ("month", "2024/05/photo.jpg"),
        ("day", "2024/05/01/photo.jpg"),
        ("{year}/custom", "2024/custom/photo.jpg"),
    ],
)
def test_organization_schemes(catalog, scheme, relative):
    root, db, conn = catalog
    photo(root / "photo.jpg")
    sync_catalog(root, db)
    plan = plan_organization(root, conn, scheme)
    assert Path(plan[0][1]) == root / relative


def test_custom_scheme_cannot_escape(catalog):
    root, db, conn = catalog
    photo(root / "photo.jpg")
    sync_catalog(root, db)
    with pytest.raises(ValueError):
        plan_organization(root, conn, "../../outside")


def test_partial_move_failure_keeps_completed_paths(catalog):
    root, db, conn = catalog
    photo(root / "a.jpg")
    photo(root / "b.jpg", "blue")
    sync_catalog(root, db)
    from core.organizer import verified_copy as copy

    calls = [0]

    def fail_second(*args, **kwargs):
        calls[0] += 1
        if calls[0] == 2:
            raise OSError("disk full")
        return copy(*args, **kwargs)

    plan = plan_organization(root, conn)
    with patch("core.organizer.verified_copy", side_effect=fail_second):
        with pytest.raises(OSError):
            organize_photos(root, conn, mode="move", plan=plan)
    assert get_photo_by_path(conn, plan[0][1])
    assert get_photo_by_path(conn, plan[1][0])
    assert Path(plan[1][0]).exists()


def test_search_and_labels(catalog):
    root, db, conn = catalog
    first = photo(root / "family.jpg")
    photo(root / "other.jpg", "blue")
    sync_catalog(root, db)
    set_labels(conn, first, 5, True, "holiday, family")
    assert (
        len(
            search_photos(
                conn,
                text="holiday",
                favorite=True,
                min_rating=4,
                camera="Test",
                extension=".jpg",
                date_from="2024-05-01",
                date_to="2024-05-01",
            )
        )
        == 1
    )
    assert search_photos(conn, gps=True) == []
    with pytest.raises(ValueError):
        set_labels(conn, first, 6, False, "")


@pytest.mark.parametrize("include", [False, True])
def test_backup_verified_and_snapshot(catalog, tmp_path, include):
    root, db, conn = catalog
    photo(root / "photo.jpg")
    sync_catalog(root, db)
    target = tmp_path / "backup.zip"
    backup_catalog(root, db, target, {"language": "pl"}, include)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        assert "catalog.db" in manifest
        assert ("photos/photo.jpg" in archive.namelist()) is include
        snapshot = tmp_path / "snapshot.db"
        snapshot.write_bytes(archive.read("catalog.db"))
    restored = sqlite3.connect(snapshot)
    assert restored.execute("SELECT count(*) FROM photos").fetchone()[0] == 1
    restored.close()


def test_backup_rejects_catalog_destination(catalog):
    root, db, conn = catalog
    with pytest.raises(ValueError):
        backup_catalog(root, db, root / "backup.zip", {})


def test_backup_cancel_never_publishes(catalog, tmp_path):
    root, db, conn = catalog
    photo(root / "photo.jpg")
    sync_catalog(root, db)
    target = tmp_path / "backup.zip"
    with pytest.raises(InterruptedError):
        backup_catalog(root, db, target, {}, True, lambda: True)
    assert not target.exists()


def test_migrate_old_database_preserves_rotation_and_rows(tmp_path):
    db = tmp_path / "old.db"
    conn = init_db(db)
    conn.execute("PRAGMA user_version=1")
    conn.commit()
    conn.close()
    conn = init_db(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert "sha256" in {row[1] for row in conn.execute("PRAGMA table_info(photos)")}
    conn.close()


class FakeStream:
    def __init__(self, data):
        self.stream = io.BytesIO(data)

    def Read(self, size):
        return self.stream.read(size)


def test_device_stream_resume_and_verify(tmp_path):
    from core.portable import receive_stream

    target = tmp_path / "phone.jpg"
    payload = b"photo" * 500000
    part = target.with_name(target.name + ".photo_catalog.part")
    part.write_bytes(payload[:100])
    receive_stream(lambda: FakeStream(payload), target, len(payload))
    assert target.read_bytes() == payload
    assert not part.exists()


def test_device_stream_detects_disconnect(tmp_path):
    from core.portable import receive_stream

    target = tmp_path / "phone.jpg"
    with pytest.raises(OSError):
        receive_stream(lambda: FakeStream(b"short"), target, 100)
    assert not target.exists()


def test_finish_import_does_not_move_existing_library(catalog, tmp_path):
    from core.tasks import finish_import

    root, db, conn = catalog
    existing = photo(root / "existing.jpg")
    incoming = photo(tmp_path / "incoming.jpg", "blue")
    import_files(root, [incoming])
    finish_import(root, db, "month")
    assert existing.exists()
    assert (root / "2024" / "05" / "incoming.jpg").exists()
    assert get_photo_by_path(conn, root / "2024" / "05" / "incoming.jpg")


def test_trash_database_failure_rolls_back_file(catalog):
    root, db, conn = catalog
    path = photo(root / "photo.jpg")
    sync_catalog(root, db)
    with patch("core.trash.delete_photo", side_effect=sqlite3.OperationalError("locked")):
        with pytest.raises(sqlite3.OperationalError):
            move_to_trash(root, conn, path)
    assert path.exists()
    assert get_photo_by_path(conn, path)


def test_partial_copy_rejects_symlink_path(tmp_path):
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source.write_bytes(b"keep")
    with patch.object(Path, "is_symlink", lambda path: path.name.endswith(".photo_catalog.part")):
        with pytest.raises(ValueError):
            verified_copy(source, destination)
    assert source.read_bytes() == b"keep"
    assert not destination.exists()


def test_actual_legacy_schema_is_backed_up(tmp_path):
    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE photos (id INTEGER PRIMARY KEY, path TEXT UNIQUE, filename TEXT, date_taken TEXT,week INTEGER,year INTEGER,lat REAL,lon REAL,thumbnail_blob BLOB,rotation INTEGER DEFAULT 0)"
    )
    conn.execute("INSERT INTO photos (path,filename,rotation) VALUES (?,?,?)", ("photo.jpg", "photo.jpg", 90))
    conn.commit()
    conn.close()
    upgraded = init_db(db)
    assert upgraded.execute("SELECT rotation FROM photos").fetchone()[0] == 90
    upgraded.close()
    backup = sqlite3.connect(str(db) + ".before-v2.bak")
    assert backup.execute("SELECT rotation FROM photos").fetchone()[0] == 90
    assert "sha256" not in {row[1] for row in backup.execute("PRAGMA table_info(photos)")}
    backup.close()


def test_missing_raw_dependency_is_explicit(tmp_path):
    from core.scanner import read_exif

    path = tmp_path / "photo.nef"
    path.write_bytes(b"raw")
    with patch("core.scanner.HAS_EXIFREAD", False):
        with pytest.raises(RuntimeError, match="exifread"):
            read_exif(path)
