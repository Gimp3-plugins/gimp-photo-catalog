import subprocess
import sys

import pytest

from core.host_process import HostProcess, ensure_host_running, host_from_environment


def test_tracks_specific_host_until_exit(monkeypatch):
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    host = HostProcess(process.pid)
    try:
        assert host.is_running()
        monkeypatch.setenv("PHOTO_CATALOG_GIMP_PID", str(process.pid))
        ensure_host_running()
        process.terminate()
        process.wait(timeout=5)
        assert not host.is_running()
        with pytest.raises(InterruptedError):
            ensure_host_running()
    finally:
        host.close()
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


def test_standalone_has_no_host(monkeypatch):
    monkeypatch.delenv("PHOTO_CATALOG_GIMP_PID", raising=False)
    assert host_from_environment() is None
    ensure_host_running()


def test_invalid_host_configuration_is_ignored(monkeypatch):
    monkeypatch.setenv("PHOTO_CATALOG_GIMP_PID", "invalid")
    assert host_from_environment() is None


def test_closed_host_never_restarts_gimp(tmp_path):
    from unittest.mock import patch

    from core.gimp_bridge import open_in_gimp

    with patch("core.host_process.ensure_host_running", side_effect=InterruptedError), patch(
        "core.gimp_bridge.subprocess.Popen"
    ) as launch:
        with pytest.raises(InterruptedError):
            open_in_gimp(tmp_path / "photo.nef")
    launch.assert_not_called()
