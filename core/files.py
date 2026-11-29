"""Verified file operations; never overwrite an existing destination."""

import hashlib
import os
import shutil
from pathlib import Path


def file_hash(path, cancelled=lambda: False):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            if cancelled():
                raise InterruptedError("Anulowano")
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def managed_path(root, path):
    root, path = Path(root).resolve(), Path(path)
    if path.is_symlink():
        raise ValueError("Dowiązanie symboliczne")
    resolved = path.resolve()
    if resolved == root or root not in resolved.parents:
        raise ValueError("Plik poza katalogiem zdjęć")
    return resolved


def unique_path(path):
    path = Path(path)
    candidate = path
    number = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{number}{path.suffix}")
        number += 1
    return candidate


def verified_copy(src, dst, cancelled=lambda: False, progress=lambda n: None):
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        raise FileExistsError(str(dst))
    part = dst.with_name(dst.name + ".photo_catalog.part")
    if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
        raise ValueError("Niebezpieczny plik częściowy")
    # A partial file is resumed only if its prefix matches the current source.
    offset = part.stat().st_size if part.exists() else 0
    if offset > src.stat().st_size:
        offset = 0
    if offset:
        with open(src, "rb") as a, open(part, "rb") as b:
            remaining = offset
            while remaining:
                size = min(1024 * 1024, remaining)
                if cancelled():
                    raise InterruptedError("Anulowano")
                if a.read(size) != b.read(size):
                    offset = 0
                    break
                remaining -= size
    if shutil.disk_usage(dst.parent).free < src.stat().st_size - offset:
        raise OSError("Brak miejsca na dysku")
    with open(src, "rb") as source, open(part, "ab" if offset else "wb") as target:
        source.seek(offset)
        progress(offset)
        while True:
            if cancelled():
                raise InterruptedError("Anulowano")
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
            progress(len(chunk))
        target.flush()
        os.fsync(target.fileno())
    if file_hash(src, cancelled) != file_hash(part, cancelled):
        raise IOError("Niezgodna suma kontrolna")
    shutil.copystat(src, part)
    # Link creation is exclusive; a concurrent destination is never replaced.
    try:
        os.link(part, dst)
    except OSError:
        if dst.exists():
            raise FileExistsError(str(dst))
        # Windows rename also refuses overwrites. On POSIX link support is required.
        if os.name != "nt":
            raise
        part.rename(dst)
    else:
        part.unlink()
    return dst
