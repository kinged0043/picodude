import os
import subprocess
import sys
from pathlib import Path

import pytest

from picodude import cli

ROOT = Path(__file__).resolve().parent.parent


def test_doctor_runs():
    r = subprocess.run([sys.executable, "-m", "picodude.cli", "doctor"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    assert "PICO_SDK_PATH" in r.stdout


def test_new_scaffolds(tmp_path):
    sdk = tmp_path / "sdk"
    (sdk / "external").mkdir(parents=True)
    (sdk / "external" / "pico_sdk_import.cmake").write_text("# stub")
    env = {**os.environ, "PICO_SDK_PATH": str(sdk), "PYTHONPATH": str(ROOT)}
    r = subprocess.run([sys.executable, "-m", "picodude.cli", "new", "blink"],
                       cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for f in ["CMakeLists.txt", "pico_sdk_import.cmake", ".gitignore", "src/main.c"]:
        assert (tmp_path / "blink" / f).exists(), f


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


def test_build_reports_missing_tools(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.shutil, "which", lambda tool: None if tool == "cmake" else "/usr/bin/ninja")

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