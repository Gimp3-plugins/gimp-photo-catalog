"""Semantic colors and native Qt styling shared across the application."""

from pathlib import Path

from gui.qt import QApplication, QColor, QFont, QFontDatabase, QPalette

LIGHT = {
    "background": "#F4F6FA",
    "surface": "#FFFFFF",
    "sidebar": "#F8FAFC",
    "canvas": "#EDF1F7",
    "text": "#19253B",
    "muted": "#56657A",
    "border": "#CAD3DF",
    "divider": "#E3E8F0",
    "accent": "#245BD7",
    "accent_hover": "#194BC2",
    "accent_soft": "#EAF0FF",
    "on_accent": "#FFFFFF",
    "hover": "#EDF2FA",
    "disabled": "#67758A",
    "danger": "#B42336",
    "danger_soft": "#FFF0F1",
}
DARK = {
    "background": "#111722",
    "surface": "#1A2331",
    "sidebar": "#151D29",
    "canvas": "#111924",
    "text": "#EFF3FA",
    "muted": "#AFBCD0",
    "border": "#526278",
    "divider": "#303D50",
    "accent": "#8AB4FF",
    "accent_hover": "#ADCAFF",
    "accent_soft": "#243B61",
    "on_accent": "#12213B",
    "hover": "#26344A",
    "disabled": "#8F9CB0",
    "danger": "#FFA1AB",
    "danger_soft": "#422634",
}


def colors():
    app = QApplication.instance()
    return DARK if app and app.property("theme_mode") == "dark" else LIGHT


def _apply(app, dark):
    c = DARK if dark else LIGHT
    app.setProperty("theme_mode", "dark" if dark else "light")
    app.setStyle("Fusion")
    # The offscreen Qt backend has no Windows font enumeration. Load the native
    # OS font if necessary; the font is never copied or redistributed.
    if not QFontDatabase.families():
        for name in ("segoeui.ttf", "segoeuib.ttf"):
            path = Path("C:/Windows/Fonts") / name
            if path.exists():
                QFontDatabase.addApplicationFont(str(path))
    font = QFont("Segoe UI" if "Segoe UI" in QFontDatabase.families() else "Sans Serif", 10)
    app.setFont(font)
    palette = QPalette()
    for role, key in (
        (QPalette.Window, "background"),
        (QPalette.WindowText, "text"),
        (QPalette.Base, "surface"),
        (QPalette.AlternateBase, "sidebar"),
        (QPalette.Text, "text"),
        (QPalette.Button, "surface"),
        (QPalette.ButtonText, "text"),
        (QPalette.Highlight, "accent"),
        (QPalette.HighlightedText, "on_accent"),
        (QPalette.ToolTipBase, "surface"),
        (QPalette.ToolTipText, "text"),
        (QPalette.Link, "accent"),
    ):
        palette.setColor(role, QColor(c[key]))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        palette.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    app.setPalette(palette)
    theme = "dark" if dark else "light"
    assets = (Path(__file__).resolve().parent.parent / "resources" / "ui").as_posix()
    app.setStyleSheet(f"""
        QWidget {{ color:{c["text"]}; }}
        QMainWindow, QDialog {{ background:{c["background"]}; }}
        QWidget#AppHeader {{ background:{c["surface"]}; border-bottom:1px solid {c["divider"]}; }}
        QWidget#Sidebar {{ background:{c["sidebar"]}; border-right:1px solid {c["divider"]}; }}
        QWidget#Gallery, QWidget#EmptyState {{ background:{c["background"]}; }}
        QLabel {{ background:transparent; border:0; }}
        QLabel#AppTitle {{ font-size:18px; font-weight:600; }}
        QLabel#PageTitle {{ font-size:24px; font-weight:600; }}
        QLabel#SectionTitle {{ font-size:11px; font-weight:600; color:{c["muted"]}; padding-top:12px; }}
        QLabel#Muted, QLabel#Hint {{ color:{c["muted"]}; }}
        QLabel#Hint {{ font-size:12px; }}
        QLabel#FieldLabel {{ font-size:12px; font-weight:600; color:{c["muted"]}; }}
        QLabel#Badge {{ background:{c["accent_soft"]}; color:{c["accent"]}; border-radius:10px; padding:4px 10px; font-size:12px; }}
        QLabel#EmptyTitle {{ font-size:22px; font-weight:600; }}
        QLabel#Error {{ color:{c["danger"]}; }}
        QFrame#FilterPanel, QFrame#DialogCard {{ background:{c["surface"]}; border:1px solid {c["divider"]}; border-radius:10px; }}
        QLineEdit, QComboBox, QSpinBox {{ background:{c["surface"]}; border:1px solid {c["border"]}; border-radius:7px; padding:7px 10px; min-height:20px; selection-background-color:{c["accent"]}; selection-color:{c["on_accent"]}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border:2px solid {c["accent"]}; padding:6px 9px; }}
        QLineEdit[invalid="true"] {{ border:2px solid {c["danger"]}; padding:6px 9px; }}
        QComboBox {{ padding-right:28px; }}
        QComboBox::drop-down {{ border:0; width:24px; }}
        QComboBox::down-arrow {{ image:url("{assets}/down-{theme}.svg"); width:16px; height:16px; }}
        QSpinBox {{ padding-right:28px; }}
        QSpinBox::up-button {{ subcontrol-origin:border; subcontrol-position:top right; width:22px; height:18px; border-left:1px solid {c["divider"]}; }}
        QSpinBox::down-button {{ subcontrol-origin:border; subcontrol-position:bottom right; width:22px; height:18px; border-left:1px solid {c["divider"]}; }}
        QSpinBox::up-arrow {{ image:url("{assets}/up-{theme}.svg"); width:12px; height:12px; }}
        QSpinBox::down-arrow {{ image:url("{assets}/down-{theme}.svg"); width:12px; height:12px; }}
        QComboBox QAbstractItemView {{ background:{c["surface"]}; border:1px solid {c["border"]}; selection-background-color:{c["accent_soft"]}; selection-color:{c["text"]}; padding:4px; }}
        QPushButton {{ background:{c["surface"]}; border:1px solid {c["border"]}; border-radius:7px; padding:8px 14px; min-height:20px; font-weight:500; }}
        QPushButton:hover {{ background:{c["hover"]}; border-color:{c["accent"]}; }}
        QPushButton:pressed {{ background:{c["accent_soft"]}; }}
        QPushButton:focus {{ border:2px solid {c["accent"]}; padding:7px 13px; }}
        QPushButton:disabled {{ background:{c["sidebar"]}; color:{c["disabled"]}; border-color:{c["divider"]}; }}
        QPushButton#Primary {{ background:{c["accent"]}; color:{c["on_accent"]}; border-color:{c["accent"]}; font-weight:600; }}
        QPushButton#Primary:hover {{ background:{c["accent_hover"]}; }}
        QPushButton#Primary:focus {{ border:2px solid {c["text"]}; }}
        QPushButton#Primary:disabled {{ background:{c["divider"]}; border-color:{c["divider"]}; color:{c["disabled"]}; }}
        QPushButton#Nav {{ text-align:left; background:transparent; border:1px solid transparent; padding:10px 12px; }}
        QPushButton#Nav:hover {{ background:{c["hover"]}; }}
        QPushButton#Nav:checked {{ background:{c["accent_soft"]}; color:{c["accent"]}; font-weight:600; }}
        QPushButton#Nav:focus {{ border-color:{c["accent"]}; }}
        QPushButton#Danger {{ color:{c["danger"]}; }}
        QPushButton#Danger:hover {{ background:{c["danger_soft"]}; border-color:{c["danger"]}; }}
        QCheckBox {{ spacing:8px; padding:6px 0; }}
        QCheckBox:focus {{ outline:2px solid {c["accent"]}; }}
        QTreeWidget#FolderTree {{ background:transparent; border:0; outline:0; }}
        QTreeWidget#FolderTree::item {{ min-height:28px; padding:4px; border-radius:5px; }}
        QTreeWidget#FolderTree::item:hover {{ background:{c["hover"]}; }}
        QTreeWidget#FolderTree::item:selected {{ background:{c["accent_soft"]}; color:{c["text"]}; }}
        QTreeWidget#FolderTree::item:focus {{ border:1px solid {c["accent"]}; }}
        QListView#PhotoGrid {{ background:transparent; border:0; outline:0; }}
        QListWidget, QTreeWidget {{ background:{c["surface"]}; border:1px solid {c["divider"]}; border-radius:7px; padding:6px; }}
        QListWidget::item {{ padding:12px; border-radius:5px; }}
        QListWidget::item:selected {{ background:{c["accent_soft"]}; color:{c["text"]}; }}
        QHeaderView::section {{ background:{c["sidebar"]}; color:{c["muted"]}; border:0; border-bottom:1px solid {c["divider"]}; padding:8px; }}
        QMenuBar {{ background:{c["surface"]}; padding:3px 8px; }}
        QMenuBar::item {{ padding:5px 10px; background:transparent; border-radius:4px; }}
        QMenuBar::item:selected {{ background:{c["hover"]}; }}
        QMenu {{ background:{c["surface"]}; border:1px solid {c["border"]}; padding:5px; }}
        QMenu::item {{ padding:8px 24px; border-radius:4px; }}
        QMenu::item:selected {{ background:{c["accent_soft"]}; color:{c["text"]}; }}
        QMenu::separator {{ height:1px; background:{c["divider"]}; margin:4px 8px; }}
        QStatusBar {{ background:{c["surface"]}; border-top:1px solid {c["divider"]}; min-height:30px; padding:2px 12px; }}
        QStatusBar::item {{ border:0; }}
        QProgressBar {{ background:{c["canvas"]}; border:0; border-radius:4px; text-align:center; min-height:16px; }}
        QProgressBar::chunk {{ background:{c["accent"]}; border-radius:4px; }}
        QScrollBar:vertical {{ background:transparent; width:12px; margin:2px; }}
        QScrollBar::handle:vertical {{ background:{c["border"]}; border-radius:4px; min-height:30px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
        QSplitter::handle {{ background:{c["divider"]}; width:1px; }}
        QSlider::groove:horizontal {{ height:4px; background:{c["border"]}; border-radius:2px; }}
        QSlider::sub-page:horizontal {{ background:{c["accent"]}; border-radius:2px; }}
        QSlider::handle:horizontal {{ background:{c["surface"]}; border:2px solid {c["accent"]}; width:12px; height:12px; border-radius:7px; margin:-6px 0; }}
        QSlider::handle:horizontal:focus {{ border-color:{c["text"]}; }}
        QScrollArea#FilterScroll {{ background:transparent; border:0; }}
        QScrollArea#ImageStage {{ background:{c["canvas"]}; border:0; border-radius:10px; }}
        QToolTip {{ background:{c["surface"]}; color:{c["text"]}; border:1px solid {c["border"]}; padding:6px; }}
    """)


def apply_dark_theme(app):
    _apply(app, True)


def apply_light_theme(app):
    _apply(app, False)


def system_is_dark(fallback_palette):
    import os

    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            ) as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except OSError:
            pass
    return fallback_palette.color(QPalette.Window).lightness() < 128
