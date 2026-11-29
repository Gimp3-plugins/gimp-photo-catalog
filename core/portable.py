"""Windows virtual MTP/PTP folders via Shell IStream (no asynchronous CopyHere)."""

import hashlib
import os
from pathlib import Path

from core.files import file_hash, managed_path
from core.scanner import SUPPORTED_EXTENSIONS

PREFIX = "wpd:"


def find_portable_devices():
    if os.name != "nt":
        return []
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        application = win32com.client.Dispatch("Shell.Application")
        folder = application.NameSpace(17)
        return [
            {"name": item.Name, "path": PREFIX + item.Path, "type": "MTP / PTP"}
            for item in folder.Items()
            if item.IsFolder and not item.IsFileSystem
        ]
    finally:
        pythoncom.CoUninitialize()


def receive_stream(open_stream, target, expected_size, cancelled=lambda: False, progress=lambda n: None):
    """Resume only after checking the saved prefix against the current device stream."""
    target = Path(target)
    part = target.with_name(target.name + ".photo_catalog.part")
    target.parent.mkdir(parents=True, exist_ok=True)
    stream = open_stream()
    offset = part.stat().st_size if part.exists() else 0
    if expected_size is not None and offset > expected_size:
        offset = 0
    if offset:
        with part.open("rb") as saved:
            remaining = offset
            while remaining:
                if cancelled():
                    raise InterruptedError("Anulowano")
                count = min(1024 * 1024, remaining)
                block = stream.Read(count)
                if not block or block != saved.read(len(block)):
                    offset = 0
                    stream = open_stream()
                    break
                remaining -= len(block)
    written = offset
    progress(offset)
    with part.open("ab" if offset else "wb") as output:
        while True:
            if cancelled():
                raise InterruptedError("Anulowano")
            block = stream.Read(1024 * 1024)
            if not block:
                break
            output.write(block)
            written += len(block)
            progress(len(block))
        output.flush()
        os.fsync(output.fileno())
    if expected_size is not None and written != expected_size:
        raise OSError("Niepełny plik z urządzenia")
    # Reopen the device stream and compare its digest, never trust file size alone.
    check = open_stream()
    digest = hashlib.sha256()
    while True:
        if cancelled():
            raise InterruptedError("Anulowano")
        block = check.Read(1024 * 1024)
        if not block:
            break
        digest.update(block)
    if digest.hexdigest() != file_hash(part, cancelled):
        raise OSError("Niezgodna suma pliku z urządzenia")
    if target.exists():
        if file_hash(target, cancelled) != digest.hexdigest():
            raise FileExistsError(str(target))
        part.unlink()
    elif os.name == "nt":
        part.rename(target)
    else:
        os.link(part, target)
        part.unlink()
    return target


def import_portable(
    root, source, cancelled=lambda: False, progress=lambda *args: None, stats=lambda *args: None
):
    import pythoncom
    import win32com.client
    from win32com.shell import shell

    from core.tasks import import_files

    pythoncom.CoInitialize()
    try:
        application = win32com.client.Dispatch("Shell.Application")
        folder = application.NameSpace(source[len(PREFIX) :])
        if folder is None:
            raise OSError("Odblokuj urządzenie i włącz transfer zdjęć / plików")
        items = []
        stack = [folder]
        visited = set()
        while stack:
            if cancelled():
                raise InterruptedError("Anulowano")
            current = stack.pop()
            for item in current.Items():
                if cancelled():
                    raise InterruptedError("Anulowano")
                if item.Path in visited:
                    continue
                visited.add(item.Path)
                if item.IsFolder:
                    stack.append(item.GetFolder)
                elif Path(item.Name).suffix.lower() in SUPPORTED_EXTENSIONS:
                    size = item.ExtendedProperty("System.Size")
                    items.append((item.Path, item.Name, int(size) if size is not None else None))
        staged = []
        for index, (parsing_name, name, size) in enumerate(items):
            token = hashlib.sha256(parsing_name.encode("utf-8")).hexdigest()
            path = managed_path(root, Path(root) / ".photo_catalog_staging" / token / Path(name).name)

            def open_stream(parsing_name=parsing_name):
                item = shell.SHCreateItemFromParsingName(parsing_name, None, shell.IID_IShellItem)
                return item.BindToHandler(None, shell.BHID_Stream, pythoncom.IID_IStream)

            receive_stream(open_stream, path, size, cancelled)
            staged.append(path)
            progress(index + 1, len(items), name)
        result = import_files(root, staged, cancelled, progress, stats)
        for path in staged:
            path.unlink()
        return result
    finally:
        pythoncom.CoUninitialize()
