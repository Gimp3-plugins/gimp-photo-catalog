from pathlib import Path

from core.database import (
    get_all_weeks,
    get_photo_by_path,
    get_photos_by_week,
    get_photos_by_year,
    init_db,
    search_photos,
    set_labels,
)
from core.files import managed_path
from core.organizer import organize_photos, plan_organization
from core.tasks import backup_catalog, finish_import, import_files, sync_catalog
from core.trash import move_to_trash, restore_last
from gui.folder_tree import FolderTree
from gui.i18n import tr
from gui.icons import icon
from gui.image_viewer import ImageViewer
from gui.qt import (
    QAction,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPalette,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSize,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
)
from gui.settings import settings
from gui.themes import apply_dark_theme, apply_light_theme, colors, system_is_dark
from gui.thumbnail_grid import ThumbnailGrid
from gui.widgets import ElidedLabel
from gui.workers import TaskWorker


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1280, 820)
        self.setMinimumSize(900, 640)
        self._catalog_count = 0
        self._settings = settings()
        self._db_conn = None
        self._db_path = None
        self._catalog_root = None
        self._worker = None
        self._closing = False
        self._rescan_after_import = False
        self._week = None
        self._system_palette = QPalette(QApplication.instance().palette())
        self._build_ui()
        self._build_menu()
        self._apply_saved_theme()
        self._theme_timer = QTimer(self)
        self._theme_timer.setInterval(2000)
        self._theme_timer.timeout.connect(self._refresh_system_theme)
        self._theme_timer.start()
        QTimer.singleShot(0, self._restore_or_prompt)

    def _build_ui(self):
        self.setWindowTitle(tr("Katalog zdjęć", "Photo Catalog"))
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)
        self._icon_buttons = []
        header = QWidget()
        header.setObjectName("AppHeader")
        bar = QHBoxLayout(header)
        bar.setContentsMargins(24, 16, 24, 16)
        bar.setSpacing(12)
        self._brand_icon = QLabel()
        self._brand_icon.setFixedSize(36, 36)
        bar.addWidget(self._brand_icon)
        names = QVBoxLayout()
        names.setSpacing(2)
        title = QLabel(tr("Katalog zdjęć", "Photo Catalog"))
        title.setObjectName("AppTitle")
        names.addWidget(title)
        subtitle = QLabel(tr("Twoje zdjęcia. W dobrym porządku.", "Your photos, beautifully organized."))
        subtitle.setObjectName("Muted")
        names.addWidget(subtitle)
        bar.addLayout(names)
        bar.addStretch()
        self._open_button = self._button(
            tr("Otwórz katalog", "Open catalog"), "folder", self._open_catalog_dir
        )
        self._open_button.setToolTip(
            tr("Wybierz bibliotekę zdjęć · Ctrl+O", "Choose a photo library · Ctrl+O")
        )
        bar.addWidget(self._open_button)
        self._gimp_button = QPushButton(tr("Otwórz w GIMP", "Open in GIMP"))
        self._gimp_button.clicked.connect(self._open_selected_in_gimp)
        bar.addWidget(self._gimp_button)
        self._import_button = self._button(
            tr("Importuj zdjęcia", "Import photos"), "import", self._open_import_dialog, "Primary"
        )
        self._import_button.setToolTip(
            tr("Import z aparatu, USB lub folderu · Ctrl+I", "Import from camera, USB or folder · Ctrl+I")
        )
        bar.addWidget(self._import_button)
        layout.addWidget(header)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        layout.addWidget(splitter, 1)
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(210)
        sidebar.setMaximumWidth(300)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 12, 16, 16)
        side.setSpacing(8)
        section = QLabel(tr("BIBLIOTEKA", "LIBRARY"))
        section.setObjectName("SectionTitle")
        side.addWidget(section)
        self._all_photos_button = self._button(
            tr("Wszystkie zdjęcia", "All photos"), "library", lambda: self._show_library(False), "Nav"
        )
        self._favorites_button = self._button(
            tr("Ulubione", "Favorites"), "star", lambda: self._show_library(True), "Nav"
        )
        for button in (self._all_photos_button, self._favorites_button):
            button.setCheckable(True)
            side.addWidget(button)
        self._all_photos_button.setChecked(True)
        section = QLabel(tr("WEDŁUG DATY", "BY DATE"))
        section.setObjectName("SectionTitle")
        side.addWidget(section)
        self._folder_tree = FolderTree()
        self._folder_tree.setObjectName("FolderTree")
        self._folder_tree.setHeaderHidden(True)
        self._folder_tree.setIndentation(14)
        self._folder_tree.setUniformRowHeights(True)
        side.addWidget(self._folder_tree, 1)
        self._folder_tree.week_selected.connect(self._on_week_selected)
        self._folder_tree.week_delete_requested.connect(self._delete_week)
        self._folder_tree.year_delete_requested.connect(self._delete_year)
        self._organize_btn = self._button(
            tr("Porządkuj zdjęcia", "Organize photos"), "organize", self._organize_photos
        )
        side.addWidget(self._organize_btn)
        self._backup_button = self._button(tr("Kopia zapasowa", "Backup"), "archive", self._backup)
        side.addWidget(self._backup_button)
        splitter.addWidget(sidebar)
        gallery = QWidget()
        gallery.setObjectName("Gallery")
        content = QVBoxLayout(gallery)
        self._content_layout = content
        content.setContentsMargins(24, 20, 24, 12)
        content.setSpacing(16)
        heading = QHBoxLayout()
        heading.setSpacing(12)
        self._gallery_title = ElidedLabel(tr("Wszystkie zdjęcia", "All photos"))
        self._gallery_title.setObjectName("PageTitle")
        heading.addWidget(self._gallery_title, 1)
        self._result_count = QLabel("0")
        self._result_count.setObjectName("Badge")
        heading.addWidget(self._result_count)
        heading.addStretch()
        sort_label = QLabel(tr("Sortuj", "Sort"))
        sort_label.setObjectName("Muted")
        heading.addWidget(sort_label)
        self._sort_field_combo = QComboBox()
        self._sort_field_combo.setAccessibleName(tr("Sortuj według", "Sort by"))
        for pl, en, key in [
            ("Data", "Date", "date_taken"),
            ("Nazwa", "Filename", "filename"),
            ("Ocena", "Rating", "rating"),
        ]:
            self._sort_field_combo.addItem(tr(pl, en), key)
        self._sort_order_combo = QComboBox()
        self._sort_order_combo.setAccessibleName(tr("Kolejność sortowania", "Sort order"))
        self._sort_order_combo.addItem(tr("Rosnąco", "Ascending"), True)
        self._sort_order_combo.addItem(tr("Malejąco", "Descending"), False)
        heading.addWidget(self._sort_field_combo)
        heading.addWidget(self._sort_order_combo)
        content.addLayout(heading)
        self._catalog_path = ElidedLabel(
            str(self._catalog_root)
            if self._catalog_root
            else tr(
                "Wybierz katalog, aby otworzyć swoją bibliotekę.", "Choose a folder to open your library."
            )
        )
        self._catalog_path.setObjectName("Muted")
        content.addWidget(self._catalog_path)
        search_label = QLabel(tr("Szukaj w bibliotece", "Search library"))
        search_label.setObjectName("FieldLabel")
        content.addWidget(search_label)
        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("Nazwa pliku lub tag…", "Filename or tag…"))
        self.query.setClearButtonEnabled(True)
        search_label.setBuddy(self.query)
        self.query.setAccessibleName(search_label.text())
        search_row.addWidget(self.query, 1)
        self._search_button = self._button(tr("Szukaj", "Search"), "search", self._search)
        search_row.addWidget(self._search_button)
        self._filter_button = self._button(
            tr("Filtry", "Filters"),
            "filter",
            self._toggle_filters,
        )
        self._filter_button.setCheckable(True)
        search_row.addWidget(self._filter_button)
        content.addLayout(search_row)
        self._filter_panel = QScrollArea()
        self._filter_panel.setObjectName("FilterScroll")
        self._filter_panel.setFrameShape(QFrame.NoFrame)
        self._filter_panel.setWidgetResizable(True)
        self._filter_panel.setFixedHeight(188)
        filter_content = QFrame()
        filter_content.setObjectName("FilterPanel")
        self._filter_panel.setWidget(filter_content)
        fields = QGridLayout(filter_content)
        fields.setSizeConstraint(QLayout.SetMinimumSize)
        fields.setContentsMargins(16, 14, 16, 14)
        fields.setHorizontalSpacing(16)
        fields.setVerticalSpacing(12)
        self.date_from = QLineEdit()
        self.date_to = QLineEdit()
        for field in (self.date_from, self.date_to):
            field.setPlaceholderText(tr("RRRR-MM-DD", "YYYY-MM-DD"))
            field.setMaxLength(10)
        self.extension = QComboBox()
        self.extension.addItem(tr("Wszystkie formaty", "All formats"), "")
        from core.scanner import SUPPORTED_EXTENSIONS

        for extension in sorted(SUPPORTED_EXTENSIONS):
            self.extension.addItem(extension, extension)
        self.camera = QLineEdit()
        self.camera.setPlaceholderText(tr("Dowolny aparat", "Any camera"))
        self.rating = QSpinBox()
        self.rating.setRange(0, 5)
        self.rating.setSpecialValueText(tr("Dowolna ocena", "Any rating"))
        self.gps = QCheckBox(tr("Tylko zdjęcia z lokalizacją", "Only geotagged photos"))
        self.favorites = QCheckBox(self._filter_panel)
        self.favorites.hide()
        for row, column, text, field in [
            (0, 0, tr("Data od", "Date from"), self.date_from),
            (0, 1, tr("Data do", "Date to"), self.date_to),
            (0, 2, tr("Format", "Format"), self.extension),
            (1, 0, tr("Model aparatu", "Camera model"), self.camera),
            (1, 1, tr("Minimalna ocena", "Minimum rating"), self.rating),
        ]:
            group = QWidget()
            form = QVBoxLayout(group)
            form.setContentsMargins(0, 0, 0, 0)
            form.setSpacing(6)
            label = QLabel(text)
            label.setObjectName("FieldLabel")
            label.setBuddy(field)
            field.setAccessibleName(text)
            form.addWidget(label)
            form.addWidget(field)
            fields.addWidget(group, row, column)
        fields.addWidget(self.gps, 1, 2, Qt.AlignBottom)
        self._filter_error = QLabel()
        self._filter_error.setObjectName("Error")
        self._filter_error.setWordWrap(True)
        self._filter_error.hide()
        content.addWidget(self._filter_error)
        self._reset_button = QPushButton(tr("Wyczyść", "Reset"))
        self._reset_button.setToolTip(tr("Wyczyść wszystkie filtry wyszukiwania", "Clear all search filters"))
        self._reset_button.clicked.connect(self._reset_filters)
        search_row.addWidget(self._reset_button)
        self._reset_button.hide()
        for column in range(3):
            fields.setColumnStretch(column, 1)
        self._filter_panel.hide()
        content.addWidget(self._filter_panel)
        for field in (self.query, self.date_from, self.date_to, self.camera):
            field.returnPressed.connect(self._search)
        self._gallery_stack = QStackedWidget()
        self._gallery_stack.setMinimumSize(0, 80)
        self._thumb_grid = ThumbnailGrid()
        self._gallery_stack.addWidget(self._thumb_grid)
        empty = QWidget()
        empty.setObjectName("EmptyState")
        empty_layout = QVBoxLayout(empty)
        empty_layout.setAlignment(Qt.AlignCenter)
        empty_layout.setSpacing(14)
        self._empty_icon = QLabel()
        self._empty_icon.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(self._empty_icon)
        self._empty_title = QLabel()
        self._empty_title.setObjectName("EmptyTitle")
        self._empty_title.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(self._empty_title)
        self._empty_description = QLabel()
        self._empty_description.setObjectName("Muted")
        self._empty_description.setWordWrap(True)
        self._empty_description.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(self._empty_description)
        empty_actions = QHBoxLayout()
        empty_actions.addStretch()
        self._empty_primary = self._button(
            tr("Otwórz katalog", "Open catalog"), "folder", self._empty_action, "Primary"
        )
        empty_actions.addWidget(self._empty_primary)
        empty_actions.addStretch()
        empty_layout.addLayout(empty_actions)
        self._empty_page = empty
        self._gallery_stack.addWidget(empty)
        content.addWidget(self._gallery_stack, 1)
        footer = QHBoxLayout()
        hint = QLabel(tr("Kliknij zdjęcie, aby otworzyć podgląd", "Click a photo to preview"))
        hint.setObjectName("Hint")
        footer.addWidget(hint)
        footer.addStretch()
        label = QLabel(tr("Rozmiar miniatur", "Thumbnail size"))
        label.setObjectName("Hint")
        footer.addWidget(label)
        self._size_slider = QSlider(Qt.Horizontal)
        self._size_slider.setRange(120, 240)
        self._size_slider.setSingleStep(20)
        self._size_slider.setPageStep(20)
        self._size_slider.setFixedWidth(120)
        self._size_slider.setAccessibleName(label.text())
        label.setBuddy(self._size_slider)
        try:
            size = int(self._settings.value("thumbnail_size", 160))
        except (ValueError, TypeError):
            size = 160
        self._size_slider.setValue(size)
        self._thumb_grid.set_thumbnail_size(self._size_slider.value())
        footer.addWidget(self._size_slider)
        content.addLayout(footer)
        self._size_slider.valueChanged.connect(self._resize_thumbnails)
        self._sort_field_combo.currentIndexChanged.connect(self._on_sort_changed)
        self._sort_order_combo.currentIndexChanged.connect(self._on_sort_changed)
        self._thumb_grid.photo_selected.connect(self._open_viewer)
        self._thumb_grid.photo_delete_requested.connect(self._delete_photo)
        self._thumb_grid.labels_requested.connect(self._edit_labels)
        self._thumb_grid.gimp_requested.connect(self._open_in_gimp)
        self._thumb_grid.photos_loaded.connect(self._photos_loaded)
        splitter.addWidget(gallery)
        splitter.setSizes([240, 1040])
        self._status_label = ElidedLabel(tr("Gotowy", "Ready"))
        self.statusBar().addWidget(self._status_label, 1)
        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedWidth(180)
        self._progress_bar.hide()
        self.statusBar().addPermanentWidget(self._progress_bar)
        self.cancel = QPushButton(tr("Anuluj operację", "Cancel operation"))
        self.cancel.setObjectName("Danger")
        self.cancel.clicked.connect(self._cancel)
        self.cancel.hide()
        self.statusBar().addPermanentWidget(self.cancel)
        self._adapt_layout()
        self._photos_loaded(0)
        self._update_controls()
        self._refresh_icons()

    def _toggle_filters(self):
        expanded = self._filter_button.isChecked()
        self._filter_panel.setVisible(expanded)
        self._reset_button.setVisible(expanded or bool(self._active_filters()))

    def _adapt_layout(self):
        compact = self.width() < 1050 or self.height() < 720
        self._content_layout.setSpacing(8 if compact else 14)
        self._content_layout.setContentsMargins(
            16 if compact else 24, 16 if compact else 20, 16 if compact else 24, 12
        )
        self._catalog_path.setVisible(not compact)
        self._filter_panel.setFixedHeight(172 if compact else 188)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_filter_panel"):
            self._adapt_layout()

    def _button(self, text, name, callback, role=None):
        button = QPushButton(text)
        button.setIconSize(QSize(18, 18))
        button.clicked.connect(callback)
        if role:
            button.setObjectName(role)
        self._icon_buttons.append((button, name, role))
        return button

    def _refresh_icons(self):
        c = colors()
        for button, name, role in self._icon_buttons:
            button.setIcon(icon(name, c["on_accent"] if role == "Primary" else c["muted"]))
        self._brand_icon.setPixmap(icon("library", c["accent"], 32).pixmap(32, 32))
        self._empty_icon.setPixmap(icon("library", c["muted"], 56).pixmap(56, 56))
        self._thumb_grid.viewport().update()

    def _update_controls(self):
        enabled = bool(self._catalog_root) and not self._busy()
        for widget in (
            self._import_button,
            self._organize_btn,
            self._backup_button,
            self._search_button,
            self._filter_button,
            self._all_photos_button,
            self._favorites_button,
            self._size_slider,
            self._sort_field_combo,
            self._sort_order_combo,
            self.query,
        ):
            widget.setEnabled(enabled)
        for action in getattr(self, "_catalog_actions", []):
            action.setEnabled(enabled)

    def _photos_loaded(self, count):
        self._result_count.setText(str(count))
        self._result_count.setAccessibleName(tr("Liczba zdjęć: ", "Photo count: ") + str(count))
        self._gallery_stack.setCurrentWidget(self._thumb_grid if count else self._empty_page)
        if not self._catalog_root:
            title = tr("Zacznij od swojej biblioteki", "Start with your library")
            description = tr(
                "Wybierz folder ze zdjęciami lub pusty katalog na nową kolekcję.",
                "Choose a photo folder or an empty folder for a new collection.",
            )
            self._empty_kind = "catalog"
            action = tr("Otwórz katalog", "Open catalog")
        elif self._catalog_count or self._active_filters():
            title = tr("Brak pasujących zdjęć", "No matching photos")
            description = tr(
                "Zmień filtry lub wróć do wszystkich zdjęć w bibliotece.",
                "Adjust the filters or return to all photos in your library.",
            )
            self._empty_kind = "filtered"
            action = tr("Pokaż wszystkie zdjęcia", "Show all photos")
        else:
            title = tr("Tutaj zaczyna się Twoja kolekcja", "Your collection starts here")
            description = tr(
                "Importuj zdjęcia z aparatu, karty pamięci lub innego folderu.",
                "Import photos from a camera, memory card or another folder.",
            )
            self._empty_kind = "empty"
            action = tr("Importuj zdjęcia", "Import photos")
        self._empty_title.setText(title)
        self._empty_description.setText(description)
        self._empty_primary.setText(action)

    def _empty_action(self):
        if self._empty_kind == "catalog":
            self._open_catalog_dir()
        elif self._empty_kind == "filtered":
            self._show_library(False)
        else:
            self._open_import_dialog()

    def _active_filters(self):
        return sum(
            bool(value)
            for value in (
                self.query.text(),
                self.date_from.text(),
                self.date_to.text(),
                self.camera.text(),
                self.extension.currentData(),
                self.gps.isChecked(),
                self.rating.value(),
            )
        )

    def _show_library(self, favorite):
        self._reset_filters(search=False)
        self.favorites.setChecked(favorite)
        self._search()

    def _resize_thumbnails(self, value):
        self._thumb_grid.set_thumbnail_size(value)
        self._settings.setValue("thumbnail_size", value)

    def _action(self, menu, pl, en, callback, shortcut=None):
        action = QAction(tr(pl, en), self)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(shortcut)
        menu.addAction(action)
        if getattr(callback, "__name__", "") in (
            "_start_scan",
            "_open_import_dialog",
            "_import_single_photo",
            "_undo",
            "_duplicates",
            "_backup",
        ):
            self._catalog_actions.append(action)
        return action

    def _build_menu(self):
        self.menuBar().clear()
        self._catalog_actions = []
        self._theme_actions = {}
        files = self.menuBar().addMenu(tr("Plik", "File"))
        self._action(files, "Otwórz katalog", "Open catalog", self._open_catalog_dir, "Ctrl+O")
        self._action(files, "Skanuj ponownie", "Rescan", self._start_scan, "F5")
        self._action(
            files,
            "Importuj z urządzenia / folderu",
            "Import from device / folder",
            self._open_import_dialog,
            "Ctrl+I",
        )
        self._action(
            files,
            "Importuj wybrane zdjęcia",
            "Import selected photos",
            self._import_single_photo,
            "Ctrl+Shift+I",
        )
        self._action(
            files, "Przywróć ostatnie zdjęcie z kosza", "Restore last trashed photo", self._undo, "Ctrl+Z"
        )
        self._action(files, "Wykryj duplikaty", "Find duplicates", self._duplicates)
        self._action(files, "Utwórz kopię zapasową", "Create backup", self._backup)
        self._action(files, "Zakończ", "Quit", self.close, "Ctrl+Q")
        view = self.menuBar().addMenu(tr("Widok", "View"))
        self._action(view, "Szukaj w bibliotece", "Search library", lambda: self.query.setFocus(), "Ctrl+F")
        for pl, en, key in [
            ("Jasny", "Light", "light"),
            ("Ciemny", "Dark", "dark"),
            ("Systemowy", "System", "system"),
        ]:
            action = self._action(view, pl, en, lambda checked=False, key=key: self._set_theme(key))
            action.setCheckable(True)
            action.setChecked(self._settings.value("theme", "system") == key)
            self._theme_actions[key] = action
        language = self.menuBar().addMenu(tr("Język", "Language"))
        self._action(language, "Polski", "Polski", lambda: self._language("pl"))
        self._action(language, "English", "English", lambda: self._language("en"))
        self._update_controls()

    def _language(self, language):
        if self._busy():
            return
        text_values = {key: getattr(self, key).text() for key in ("query", "date_from", "date_to", "camera")}
        extension = self.extension.currentData()
        rating = self.rating.value()
        gps = self.gps.isChecked()
        favorite = self.favorites.isChecked()
        sort_field = self._sort_field_combo.currentData()
        sort_order = self._sort_order_combo.currentData()
        expanded = self._filter_button.isChecked()
        week = self._week
        self._settings.setValue("language", language)
        self._settings.sync()
        self.statusBar().removeWidget(self._status_label)
        self.statusBar().removeWidget(self._progress_bar)
        self.statusBar().removeWidget(self.cancel)
        self._status_label.deleteLater()
        self._progress_bar.deleteLater()
        self.cancel.deleteLater()
        self._build_ui()
        self._build_menu()
        self._refresh_tree()
        for key, value in text_values.items():
            getattr(self, key).setText(value)
        self.extension.setCurrentIndex(max(0, self.extension.findData(extension)))
        self.rating.setValue(rating)
        self.gps.setChecked(gps)
        self.favorites.setChecked(favorite)
        self._sort_field_combo.setCurrentIndex(max(0, self._sort_field_combo.findData(sort_field)))
        self._sort_order_combo.setCurrentIndex(max(0, self._sort_order_combo.findData(sort_order)))
        if week:
            self._on_week_selected(*week)
        else:
            self._search()
        self._filter_button.setChecked(expanded)
        self._toggle_filters()
        self._refresh_icons()

    def _apply_saved_theme(self):
        self._set_theme(self._settings.value("theme", "system"))

    def _set_theme(self, theme):
        app = QApplication.instance()
        if theme == "system":
            app.setStyleSheet("")
            self._system_dark = system_is_dark(self._system_palette)
            if self._system_dark:
                apply_dark_theme(app)
            else:
                apply_light_theme(app)
        elif theme == "dark":
            apply_dark_theme(app)
        else:
            apply_light_theme(app)
        self._settings.setValue("theme", theme)
        for key, action in getattr(self, "_theme_actions", {}).items():
            action.setChecked(key == theme)
        self._refresh_icons()

    def _refresh_system_theme(self):
        if self._settings.value("theme", "system") == "system" and system_is_dark(
            self._system_palette
        ) != getattr(self, "_system_dark", None):
            self._set_theme("system")

    def _busy(self):
        return bool(self._worker and self._worker.isRunning())

    def _cancel(self):
        if self._busy():
            self._worker.requestInterruption()
            self._status_label.setText(tr("Zatrzymywanie…", "Stopping…"))

    def _run(self, operation, success):
        if self._busy():
            return
        self.centralWidget().setEnabled(False)
        self.menuBar().setEnabled(False)
        self.cancel.show()
        self._progress_bar.show()
        self._progress_bar.setRange(0, 0)
        self._status_label.setText(
            tr("Operacja w toku — możesz ją anulować.", "Working — you can cancel this operation.")
        )
        self._worker = TaskWorker(operation, self)
        self._worker.progress.connect(self._progress)
        self._worker.stats.connect(
            lambda done, total, eta: self._status_label.setText(
                f"{done / 1048576:.1f}/{total / 1048576:.1f} MB; "
                + tr("pozostało", "remaining")
                + f" {eta:.0f} s"
            )
        )
        self._worker.result.connect(success)
        self._worker.error.connect(self._error)
        self._worker.cancelled.connect(
            lambda: self._status_label.setText(tr("Anulowano operację", "Operation cancelled"))
        )
        self._worker.finished.connect(self._finished)
        self._worker.start()

    def _progress(self, current, total, name):
        self._progress_bar.setRange(0, max(1, total))
        self._progress_bar.setValue(current)
        self._status_label.setText(f"{name} ({current}/{total})")

    def _finished(self):
        worker = self.sender()
        if worker is not self._worker:
            return
        self._worker = None
        worker.deleteLater()
        self.centralWidget().setEnabled(True)
        self.menuBar().setEnabled(True)
        self.cancel.hide()
        self._progress_bar.hide()
        self._reload()
        self._update_controls()
        if self._closing:
            QTimer.singleShot(0, self.close)
        elif self._rescan_after_import:
            self._rescan_after_import = False
            QTimer.singleShot(0, self._start_scan)

    def _error(self, message):
        self._status_label.setText(message)
        if not self._closing:
            QMessageBox.warning(self, tr("Błąd", "Error"), message)

    def _restore_or_prompt(self):
        last = self._settings.value("catalog_root", "")
        if last and Path(last).is_dir():
            self._open_catalog(last)
        else:
            self._open_catalog_dir()

    def _open_catalog_dir(self):
        if self._busy():
            return
        path = QFileDialog.getExistingDirectory(self, tr("Folder katalogu", "Catalog folder"))
        if path:
            self._open_catalog(path)

    def _open_catalog(self, directory):
        if self._busy():
            return
        root = Path(directory).resolve()
        db_path = str(root / ".photo_catalog.db")
        try:
            connection = init_db(db_path)
        except Exception as error:
            self._error(str(error))
            return
        if self._db_conn:
            self._db_conn.close()
        self._db_conn = connection
        self._db_path = db_path
        self._catalog_root = root
        self._catalog_path.setText(str(root))
        self._update_controls()
        self._week = None
        self._settings.setValue("catalog_root", str(root))
        self._thumb_grid.clear()
        self._refresh_tree()
        self._start_scan()

    def _start_scan(self):
        if not self._catalog_root or self._busy():
            return
        root = str(self._catalog_root)
        db = self._db_path
        self._run(
            lambda w: sync_catalog(root, db, w.isInterruptionRequested, w.progress.emit),
            lambda result: self._scan_complete(result),
        )

    def _scan_complete(self, count):
        self._refresh_tree()
        self._search()
        self._status_label.setText(tr("Zdjęć w katalogu: ", "Photos in catalog: ") + str(count))

    def _refresh_tree(self):
        if self._db_conn:
            self._catalog_count = self._db_conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
            self._folder_tree.populate(get_all_weeks(self._db_conn))

    def _on_sort_changed(self):
        self._thumb_grid.set_sort(self._sort_field_combo.currentData(), self._sort_order_combo.currentData())

    def _on_week_selected(self, year, week):
        if not self._db_conn:
            return
        self._week = (year, week)
        self._gallery_title.setText(tr("Tydzień", "Week") + f" {week:02d} / {year}")
        self._all_photos_button.setChecked(False)
        self._favorites_button.setChecked(False)
        self._thumb_grid.load_week(get_photos_by_week(self._db_conn, year, week))

    def _reset_filters(self, checked=False, *, search=True):
        for widget in (self.query, self.date_from, self.date_to, self.camera):
            widget.clear()
        self.extension.setCurrentIndex(0)
        self.gps.setChecked(False)
        self.favorites.setChecked(False)
        self.rating.setValue(0)
        self.favorites.setChecked(False)
        self._filter_error.hide()
        for field in (self.date_from, self.date_to):
            field.setProperty("invalid", False)
            field.style().unpolish(field)
            field.style().polish(field)
        if search:
            self._search()

    def _search(self):
        if not self._db_conn:
            return
        from datetime import date

        invalid = None
        message = ""
        for field in (self.date_from, self.date_to):
            field.setProperty("invalid", False)
            try:
                if field.text():
                    date.fromisoformat(field.text())
            except ValueError:
                invalid = field
                message = tr(
                    "Wpisz poprawną datę w formacie RRRR-MM-DD.", "Enter a valid date in YYYY-MM-DD format."
                )
        if (
            not invalid
            and self.date_from.text()
            and self.date_to.text()
            and self.date_from.text() > self.date_to.text()
        ):
            invalid = self.date_to
            message = tr(
                "Data końcowa nie może być wcześniejsza od początkowej.",
                "The end date cannot be earlier than the start date.",
            )
        if invalid:
            invalid.setProperty("invalid", True)
            self._filter_button.setChecked(True)
            self._filter_panel.show()
            self._filter_error.setText(message)
            self._filter_error.show()
            invalid.setFocus()
        else:
            self._filter_error.hide()
        for field in (self.date_from, self.date_to):
            field.style().unpolish(field)
            field.style().polish(field)
        if invalid:
            return
        photos = search_photos(
            self._db_conn,
            self.query.text(),
            self.date_from.text(),
            self.date_to.text(),
            self.extension.currentData(),
            self.camera.text(),
            self.gps.isChecked(),
            self.favorites.isChecked(),
            self.rating.value(),
        )
        if (self.width() < 1050 or self.height() < 720) and self._filter_button.isChecked():
            self._filter_button.setChecked(False)
            self._filter_panel.hide()
        self._reset_button.setVisible(self._filter_button.isChecked() or bool(self._active_filters()))
        self._week = None
        self._gallery_title.setText(
            tr("Ulubione", "Favorites")
            if self.favorites.isChecked()
            else (
                tr("Wyniki wyszukiwania", "Search results")
                if self._active_filters()
                else tr("Wszystkie zdjęcia", "All photos")
            )
        )
        self._all_photos_button.setChecked(not self.favorites.isChecked())
        self._favorites_button.setChecked(self.favorites.isChecked())
        active = self._active_filters()
        self._filter_button.setText(tr("Filtry", "Filters") + (f" ({active})" if active else ""))
        self._thumb_grid.load_week(photos)
        self._status_label.setText(tr("Wyniki: ", "Results: ") + str(len(photos)))

    def _reload(self):
        if self._week:
            self._on_week_selected(*self._week)
        else:
            self._search()
        self._refresh_tree()

    def _open_viewer(self, path):
        if self._busy() or not self._db_conn:
            return
        photo = get_photo_by_path(self._db_conn, path)
        if not photo:
            return
        viewer = ImageViewer(photo, self._thumb_grid.get_all_paths(), self._db_conn, self)
        viewer.rotation_changed.connect(self._thumb_grid.update_rotation)
        viewer.exec_()

    def _open_selected_in_gimp(self):
        index = self._thumb_grid.currentIndex()
        if index.isValid():
            self._open_in_gimp(index.data(Qt.UserRole)["path"])
        else:
            QMessageBox.information(self, "GIMP", tr("Najpierw zaznacz zdjęcie.", "Select a photo first."))

    def _open_in_gimp(self, path):
        from gui.gimp_opener import open_photo

        open_photo(self, path)

    def _edit_labels(self, path):
        photo = get_photo_by_path(self._db_conn, path)
        if not photo:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Ocena i tagi", "Rating and tags"))
        form = QFormLayout(dialog)
        rating = QSpinBox()
        rating.setRange(0, 5)
        rating.setValue(photo["rating"])
        form.addRow(tr("Ocena", "Rating"), rating)
        favorite = QCheckBox()
        favorite.setChecked(bool(photo["favorite"]))
        form.addRow(tr("Ulubione", "Favorite"), favorite)
        tags = QLineEdit(photo["tags"])
        form.addRow(tr("Tagi, oddzielone przecinkami", "Tags, comma separated"), tags)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec_() == QDialog.Accepted:
            set_labels(self._db_conn, path, rating.value(), favorite.isChecked(), tags.text())
            self._reload()

    def _delete_photo(self, path, confirmed=False):
        if self._busy():
            return False
        if (
            not confirmed
            and QMessageBox.question(
                self,
                tr("Kosz", "Trash"),
                tr("Przenieść zdjęcie do kosza katalogu?", "Move photo to catalog trash?")
                + "\n"
                + Path(path).name,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return False
        try:
            move_to_trash(self._catalog_root, self._db_conn, path)
        except Exception as error:
            self._error(str(error))
            return False
        self._reload()
        return True

    def _delete_group(self, photos):
        if self._busy() or not photos:
            return
        if (
            QMessageBox.question(
                self,
                tr("Kosz", "Trash"),
                tr("Przenieść do kosza zdjęcia: ", "Move photos to trash: ") + str(len(photos)),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        root = str(self._catalog_root)
        db = self._db_path

        def operation(worker):
            conn = init_db(db)
            errors = []
            done = 0
            try:
                for index, photo in enumerate(photos):
                    if worker.isInterruptionRequested():
                        raise InterruptedError()
                    try:
                        move_to_trash(root, conn, photo["path"])
                        done += 1
                    except Exception as error:
                        errors.append(photo["filename"] + ": " + str(error))
                    worker.progress.emit(index + 1, len(photos), photo["filename"])
            finally:
                conn.close()
            return done, errors

        def success(result):
            self._reload()
            if result[1]:
                self._error("\n".join(result[1][:20]))

        self._run(operation, success)

    def _delete_week(self, year, week):
        self._delete_group(get_photos_by_week(self._db_conn, year, week))

    def _delete_year(self, year):
        self._delete_group(get_photos_by_year(self._db_conn, year))

    def _undo(self):
        try:
            path = restore_last(self._catalog_root, self._db_conn) if self._db_conn else None
            if path:
                self._reload()
            else:
                QMessageBox.information(self, tr("Kosz", "Trash"), tr("Kosz jest pusty", "Trash is empty"))
        except Exception as error:
            self._error(str(error))

    def _organize_photos(self):
        if not self._db_conn or self._busy():
            return
        dialog = QDialog(self)
        form = QFormLayout(dialog)
        dialog.setWindowTitle(tr("Plan porządkowania", "Organization plan"))
        scheme = QComboBox()
        for pl, en, key in [
            ("Rok / tydzień", "Year / week", "week"),
            ("Rok / miesiąc", "Year / month", "month"),
            ("Rok / miesiąc / dzień", "Year / month / day", "day"),
            ("Własny schemat", "Custom pattern", "custom"),
        ]:
            scheme.addItem(tr(pl, en), key)
        scheme.setCurrentIndex(max(0, scheme.findData(self._settings.value("scheme", "week"))))
        form.addRow(tr("Układ", "Layout"), scheme)
        custom = QLineEdit(self._settings.value("custom_scheme", "{year}/{month:02d}"))
        form.addRow(
            tr(
                "Własny: {year}, {month}, {day}, {week}, {iso_year}",
                "Custom: {year}, {month}, {day}, {week}, {iso_year}",
            ),
            custom,
        )
        mode = QComboBox()
        mode.addItem(tr("Kopiuj", "Copy"), "copy")
        mode.addItem(tr("Przenieś", "Move"), "move")
        form.addRow(tr("Operacja", "Operation"), mode)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec_() != QDialog.Accepted:
            return
        key = scheme.currentData()
        pattern = custom.text() if key == "custom" else key
        operation_mode = mode.currentData()
        self._settings.setValue("scheme", key)
        self._settings.setValue("custom_scheme", custom.text())
        root = str(self._catalog_root)
        db = self._db_path

        def plan_task(worker):
            conn = init_db(db)
            try:
                plan = plan_organization(root, conn, pattern, worker.isInterruptionRequested)
                for src, dst in plan:
                    managed_path(root, src)
                return plan
            finally:
                conn.close()

        def preview(plan):
            # Defer the next worker until this worker has fully finished.
            QTimer.singleShot(0, lambda: self._preview_plan(plan, operation_mode))

        self._run(plan_task, preview)

    def _preview_plan(self, plan, mode):
        if self._busy():
            QTimer.singleShot(30, lambda: self._preview_plan(plan, mode))
            return
        if not plan:
            QMessageBox.information(
                self, tr("Plan", "Plan"), tr("Brak plików do uporządkowania", "No files need organizing")
            )
            return
        message = QMessageBox(self)
        message.setWindowTitle(tr("Zatwierdź plan", "Approve plan"))
        message.setText(tr("Liczba operacji: ", "Operations: ") + str(len(plan)))
        message.setInformativeText(
            tr("Rozwiń szczegóły, aby sprawdzić ścieżki.", "Expand details to inspect paths.")
        )
        message.setDetailedText("\n".join(src + " → " + dst for src, dst in plan))
        message.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        message.setDefaultButton(QMessageBox.Cancel)
        if message.exec_() != QMessageBox.Ok:
            return
        root = str(self._catalog_root)
        db = self._db_path

        def operation(worker):
            conn = init_db(db)
            try:
                result = organize_photos(
                    root,
                    conn,
                    mode,
                    plan=plan,
                    cancelled=worker.isInterruptionRequested,
                    callback=worker.progress.emit,
                )
                sync_catalog(root, db, worker.isInterruptionRequested, worker.progress.emit)
                return result
            finally:
                conn.close()

        self._run(operation, lambda result: self._reload())

    def _selected_scheme(self):
        scheme = self._settings.value("scheme", "week")
        return self._settings.value("custom_scheme", "{year}/{month:02d}") if scheme == "custom" else scheme

    def _open_import_dialog(self):
        if not self._catalog_root or self._busy():
            return
        from gui.import_dialog import ImportDialog

        dialog = ImportDialog(self._catalog_root, self._db_conn, self)
        dialog.exec_()
        root = str(self._catalog_root)
        db = self._db_path
        scheme = self._selected_scheme()
        self._run(
            lambda w: finish_import(root, db, scheme, w.isInterruptionRequested, w.progress.emit),
            lambda result: self._reload(),
        )

    def _import_single_photo(self):
        if not self._catalog_root or self._busy():
            return
        from core.scanner import SUPPORTED_EXTENSIONS

        pattern = " ".join("*" + e + " *" + e.upper() for e in sorted(SUPPORTED_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(
            self, tr("Wybierz zdjęcia", "Choose photos"), "", f"Photos ({pattern})"
        )
        if not files:
            return
        root = str(self._catalog_root)
        db = self._db_path
        scheme = self._selected_scheme()

        def operation(worker):
            result = import_files(
                root, files, worker.isInterruptionRequested, worker.progress.emit, worker.stats.emit
            )
            finish_import(root, db, scheme, worker.isInterruptionRequested, worker.progress.emit)
            return result

        def completed(result):
            self._rescan_after_import = False
            self._reload()

        self._rescan_after_import = True
        self._run(operation, completed)

    def _duplicates(self):
        if not self._db_conn:
            return
        rows = self._db_conn.execute(
            "SELECT sha256, COUNT(*) FROM photos WHERE sha256 IS NOT NULL GROUP BY sha256 HAVING COUNT(*)>1"
        ).fetchall()
        details = []
        for digest, count in rows:
            details.append("SHA-256: " + digest)
            details.extend(
                row[0] for row in self._db_conn.execute("SELECT path FROM photos WHERE sha256=?", (digest,))
            )
        message = QMessageBox(self)
        message.setWindowTitle(tr("Duplikaty", "Duplicates"))
        message.setText(tr("Grupy identycznych zdjęć: ", "Identical photo groups: ") + str(len(rows)))
        message.setDetailedText("\n".join(details))
        message.exec_()

    def _backup(self):
        if not self._db_conn:
            return
        target, _ = QFileDialog.getSaveFileName(
            self, tr("Kopia zapasowa", "Backup"), "catalog-backup.zip", "ZIP (*.zip)"
        )
        if not target:
            return
        include = (
            QMessageBox.question(
                self,
                tr("Kopia zapasowa", "Backup"),
                tr(
                    "Dołączyć zdjęcia? Bez nich kopia zawiera bazę i ustawienia.",
                    "Include photos? Otherwise only the database and settings are saved.",
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )
        root = str(self._catalog_root)
        db = self._db_path
        settings = {key: self._settings.value(key) for key in self._settings.allKeys()}
        self._run(
            lambda w: backup_catalog(
                root, db, target, settings, include, w.isInterruptionRequested, w.progress.emit
            ),
            lambda result: QMessageBox.information(
                self, tr("Kopia zweryfikowana", "Backup verified"), result
            ),
        )

    def closeEvent(self, event):
        if self._busy():
            self._closing = True
            self._cancel()
            event.ignore()
            return
        if self._db_conn:
            self._db_conn.close()
            self._db_conn = None
        super().closeEvent(event)
