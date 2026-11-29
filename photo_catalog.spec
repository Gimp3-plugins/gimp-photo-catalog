# -*- mode: python ; coding: utf-8 -*-
# =============================================================================
#  PyInstaller spec dla aplikacji „Katalog Zdjęć"
#  Użycie:  pyinstaller photo_catalog.spec
# =============================================================================

import os
import sys
import importlib.util

sys.path.insert(0, os.path.join(SPECPATH, 'vendor'))

portable_imports = ['pythoncom', 'pywintypes', 'win32com.client', 'win32com.shell.shell'] if sys.platform == 'win32' else []

required_modules = ['PIL', 'exifread', 'rawpy', 'tifffile', 'numpy'] + (['pythoncom', 'win32com'] if sys.platform == 'win32' else [])
missing_modules = [module for module in required_modules if importlib.util.find_spec(module) is None]
if missing_modules:
    raise SystemExit('Missing build dependencies: ' + ', '.join(missing_modules) + '. Install requirements.txt before building.')

qt_binding = 'PyQt5' if importlib.util.find_spec('PyQt5') else 'PySide6'
if importlib.util.find_spec(qt_binding) is None:
    raise SystemExit('Install PyQt5 from requirements.txt or PySide6 before building.')
qt_imports = [qt_binding, qt_binding+'.QtCore', qt_binding+'.QtGui', qt_binding+'.QtWidgets']
qt_excludes = ['PySide6', 'PyQt6', 'PySide2'] if qt_binding == 'PyQt5' else ['PyQt5', 'PyQt6', 'PySide2']

a = Analysis(
    ['main.py'],
    pathex=['.', 'vendor'],
    binaries=[],
    datas=[
        ('resources', 'resources'),
        ('LICENSE', 'licenses'),
        ('vendor/ExifRead-LICENSE', 'licenses'),
        ('vendor/rawpy-0.28.0.dist-info/licenses', 'licenses/rawpy'),
        ('vendor/tifffile-2026.11.26.dist-info/licenses', 'licenses/tifffile'),
    ],
    hiddenimports=portable_imports + qt_imports + [
        # Pillow
        'PIL',
        'PIL.Image',
        'PIL.ImageOps',
        'PIL.ExifTags',
        # exifread
        'exifread',
        'rawpy',
        'tifffile',
        'numpy',
        # stdlib
        'sqlite3',
        'pathlib',
        'logging',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=qt_excludes + [
        'tkinter',
        'matplotlib',
        'scipy',
        'pandas',
        'IPython',
        'pytest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    noarchive=False,
)

# Qt 6.12 on Windows imports the OS ICU API without versioned symbols.
# Other tools may put an incompatible ICU (e.g. Poppler's) on PATH. Never
# bundle that DLL: the Windows system copy provides the required API.
if sys.platform == 'win32' and qt_binding == 'PySide6':
    import pefile
    qt_core = next((source for target, source, kind in a.binaries
                    if os.path.basename(target).lower() == 'qt6core.dll'), None)
    if qt_core:
        image = pefile.PE(qt_core, fast_load=True)
        image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
        uses_system_icu = any(entry.dll.lower() == b'icuuc.dll'
                              and any(symbol.name == b'ucnv_open' for symbol in entry.imports)
                              for entry in image.DIRECTORY_ENTRY_IMPORT)
        image.close()
        if uses_system_icu:
            contaminated_dirs = {os.path.dirname(source) for target, source, kind in a.binaries
                                 if os.path.basename(target).lower() == 'icuuc.dll'}
            a.binaries = [entry for entry in a.binaries
                          if os.path.basename(entry[0]).lower() != 'icuuc.dll'
                          and not (os.path.basename(entry[0]).lower().startswith('icudt')
                                   and os.path.dirname(entry[1]) in contaminated_dirs)]

pyz = PYZ(
    a.pure,
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='KatalogZdjec',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=os.environ.get("PHOTO_CATALOG_CONSOLE")=="1",          # Brak okna terminala przy starcie
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/photo_catalog.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='KatalogZdjec',
)
