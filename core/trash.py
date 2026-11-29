"""Recoverable catalog trash with a durable journal."""

import base64
import json
import os
import uuid
from pathlib import Path

from core.database import delete_photo, upsert_photo
from core.files import managed_path


def move_to_trash(root, conn, path):
    src = managed_path(root, path)
    photo = conn.execute("SELECT * FROM photos WHERE path=?", (str(src),)).fetchone()
    if photo is None:
        raise ValueError("Brak zdjęcia w bazie")
    folder = Path(root) / ".photo_catalog_trash"
    folder.mkdir(exist_ok=True)
    token = uuid.uuid4().hex
    dst = managed_path(root, folder / (token + src.suffix))
    data = dict(photo)
    blob = data.get("thumbnail_blob")
    data["thumbnail_blob"] = base64.b64encode(blob).decode() if blob else None
    entry = {"original": str(src), "stored": str(dst), "photo": data}
    journal = folder / (token + ".json")
    with journal.open("x", encoding="utf-8") as stream:
        json.dump(entry, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        src.rename(dst)
    except Exception:
        journal.unlink()
        raise
    try:
        delete_photo(conn, src)
    except Exception:
        conn.rollback()
        dst.rename(src)
        journal.unlink()
        raise
    return journal


def restore_last(root, conn):
    folder = Path(root) / ".photo_catalog_trash"
    entries = sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    for journal in entries:
        data = json.loads(journal.read_text("utf-8"))
        stored = managed_path(root, data["stored"])
        original = managed_path(root, data["original"])
        if not stored.exists():
            continue
        if original.exists():
            raise FileExistsError(str(original))
        original.parent.mkdir(parents=True, exist_ok=True)
        stored.rename(original)
        photo = data["photo"]
        photo["path"] = str(original)
        photo["filename"] = original.name
        blob = photo.get("thumbnail_blob")
        photo["thumbnail_blob"] = base64.b64decode(blob) if blob else None
        try:
            upsert_photo(conn, photo)
            conn.execute(
                "UPDATE photos SET rotation=?,rating=?,favorite=?,tags=? WHERE path=?",
                (
                    photo.get("rotation", 0),
                    photo.get("rating", 0),
                    photo.get("favorite", 0),
                    photo.get("tags", ""),
                    str(original),
                ),
            )
            conn.commit()
        except Exception:
            original.rename(stored)
            raise
        journal.unlink()
        return str(original)
    return None
