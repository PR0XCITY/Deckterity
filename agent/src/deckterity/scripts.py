from pathlib import Path

SCRIPTS_DIR = "scripts"
SCRIPT_RE = r"^[A-Za-z0-9 _-]{1,60}\.(ps1|bat|cmd)$"
SCRIPT_SUFFIXES = frozenset({".ps1", ".bat", ".cmd"})
POWERSHELL = (
    "powershell.exe",
    "-NoProfile",
    "-NonInteractive",
    "-ExecutionPolicy",
    "Bypass",
    "-File",
)
CMD = ("cmd.exe", "/d", "/c")


def scripts_dir(home: Path) -> Path:
    return home / SCRIPTS_DIR


def ensure_scripts_dir(home: Path) -> Path:
    d = scripts_dir(home)
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_scripts(d: Path) -> list[str]:
    if not d.is_dir():
        return []
    return sorted(
        p.name for p in d.iterdir() if p.is_file() and p.suffix.lower() in SCRIPT_SUFFIXES
    )


def script_command(nm: str) -> list[str]:
    if nm.lower().endswith(".ps1"):
        return [*POWERSHELL, nm]
    return [*CMD, nm]
