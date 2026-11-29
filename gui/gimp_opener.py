"""Keep RAW development off the UI thread and prevent repeated open requests."""

from pathlib import Path

from core.gimp_bridge import open_in_gimp
from core.scanner import RAW_EXTENSIONS
from gui.i18n import tr
from gui.qt import QDialog, QLabel, QMessageBox, QProgressBar, QVBoxLayout
from gui.workers import TaskWorker


class RawOpenDialog(QDialog):
    def __init__(self, parent, path):
        # An owned dialog would disappear when its catalog owner is minimized.
        super().__init__(None)
        self.setWindowTitle(tr("Otwórz RAW w GIMP", "Open RAW in GIMP"))
        self.setMinimumWidth(420)
        self.error = None
        layout = QVBoxLayout(self)
        label = QLabel(tr(
            "Wywoływanie RAW do TIFF 16-bit…\nOryginał pozostaje bez zmian.\nMoże to potrwać kilkanaście sekund.",
            "Developing RAW to 16-bit TIFF…\nThe original remains unchanged.\nThis may take several seconds.",
        ))
        label.setWordWrap(True)
        layout.addWidget(label)
        progress = QProgressBar()
        progress.setRange(0, 0)
        layout.addWidget(progress)
        self.worker = TaskWorker(lambda worker: open_in_gimp(path), self)
        self.worker.error.connect(self._failed)
        self.worker.finished.connect(self.accept)

    def _failed(self, message):
        self.error = message

    def reject(self):
        if not self.worker.isRunning():
            super().reject()

    def closeEvent(self, event):
        if self.worker.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)


def open_photo(parent, path):
    catalog = parent
    while catalog is not None and catalog.parentWidget() is not None:
        catalog = catalog.parentWidget()
    previous_state = catalog.windowState() if catalog is not None else None

    def restore_catalog():
        if catalog is not None:
            catalog.setWindowState(previous_state)
            catalog.show()
            catalog.raise_()
            catalog.activateWindow()

    if catalog is not None:
        catalog.showMinimized()
    if Path(path).suffix.lower() in RAW_EXTENSIONS:
        dialog = RawOpenDialog(parent, path)
        dialog.worker.start()
        dialog.exec_()
        dialog.worker.wait()
        if dialog.error:
            restore_catalog()
            QMessageBox.warning(parent, "GIMP", dialog.error)
        return
    try:
        open_in_gimp(path)
    except (OSError, ValueError) as error:
        restore_catalog()
        QMessageBox.warning(parent, "GIMP", str(error))
