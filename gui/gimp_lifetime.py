"""Close the companion gracefully when the GIMP instance that launched it exits."""

from core.host_process import host_from_environment
from gui.qt import QDialog, QTimer


def watch_gimp(app, window):
    host = host_from_environment()
    if host is None:
        return None
    timer = QTimer(window)
    timer.setInterval(500)

    def check():
        if host.is_running():
            return
        app.setProperty("gimpClosing", True)
        if window._busy():
            window._cancel()
            return
        for widget in app.topLevelWidgets():
            worker = getattr(widget, "worker", None)
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                return
        # End preview/message/file dialogs before leaving their nested loops.
        for widget in app.topLevelWidgets():
            if isinstance(widget, QDialog):
                widget.reject()
        window.close()
        app.quit()
        timer.stop()

    timer.timeout.connect(check)
    app.aboutToQuit.connect(host.close)
    timer.start()
    return timer
