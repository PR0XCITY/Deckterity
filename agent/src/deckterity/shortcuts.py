import sys

assert sys.platform == "win32"  # noqa: S101

import gc
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pythoncom
from win32com.client import Dispatch

EDITOR_LINK = "Deckterity Editor.lnk"
TRAY_LINK = "Deckterity.lnk"
FOLDERS = ("Programs", "Desktop")
STARTUP_DIR = ("Microsoft", "Windows", "Start Menu", "Programs", "Startup")


@dataclass(frozen=True)
class Launch:
    target: Path
    args: str
    description: str


def write_link(sh: Any, p: Path, la: Launch, wd: Path) -> None:
    lk = sh.CreateShortCut(str(p))
    lk.TargetPath = str(la.target)
    lk.Arguments = la.args
    lk.WorkingDirectory = str(wd)
    lk.Description = la.description
    lk.Save()


def write_shortcuts(ed: Launch, ty: Launch, wd: Path) -> list[Path]:
    sh = Dispatch("WScript.Shell")
    out: list[Path] = []
    for fn in FOLDERS:
        dr = Path(str(sh.SpecialFolders(fn)))
        for nm, la in ((EDITOR_LINK, ed), (TRAY_LINK, ty)):
            write_link(sh, dr / nm, la, wd)
            out.append(dr / nm)
    return out


def create_shortcuts(ed: Launch, ty: Launch, wd: Path) -> list[Path]:
    pythoncom.CoInitialize()
    try:
        return write_shortcuts(ed, ty, wd)
    finally:
        gc.collect()
        pythoncom.CoUninitialize()


def startup_link() -> Path:
    return Path(os.environ["APPDATA"]).joinpath(*STARTUP_DIR, TRAY_LINK)


def write_startup(ty: Launch, wd: Path) -> None:
    write_link(Dispatch("WScript.Shell"), startup_link(), ty, wd)


def set_startup(on: bool, ty: Launch, wd: Path) -> None:
    if not on:
        startup_link().unlink(missing_ok=True)
        return
    pythoncom.CoInitialize()
    try:
        write_startup(ty, wd)
    finally:
        gc.collect()
        pythoncom.CoUninitialize()
