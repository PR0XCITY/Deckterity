import sys

assert sys.platform == "win32"  # noqa: S101

import gc
import os
from pathlib import Path

import pythoncom
from win32com.client import Dispatch

from deckterity.editor.catalog import InstalledApps
from deckterity.store_apps import is_app_id

MAX_APPS = 400


def start_menu_dirs() -> list[Path]:
    ds = [Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
    ds.append(Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs")
    return [d for d in ds if d.is_dir()]


def app_sort_key(it: tuple[str, str]) -> str:
    return it[0].lower()


def scan_shortcuts() -> list[tuple[str, str]]:
    sh = Dispatch("WScript.Shell")
    seen: dict[str, str] = {}
    for d in start_menu_dirs():
        for lk in d.rglob("*.lnk"):
            tg = str(sh.CreateShortCut(str(lk)).Targetpath or "")
            if tg.lower().endswith(".exe") and Path(tg).is_file() and lk.stem not in seen:
                seen[lk.stem] = tg
            if len(seen) >= MAX_APPS:
                break
    return sorted(seen.items(), key=app_sort_key)


def scan_store_apps() -> list[tuple[str, str]]:
    fd = Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
    out: dict[str, str] = {}
    for it in fd.Items():
        nm, pt = str(it.Name or "").strip(), str(it.Path or "")
        if nm and is_app_id(pt) and nm not in out:
            out[nm] = pt
        if len(out) >= MAX_APPS:
            break
    return sorted(out.items(), key=app_sort_key)


def installed_apps() -> InstalledApps:
    pythoncom.CoInitialize()
    try:
        return InstalledApps(dict(scan_shortcuts()), dict(scan_store_apps()))
    finally:
        gc.collect()
        pythoncom.CoUninitialize()
