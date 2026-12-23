import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from picodude import cli

ROOT = Path(__file__).resolve().parent.parent


def test_doctor_runs():
    r = subprocess.run(
        [sys.executable, "-m", "picodude.cli", "doctor"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0
    assert "PICO_SDK_PATH" in r.stdout


def test_doctor_suggests_setup_when_tools_are_missing(monkeypatch, capsys):
    monkeypatch.setattr(cli.shutil, "which", lambda tool: None)
    monkeypatch.delenv("PICO_SDK_PATH", raising=False)

    cli.doctor(None)

    assert "Run 'picodude setup'" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("y", True), ("YES", True), ("n", False), ("", False)],
)
def test_confirm_is_opt_in(answer, expected, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: answer)

    assert cli.confirm("Install packages?") is expected


def test_setup_requires_apt_get(monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda tool: None)

    with pytest.raises(SystemExit, match="Debian-based systems"):
        cli.setup(None)


def test_new_scaffolds(tmp_path):
    sdk = tmp_path / "sdk"
    (sdk / "external").mkdir(parents=True)
    (sdk / "external" / "pico_sdk_import.cmake").write_text("# stub")
    env = {**os.environ, "PICO_SDK_PATH": str(sdk), "PYTHONPATH": str(ROOT)}
    r = subprocess.run(
        [sys.executable, "-m", "picodude.cli", "new", "blink"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    for f in ["CMakeLists.txt", "pico_sdk_import.cmake", ".gitignore", "src/main.c"]:
        assert (tmp_path / "blink" / f).exists(), f


def test_new_requires_sdk_before_creating_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PICO_SDK_PATH", raising=False)

    with pytest.raises(SystemExit, match="PICO_SDK_PATH is not set"):
        cli.new(SimpleNamespace(name="blink"))

    assert not (tmp_path / "blink").exists()


def test_build_replaces_broken_compile_commands_symlink(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    generated = build_dir / "compile_commands.json"
    generated.write_text("[]")
    link = tmp_path / "compile_commands.json"
    link.symlink_to("build/missing.json")
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(cli, "run", lambda cmd: None)

    cli.build(None)

    assert link.is_symlink()
    assert link.resolve() == generated


def test_build_passes_board_to_cmake(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "build").mkdir()
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    commands = []

    def fake_run(command):
        commands.append(command)
        if command[0] == "cmake":
            (tmp_path / "build" / "CMakeCache.txt").write_text(
                "PICO_BOARD:STRING=pico_w\n"
            )

    monkeypatch.setattr(cli, "run", fake_run)

    cli.build(SimpleNamespace(board="pico_w"))

    assert "-DPICO_BOARD=pico_w" in commands[0]


def test_build_reconfigures_when_source_file_list_changes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    (build_dir / "CMakeCache.txt").write_text("PICO_BOARD:STRING=pico\n")
    (build_dir / ".picodude-sources.json").write_text("[]")
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "main.c").write_text("int main(void) { return 0; }\n")
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    commands = []
    monkeypatch.setattr(cli, "run", commands.append)

    cli.build(SimpleNamespace(board=None))

    assert commands[0][0] == "cmake"
    assert commands[1] == ["ninja", "-C", "build"]
    assert (build_dir / ".picodude-sources.json").read_text() == '["src/main.c"]'


def test_build_reports_missing_tools(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        cli.shutil, "which", lambda tool: None if tool == "cmake" else "/usr/bin/ninja"
    )

    with pytest.raises(SystemExit, match="cmake not found.*picodude doctor"):
        cli.build(None)


def test_flash_copies_uf2_to_bootsel_drive(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    uf2 = build_dir / "blink.uf2"
    uf2.write_bytes(b"UF2 image")
    mount_root = tmp_path / "media"
    drive = mount_root / "user" / "RPI-RP2"
    drive.mkdir(parents=True)
    (drive / "INFO_UF2.TXT").write_text("UF2 Bootloader v1.0")
    monkeypatch.setattr(cli, "BOOTSEL_MOUNT_ROOTS", (mount_root,))
    monkeypatch.setattr(cli, "build", lambda a: None)

    def fail_picotool(cmd):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(cli, "run", fail_picotool)

    cli.flash(None)

    assert (drive / uf2.name).read_bytes() == uf2.read_bytes()
    assert f"Copied build/{uf2.name} to {drive / uf2.name}" in capsys.readouterr().out


def test_setup_installs_tools_and_configures_sdk_without_real_installs(
    tmp_path, monkeypatch, capsys
):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PICO_SDK_PATH", raising=False)
    installed = {"apt-get", "sudo"}

    def which(tool):
        return f"/usr/bin/{tool}" if tool in installed else None

    monkeypatch.setattr(cli.shutil, "which", which)
    monkeypatch.setattr(cli, "confirm", lambda prompt: True)
    commands = []

    def fake_subprocess_run(cmd, check):
        commands.append(cmd)
        if cmd[:2] == ["sudo", "apt-get"] and "install" in cmd:
            installed.update(cli.APT_TOOL_PACKAGES)
        elif cmd[:2] == ["git", "clone"]:
            destination = Path(cmd[-1])
            destination.mkdir(parents=True)
            if destination.name == "pico-sdk":
                external = destination / "external"
                external.mkdir()
                (external / "pico_sdk_import.cmake").write_text("# stub")
        elif cmd[:2] == ["cmake", "--install"]:
            installed.add("picotool")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(cli.subprocess, "run", fake_subprocess_run)

    cli.setup(None)

    assert ["sudo", "apt-get", "update"] in commands
    install = next(cmd for cmd in commands if cmd[:3] == ["sudo", "apt-get", "install"])
    assert "cmake" in install
    assert "gcc-arm-none-eabi" in install
    assert "libnewlib-arm-none-eabi" in install
    assert "libusb-1.0-0-dev" in install
    assert any(cmd[:2] == ["git", "clone"] for cmd in commands)
    assert any(cmd[:2] == ["cmake", "--build"] for cmd in commands)
    assert (home / ".bashrc").read_text().count("PICO_SDK_PATH=") == 1
    assert 'export PATH="$HOME/.local/bin:$PATH"' in (home / ".bashrc").read_text()
    output = capsys.readouterr().out
    assert "PICO_SDK_PATH" in output
    assert "MISSING PICO_SDK_PATH" not in output
