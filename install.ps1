param([string]$GimpProfile)
$ErrorActionPreference = 'Stop'
if (-not $GimpProfile) {
    $profiles = @('3.2', '3.0') | ForEach-Object { Join-Path $env:APPDATA "GIMP\$_" }
    $GimpProfile = $profiles | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $GimpProfile) { throw 'Uruchom GIMP 3 przynajmniej raz albo podaj -GimpProfile.' }
}
$source = Join-Path $PSScriptRoot 'plug-ins\photo-catalog'
$app = Join-Path $PSScriptRoot 'dist\KatalogZdjec'
if (-not (Test-Path -LiteralPath (Join-Path $app 'KatalogZdjec.exe'))) {
    throw 'Brak gotowej aplikacji. Uruchom build.ps1 albo użyj pełnego pakietu ZIP.'
}
$destination = Join-Path $GimpProfile 'plug-ins\photo-catalog'
$backupRoot = Join-Path $GimpProfile 'plugin-backups'
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
$misplaced = Join-Path $GimpProfile 'plug-ins\KatalogZdjec'
if (Test-Path -LiteralPath (Join-Path $misplaced 'KatalogZdjec.exe')) {
    $resolved = (Resolve-Path -LiteralPath $misplaced).Path
    $plugins = (Resolve-Path -LiteralPath (Join-Path $GimpProfile 'plug-ins')).Path
    if ((Split-Path $resolved -Parent) -ne $plugins) { throw 'Nieprawidlowy folder wtyczki.' }
    Move-Item -LiteralPath $resolved -Destination (Join-Path $backupRoot "KatalogZdjec-$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')")
}
if (Test-Path -LiteralPath $destination) {
    $backup = Join-Path $backupRoot "photo-catalog-$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')"
    Copy-Item -LiteralPath $destination -Destination $backup -Recurse
}
New-Item -ItemType Directory -Force -Path $destination | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'photo-catalog.py') -Destination $destination
$appDestination = Join-Path $destination 'app'
New-Item -ItemType Directory -Force -Path $appDestination | Out-Null
Copy-Item -LiteralPath $app -Destination $appDestination -Recurse -Force
Write-Host "Zainstalowano: $destination"
Write-Host 'Uruchom ponownie GIMP. Menu: Plik > Katalog zdjęć…'
