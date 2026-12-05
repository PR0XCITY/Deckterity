import sys

assert sys.platform == "win32"  # noqa: S101

import gc
from pathlib import Path

import pythoncom
from win32com.client import Dispatch

SHORTCUT_NAME = "Deckterity Editor.lnk"
FOLDERS = ("Programs", "Desktop")


def write_shortcuts(tg: Path, ar: str, wd: Path) -> list[Path]:
    sh = Dispatch("WScript.Shell")
    out: list[Path] = []
    for fn in FOLDERS:
        p = Path(str(sh.SpecialFolders(fn))) / SHORTCUT_NAME
        lk = sh.CreateShortCut(str(p))
        lk.TargetPath = str(tg)
        lk.Arguments = ar
        lk.WorkingDirectory = str(wd)
        lk.Description = "Customize the Deckterity phone deck"
        lk.Save()
        out.append(p)
    return out


def create_shortcuts(tg: Path, ar: str, wd: Path) -> list[Path]:
    pythoncom.CoInitialize()
    try:
        return write_shortcuts(tg, ar, wd)
    finally:
        gc.collect()
        pythoncom.CoUninitialize()
