from gui.qt import QLabel, QSizePolicy, Qt


class ElidedLabel(QLabel):
    """Keep paths and progress messages from widening the window."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self.setText(text)

    def setText(self, text):
        self._full_text = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        super().setText(self.fontMetrics().elidedText(text, Qt.ElideMiddle, max(30, self.width())))

    def resizeEvent(self, event):
        self.setText(self._full_text)
        super().resizeEvent(event)
