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


def test_doctor_reports_tool_versions_and_udev_rule(tmp_path, monkeypatch, capsys):
    rules_dir = tmp_path / "udev"
    rules_dir.mkdir()
    (rules_dir / "99-picotool.rules").write_text("# picotool rules\n")
    monkeypatch.setattr(cli, "UDEV_RULE_DIRS", (rules_dir,))
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0, stdout=f"{command[0]} test version\n", stderr=""
        ),
    )

    cli.doctor(None)

    output = capsys.readouterr().out
    assert "cmake (cmake test version)" in output
    assert "picotool (picotool test version)" in output
    assert "picotool udev rules" in output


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
    cmake = (tmp_path / "blink" / "CMakeLists.txt").read_text()
    assert "${PICODUDE_LIBRARIES}" in cmake
    assert "pico_enable_stdio_usb" in cmake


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
    (build_dir / ".picodude-config.json").write_text("{}")
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "main.c").write_text("int main(void) { return 0; }\n")
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    commands = []
    monkeypatch.setattr(cli, "run", commands.append)

    cli.build(SimpleNamespace(board=None))

    assert commands[0][0] == "cmake"
    assert commands[1] == ["ninja", "-C", "build"]
    assert '"src/main.c"' in (build_dir / ".picodude-config.json").read_text()


def test_build_configures_then_runs_ninja_and_skips_unchanged_config(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    commands = []

    def fake_run(command):
        commands.append(command)
        if command[0] == "cmake":
            (build_dir / "CMakeCache.txt").write_text("PICO_BOARD:STRING=pico\n")

    monkeypatch.setattr(cli, "run", fake_run)

    cli.build(SimpleNamespace(board=None))
    cli.build(SimpleNamespace(board=None))

    assert commands[0][0] == "cmake"
    assert "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON" in commands[0]
    assert "-DPICODUDE_LIBRARIES=" in commands[0]
    assert commands.count(["ninja", "-C", "build"]) == 2
    assert sum(command[0] == "cmake" for command in commands) == 1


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


def test_flash_runs_picotool_after_build(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    (build_dir / "blink.uf2").write_bytes(b"UF2")
    monkeypatch.setattr(cli, "build", lambda args: None)
    monkeypatch.setattr(cli.shutil, "which", lambda tool: "/usr/bin/picotool")
    commands = []
    monkeypatch.setattr(cli, "run", commands.append)

    cli.flash(SimpleNamespace(board="pico2"))

    assert commands == [["picotool", "load", "-fx", "build/blink.uf2"]]


def test_build_reads_board_libraries_and_stdio_from_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    (tmp_path / "picodude.toml").write_text(
        'board = "pico_w"\nlibraries = ["hardware_i2c", "hardware_spi"]\n'
        "stdio_usb = true\nstdio_uart = false\n"
    )
    monkeypatch.setattr(cli.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    commands = []

    def fake_run(command):
        commands.append(command)
        if command[0] == "cmake":
            (build_dir / "CMakeCache.txt").write_text("PICO_BOARD:STRING=pico_w\n")

    monkeypatch.setattr(cli, "run", fake_run)

    cli.build(SimpleNamespace(board=None))

    assert "-DPICO_BOARD=pico_w" in commands[0]
    assert "-DPICODUDE_LIBRARIES=hardware_i2c;hardware_spi" in commands[0]
    assert "-DPICODUDE_STDIO_USB=ON" in commands[0]
    assert "-DPICODUDE_STDIO_UART=OFF" in commands[0]


def test_add_appends_library_to_cmake_and_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cmake_file = tmp_path / "CMakeLists.txt"
    cmake_file.write_text(
        "add_executable(${PROJ} ${SRC})\n"
        "target_link_libraries(${PROJ} pico_stdlib)\n"
    )

    cli.add_library(SimpleNamespace(library="hardware_i2c"))
    cli.add_library(SimpleNamespace(library="hardware_i2c"))

    assert cmake_file.read_text().count("target_link_libraries(${PROJ} hardware_i2c)") == 1


def test_add_rejects_invalid_library_identifier(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="valid CMake target identifiers"):
        cli.add_library(SimpleNamespace(library="hardware_i2c;bad"))


@pytest.mark.parametrize(
    ("function", "args", "expected"),
    [
        (cli.info, SimpleNamespace(), ["picotool", "info", "-a"]),
        (cli.reboot, SimpleNamespace(bootsel=False), ["picotool", "reboot"]),
        (
            cli.reboot,
            SimpleNamespace(bootsel=True),
            ["picotool", "reboot", "--usb"],
        ),
    ],
)
def test_picotool_wrappers(function, args, expected, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda tool: "/usr/bin/picotool")
    commands = []
    monkeypatch.setattr(cli, "run", commands.append)

    function(args)

    assert commands == [expected]


def test_monitor_reads_detected_serial_device(tmp_path, monkeypatch, capsys):
    import serial

    port = tmp_path / "ttyACM0"
    port.touch()
    monkeypatch.setattr(cli, "SERIAL_PORT_ROOT", tmp_path)

    class FakeSerial:
        def __init__(self, path, baudrate, timeout):
            assert path == str(port)
            assert baudrate == 115200
            assert timeout == 1
            self.reads = 0

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def readline(self):
            self.reads += 1
            if self.reads == 1:
                return b"hello pico\\r\\n"
            raise KeyboardInterrupt

    monkeypatch.setattr(serial, "Serial", FakeSerial)

    cli.monitor(SimpleNamespace(port=None, baud=115200))

    output = capsys.readouterr().out
    assert "Monitoring" in output
    assert "hello pico" in output
    assert "Serial monitor stopped" in output


def test_completion_prints_bash_script(capsys):
    cli.completion(SimpleNamespace(shell="bash"))

    assert "complete -F _picodude_completion picodude" in capsys.readouterr().out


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

    def fake_subprocess_run(cmd, check=False, **kwargs):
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
        return subprocess.CompletedProcess(cmd, 0, stdout="mock version\n", stderr="")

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
