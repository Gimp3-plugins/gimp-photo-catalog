"""Integration check against a temporary GIMP profile, never the user's library."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GIMP = Path(os.environ["LOCALAPPDATA"]) / "Programs/GIMP 3/bin/gimp-console-3.exe"


def main():
    with tempfile.TemporaryDirectory(prefix="gimp-catalog-check-") as temporary:
        base = Path(temporary)
        profile = base / "profile"
        environment = os.environ.copy()
        environment["GIMP3_DIRECTORY"] = str(profile)
        environment["PHOTO_CATALOG_SMOKE"] = "1"
        environment["PHOTO_CATALOG_DIAGNOSTICS"] = str(base / "startup.log")
        environment["PHOTO_CATALOG_SMOKE_SCREENSHOT"] = str(ROOT / "verification-preview.png")
        subprocess.run(
            ["pwsh", "-NoProfile", "-File", str(ROOT / "install.ps1"), "-GimpProfile", str(profile)],
            check=True, capture_output=True,
        )
        photo = base / "zdjęcie & test.png"
        Image.new("RGB", (32, 48), "orange").save(photo)
        raw_sample = environment.get("PHOTO_CATALOG_SMOKE_RAW")
        if raw_sample:
            # Force the bundled decoder to render into a fresh cache, rather
            # than only proving it can reuse a TIFF prepared by this script.
            environment["LOCALAPPDATA"] = str(base / "local-appdata")
            sys.path.insert(0, str(ROOT))
            sys.path.insert(0, str(ROOT / "vendor"))
            from core.gimp_bridge import prepare_for_gimp

            photo = prepare_for_gimp(raw_sample)
        result = base / "result.txt"
        script = base / "check.py"
        script.write_text(
            "from gi.repository import Gimp\n"
            "p = Gimp.get_pdb().lookup_procedure('plug-in-photo-catalog')\n"
            "assert p is not None, 'Plugin not registered'\n"
            "r = p.run(p.create_config())\n"
            "assert r.index(0) == Gimp.PDBStatusType.SUCCESS, str(r.index(0))\n"
            "images = Gimp.get_images()\n"
            "assert len(images) == 1, str(len(images))\n"
            f"assert images[0].get_file().get_path() == {str(photo)!r}\n"
            + ("assert 'U16' in images[0].get_precision().value_name\n" if raw_sample else "")
            +
            f"open({str(result)!r}, 'w').write('registration, launch, original image: OK')\n",
            encoding="utf-8",
        )
        completed = subprocess.run(
            [str(GIMP), "--new-instance", "--no-data", "--no-fonts", "--no-splash",
             "--batch-interpreter=python-fu-eval", "--batch", f"exec(open({str(script)!r}, encoding='utf-8').read())",
             "--quit", "--", str(photo)],
            env=environment, capture_output=True, text=True, timeout=90,
        )
        print(completed.stdout)
        print(completed.stderr[-5000:])
        assert completed.returncode == 0, completed.returncode
        assert result.exists(), "GIMP batch did not complete"
        print(result.read_text())
        deadline = time.monotonic() + 35
        diagnostics = base / "startup.log"
        while time.monotonic() < deadline:
            content = diagnostics.read_text() if diagnostics.exists() else ""
            if "exit=" in content:
                print(content)
                assert "exit=0" in content
                if raw_sample:
                    assert "raw-developed=" in content
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(f"Companion smoke timeout: {content}")
        assert (ROOT / "verification-preview.png").is_file()
        shutil.copy2(result, ROOT / "verification-gimp.txt")


if __name__ == "__main__":
    main()
