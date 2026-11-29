from gui.i18n import tr
from gui.icons import icon
from gui.qt import (
    QAbstractItemView,
    QAbstractListModel,
    QColor,
    QFont,
    QIcon,
    QListView,
    QMenu,
    QModelIndex,
    QPainter,
    QPen,
    QPixmap,
    QRectF,
    QSize,
    QStyle,
    QStyledItemDelegate,
    Qt,
    QTransform,
    pyqtSignal,
)
from gui.themes import colors


class PhotoModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.photos = []
        self.icons = {}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.photos)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.photos):
            return None
        photo = self.photos[index.row()]
        if role == Qt.DisplayRole:
            return photo["filename"]
        if role == Qt.ToolTipRole:
            return "\n".join(
                filter(
                    None,
                    [
                        photo["filename"],
                        photo.get("date_taken"),
                        (tr("Ulubione", "Favorite") if photo.get("favorite") else ""),
                        (
                            tr("Ocena: ", "Rating: ") + str(photo.get("rating", 0)) + "/5"
                            if photo.get("rating")
                            else ""
                        ),
                    ],
                )
            )
        if role == Qt.UserRole:
            return photo
        if role == Qt.DecorationRole:
            key = (photo["path"], photo.get("rotation", 0), photo.get("mtime_ns"))
            if key not in self.icons:
                pixmap = QPixmap()
                pixmap.loadFromData(photo.get("thumbnail_blob") or b"")
                if photo.get("rotation"):
                    pixmap = pixmap.transformed(
                        QTransform().rotate(photo["rotation"]), Qt.SmoothTransformation
                    )
                if len(self.icons) >= 256:
                    self.icons.clear()
                self.icons[key] = QIcon(pixmap)
            return self.icons[key]


class PhotoDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        size = self.parent().gridSize()
        return QSize(size.width() - 4, size.height() - 4)

    def paint(self, painter, option, index):
        photo = index.data(Qt.UserRole)
        if not photo:
            return
        c = colors()
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        card = QRectF(option.rect.adjusted(5, 5, -5, -5))
        selected = bool(option.state & QStyle.State_Selected)
        focused = bool(option.state & QStyle.State_HasFocus)
        hovered = bool(option.state & QStyle.State_MouseOver)
        painter.setPen(
            QPen(
                QColor(c["accent"] if selected or focused else c["divider"]), 2 if selected or focused else 1
            )
        )
        painter.setBrush(QColor(c["accent_soft"] if selected else (c["hover"] if hovered else c["surface"])))
        painter.drawRoundedRect(card, 10, 10)
        image = QRectF(card.x() + 9, card.y() + 9, card.width() - 18, card.width() - 18)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(c["canvas"]))
        painter.drawRoundedRect(image, 6, 6)
        decoration = index.data(Qt.DecorationRole)
        pixmap = (
            decoration.pixmap(QSize(int(image.width()), int(image.height()))) if decoration else QPixmap()
        )
        if not pixmap.isNull():
            scaled = pixmap.scaled(
                int(image.width() - 4), int(image.height() - 4), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            painter.drawPixmap(
                int(image.center().x() - scaled.width() / 2),
                int(image.center().y() - scaled.height() / 2),
                scaled,
            )
        else:
            placeholder = icon("library", c["muted"], 32).pixmap(32, 32)
            painter.drawPixmap(int(image.center().x() - 16), int(image.center().y() - 16), placeholder)
        font = QFont(option.font)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(c["text"]))
        title = QRectF(card.x() + 11, image.bottom() + 10, card.width() - 22, 22)
        painter.drawText(
            title,
            Qt.AlignLeft | Qt.AlignVCenter,
            painter.fontMetrics().elidedText(photo["filename"], Qt.ElideRight, int(title.width())),
        )
        font.setWeight(QFont.Normal)
        font.setPointSizeF(max(8.5, option.font.pointSizeF() - 1))
        painter.setFont(font)
        painter.setPen(QColor(c["muted"]))
        date = (photo.get("date_taken") or "")[:10]
        if photo.get("rating"):
            date += "  ·  " + str(photo["rating"]) + "/5"
        painter.drawText(
            QRectF(card.x() + 11, image.bottom() + 34, card.width() - 42, 18),
            Qt.AlignLeft | Qt.AlignVCenter,
            date,
        )
        if photo.get("favorite"):
            star = icon("star", c["accent"], 16).pixmap(16, 16)
            painter.drawPixmap(int(card.right() - 27), int(image.bottom() + 35), star)
        painter.restore()


class ThumbnailGrid(QListView):
    photos_loaded = pyqtSignal(int)
    photo_selected = pyqtSignal(str)
    photo_delete_requested = pyqtSignal(str)
    labels_requested = pyqtSignal(str)
    gimp_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._photos = []
        self._sort_field = "date_taken"
        self._sort_asc = True
        self.photo_model = PhotoModel(self)
        self.setModel(self.photo_model)
        self.setObjectName("PhotoGrid")
        self.setItemDelegate(PhotoDelegate(self))
        self.setMouseTracking(True)
        self.setWordWrap(False)
        self.setSpacing(2)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setAccessibleName(tr("Galeria zdjęć", "Photo gallery"))
        self.setViewMode(QListView.IconMode)
        self.set_thumbnail_size(160)
        self.setResizeMode(QListView.Adjust)
        self.setLayoutMode(QListView.Batched)
        self.setBatchSize(100)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setUniformItemSizes(True)
        self.clicked.connect(lambda index: self.photo_selected.emit(index.data(Qt.UserRole)["path"]))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.context_menu)

    def load_week(self, photos):
        self._photos = list(photos)
        self._apply_sort()

    def clear(self):
        self.load_week([])

    def set_sort(self, field, ascending):
        self._sort_field = field
        self._sort_asc = ascending
        self._apply_sort()

    def _apply_sort(self):
        self._photos.sort(
            key=lambda p: (
                p.get("rating", 0)
                if self._sort_field == "rating"
                else str(p.get(self._sort_field) or "").lower()
            ),
            reverse=not self._sort_asc,
        )
        self.photo_model.beginResetModel()
        self.photo_model.photos = self._photos
        self.photo_model.icons.clear()
        self.photo_model.endResetModel()
        self.photos_loaded.emit(len(self._photos))

    def set_thumbnail_size(self, size):
        self.setIconSize(QSize(size, size))
        self.setGridSize(QSize(size + 28, size + 80))
        self.doItemsLayout()

    def keyPressEvent(self, event):
        index = self.currentIndex()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and index.isValid():
            self.photo_selected.emit(index.data(Qt.UserRole)["path"])
            event.accept()
            return
        if event.key() == Qt.Key_Menu and index.isValid():
            self.context_menu(self.visualRect(index).center())
            event.accept()
            return
        super().keyPressEvent(event)

    def get_all_paths(self):
        return [p["path"] for p in self._photos]

    def update_rotation(self, path, rotation):
        for row, photo in enumerate(self._photos):
            if photo["path"] == path:
                photo["rotation"] = rotation
                index = self.photo_model.index(row)
                self.photo_model.dataChanged.emit(index, index, [Qt.DecorationRole])
                break

    def context_menu(self, pos):
        index = self.indexAt(pos)
        if not index.isValid():
            return
        photo = index.data(Qt.UserRole)
        menu = QMenu(self)
        menu.addAction(tr("Otwórz w GIMP", "Open in GIMP"), lambda: self.gimp_requested.emit(photo["path"]))
        menu.addAction(tr("Otwórz / EXIF", "Open / EXIF"), lambda: self.photo_selected.emit(photo["path"]))
        menu.addAction(
            tr("Ocena, ulubione, tagi", "Rating, favorite, tags"),
            lambda: self.labels_requested.emit(photo["path"]),
        )
        if photo.get("lat") is not None and photo.get("lon") is not None:
            from core.gps import open_on_map

            menu.addAction(
                tr("Pokaż na mapie", "Show on map"), lambda: open_on_map(photo["lat"], photo["lon"])
            )
        menu.addSeparator()
        menu.addAction(
            tr("Przenieś do kosza", "Move to trash"), lambda: self.photo_delete_requested.emit(photo["path"])
        )
        menu.exec_(self.viewport().mapToGlobal(pos))
