import glob
import logging
import os
from pathlib import Path

from core.scanner import SUPPORTED_EXTENSIONS, iter_photo_files
from core.tasks import import_files
from gui.i18n import tr
from gui.icons import icon
from gui.qt import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    Qt,
    QVBoxLayout,
    QWidget,
)
from gui.widgets import ElidedLabel
from gui.workers import TaskWorker


def find_removable_devices():
    devices = []
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetLogicalDrives.restype = wintypes.DWORD
        kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
        kernel.GetDriveTypeW.restype = wintypes.UINT
        mask = kernel.GetLogicalDrives()
        for index in range(26):
            drive = f"{chr(65 + index)}:/ "
            drive = drive.strip()
            if mask & (1 << index) and kernel.GetDriveTypeW(drive) == 2:
                devices.append({"name": drive, "path": drive, "type": "USB / SD"})
        from core.portable import find_portable_devices

        try:
            devices.extend(find_portable_devices())
        except Exception as error:
            logging.getLogger(__name__).warning("Portable device discovery: %s", error)
    else:
        for base in ("/media", "/run/media"):
            if not Path(base).exists():
                continue
            for path in Path(base).glob("*"):
                if path.is_mount():
                    devices.append({"name": path.name, "path": str(path), "type": "USB / SD"})
                elif path.is_dir():
                    for sub in path.glob("*"):
                        if sub.is_mount():
                            devices.append({"name": sub.name, "path": str(sub), "type": "USB / SD"})
        for pattern in ("/run/user/*/gvfs/mtp:*", "/run/user/*/gvfs/gphoto2:*"):
            for path in glob.glob(pattern):
                devices.append({"name": Path(path).name, "path": path, "type": "MTP / PTP"})
    return list({d["path"]: d for d in devices}.values())


def count_photos(path):
    return sum(1 for _ in iter_photo_files(path))


class ImportDialog(QDialog):
    from gui.qt import pyqtSignal

    import_completed = pyqtSignal(str)

    def __init__(self, catalog_root, db_conn=None, parent=None):
        super().__init__(parent)
        self.root = str(catalog_root)
        self.worker = None
        self.sources = []
        self.setWindowTitle(tr("Import zdjęć", "Import photos"))
        self.resize(700, 600)
        self.setMinimumSize(620, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(16)
        title = QLabel(tr("Dodaj zdjęcia do biblioteki", "Add photos to your library"))
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        description = QLabel(
            tr(
                "Wybierz urządzenie, folder lub pojedyncze pliki. Identyczne zdjęcia pominiemy automatycznie.",
                "Choose a device, a folder or individual files. Identical photos are automatically skipped.",
            )
        )
        description.setWordWrap(True)
        description.setObjectName("Muted")
        layout.addWidget(description)
        card = QFrame()
        card.setObjectName("DialogCard")
        source = QVBoxLayout(card)
        source.setContentsMargins(16, 16, 16, 16)
        source.setSpacing(12)
        heading = QHBoxLayout()
        label = QLabel(tr("Urządzenia", "Devices"))
        label.setObjectName("FieldLabel")
        heading.addWidget(label)
        heading.addStretch()
        self.refresh = QPushButton(tr("Odśwież", "Refresh"))
        self.refresh.setIcon(icon("refresh"))
        self.refresh.clicked.connect(self.refresh_devices)
        heading.addWidget(self.refresh)
        source.addLayout(heading)
        self.devices = QListWidget()
        self.devices.setAccessibleName(tr("Dostępne urządzenia", "Available devices"))
        self.devices.setMinimumHeight(95)
        self.devices.setMaximumHeight(150)
        self.devices.currentItemChanged.connect(self.select_device)
        source.addWidget(self.devices)
        self.no_devices = QLabel(
            tr(
                "Nie wykryto urządzeń. Możesz wskazać folder lub pliki poniżej.",
                "No devices detected. You can choose a folder or files below.",
            )
        )
        self.no_devices.setObjectName("Hint")
        self.no_devices.setWordWrap(True)
        source.addWidget(self.no_devices)
        choices = QHBoxLayout()
        choices.setSpacing(8)
        self.folder = QPushButton(tr("Wybierz folder", "Choose folder"))
        self.folder.setIcon(icon("folder"))
        self.folder.clicked.connect(self.choose_folder)
        choices.addWidget(self.folder)
        self.files = QPushButton(tr("Wybierz pliki", "Choose files"))
        self.files.setIcon(icon("library"))
        self.files.clicked.connect(self.choose_files)
        choices.addWidget(self.files)
        source.addLayout(choices)
        selection = QLabel(tr("Wybrane źródło", "Selected source"))
        selection.setObjectName("FieldLabel")
        source.addWidget(selection)
        self.label = ElidedLabel(tr("Nie wybrano źródła", "No source selected"))
        source.addWidget(self.label)
        layout.addWidget(card)
        label = QLabel(tr("Biblioteka docelowa", "Destination library"))
        label.setObjectName("FieldLabel")
        layout.addWidget(label)
        destination = ElidedLabel(self.root)
        destination.setObjectName("Muted")
        layout.addWidget(destination)
        self.progress_card = QWidget()
        progress_layout = QVBoxLayout(self.progress_card)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setSpacing(6)
        self.progress = QProgressBar()
        self.progress.setAccessibleName(tr("Postęp importu", "Import progress"))
        progress_layout.addWidget(self.progress)
        self.statistics = QLabel()
        self.statistics.setObjectName("Muted")
        progress_layout.addWidget(self.statistics)
        self.progress_card.hide()
        layout.addWidget(self.progress_card)
        note = QLabel(
            tr(
                "Oryginały pozostają na swoim miejscu. Przerwany import możesz wznowić.",
                "Original files stay in place. An interrupted import can be resumed.",
            )
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.cancel = QPushButton(tr("Zatrzymaj import", "Stop import"))
        self.cancel.setObjectName("Danger")
        self.cancel.clicked.connect(self.cancel_task)
        buttons.addWidget(self.cancel)
        buttons.addStretch()
        self.close_button = QPushButton(tr("Zamknij", "Close"))
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)
        self.start = QPushButton(tr("Importuj zdjęcia", "Import photos"))
        self.start.setObjectName("Primary")
        self.start.clicked.connect(self.start_import)
        buttons.addWidget(self.start)
        layout.addLayout(buttons)
        self.refresh_devices()
        self.refresh_controls()

    def refresh_devices(self):
        self.devices.blockSignals(True)
        self.devices.clear()
        for device in find_removable_devices():
            item = QListWidgetItem(device["name"] + " [" + device["type"] + "]")
            item.setIcon(icon("import"))
            item.setData(Qt.UserRole, device["path"])
            self.devices.addItem(item)
        self.devices.blockSignals(False)
        self.devices.setVisible(self.devices.count() > 0)
        self.no_devices.setVisible(self.devices.count() == 0)

    def select_device(self, item, previous=None):
        if item:
            self.sources = [item.data(Qt.UserRole)]
            self.label.setText(self.sources[0])
            self.refresh_controls()

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Folder źródłowy", "Source folder"))
        if folder:
            self.sources = [folder]
            self.label.setText(folder)
            self.refresh_controls()

    def choose_files(self):
        patterns = " ".join("*" + e + " *" + e.upper() for e in sorted(SUPPORTED_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(self, tr("Zdjęcia", "Photos"), "", f"Photos ({patterns})")
        if files:
            self.sources = files
            self.label.setText(tr("Wybrano plików: ", "Selected files: ") + str(len(files)))
            self.refresh_controls()

    def refresh_controls(self):
        busy = bool(self.worker and self.worker.isRunning())
        for widget in (self.folder, self.files, self.devices, self.refresh):
            widget.setEnabled(not busy)
        self.start.setEnabled(not busy and bool(self.sources))
        self.cancel.setEnabled(busy)
        self.cancel.setVisible(busy)
        self.close_button.setEnabled(not busy)

    def start_import(self):
        if self.worker and self.worker.isRunning():
            return
        sources = list(self.sources)
        self.progress_card.show()
        self.progress.setRange(0, 0)
        self.statistics.clear()
        self.label.setText(tr("Przygotowywanie importu…", "Preparing import…"))
        self.worker = TaskWorker(
            lambda w: import_files(
                self.root, sources, w.isInterruptionRequested, w.progress.emit, w.stats.emit
            ),
            self,
        )
        self.worker.progress.connect(
            lambda n, total, name: (
                self.progress.setMaximum(max(total, 1)),
                self.progress.setValue(n),
                self.label.setText(name),
            )
        )
        self.worker.stats.connect(
            lambda done, total, eta: self.statistics.setText(
                f"{done / 1048576:.1f} / {total / 1048576:.1f} MB; "
                + tr("pozostało", "remaining")
                + f" {eta:.0f} s"
            )
        )
        self.worker.result.connect(self.success)
        self.worker.error.connect(
            lambda message: QMessageBox.warning(self, tr("Błąd importu", "Import error"), message)
        )
        self.worker.cancelled.connect(
            lambda: self.label.setText(tr("Anulowano. Ponów, aby wznowić.", "Cancelled. Retry to resume."))
        )
        self.worker.finished.connect(self.refresh_controls)
        self.worker.start()
        self.refresh_controls()

    def success(self, result):
        self.label.setText(
            tr("Skopiowano: ", "Copied: ")
            + str(result["copied"])
            + tr("; pominięto: ", "; skipped: ")
            + str(result["skipped"])
        )
        self.import_completed.emit(self.root)

    def cancel_task(self):
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.cancel_task()
            self.label.setText(tr("Zatrzymywanie. Zamknij po zakończeniu.", "Stopping. Close once finished."))
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.cancel_task()
            event.ignore()
        else:
            super().closeEvent(event)
