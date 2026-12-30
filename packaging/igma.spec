# PyInstaller spec for IGMA V3 (Windows). Build from the repo root:
#   pip install pyinstaller
#   pyinstaller packaging/igma.spec
# Produces dist/IGMA/IGMA.exe (onedir: faster start, easier debugging than
# onefile with MediaPipe's data files). Reliability over size, per brief.
import os

from PyInstaller.utils.hooks import collect_data_files

datas = [("igma/config/defaults.json", "igma/config")]
datas += collect_data_files("mediapipe")

a = Analysis(
    ["../main.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="IGMA",
    debug=False,
    strip=False,
    upx=False,
    console=False,  # GUI app; logs go to ~/.igma/igma.log (configure in main)
    icon=os.path.join("..", "assets", "igma.ico") if os.path.exists(
        os.path.join("..", "assets", "igma.ico")) else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="IGMA")
