import json
import os
import sqlite3
import time
from pathlib import Path

from core.database import init_db, upsert_photo
from core.files import file_hash, managed_path, unique_path, verified_copy
from core.scanner import iter_photo_files, scan_directory


def sync_catalog(root, db_path, cancelled=lambda: False, progress=lambda *args: None):
    conn = init_db(db_path)
    try:
        existing = {r["path"]: dict(r) for r in conn.execute("SELECT * FROM photos")}
        seen = set()
        conn.execute("BEGIN")
        for photo in scan_directory(root, progress, cancelled, existing):
            seen.add(photo["path"])
            if photo is not existing.get(photo["path"]):
                upsert_photo(conn, photo, commit=False)
        if cancelled():
            raise InterruptedError("Anulowano")
        # Only a fully successful walk may prune stale records.
        conn.executemany("DELETE FROM photos WHERE path=?", [(p,) for p in existing if p not in seen])
        conn.commit()
        return len(seen)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def import_files(
    root, sources, cancelled=lambda: False, progress=lambda *args: None, stats=lambda *args: None
):
    if len(sources) == 1 and str(sources[0]).startswith("wpd:"):
        from core.portable import import_portable

        return import_portable(root, sources[0], cancelled, progress, stats)
    root = Path(root).resolve()
    destination = managed_path(root, root / "Import")
    destination.mkdir(exist_ok=True)
    files = []
    for source in sources:
        path = Path(source)
        if path.is_dir():
            if path.resolve() == root or root in path.resolve().parents or path.resolve() in root.parents:
                raise ValueError("Źródło i katalog docelowy nie mogą się zawierać")
            files.extend(iter_photo_files(path, cancelled))
        else:
            files.append(path)
    hashes = set()
    for path in iter_photo_files(root, cancelled):
        hashes.add((path.stat().st_size, file_hash(path, cancelled)))
    total = sum(p.stat().st_size for p in files)
    done = 0
    copied = 0
    skipped = 0
    started = time.monotonic()
    for index, src in enumerate(files):
        if cancelled():
            raise InterruptedError("Anulowano")
        key = (src.stat().st_size, file_hash(src, cancelled))
        if key in hashes:
            skipped += 1
            done += key[0]
        else:
            dst = unique_path(destination / src.name)

            def advance(count):
                nonlocal done
                done += count
                elapsed = max(time.monotonic() - started, 0.001)
                eta = (total - done) / (done / elapsed) if done else 0
                stats(done, total, eta)

            verified_copy(src, dst, cancelled, advance)
            hashes.add((dst.stat().st_size, file_hash(dst, cancelled)))
            copied += 1
        progress(index + 1, len(files), src.name)
    return {"copied": copied, "skipped": skipped}


def backup_catalog(
    root,
    db_path,
    target,
    settings,
    include_photos=False,
    cancelled=lambda: False,
    progress=lambda *args: None,
):
    import tempfile
    import zipfile

    root = Path(root).resolve()
    target = Path(target).resolve()
    if target == root or root in target.parents:
        raise ValueError("Zapisz kopię poza katalogiem zdjęć")
    if target.exists():
        raise FileExistsError(str(target))
    source = sqlite3.connect(db_path)
    try:
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / "catalog.db"
            snapshot = sqlite3.connect(db)
            try:
                source.backup(snapshot)
            finally:
                snapshot.close()
            files = list(iter_photo_files(root, cancelled)) if include_photos else []
            manifest = {}
            part = target.with_name(target.name + ".part")
            if part.exists():
                raise FileExistsError(str(part))
            try:
                with zipfile.ZipFile(part, "x", zipfile.ZIP_DEFLATED) as archive:
                    archive.write(db, "catalog.db")
                    archive.writestr("settings.json", json.dumps(settings, ensure_ascii=False))
                    for index, path in enumerate(files):
                        if cancelled():
                            raise InterruptedError("Anulowano")
                        name = "photos/" + path.relative_to(root).as_posix()
                        digest = file_hash(path, cancelled)
                        archive.write(path, name)
                        if digest != file_hash(path, cancelled):
                            raise IOError("Plik zmienił się podczas kopii")
                        manifest[name] = digest
                        progress(index + 1, len(files), path.name)
                    manifest["catalog.db"] = file_hash(db)
                    archive.writestr("manifest.json", json.dumps(manifest))
                with zipfile.ZipFile(part) as archive:
                    if archive.testzip():
                        raise IOError("Uszkodzone archiwum")
                    import hashlib

                    for name, digest in manifest.items():
                        if cancelled():
                            raise InterruptedError("Anulowano")
                        calculated = hashlib.sha256()
                        with archive.open(name) as stream:
                            while True:
                                block = stream.read(1024 * 1024)
                                if not block:
                                    break
                                if cancelled():
                                    raise InterruptedError("Anulowano")
                                calculated.update(block)
                        if calculated.hexdigest() != digest:
                            raise IOError("Niezgodna suma kopii")
                if os.name == "nt":
                    part.rename(target)
                else:
                    os.link(part, target)
                    part.unlink()
            except Exception:
                part.unlink(missing_ok=True)
                raise
    finally:
        source.close()
    return str(target)


def finish_import(root, db_path, scheme="week", cancelled=lambda: False, progress=lambda *args: None):
    from core.organizer import organize_photos, plan_organization

    sync_catalog(root, db_path, cancelled, progress)
    conn = init_db(db_path)
    try:
        incoming = Path(root).resolve() / "Import"
        plan = [
            (src, dst)
            for src, dst in plan_organization(root, conn, scheme, cancelled)
            if Path(src).parent == incoming
        ]
        return organize_photos(root, conn, "move", cancelled=cancelled, callback=progress, plan=plan)
    finally:
        conn.close()
