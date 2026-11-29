from datetime import date

from gui.i18n import tr
from gui.qt import QAction, QMenu, Qt, QTreeWidget, QTreeWidgetItem, pyqtSignal


def _week_label(year, week):
    monday = date.fromisocalendar(year, week, 1)
    sunday = date.fromisocalendar(year, week, 7)
    cross_year = monday.year != sunday.year
    if cross_year:
        date_range = f"{monday.strftime('%d.%m.%y')} – {sunday.strftime('%d.%m.%y')}"
        label = f"{tr('Tydzień', 'Week')} {week:02d}   {date_range}  ⚑"
        tooltip = (
            tr("Tydzień na przełomie roku:\n", "Week across years:\n")
            + f"{monday.strftime('%d.%m.%Y')} (pon) – {sunday.strftime('%d.%m.%Y')}"
        )
    else:
        date_range = f"{monday.strftime('%d.%m')} – {sunday.strftime('%d.%m')}"
        label = f"{tr('Tydzień', 'Week')} {week:02d}   {date_range}"
        tooltip = f"{monday.strftime('%d.%m.%Y')} (pon) – {sunday.strftime('%d.%m.%Y')}"
    return label, tooltip


class FolderTree(QTreeWidget):
    week_selected = pyqtSignal(int, int)
    week_delete_requested = pyqtSignal(int, int)  # (year, week)
    year_delete_requested = pyqtSignal(int)  # year

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderLabel(tr("Katalog", "Catalog"))
        self.currentItemChanged.connect(lambda item, previous: self._on_item_clicked(item, 0))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._year_items = {}

    def populate(self, weeks):
        current = self.currentItem()
        selected = current.data(0, Qt.UserRole) if current else None
        expanded = {year: item.isExpanded() for year, item in self._year_items.items()}
        self.blockSignals(True)
        try:
            self.clear()
            self._year_items = {}
            for year, week in sorted(weeks):
                if year not in self._year_items:
                    year_item = QTreeWidgetItem(self, [str(year)])
                    year_item.setData(0, Qt.UserRole, ("year", year))
                    self._year_items[year] = year_item
                    year_item.setExpanded(expanded.get(year, True))
                label, tooltip = _week_label(year, week)
                item = QTreeWidgetItem(self._year_items[year], [label])
                item.setToolTip(0, tooltip)
                item.setData(0, Qt.UserRole, ("week", year, week))
                if selected == ("week", year, week):
                    self.setCurrentItem(item)
        finally:
            self.blockSignals(False)

    def _on_item_clicked(self, item, column):
        if item is None:
            return
        data = item.data(0, Qt.UserRole)
        if data and data[0] == "week":
            _, year, week = data
            self.week_selected.emit(year, week)

    def _show_context_menu(self, pos):
        item = self.itemAt(pos)
        if not item:
            return
        data = item.data(0, Qt.UserRole)
        if not data:
            return

        menu = QMenu(self)
        if data[0] == "week":
            _, year, week = data
            act = QAction(tr("Przenieś tydzień do kosza", "Trash week") + f" {week:02d}/{year}", self)
            act.triggered.connect(lambda: self.week_delete_requested.emit(year, week))
            menu.addAction(act)
        elif data[0] == "year":
            _, year = data
            act = QAction(tr("Przenieś rok do kosza", "Trash year") + f" {year}", self)
            act.triggered.connect(lambda: self.year_delete_requested.emit(year))
            menu.addAction(act)

        menu.exec_(self.mapToGlobal(pos))
