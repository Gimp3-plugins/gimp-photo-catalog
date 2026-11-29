"""Verify graceful shutdown using an isolated test host and catalog settings."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="catalog-lifetime-") as temporary:
        root = Path(temporary)
        photos = root / "photos"
        photos.mkdir()
        Image.new("RGB", (32, 48), "blue").save(photos / "test.jpg")
        settings = root / "settings.ini"
        settings.write_text(f"[General]\ncatalog_root={photos.as_posix()}\n", encoding="utf-8")
        log = root / "startup.log"
        env = os.environ.copy()
        env.pop("PHOTO_CATALOG_SMOKE", None)
        env["PHOTO_CATALOG_SETTINGS"] = str(settings)
        env["PHOTO_CATALOG_DIAGNOSTICS"] = str(log)
        env["QT_QPA_PLATFORM"] = "offscreen"
        host = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        env["PHOTO_CATALOG_GIMP_PID"] = str(host.pid)
        command = ([sys.executable, str(ROOT / "main.py")] if "--source" in sys.argv
                   else [str(ROOT / "dist/KatalogZdjec/KatalogZdjec.exe")])
        catalog = subprocess.Popen(command, env=env)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                content = log.read_text() if log.exists() else ""
                if "event-loop-start" in content:
                    break
                if catalog.poll() is not None:
                    raise AssertionError(f"Catalog exited early: {content}")
                time.sleep(0.1)
            else:
                raise AssertionError("Catalog failed to start")
            assert catalog.poll() is None
            host.terminate()
            host.wait(timeout=5)
            assert catalog.wait(timeout=10) == 0
            assert "exit=0" in log.read_text()
            print("PASS: catalog remains open while host runs, closes normally after host exits")
        finally:
            for process in (catalog, host):
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)


if __name__ == "__main__":
    main()
