import logging
import os
import sys

# A manually misplaced standalone EXE must never block GIMP's plug-in scanner.
if any(argument in ("-gimp", "--gimp", "--gimp-query", "--gimp-init") for argument in sys.argv[1:]):
    sys.exit(0)

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vendor"))


def _startup_trace(stage):
    destination = os.environ.get("PHOTO_CATALOG_DIAGNOSTICS")
    if destination:
        try:
            with open(destination, "a", encoding="utf-8") as stream:
                stream.write(stage + "\n")
        except OSError:
            pass


_startup_trace("python-started")

os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.wayland=false")
logging.getLogger("exifread").setLevel(logging.CRITICAL)

from gui.main_window import MainWindow  # noqa: E402
from gui.qt import (  # noqa: E402
    QApplication,  # noqa: E402
    Qt,  # noqa: E402
)


def main():
    _startup_trace("gui-imports-complete")
    smoke = "--smoke-test" in sys.argv or os.environ.get("PHOTO_CATALOG_SMOKE") == "1"
    temporary = None
    if smoke:
        import tempfile
        from pathlib import Path

        from PIL import Image

        temporary = tempfile.TemporaryDirectory(prefix="photo-catalog-smoke-")
        root = Path(temporary.name)
        catalog = root / "photos"
        catalog.mkdir()
        Image.new("RGB", (40, 60), "blue").save(catalog / "sample.jpg")
        os.environ["PHOTO_CATALOG_SETTINGS"] = str(root / "settings.ini")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from gui.settings import settings

        config = settings()
        config.setValue("catalog_root", str(catalog))
        config.sync()
        from datetime import datetime

        from core.scanner import read_exif

        exif = Image.Exif()
        exif[36867] = "2024:01:02 03:04:05"
        raw = root / "raw-metadata.dng"
        Image.new("RGB", (24, 32), "green").save(raw, format="TIFF", exif=exif)
        if read_exif(raw)["date_taken"] != datetime(2024, 1, 2, 3, 4, 5):
            raise RuntimeError("RAW EXIF verification failed")
        _startup_trace("raw-metadata-verified")
        import rawpy
        import tifffile

        _startup_trace(f"raw-decoder={rawpy.__version__};tiff={tifffile.__version__}")
        raw_sample = os.environ.get("PHOTO_CATALOG_SMOKE_RAW")
        if raw_sample:
            from core.gimp_bridge import prepare_for_gimp

            developed = prepare_for_gimp(raw_sample)
            with tifffile.TiffFile(developed) as image:
                assert image.pages[0].dtype.name == "uint16"
                _startup_trace(f"raw-developed={image.pages[0].shape}")

    if QApplication.__module__.startswith("PyQt5"):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    _startup_trace("creating-application")
    app = QApplication([argument for argument in sys.argv if argument != "--smoke-test"])
    _startup_trace("application-created")
    app.setApplicationName("Katalog zdjęć")
    app.setOrganizationName("PhotoCatalog")
    window = MainWindow()
    _startup_trace("window-created")
    if not smoke:
        from gui.gimp_lifetime import watch_gimp

        window._gimp_lifetime = watch_gimp(app, window)
    if smoke:
        import time

        from gui.qt import QTimer

        started = time.monotonic()
        timer = QTimer(app)
        timer.setInterval(50)

        def check():
            expired = time.monotonic() - started > 25
            if expired and window._busy():
                window._cancel()
            if not window._busy() and (window._db_conn or expired):
                count = window._thumb_grid.photo_model.rowCount() if window._db_conn else 0
                _startup_trace(f"smoke-photos={count};expired={expired}")
                rendered = window.grab()
                if rendered.isNull():
                    count = -1
                screenshot = os.environ.get("PHOTO_CATALOG_SMOKE_SCREENSHOT")
                if screenshot:
                    rendered.save(screenshot)
                _startup_trace("gallery-rendered")
                timer.stop()
                if count == 1:
                    from core.database import get_photo_by_path
                    from gui.image_viewer import ImageViewer

                    paths = window._thumb_grid.get_all_paths()
                    viewer = ImageViewer(
                        get_photo_by_path(window._db_conn, paths[0]), paths, window._db_conn, window
                    )
                    viewer.show()
                    for _ in range(6):
                        app.processEvents()
                    picture = viewer._image_label.pixmap().size()
                    area = viewer._scroll.viewport().size()
                    fitted = (
                        picture.width() <= area.width()
                        and picture.height() <= area.height()
                        and min(area.width() - picture.width(), area.height() - picture.height()) <= 2
                        and not viewer._sidebar.isVisible()
                    )
                    _startup_trace(f"large-preview-fit={fitted}")
                    if not fitted:
                        count = -1
                    viewer.close()

                window.close()
                app.exit(0 if count == 1 and not expired else 2)

        timer.timeout.connect(check)
        timer.start()
    else:
        window.show()
    _startup_trace("event-loop-start")
    result = app.exec()
    _startup_trace(f"exit={result}")
    if temporary:
        temporary.cleanup()
    return result


if __name__ == "__main__":
    sys.exit(main())
