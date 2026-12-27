"""Baut die portable Windows-Version mit PyInstaller.

    pip install pyinstaller PyQt6
    python packaging/windows/build_windows.py

Ergebnis: dist/TiRail-<version>-windows-x64.zip mit TiRail.exe und TiRail-Server.exe
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DIST = ROOT / "dist"
WORK = ROOT / "build" / "pyinstaller"
OUT = DIST / "TiRail-windows"
SEP = os.pathsep


def version() -> str:
    try:
        tag = subprocess.check_output(["git", "describe", "--tags", "--exact-match"], cwd=ROOT,
                                      stderr=subprocess.DEVNULL, text=True).strip()
        return tag.lstrip("v")
    except Exception:
        base = re.search(r'__version__ = "(.*)"', (ROOT / "server" / "__init__.py").read_text()).group(1)
        try:
            sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
            return f"{base}-git{sha}"
        except Exception:
            return base


def data(src: str, dest: str) -> list[str]:
    return ["--add-data", f"{ROOT / src}{SEP}{dest}"]


def build(name: str, entry: str, windowed: bool, extra: list[str]):
    args = [str(HERE / entry), "--name", name, "--onefile", "--noconfirm", "--clean",
            "--paths", str(ROOT), "--distpath", str(OUT), "--workpath", str(WORK),
            "--specpath", str(WORK), "--icon", str(ROOT / "assets" / "tirail.ico")]
    args.append("--windowed" if windowed else "--console")
    PyInstaller.__main__.run(args + extra)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    build("TiRail", "entry_client.py", True,
          data("assets", "assets") + ["--hidden-import", "PyQt6.QtWebSockets"])
    build("TiRail-Server", "entry_server.py", False,
          data("server/web", "server/web") + data("config.example.json", ".")
          + data("layout.example.json", ".") + ["--exclude-module", "PyQt6"])
    shutil.copy(HERE / "README-Windows.txt", OUT / "README.txt")
    shutil.copy(ROOT / "config.example.json", OUT / "config.example.json")
    shutil.copy(ROOT / "examples" / "tih0_zubehoer.json", OUT / "tih0_zubehoer.json")
    zpath = DIST / f"TiRail-{version()}-windows-x64.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(OUT.iterdir()):
            z.write(f, f"TiRail/{f.name}")
    print("gebaut:", zpath)


if __name__ == "__main__":
    main()
