from unittest.mock import patch

import pytest

from core.gimp_bridge import find_gimp, open_in_gimp, prepare_for_gimp


def test_explicit_gimp_missing_does_not_fall_back(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTO_CATALOG_GIMP", str(tmp_path / "missing.exe"))
    with pytest.raises(FileNotFoundError):
        find_gimp()


def test_open_uses_original_absolute_path_without_shell(tmp_path, monkeypatch):
    path = tmp_path / "zdjęcie & test.jpg"
    path.write_bytes(b"original")
    monkeypatch.setenv("PYTHONHOME", "conflicting-runtime")
    with patch("core.gimp_bridge.find_gimp", return_value="gimp-3.exe"), patch(
        "core.gimp_bridge.subprocess.Popen"
    ) as launch:
        open_in_gimp(path)
    args, kwargs = launch.call_args
    assert args[0] == ["gimp-3.exe", "--", str(path.resolve())]
    assert "PYTHONHOME" not in kwargs["env"]
    assert not kwargs.get("shell")
    assert path.read_bytes() == b"original"


def test_missing_photo_never_launches(tmp_path):
    with patch("core.gimp_bridge.subprocess.Popen") as launch:
        with pytest.raises(FileNotFoundError):
            open_in_gimp(tmp_path / "missing.jpg")
    launch.assert_not_called()


def test_preview_button_tracks_navigation(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from gui.image_viewer import ImageViewer
    from gui.qt import QApplication
    from tests.test_reliability import photo

    app = QApplication.instance() or QApplication([])
    first = str(photo(tmp_path / "first.jpg"))
    second = str(photo(tmp_path / "second.jpg"))
    viewer = ImageViewer({"path": first}, [first, second])
    with patch("gui.gimp_opener.open_in_gimp") as launch:
        viewer._gimp_button.click()
        launch.assert_called_with(first)
        viewer._go_next()
        viewer._gimp_button.click()
        launch.assert_called_with(second)
    viewer.close()
    app.processEvents()


def test_raw_develops_full_16bit_and_reuses_cache(tmp_path, monkeypatch):
    import numpy as np
    import tifffile

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    source = tmp_path / "camera.NEF"
    source.write_bytes(b"camera-original")
    pixels = np.full((8, 12, 3), 32768, dtype=np.uint16)
    with patch("rawpy.imread") as read:
        read.return_value.__enter__.return_value.postprocess.return_value = pixels
        target = prepare_for_gimp(source)
        assert prepare_for_gimp(source) == target
        read.assert_called_once_with(str(source.resolve()))
        read.return_value.__enter__.return_value.postprocess.assert_called_once_with(
            use_camera_wb=True, output_bps=16, no_auto_bright=True
        )
    with tifffile.TiffFile(target) as image:
        assert image.pages[0].dtype == np.uint16
        assert image.pages[0].shape == (8, 12, 3)
        assert 34675 in image.pages[0].tags
    assert source.read_bytes() == b"camera-original"


def test_corrupt_raw_never_launches_gimp(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    source = tmp_path / "broken.nef"
    source.write_bytes(b"broken")
    with patch("core.gimp_bridge.find_gimp", return_value="gimp-3.exe"), patch(
        "core.gimp_bridge.subprocess.Popen"
    ) as launch:
        with pytest.raises(ValueError, match="Nie udało się wywołać RAW"):
            open_in_gimp(source)
    launch.assert_not_called()
    assert not list((tmp_path / "cache").rglob("*.tmp"))


def test_raw_dialog_reports_error_and_keeps_event_loop_responsive(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from gui.gimp_opener import open_photo
    from gui.qt import QApplication, QTimer

    app = QApplication.instance() or QApplication([])
    calls = []
    timer = QTimer()
    timer.timeout.connect(lambda: calls.append(True))
    timer.start(1)

    def fail(path):
        import time

        time.sleep(0.05)
        raise ValueError("RAW decode failed")

    with patch("gui.gimp_opener.open_in_gimp", side_effect=fail), patch(
        "gui.gimp_opener.QMessageBox.warning"
    ) as warning:
        open_photo(None, str(tmp_path / "broken.nef"))
    timer.stop()
    assert calls
    assert warning.call_args.args[2] == "RAW decode failed"
    app.processEvents()
