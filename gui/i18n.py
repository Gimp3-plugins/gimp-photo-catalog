from gui.settings import settings


def tr(pl, en):
    return en if settings().value("language", "pl") == "en" else pl
