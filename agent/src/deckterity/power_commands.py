from collections.abc import Mapping
from pathlib import Path

SHUTDOWN_DELAY_S = 30
SHUTDOWN_NOTE = "Deckterity: shutting down in 30 seconds. Press Cancel shutdown to stop it."
DEFAULT_ROOT = "C:\\Windows"


def shutdown_exe(ev: Mapping[str, str]) -> str:
    return str(Path(ev.get("SystemRoot") or DEFAULT_ROOT) / "System32" / "shutdown.exe")


def shutdown_command(ev: Mapping[str, str]) -> list[str]:
    return [shutdown_exe(ev), "/s", "/t", str(SHUTDOWN_DELAY_S), "/c", SHUTDOWN_NOTE]


def cancel_shutdown_command(ev: Mapping[str, str]) -> list[str]:
    return [shutdown_exe(ev), "/a"]
