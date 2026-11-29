"""End-to-end check: a real isolated GIMP launches and closes its companion."""

import os
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GIMP = Path(os.environ["LOCALAPPDATA"]) / "Programs/GIMP 3/bin/gimp-console-3.exe"

with tempfile.TemporaryDirectory(prefix="gimp-shutdown-") as temporary:
    base = Path(temporary)
    profile = base / "profile"
    photos = base / "photos"
    photos.mkdir()
    Image.new("RGB", (32, 48), "blue").save(photos / "test.jpg")
    settings = base / "settings.ini"
    settings.write_text(f"[General]\ncatalog_root={photos.as_posix()}\n", encoding="utf-8")
    log = base / "startup.log"
    environment = os.environ.copy()
    environment.pop("PHOTO_CATALOG_SMOKE", None)
    environment["GIMP3_DIRECTORY"] = str(profile)
    environment["PHOTO_CATALOG_SETTINGS"] = str(settings)
    environment["PHOTO_CATALOG_DIAGNOSTICS"] = str(log)
    environment["QT_QPA_PLATFORM"] = "offscreen"
    subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(ROOT / "install.ps1"), "-GimpProfile", str(profile)],
        check=True, capture_output=True,
    )
    script = base / "check.py"
    script.write_text(
        "from gi.repository import Gimp\nimport time\nfrom pathlib import Path\n"
        "p = Gimp.get_pdb().lookup_procedure('plug-in-photo-catalog')\n"
        "assert p is not None\n"
        "assert p.run(p.create_config()).index(0) == Gimp.PDBStatusType.SUCCESS\n"
        f"log = Path({str(log)!r})\n"
        "deadline = time.monotonic() + 20\n"
        "while time.monotonic() < deadline:\n"
        "    content = log.read_text() if log.exists() else ''\n"
        "    if 'event-loop-start' in content: break\n"
        "    time.sleep(.1)\n"
        "else: raise AssertionError('Catalog failed to start')\n"
        "assert 'exit=' not in content\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [str(GIMP), "--new-instance", "--no-data", "--no-fonts", "--no-splash",
         "--batch-interpreter=python-fu-eval", "--batch", f"exec(open({str(script)!r}).read())", "--quit"],
        env=environment, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        content = log.read_text() if log.exists() else ""
        if "exit=0" in content:
            break
        time.sleep(.1)
    else:
        raise AssertionError(f"Catalog did not close after GIMP quit: {content}")
    print("PASS: actual GIMP 3 launched the installed companion; companion exited normally after GIMP quit")
