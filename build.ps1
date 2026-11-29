$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -m PyInstaller --noconfirm photo_catalog.spec
    if ($LASTEXITCODE -ne 0) { throw 'Budowanie nie powiodło się.' }
    python tools/collect_licenses.py
    if ($LASTEXITCODE -ne 0) { throw 'Zbieranie licencji nie powiodlo sie.' }
} finally { Pop-Location }
