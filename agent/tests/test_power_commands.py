from pathlib import Path

from deckterity.power_commands import (
    SHUTDOWN_DELAY_S,
    cancel_shutdown_command,
    shutdown_command,
    shutdown_exe,
)


def test_shutdown_uses_the_system_binary_with_a_delay() -> None:
    ev = {"SystemRoot": r"D:\Win"}
    ex = str(Path(r"D:\Win") / "System32" / "shutdown.exe")
    cm = shutdown_command(ev)
    assert cm[:4] == [ex, "/s", "/t", str(SHUTDOWN_DELAY_S)]
    assert cm[4] == "/c"
    assert SHUTDOWN_DELAY_S >= 30
    assert cancel_shutdown_command(ev) == [ex, "/a"]


def test_shutdown_exe_defaults_when_root_missing() -> None:
    assert shutdown_exe({}).endswith("shutdown.exe")
    assert shutdown_exe({"SystemRoot": ""}).startswith("C:")
