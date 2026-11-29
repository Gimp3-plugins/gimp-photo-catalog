"""Track the specific GIMP process, retaining a handle to avoid PID reuse."""

import os


class HostProcess:
    def __init__(self, pid):
        self.pid = pid
        self.handle = None
        self.missing = False
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            self.kernel.OpenProcess.restype = wintypes.HANDLE
            self.kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            self.kernel.WaitForSingleObject.restype = wintypes.DWORD
            self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.kernel.CloseHandle.restype = wintypes.BOOL
            self.handle = self.kernel.OpenProcess(0x00100000, False, pid)
            self.missing = not self.handle and ctypes.get_last_error() == 87

    def is_running(self):
        if os.name == "nt":
            if self.missing:
                return False
            if self.handle:
                return self.kernel.WaitForSingleObject(self.handle, 0) != 0
            # Access denied does not mean the process has exited.
            return True
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
        return True

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def host_from_environment():
    try:
        pid = int(os.environ.get("PHOTO_CATALOG_GIMP_PID", "0"))
    except ValueError:
        return None
    return HostProcess(pid) if pid > 0 else None


def ensure_host_running():
    host = host_from_environment()
    if host is not None:
        try:
            if not host.is_running():
                raise InterruptedError("GIMP został zamknięty.")
        finally:
            host.close()
