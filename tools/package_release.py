"""Create the Windows distribution ZIP and verify its contents."""

import hashlib
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
files = []
for folder in ("dist/KatalogZdjec", "plug-ins"):
    files.extend(p for p in (root / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
files.extend(root / name for name in (
    "install.ps1", "README.md", "README-original.md", "LICENSE", "THIRD_PARTY_NOTICES.md",
))
release = root / "release"
release.mkdir(exist_ok=True)
archive = release / "Katalog-zdjec-GIMP3-Windows-1.3.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as output:
    for path in files:
        output.write(path, path.relative_to(root))
with zipfile.ZipFile(archive) as check:
    assert check.testzip() is None
checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
(release / "SHA256-1.3.txt").write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")
print(f"{archive}: {archive.stat().st_size / 1024 / 1024:.1f} MB; ZIP verified")
