import os
import time
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from core.database import get_photo_by_path  # noqa: E402
from gui.image_viewer import ImageViewer  # noqa: E402
from gui.import_dialog import ImportDialog  # noqa: E402
from gui.main_window import MainWindow  # noqa: E402
from gui.qt import QApplication, QEvent, QSettings, Qt  # noqa: E402
from tests.test_reliability import photo  # noqa: E402


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    return application


def pump(app, predicate, timeout=8):
    end = time.monotonic() + timeout
    while not predicate() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    assert predicate(), "Qt task timed out"
    app.processEvents()


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_CATALOG_SETTINGS", str(tmp_path / "settings.ini"))


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_CATALOG_SETTINGS", str(tmp_path / "settings.ini"))
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "settings"))
    with patch.object(MainWindow, "_restore_or_prompt"):
        widget = MainWindow()
        app.processEvents()
    yield widget
    if widget._busy():
        widget._cancel()
        pump(app, lambda: not widget._busy())
    widget.close()
    app.processEvents()


def test_window_scan_and_language(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    assert window._thumb_grid.photo_model.rowCount() == 1
    window._language("en")
    assert window.windowTitle() == "Photo Catalog"
    assert window._thumb_grid.photo_model.rowCount() == 1
    window._language("pl")
    assert window.windowTitle() == "Katalog zdjęć"


def test_delete_failure_does_not_advance_viewer(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    path = photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    record = get_photo_by_path(window._db_conn, path)
    viewer = ImageViewer(record, [str(path)], window._db_conn, window)
    with patch.object(window, "_delete_photo", return_value=False):
        viewer._delete_current()
    assert viewer._all_paths == [str(path)]
    viewer.close()


def test_trash_through_gui_keeps_documents(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    path = photo(root / "photo.jpg")
    document = root / "document.txt"
    document.write_text("keep")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    assert window._delete_photo(str(path), confirmed=True)
    assert document.exists() and not path.exists()
    window._undo()
    assert path.exists()
    assert window._thumb_grid.photo_model.rowCount() == 1


def test_worker_cancel_keeps_window_alive(window, app):
    started = []

    def operation(worker):
        started.append(True)
        while not worker.isInterruptionRequested():
            time.sleep(0.005)
        raise InterruptedError()

    window._run(operation, lambda value: None)
    pump(app, lambda: bool(started))
    window._cancel()
    pump(app, lambda: window._worker is None)
    assert window.centralWidget().isEnabled()


def test_close_waits_for_worker(window, app):
    def operation(worker):
        while not worker.isInterruptionRequested():
            time.sleep(0.005)
        raise InterruptedError()

    window._run(operation, lambda value: None)
    window.close()
    pump(app, lambda: window._worker is None)
    assert window._db_conn is None


def test_import_dialog_controls(app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    with patch("gui.import_dialog.find_removable_devices", return_value=[]):
        dialog = ImportDialog(root)
    assert not dialog.start.isEnabled()
    dialog.sources = [str(tmp_path / "source")]
    dialog.refresh_controls()
    assert dialog.start.isEnabled()
    dialog.reject()


def test_viewer_navigation_and_rotation(window, app, tmp_path):
    from gui.qt import QKeyEvent

    root = tmp_path / "catalog"
    root.mkdir()
    first = photo(root / "a.jpg", orientation=6)
    second = photo(root / "b.jpg", "blue")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    viewer = ImageViewer(
        get_photo_by_path(window._db_conn, first), [str(first), str(second)], window._db_conn, window
    )
    assert viewer._base_pixmap.height() > viewer._base_pixmap.width()
    viewer.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
    assert viewer._current_path == str(second)
    viewer._rotate_right()
    assert get_photo_by_path(window._db_conn, second)["rotation"] == 90
    viewer.close()


def test_delete_year_preserves_non_photo_files(window, app, tmp_path):
    from gui.qt import QMessageBox

    root = tmp_path / "catalog"
    root.mkdir()
    year = root / "2024"
    year.mkdir()
    path = photo(year / "photo.jpg")
    document = year / "notes.txt"
    document.write_text("keep")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        window._delete_year(2024)
    pump(app, lambda: window._worker is None)
    assert document.read_text() == "keep"
    assert not path.exists()
    assert not get_photo_by_path(window._db_conn, path)


def test_empty_state_explains_first_action(window, app):
    window.show()
    app.processEvents()
    assert window._gallery_stack.currentWidget() is window._empty_page
    assert window._empty_primary.isEnabled()
    assert not window._import_button.isEnabled()
    assert not window._organize_btn.isEnabled()


def test_invalid_date_keeps_results_and_shows_inline_error(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    window.show()
    window.date_from.setText("2026-99-12")
    window._search()
    app.processEvents()
    assert window._thumb_grid.photo_model.rowCount() == 1
    assert window._filter_error.isVisible()
    assert window.date_from.property("invalid") is True
    assert window._filter_panel.isVisible()
    assert window.date_from.hasFocus()


def test_gallery_keyboard_open_and_thumbnail_resize(window, app, tmp_path):
    from gui.qt import QKeyEvent

    root = tmp_path / "catalog"
    root.mkdir()
    path = photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    grid = window._thumb_grid
    index = grid.photo_model.index(0)
    grid.setCurrentIndex(index)
    selected = []
    grid.photo_selected.disconnect()
    grid.photo_selected.connect(selected.append)
    grid.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    assert selected == [str(path)]
    original = grid.gridSize().width()
    window._size_slider.setValue(220)
    assert grid.gridSize().width() > original
    assert int(window._settings.value("thumbnail_size")) == 220


def test_favorites_navigation_and_no_results_action(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    window._show_library(True)
    assert window._thumb_grid.photo_model.rowCount() == 0
    assert window._empty_kind == "filtered"
    window._empty_action()
    assert window._thumb_grid.photo_model.rowCount() == 1
    assert not window.favorites.isChecked()


def test_compact_layout_keeps_controls_accessible(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    window.resize(900, 640)
    window.show()
    window._filter_button.click()
    app.processEvents()
    assert window.width() == 900 and window.height() == 640
    assert window._filter_panel.widget().height() >= window._filter_panel.widget().minimumSizeHint().height()
    assert window.query.width() > 100
    window.camera.setText("No matches")
    window._search()
    app.processEvents()
    assert not window._filter_panel.isVisible()
    assert window._empty_kind == "filtered"


def test_no_gps_disables_map_with_explanation(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    path = photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    viewer = ImageViewer(get_photo_by_path(window._db_conn, path), [str(path)], window._db_conn, window)
    assert not viewer._map_btn.isEnabled()
    assert viewer._map_btn.toolTip()
    viewer.close()


def test_outline_icons_render_in_both_themes(window, app):
    from gui.icons import PATHS, icon

    for theme in ("light", "dark"):
        window._set_theme(theme)
        for name in PATHS:
            assert not icon(name).isNull(), (theme, name)


def test_theme_text_contrast():
    from gui.themes import DARK, LIGHT

    def luminance(hex_value):
        channels = [int(hex_value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        channels = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in channels]
        return sum(x * w for x, w in zip(channels, (0.2126, 0.7152, 0.0722)))

    def ratio(a, b):
        first, second = sorted((luminance(a), luminance(b)))
        return (second + 0.05) / (first + 0.05)

    for palette in (LIGHT, DARK):
        for foreground in ("text", "muted"):
            for background in ("background", "surface", "sidebar"):
                assert ratio(palette[foreground], palette[background]) >= 4.5
        assert ratio(palette["on_accent"], palette["accent"]) >= 4.5


def test_language_change_preserves_search_context(window, app, tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    window.query.setText("photo")
    window._size_slider.setValue(200)
    window._search()
    window._language("en")
    assert window.query.text() == "photo"
    assert window._size_slider.value() == 200
    assert window._thumb_grid.photo_model.rowCount() == 1
    assert window.windowTitle() == "Photo Catalog"


def test_single_click_opens_selected_photo(window, app, tmp_path):
    try:
        from PyQt5.QtTest import QTest
    except ImportError:
        from PySide6.QtTest import QTest
    root = tmp_path / "catalog"
    root.mkdir()
    path = photo(root / "photo.jpg")
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    window.show()
    app.processEvents()
    grid = window._thumb_grid
    grid.photo_selected.disconnect()
    selected = []
    grid.photo_selected.connect(selected.append)
    position = grid.visualRect(grid.photo_model.index(0)).center()
    QTest.mouseClick(grid.viewport(), Qt.LeftButton, Qt.NoModifier, position)
    assert selected == [str(path)]


@pytest.mark.parametrize("dimensions", [(3600, 1200), (1200, 3600)])
def test_large_preview_fits_application_and_resize(window, app, tmp_path, dimensions):
    from PIL import Image

    root = tmp_path / "catalog"
    root.mkdir()
    path = root / "large.jpg"
    Image.new("RGB", dimensions, "blue").save(path)
    window._open_catalog(str(root))
    pump(app, lambda: window._worker is None)
    window.resize(1100, 740)
    window.show()
    app.processEvents()
    viewer = ImageViewer(get_photo_by_path(window._db_conn, path), [str(path)], window._db_conn, window)
    viewer.show()
    for _ in range(6):
        app.processEvents()
    assert not viewer._sidebar.isVisible()
    assert viewer.size() == window.size()
    for size in ((1100, 740), (960, 680)):
        viewer.resize(*size)
        for _ in range(6):
            app.processEvents()
        picture = viewer._image_label.pixmap().size()
        area = viewer._scroll.viewport().size()
        assert picture.width() <= area.width() and picture.height() <= area.height()
        assert min(area.width() - picture.width(), area.height() - picture.height()) <= 2
        assert abs(picture.width() / picture.height() - dimensions[0] / dimensions[1]) < 0.02
    viewer._info_button.click()
    for _ in range(6):
        app.processEvents()
    assert viewer._sidebar.isVisible()
    picture = viewer._image_label.pixmap().size()
    area = viewer._scroll.viewport().size()
    assert picture.width() <= area.width() and picture.height() <= area.height()
    viewer.reject()
