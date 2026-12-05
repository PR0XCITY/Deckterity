import asyncio
import base64
import io
import os
import socket
import sys
from pathlib import Path

import pytest
from cryptography import x509

from deckterity import cli
from deckterity.cli import TerminalPrompt, lan_host, main, run_pair
from deckterity.pki import cert_fp
from deckterity.settings import load_settings
from deckterity.store import DeviceStore
from tests.phone import Phone, b64url_bytes, parse_invite


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        p: int = s.getsockname()[1]
    return p


def env_for(home: Path) -> dict[str, str]:
    return {
        "DECKTERITY_HOME": str(home),
        "DECKTERITY_BIND": "127.0.0.1",
        "DECKTERITY_PAIR_PORT": str(free_port()),
    }


async def wait_for_uri(ou: io.StringIO) -> str:
    for _ in range(200):
        for ln in ou.getvalue().splitlines():
            if ln.startswith("deckterity://"):
                return ln
        await asyncio.sleep(0.02)
    raise AssertionError("no pairing uri printed")


def answer(tx: str) -> object:
    def read() -> str:
        return tx

    return read


async def drive_pair(home: Path, tx: str) -> tuple[int, str, list[dict[str, object]], Phone]:
    se = load_settings(env_for(home))
    ou = io.StringIO()
    tk = asyncio.create_task(run_pair(se, ou, TerminalPrompt(ou, answer(tx)), wn=False))  # type: ignore[arg-type]

    q = parse_invite(await wait_for_uri(ou))
    assert q["h"] == "127.0.0.1"
    assert q["m"] == "47821"
    fp, t = b64url_bytes(q["fp"]), b64url_bytes(q["t"])
    ph = Phone()
    ms = await ph.pair(int(q["p"]), fp, ph.request(t, fp, nm="Old Phone"))
    rc = await asyncio.wait_for(tk, 10)
    return rc, ou.getvalue(), ms, ph


async def test_full_pair_flow_with_prompt(tmp_path: Path) -> None:
    rc, out, ms, ph = await drive_pair(tmp_path, "y\n")

    assert rc == 0
    sas = ms[0]["sas"]
    assert f"Approve Old Phone with code {sas}? [y/N]" in out
    assert ms[1]["type"] == "pair_ok"
    assert f"Paired Old Phone as {ms[1]['device_id']}" in out

    der = base64.b64decode(str(ms[1]["cert"]))
    c = x509.load_der_x509_certificate(der)
    assert c.public_key().public_numbers() == ph.key.public_key().public_numbers()

    st = DeviceStore(tmp_path / "deckterity.db")
    d = st.find_by_fp(cert_fp(der))
    st.close()
    assert d is not None
    assert d.name == "Old Phone"


@pytest.mark.parametrize("tx", ["n\n", "\n", "yes please\n", ""])
async def test_pair_flow_anything_but_y_denies(tmp_path: Path, tx: str) -> None:
    rc, out, ms, _ = await drive_pair(tmp_path, tx)
    assert rc == 1
    assert [m["type"] for m in ms] == ["pair_pending", "pair_denied"]
    assert "Pairing did not complete." in out


def test_device_management_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ev = env_for(tmp_path)
    assert main(["devices"], ev) == 0
    assert "No paired devices." in capsys.readouterr().out

    st = DeviceStore(tmp_path / "deckterity.db")
    st.add("dev-1", "Pixel", "ab" * 32, 1_700_000_000)
    st.close()

    assert main(["devices"], ev) == 0
    out = capsys.readouterr().out
    assert "dev-1" in out
    assert "Pixel" in out
    assert "active" in out

    assert main(["grant", "dev-1", "remote-input", "on"], ev) == 0
    assert "remote-input on for dev-1" in capsys.readouterr().out
    assert main(["grant", "dev-1", "remote-input", "off"], ev) == 0
    capsys.readouterr()

    assert main(["revoke", "dev-1"], ev) == 0
    assert "Revoked dev-1" in capsys.readouterr().out
    assert main(["devices"], ev) == 0
    assert "revoked" in capsys.readouterr().out

    assert main(["grant", "dev-1", "remote-input", "on"], ev) == 1
    assert main(["revoke", "missing"], ev) == 1


def test_parser_rejects_unknown_capability() -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["grant", "x", "admin", "on"])


def test_lan_host() -> None:
    assert lan_host("192.168.5.5") == "192.168.5.5"
    h = lan_host("0.0.0.0")
    assert socket.inet_aton(h)


def test_formatting() -> None:
    assert cli.fmt_ts(None) == "-"
    assert cli.fmt_ts(0) == "1970-01-01 00:00"


async def test_run_serves_mtls_sessions(tmp_path: Path) -> None:
    from deckterity.pki import default_vault, load_or_create_pki  # noqa: PLC0415
    from tests.device import enroll, request, start_session  # noqa: PLC0415

    pt = free_port()
    se = load_settings({**env_for(tmp_path), "DECKTERITY_PORT": str(pt)})
    ou = io.StringIO()
    from deckterity.actions.fake import FakeBackend  # noqa: PLC0415

    rt = cli.Runtime(FakeBackend(), [], advertise=False)
    tk = asyncio.create_task(cli.run_server(se, ou, rt))
    for _ in range(200):
        if "listening" in ou.getvalue():
            break
        await asyncio.sleep(0.02)
    assert f"Deckterity listening on 127.0.0.1:{pt}" in ou.getvalue()

    pk = load_or_create_pki(tmp_path, cli.pc_name(), default_vault())
    st = DeviceStore(tmp_path / "deckterity.db")
    dv = enroll(pk, st)
    ws, wl = await start_session(pt, pk, dv.context(tmp_path))
    assert wl["device_id"] == dv.device_id
    r = await request(ws, {"type": "press", "id": "pp", "seq": 1})
    assert (r["type"], r["seq"]) == ("ack", 1)
    await ws.close()
    st.close()

    tk.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tk


def test_check_config_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from deckterity.config import example_path  # noqa: PLC0415

    ev = env_for(tmp_path)
    assert main(["check-config", str(example_path())], ev) == 0
    assert "is valid: 1 pages, 3 items" in capsys.readouterr().out

    bad = tmp_path / "bad.toml"
    bad.write_text(example_path().read_text(encoding="utf-8").replace("mic.toggle", "volume.set"))
    assert main(["check-config", str(bad)], ev) == 1
    out = capsys.readouterr().out
    assert "is invalid" in out
    assert "is a slider action, not a button" in out

    assert main(["check-config"], ev) == 1
    assert "cannot read deck.toml" in capsys.readouterr().out


async def test_run_refuses_invalid_deck(tmp_path: Path) -> None:
    from deckterity.actions.fake import FakeBackend  # noqa: PLC0415

    (tmp_path / "deck.toml").write_text("[[page]]\n", encoding="utf-8")
    ou = io.StringIO()
    rt = cli.Runtime(FakeBackend(), [], advertise=False)
    assert await cli.run_server(load_settings(env_for(tmp_path)), ou, rt) == 2
    assert "is invalid" in ou.getvalue()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows runtime")
def test_platform_runtime_on_windows(tmp_path: Path) -> None:
    rt = cli.platform_runtime(load_settings(env_for(tmp_path)))
    assert type(rt.backend).__name__ == "WindowsBackend"
    assert [p.name for p in rt.providers] == ["audio", "media", "radio", "system", "obs"]


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows guard")
def test_platform_runtime_requires_windows(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        cli.platform_runtime(load_settings(env_for(tmp_path)))


def test_editor_refuses_invalid_deck(tmp_path: Path) -> None:
    (tmp_path / "deck.toml").write_text("[[page]]\n", encoding="utf-8")
    ou = io.StringIO()
    assert cli.cmd_editor(load_settings(env_for(tmp_path)), ou) == 2
    assert "fix it before editing" in ou.getvalue()


def test_installed_apps_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.sys, "platform", "linux")
    assert cli.installed_apps() == cli.InstalledApps({}, {})


def test_no_command_opens_the_editor() -> None:
    assert cli.build_parser().parse_args([]).command is None
    assert cli.APP_COMMANDS[None] is cli.cmd_editor
    assert cli.build_parser().parse_args(["tray"]).command == "tray"


def test_tray_off_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.sys, "platform", "linux")
    ou = io.StringIO()
    assert cli.cmd_tray(cli.load_settings(env_for(tmp_path)), ou) == 1
    assert "deckterity run" in ou.getvalue()


def test_launch_args_use_the_running_python(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.sys, "executable", "C:/nowhere/python.exe")
    py = str(Path("C:/nowhere/python.exe"))
    assert cli.launch_args("tray") == [py, "-m", "deckterity", "tray"]
    monkeypatch.setattr(cli.sys, "frozen", True, raising=False)
    assert cli.launch_args("editor") == [py, "editor"]


def test_shortcut_target(tmp_path: Path) -> None:
    ex = tmp_path / "deckterity.exe"
    assert cli.shortcut_target(True, ex) == (ex, "editor")
    py = tmp_path / "python.exe"
    assert cli.shortcut_target(False, py) == (py, "-m deckterity editor")
    (tmp_path / "pythonw.exe").write_bytes(b"")
    assert cli.shortcut_target(False, py) == (tmp_path / "pythonw.exe", "-m deckterity editor")
    assert cli.shortcut_target(True, ex, "tray") == (ex, "tray")


def test_shortcut_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.sys, "platform", "linux")
    ou = io.StringIO()
    assert cli.cmd_shortcut(ou) == 1
    assert "only available on Windows" in ou.getvalue()


def test_module_entry_point(monkeypatch: pytest.MonkeyPatch) -> None:
    import runpy  # noqa: PLC0415

    monkeypatch.setattr(sys, "argv", ["deckterity", "--help"])
    with pytest.raises(SystemExit) as e:
        runpy.run_module("deckterity", run_name="__main__")
    assert e.value.code == 0


def test_stdout_sink_when_windowless(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    assert isinstance(cli.utf8_stdout(), io.StringIO)


def test_runs_without_any_console(tmp_path: Path) -> None:
    import subprocess  # noqa: PLC0415

    cd = (
        "import sys\n"
        "sys.stdin = sys.stdout = sys.stderr = None\n"
        "from deckterity.cli import main, read_stdin_line\n"
        "assert read_stdin_line() == ''\n"
        "raise SystemExit(main(['devices']))\n"
    )
    ev = {**os.environ, "DECKTERITY_HOME": str(tmp_path)}
    ar = [sys.executable, "-c", cd]
    r = subprocess.run(ar, env=ev, capture_output=True, timeout=60, check=False)  # noqa: S603
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "logs").is_dir()
