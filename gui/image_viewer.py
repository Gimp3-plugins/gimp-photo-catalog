import io
from pathlib import Path

from core.gps import open_on_map
from core.scanner import RAW_EXTENSIONS, _extract_embedded_jpeg, read_exif
from gui.i18n import tr
from gui.icons import icon
from gui.qt import (
    QDialog,
    QEvent,
    QFrame,
    QHBoxLayout,
    QImage,
    QLabel,
    QMessageBox,
    QPixmap,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    Qt,
    QTimer,
    QTransform,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    pyqtSignal,
)
from gui.widgets import ElidedLabel


def _load_pixmap(path):
    """Load a pixmap from any supported format including RAW files."""
    ext = Path(path).suffix.lower()
    if ext not in RAW_EXTENSIONS:
        try:
            from PIL import Image, ImageOps

            with Image.open(path) as original:
                image = ImageOps.exif_transpose(original).convert("RGB")
                buf = io.BytesIO()
                image.save(buf, format="JPEG", quality=95)
            pixmap = QPixmap()
            pixmap.loadFromData(buf.getvalue())
            if not pixmap.isNull():
                return pixmap
        except Exception:
            pass
    try:
        jpeg_data = _extract_embedded_jpeg(path, size=(2560, 2560))
        if jpeg_data:
            img = QImage()
            img.loadFromData(jpeg_data)
            if not img.isNull():
                return QPixmap.fromImage(img)
    except Exception:
        pass
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
        qimg = QImage()
        qimg.loadFromData(buf.getvalue())
        if not qimg.isNull():
            return QPixmap.fromImage(qimg)
    except Exception:
        pass
    return None


class ImageViewer(QDialog):
    photo_deleted = pyqtSignal(str)
    rotation_changed = pyqtSignal(str, int)

    def __init__(self, photo, all_paths=None, db_conn=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(photo.get("filename", tr("Przeglądarka zdjęć", "Photo viewer")))
        self.resize(1200, 800)
        self.setMinimumSize(900, 600)
        if parent is not None:
            self.setGeometry(parent.geometry())
            if parent.isMaximized():
                self.setWindowState(self.windowState() | Qt.WindowMaximized)
        self._all_paths = list(all_paths or [photo.get("path", "")])
        self._current_path = photo.get("path", "")
        self._current_idx = self._find_index(self._current_path)
        self._photo = photo
        self._lat = None
        self._lon = None
        self._db_conn = db_conn
        self._rotation = 0
        self._zoom = 1.0
        self._base_pixmap = None
        self._build_ui()
        self._load_photo(photo)

    def _find_index(self, path):
        try:
            return self._all_paths.index(path)
        except ValueError:
            return 0

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(16)
        header = QHBoxLayout()
        back = QPushButton(tr("Wróć do galerii", "Back to gallery"))
        back.setIcon(icon("left"))
        back.setToolTip(tr("Zamknij podgląd · Esc", "Close preview · Esc"))
        back.clicked.connect(self.reject)
        header.addWidget(back)
        self._gimp_button = QPushButton(tr("Otwórz w GIMP", "Open in GIMP"))
        self._gimp_button.setObjectName("Primary")
        self._gimp_button.clicked.connect(self._open_in_gimp)
        header.addWidget(self._gimp_button)
        self._filename = ElidedLabel()
        self._filename.setObjectName("PageTitle")
        header.addWidget(self._filename, 1)
        self._position_label = QLabel()
        self._position_label.setObjectName("Badge")
        header.addWidget(self._position_label)
        self._info_button = QPushButton(tr("Informacje", "Info"))
        self._info_button.setCheckable(True)
        self._info_button.setToolTip(tr("Pokaż lub ukryj metadane zdjęcia", "Show or hide photo metadata"))
        self._info_button.toggled.connect(self._toggle_info)
        header.addWidget(self._info_button)
        self._zoom_label = QLabel(tr("Dopasowanie", "Fit"))
        self._zoom_label.setObjectName("Muted")
        header.addWidget(self._zoom_label)
        fit = QPushButton(tr("Dopasuj", "Fit"))
        fit.setIcon(icon("zoom"))
        fit.clicked.connect(self._fit)
        header.addWidget(fit)
        smaller = QPushButton("−")
        smaller.setAccessibleName(tr("Pomniejsz zdjęcie", "Zoom out"))
        smaller.setToolTip(smaller.accessibleName())
        smaller.clicked.connect(lambda: self._zoom_by(1 / 1.2))
        header.addWidget(smaller)
        larger = QPushButton("+")
        larger.setAccessibleName(tr("Powiększ zdjęcie", "Zoom in"))
        larger.setToolTip(larger.accessibleName())
        larger.clicked.connect(lambda: self._zoom_by(1.2))
        header.addWidget(larger)
        layout.addLayout(header)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        self._image_label = QLabel()
        self._image_label.setAlignment(Qt.AlignCenter)
        self._image_label.setAccessibleName(tr("Podgląd zdjęcia", "Photo preview"))
        self._image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("ImageStage")
        self._scroll.setWidget(self._image_label)
        self._scroll.setAlignment(Qt.AlignCenter)
        self._scroll.setWidgetResizable(False)
        self._scroll.viewport().installEventFilter(self)
        splitter.addWidget(self._scroll)
        sidebar = QFrame()
        self._sidebar = sidebar
        sidebar.setObjectName("DialogCard")
        sidebar.setMinimumWidth(260)
        sidebar.setMaximumWidth(360)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 16, 16, 16)
        side.setSpacing(12)
        title = QLabel(tr("Informacje o zdjęciu", "Photo information"))
        title.setObjectName("AppTitle")
        side.addWidget(title)
        self._exif_tree = QTreeWidget()
        self._exif_tree.setHeaderLabels([tr("Pole", "Field"), tr("Wartość", "Value")])
        self._exif_tree.setColumnWidth(0, 130)
        self._exif_tree.setRootIsDecorated(False)
        self._exif_tree.setWordWrap(True)
        self._exif_tree.setAccessibleName(tr("Dane EXIF zdjęcia", "Photo EXIF metadata"))
        side.addWidget(self._exif_tree, 1)
        self._map_btn = QPushButton(tr("Pokaż na mapie", "Show on map"))
        self._map_btn.setIcon(icon("map"))
        self._map_btn.clicked.connect(self._show_on_map)
        side.addWidget(self._map_btn)
        splitter.addWidget(sidebar)
        sidebar.hide()
        splitter.setSizes([840, 300])
        layout.addWidget(splitter, 1)
        nav = QHBoxLayout()
        nav.setSpacing(8)
        self._prev_btn = QPushButton(tr("Poprzednie", "Previous"))
        self._prev_btn.setIcon(icon("left"))
        self._prev_btn.clicked.connect(self._go_prev)
        self._next_btn = QPushButton(tr("Następne", "Next"))
        self._next_btn.setIcon(icon("right"))
        self._next_btn.clicked.connect(self._go_next)
        self._rotate_left_btn = QPushButton(tr("Obróć w lewo", "Rotate left"))
        self._rotate_left_btn.setIcon(icon("rotate-left"))
        self._rotate_left_btn.clicked.connect(self._rotate_left)
        self._rotate_right_btn = QPushButton(tr("Obróć w prawo", "Rotate right"))
        self._rotate_right_btn.setIcon(icon("rotate-right"))
        self._rotate_right_btn.clicked.connect(self._rotate_right)
        self._delete_btn = QPushButton(tr("Do kosza", "Move to trash"))
        self._delete_btn.setObjectName("Danger")
        self._delete_btn.setIcon(icon("trash"))
        self._delete_btn.clicked.connect(self._delete_current)
        for button in (self._prev_btn, self._next_btn):
            nav.addWidget(button)
        nav.addStretch()
        for button in (self._rotate_left_btn, self._rotate_right_btn):
            nav.addWidget(button)
        nav.addStretch()
        nav.addWidget(self._delete_btn)
        layout.addLayout(nav)
        hint = QLabel(
            tr(
                "Esc: wróć do galerii   ·   Strzałki: poprzednie / następne   ·   Kółko myszy: powiększenie   ·   0: dopasuj",
                "Esc: back to gallery   ·   Arrow keys: previous / next   ·   Mouse wheel: zoom   ·   0: fit",
            )
        )
        hint.setObjectName("Hint")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)
        self._update_nav_buttons()

    def _toggle_info(self, visible):
        self._sidebar.setVisible(visible)
        QTimer.singleShot(0, self._display_photo)

    def _open_in_gimp(self):
        from gui.gimp_opener import open_photo

        open_photo(self, self._current_path)

    def _fit(self):
        self._zoom = 1.0
        self._display_photo()

    def _zoom_by(self, factor):
        self._zoom = max(0.1, min(10.0, self._zoom * factor))
        self._display_photo()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._display_photo)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_base_pixmap") and self._base_pixmap:
            QTimer.singleShot(0, self._display_photo)

    def _load_photo(self, photo):
        path = photo.get("path", "")
        self._current_path = path
        self._filename.setText(photo.get("filename", Path(path).name))
        self._zoom = 1.0
        self._rotation = int(photo.get("rotation") or 0)
        self._base_pixmap = _load_pixmap(path)
        self._display_photo()
        self._load_exif(path, photo)
        self.setWindowTitle(photo.get("filename", tr("Przeglądarka zdjęć", "Photo viewer")))

    def _display_photo(self):
        self._zoom_label.setText(
            tr("Dopasowanie", "Fit") if abs(self._zoom - 1.0) < 0.01 else f"{self._zoom:.1f}×"
        )
        if not self._base_pixmap:
            self._image_label.clear()
            self._image_label.resize(320, 180)
            self._image_label.setText(tr("Nie można załadować zdjęcia", "Cannot load photo"))
            return
        pixmap = self._base_pixmap
        if self._rotation:
            transform = QTransform().rotate(self._rotation)
            pixmap = pixmap.transformed(transform, Qt.SmoothTransformation)
        max_w = max(1, int(self._scroll.viewport().width() * self._zoom))
        max_h = max(1, int(self._scroll.viewport().height() * self._zoom))
        scaled = pixmap.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._image_label.setPixmap(scaled)
        self._image_label.resize(scaled.size())

    def _rotate_left(self):
        self._rotation = (self._rotation - 90) % 360
        self._display_photo()
        self._save_rotation()

    def _rotate_right(self):
        self._rotation = (self._rotation + 90) % 360
        self._display_photo()
        self._save_rotation()

    def _save_rotation(self):
        path = self._all_paths[self._current_idx] if self._all_paths else self._current_path
        if self._db_conn:
            from core.database import update_rotation

            update_rotation(self._db_conn, path, self._rotation)
        self.rotation_changed.emit(path, self._rotation)

    def _load_exif(self, path, photo):
        self._exif_tree.clear()
        try:
            exif_data = read_exif(path)
        except Exception:
            exif_data = {"lat": None, "lon": None, "exif": {}, "date_taken": None}
        lat = photo.get("lat") if photo.get("lat") is not None else exif_data.get("lat")
        lon = photo.get("lon") if photo.get("lon") is not None else exif_data.get("lon")
        date_taken = photo.get("date_taken")
        if not date_taken:
            dt = exif_data.get("date_taken")
            date_taken = dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "Nieznana"
        self._lat = lat
        self._lon = lon
        self._map_btn.setEnabled(lat is not None and lon is not None)
        self._map_btn.setToolTip(
            tr("Otwórz lokalizację w przeglądarce", "Open location in your browser")
            if lat is not None and lon is not None
            else tr("To zdjęcie nie ma zapisanej lokalizacji GPS.", "This photo has no stored GPS location.")
        )
        basic = [
            (tr("Nazwa pliku", "Filename"), photo.get("filename", Path(path).name)),
            (tr("Data wykonania", "Date taken"), date_taken),
            (tr("Rok", "Year"), str(photo.get("year", ""))),
            (tr("Tydzień", "Week"), str(photo.get("week", ""))),
            (tr("Obrót", "Rotation"), f"{self._rotation}°"),
            (tr("Szerokość geogr.", "Latitude"), f"{lat:.6f}" if lat is not None else ""),
            (tr("Długość geogr.", "Longitude"), f"{lon:.6f}" if lon is not None else ""),
        ]
        for tag, val in basic:
            if val:
                item = QTreeWidgetItem(self._exif_tree, [tag, val])
                item.setToolTip(0, tag)
                item.setToolTip(1, val)
        for tag, val in sorted(exif_data.get("exif", {}).items(), key=lambda x: str(x[0])):
            display_val = str(val)
            if len(display_val) > 100:
                display_val = display_val[:100] + "…"
            item = QTreeWidgetItem(self._exif_tree, [str(tag), display_val])
            item.setToolTip(0, str(tag))
            item.setToolTip(1, str(val))

    def _show_on_map(self):
        if self._lat is not None and self._lon is not None:
            open_on_map(self._lat, self._lon)
        else:
            QMessageBox.information(
                self,
                tr("Brak lokalizacji", "No location"),
                tr("Brak zapisanej lokalizacji w danych zdjęcia.", "No location stored in photo metadata."),
            )

    def _go_prev(self):
        if self._current_idx > 0:
            self._current_idx -= 1
            self._navigate_to(self._current_idx)

    def _go_next(self):
        if self._current_idx < len(self._all_paths) - 1:
            self._current_idx += 1
            self._navigate_to(self._current_idx)

    def _navigate_to(self, idx):
        path = self._all_paths[idx]
        photo = {"path": path, "filename": Path(path).name}
        if self._db_conn:
            from core.database import get_photo_by_path

            db_photo = get_photo_by_path(self._db_conn, path)
            if db_photo:
                photo = db_photo
        self._load_photo(photo)
        self._update_nav_buttons()

    def _delete_current(self):
        path = self._all_paths[self._current_idx] if self._all_paths else self._current_path
        parent = self.parent()
        if not parent or not hasattr(parent, "_delete_photo"):
            return
        if not parent._delete_photo(path):
            return
        self._all_paths.pop(self._current_idx)
        if not self._all_paths:
            self.accept()
            return
        if self._current_idx >= len(self._all_paths):
            self._current_idx = len(self._all_paths) - 1
        self._navigate_to(self._current_idx)

    def _update_nav_buttons(self):
        self._position_label.setText(f"{self._current_idx + 1} / {len(self._all_paths)}")
        self._prev_btn.setEnabled(self._current_idx > 0)
        self._next_btn.setEnabled(self._current_idx < len(self._all_paths) - 1)

    def eventFilter(self, watched, event):
        if watched is self._scroll.viewport() and event.type() == QEvent.Resize:
            if getattr(self, "_base_pixmap", None):
                QTimer.singleShot(0, self._display_photo)
        if watched is self._scroll.viewport() and event.type() == QEvent.Wheel:
            self._zoom_by(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Left:
            self._go_prev()
        elif event.key() == Qt.Key_Right:
            self._go_next()
        elif event.key() == Qt.Key_0:
            self._fit()
        else:
            super().keyPressEvent(event)
