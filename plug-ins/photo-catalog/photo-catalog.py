#!/usr/bin/env python3
"""GIMP 3 entry point. Qt runs separately from GIMP's GTK/Python runtime."""

import os
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gimp", "3.0")
from gi.repository import Gimp, GLib, GObject  # noqa: E402


class PhotoCatalog(Gimp.PlugIn):
    def do_set_i18n(self, procedure_name):
        return False, None, None

    def do_query_procedures(self):
        return ["plug-in-photo-catalog"]

    def do_create_procedure(self, name):
        if name != "plug-in-photo-catalog":
            return None
        procedure = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.run, None)
        procedure.add_enum_argument(
            "run-mode", "Run mode", "Run mode", Gimp.RunMode,
            Gimp.RunMode.INTERACTIVE, GObject.ParamFlags.READWRITE,
        )
        procedure.set_menu_label("Katalog zdjęć…")
        procedure.add_menu_path("<Image>/File")
        procedure.set_documentation("Katalog zdjęć z otwieraniem w GIMP", "Pełny katalog: import, EXIF, filtry, kosz i kopie.", name)
        procedure.set_attribution("Marek Zettel", "Marek Zettel", "2026")
        return procedure

    def run(self, procedure, config, data):
        try:
            executable = Path(__file__).resolve().parent / "app" / "KatalogZdjec" / "KatalogZdjec.exe"
            if not executable.is_file():
                raise FileNotFoundError("Brak aplikacji katalogu. Uruchom install.ps1 z pełnego pakietu wtyczki.")
            environment = os.environ.copy()
            environment["PHOTO_CATALOG_GIMP_PID"] = str(Gimp.getpid())
            for key in ("PYTHONHOME", "PYTHONPATH", "GI_TYPELIB_PATH", "GTK_PATH", "GTK_DATA_PREFIX", "GDK_PIXBUF_MODULE_FILE"):
                environment.pop(key, None)
            # Do not let GIMP's DLLs override the companion application's Qt DLLs.
            environment["PATH"] = os.pathsep.join(
                part for part in environment.get("PATH", "").split(os.pathsep)
                if "gimp" not in part.lower()
            )
            gimp_bin = Path(sys.executable).parent
            if (gimp_bin / "gimp-3.exe").is_file():
                environment["PHOTO_CATALOG_GIMP"] = str(gimp_bin / "gimp-3.exe")
            subprocess.Popen([str(executable)], cwd=str(executable.parent), env=environment)
            return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)
        except (OSError, ValueError) as error:
            return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(error)))


if __name__ == "__main__":
    Gimp.main(PhotoCatalog.__gtype__, sys.argv)
