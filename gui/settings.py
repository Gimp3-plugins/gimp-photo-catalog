"""Portable, explicit settings storage with legacy read-only migration."""

import os
from pathlib import Path

from gui.qt import QSettings


def settings():
    default = Path(os.environ.get("APPDATA", str(Path.home() / ".config"))) / "PhotoCatalog" / "settings.ini"
    path = Path(os.environ.get("PHOTO_CATALOG_SETTINGS", str(default)))
    path.parent.mkdir(parents=True, exist_ok=True)
    result = QSettings(str(path), QSettings.IniFormat)
    if not path.exists() and "PHOTO_CATALOG_SETTINGS" not in os.environ:
        legacy = QSettings("PhotoCatalog", "PhotoCatalog")
        for key in legacy.allKeys():
            result.setValue(key, legacy.value(key))
    return result
