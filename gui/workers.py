from gui.qt import QThread, pyqtSignal


class TaskWorker(QThread):
    progress = pyqtSignal(int, int, str)
    stats = pyqtSignal(object, object, float)
    result = pyqtSignal(object)
    error = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self.operation = operation

    def run(self):
        try:
            result = self.operation(self)
            if self.isInterruptionRequested():
                self.cancelled.emit()
            else:
                self.result.emit(result)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as error:
            self.error.emit(str(error))
