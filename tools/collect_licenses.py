"""Collect dependency notices from the exact packages used for the Windows build."""

import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "vendor"))
destination = root / "dist/KatalogZdjec/_internal/licenses"
destination.mkdir(parents=True, exist_ok=True)
packages = ["Pillow", "numpy", "PySide6", "PySide6_Essentials", "shiboken6", "pywin32", "lxml",
            "PyInstaller", "rawpy", "tifffile"]
lines = ["# Third-party notices", "", "The application and GIMP entry point use the MIT license in LICENSE.",
         "Bundled dependencies retain their respective licenses. Texts supplied by the installed",
         "distributions are included in `_internal/licenses`. Shared libraries remain separate files",
         "and can be replaced with compatible versions; source and build scripts are public.", "",
         "| Package | Version | Package/source information |", "|---|---|---|"]
for name in packages:
    package = distribution(name)
    lines.append(f"| {name} | {package.version} | https://pypi.org/project/{name}/{package.version}/ |")
    for relative in package.files or []:
        parts = [part.lower() for part in relative.parts]
        basename = relative.name.lower()
        if "licenses" not in parts and not basename.startswith(("license", "copying", "copyright", "notice")):
            continue
        source = Path(package.locate_file(relative))
        if source.is_file():
            safe = Path(*[part for part in relative.parts if part not in ("..", ".")])
            target = destination / name / safe
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.is_file():
    shutil.copy2(python_license, destination / "Python-LICENSE.txt")
shutil.copytree(root / "licenses", destination / "Qt-open-source", dirs_exist_ok=True)
lines.extend(["", "ExifRead 3.5.1: BSD license in `_internal/licenses/ExifRead-LICENSE`.",
              "rawpy includes LibRaw, whose LGPL 2.1 text is included with rawpy's notices.",
              "PySide6/Qt and shiboken6 are distributed under their open-source LGPL terms;",
              "the LGPL v3 and GPL v3 texts are included. See https://code.qt.io/cgit/ for source.",
              "Python and the PyInstaller bootloader include their own license notices.", ""])
(root / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines), encoding="utf-8")
print("Collected third-party notices and license texts")
