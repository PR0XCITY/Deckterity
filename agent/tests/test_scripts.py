from pathlib import Path

from deckterity.scripts import (
    CMD,
    POWERSHELL,
    ensure_scripts_dir,
    list_scripts,
    script_command,
    scripts_dir,
)


def test_ensure_scripts_dir_is_idempotent(tmp_path: Path) -> None:
    d = ensure_scripts_dir(tmp_path)
    assert d == scripts_dir(tmp_path)
    assert d.is_dir()
    assert ensure_scripts_dir(tmp_path) == d


def test_list_scripts_filters_and_sorts(tmp_path: Path) -> None:
    assert list_scripts(tmp_path / "missing") == []
    d = ensure_scripts_dir(tmp_path)
    for n in ("b.ps1", "a.BAT", "c.cmd", "notes.txt", "tool.exe"):
        (d / n).write_text("", encoding="utf-8")
    (d / "dir.ps1").mkdir()
    assert list_scripts(d) == ["a.BAT", "b.ps1", "c.cmd"]


def test_script_command_picks_the_interpreter() -> None:
    assert script_command("Sync.PS1") == [*POWERSHELL, "Sync.PS1"]
    assert script_command("go.bat") == [*CMD, "go.bat"]
    assert "-NonInteractive" in POWERSHELL
