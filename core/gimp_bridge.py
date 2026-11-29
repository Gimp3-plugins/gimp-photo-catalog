"""Open originals in GIMP 3 using its documented single-instance file CLI."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def find_gimp():
    configured = os.environ.get("PHOTO_CATALOG_GIMP")
    if configured:
        path = Path(configured)
        if path.is_file():
            return str(path)
        raise FileNotFoundError(f"GIMP: {configured}")
    candidates = []
    for variable in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"):
        root = os.environ.get(variable)
        if root:
            base = Path(root) / "Programs" if variable == "LOCALAPPDATA" else Path(root)
            for name in ("gimp-3.exe", "gimp-3.2.exe", "gimp-3.0.exe"):
                candidates.append(base / "GIMP 3" / "bin" / name)
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    for name in ("gimp-3", "gimp-3.2", "gimp-3.0", "gimp"):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError("Nie znaleziono GIMP 3. Ustaw PHOTO_CATALOG_GIMP na plik programu.")


def prepare_for_gimp(path):
    """Develop RAW at full resolution; leave the camera original untouched."""
    from core.scanner import RAW_EXTENSIONS

    original = Path(path).resolve(strict=True)
    if not original.is_file():
        raise ValueError("Wybierz plik zdjęcia.")
    if original.suffix.lower() not in RAW_EXTENSIONS:
        return original
    try:
        import rawpy
        import tifffile
        from PIL import ImageCms
    except ImportError as error:
        raise ValueError("Brak modułu wywoływania RAW. Zainstaluj aktualny pełny pakiet wtyczki.") from error
    stat = original.stat()
    identity = f"{original}|{stat.st_size}|{stat.st_mtime_ns}|rawpy-0.28-srgb16-v1"
    key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "PhotoCatalog" / "gimp-raw"
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{original.stem}-{key}.tif"
    if target.is_file():
        return target
    descriptor, partial = tempfile.mkstemp(prefix="render-", suffix=".tmp", dir=root)
    os.close(descriptor)
    try:
        with rawpy.imread(str(original)) as raw:
            rgb = raw.postprocess(use_camera_wb=True, output_bps=16, no_auto_bright=True)
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        tifffile.imwrite(
            partial, rgb, photometric="rgb", metadata=None,
            description=f"Developed from {original.name}; original RAW unchanged",
            extratags=[(34675, "B", len(profile), profile, False)],
        )
        os.replace(partial, target)
    except Exception as error:
        raise ValueError(f"Nie udało się wywołać RAW {original.name}: {error}") from error
    finally:
        Path(partial).unlink(missing_ok=True)
    return target


def open_in_gimp(path):
    from core.host_process import ensure_host_running

    ensure_host_running()
    executable = find_gimp()
    original = prepare_for_gimp(path)
    ensure_host_running()
    environment = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        environment.pop(key, None)
    # PyInstaller alters the Windows DLL search path; restore it for GIMP.
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        buffer = ctypes.create_unicode_buffer(32768)
        kernel.GetDllDirectoryW(len(buffer), buffer)
        kernel.SetDllDirectoryW(None)
        try:
            return subprocess.Popen([executable, "--", str(original)], env=environment)
        finally:
            kernel.SetDllDirectoryW(buffer.value or None)
    return subprocess.Popen([executable, "--", str(original)], env=environment)
