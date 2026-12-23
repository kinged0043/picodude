import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib

BOOTSEL_MOUNT_ROOTS = (Path("/media"), Path("/run/media"))
SERIAL_PORT_ROOT = Path("/dev")
UDEV_RULE_DIRS = (
    Path("/etc/udev/rules.d"),
    Path("/lib/udev/rules.d"),
    Path("/usr/lib/udev/rules.d"),
)
BOARD_CHOICES = ("pico", "pico_w", "pico2")
VERSION_COMMANDS = {
    "cmake": ["cmake", "--version"],
    "ninja": ["ninja", "--version"],
    "arm-none-eabi-gcc": ["arm-none-eabi-gcc", "--version"],
    "picotool": ["picotool", "version"],
    "git": ["git", "--version"],
}
APT_TOOL_PACKAGES = {
    "cmake": "cmake",
    "ninja": "ninja-build",
    "arm-none-eabi-gcc": "gcc-arm-none-eabi",
    "git": "git",
}
ARM_GCC_PACKAGES = ["libnewlib-arm-none-eabi", "libstdc++-arm-none-eabi-newlib"]
PICOTOOL_BUILD_PACKAGES = ["build-essential", "pkg-config", "libusb-1.0-0-dev"]
BASH_COMPLETION = """\
_picodude_completion() {
    local cur prev
    cur="${COMP_WORDS[COMP_CWORD]}"
    prev="${COMP_WORDS[COMP_CWORD-1]}"
    COMPREPLY=()

    if (( COMP_CWORD == 1 )); then
        COMPREPLY=( $(compgen -W "setup doctor new build flash clean monitor add info reboot completion" -- "$cur") )
        return
    fi

    case "${COMP_WORDS[1]}" in
        build|flash)
            if [[ "$prev" == "--board" ]]; then
                COMPREPLY=( $(compgen -W "pico pico_w pico2" -- "$cur") )
            else
                COMPREPLY=( $(compgen -W "--board" -- "$cur") )
            fi
            ;;
        monitor)
            COMPREPLY=( $(compgen -W "--port --baud" -- "$cur") )
            ;;
        add)
            COMPREPLY=( $(compgen -W "hardware_adc hardware_dma hardware_i2c hardware_pio hardware_pwm hardware_spi hardware_uart pico_cyw43_arch_lwip_poll pico_multicore pico_stdio_uart pico_stdio_usb pico_stdlib" -- "$cur") )
            ;;
        reboot)
            COMPREPLY=( $(compgen -W "--bootsel" -- "$cur") )
            ;;
        completion)
            COMPREPLY=( $(compgen -W "bash" -- "$cur") )
            ;;
    esac
}
complete -F _picodude_completion picodude
"""


def run(cmd):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def sdk():
    p = os.environ.get("PICO_SDK_PATH")
    if not p:
        sys.exit("PICO_SDK_PATH is not set")
    return Path(p)


def load_config():
    path = Path("picodude.toml")
    if not path.exists():
        return {}
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        sys.exit(f"Could not read {path}: {e}")

    allowed = {"board", "libraries", "stdio_usb", "stdio_uart"}
    unknown = sorted(set(config) - allowed)
    if unknown:
        sys.exit(f"Unknown setting(s) in {path}: {', '.join(unknown)}")
    if "board" in config and config["board"] not in BOARD_CHOICES:
        sys.exit(f"board in {path} must be one of: {', '.join(BOARD_CHOICES)}")
    libraries = config.get("libraries", [])
    if not isinstance(libraries, list) or any(
        not isinstance(lib, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", lib)
        for lib in libraries
    ):
        sys.exit(f"libraries in {path} must be a list of CMake target names")
    if len(set(libraries)) != len(libraries):
        sys.exit(f"libraries in {path} must not contain duplicates")
    for setting in ("stdio_usb", "stdio_uart"):
        if setting in config and type(config[setting]) is not bool:
            sys.exit(f"{setting} in {path} must be true or false")
    return config


def cmake_cache_value(cache, name):
    if not cache.is_file():
        return None
    for line in cache.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}:"):
            return line.partition("=")[2]
    return None


def new(a):
    dest = Path(a.name)
    if dest.exists():
        sys.exit(f"{dest} already exists")
    pico_sdk_import = sdk() / "external" / "pico_sdk_import.cmake"
    if not pico_sdk_import.is_file():
        sys.exit(f"{pico_sdk_import} not found; check PICO_SDK_PATH")
    shutil.copytree(str(files("picodude") / "template"), dest)
    # packaged as "gitignore" so build tools don't treat it as a real ignore file
    (dest / "gitignore").rename(dest / ".gitignore")
    shutil.copy(pico_sdk_import, dest)
    subprocess.run(["git", "init", "-q"], cwd=dest)
    print(f"Created {dest}. Next: cd {dest} && picodude build")


def build(a):
    missing = [tool for tool in ("cmake", "ninja") if shutil.which(tool) is None]
    if missing:
        sys.exit(
            f"{', '.join(missing)} not found; run 'picodude doctor' for requirements"
        )

    config = load_config()
    board = getattr(a, "board", None) or config.get("board")
    sources = sorted(str(path) for path in Path("src").glob("*.c"))
    build_dir = Path("build")
    cache = build_dir / "CMakeCache.txt"
    config_manifest = build_dir / ".picodude-config.json"
    cached_board = cmake_cache_value(cache, "PICO_BOARD")
    expected_config = {
        "sources": sources,
        "board": board or cached_board,
        "libraries": config.get("libraries", []),
        "stdio_usb": config.get("stdio_usb"),
        "stdio_uart": config.get("stdio_uart"),
    }

    needs_configure = not cache.is_file() or not config_manifest.is_file()
    if not needs_configure:
        try:
            needs_configure = (
                json.loads(config_manifest.read_text(encoding="utf-8"))
                != expected_config
            )
        except json.JSONDecodeError:
            needs_configure = True
    if not needs_configure and board:
        needs_configure = cached_board != board

    if needs_configure:
        cmake = [
            "cmake",
            "-B",
            "build",
            "-G",
            "Ninja",
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            f"-DPICODUDE_LIBRARIES={';'.join(config.get('libraries', []))}",
            f"-DPICODUDE_STDIO_USB={_stdio_setting(config, 'stdio_usb')}",
            f"-DPICODUDE_STDIO_UART={_stdio_setting(config, 'stdio_uart')}",
        ]
        if board:
            cmake.append(f"-DPICO_BOARD={board}")
        run(cmake)
        if not board:
            expected_config["board"] = cmake_cache_value(cache, "PICO_BOARD")
        config_manifest.write_text(json.dumps(expected_config), encoding="utf-8")

    run(["ninja", "-C", "build"])
    link = Path("compile_commands.json")
    if link.is_symlink() and not link.exists():
        link.unlink()
    if not link.exists():
        link.symlink_to("build/compile_commands.json")


def bootsel_drive():
    for root in BOOTSEL_MOUNT_ROOTS:
        candidates = [root / "RPI-RP2", *root.glob("*/RPI-RP2")]
        for drive in candidates:
            info = drive / "INFO_UF2.TXT"
            if info.is_file() and "UF2 Bootloader" in info.read_text(
                encoding="utf-8", errors="replace"
            ):
                return drive
    return None


def _stdio_setting(config, key):
    value = config.get(key)
    return "DEFAULT" if value is None else "ON" if value else "OFF"


def require_picotool():
    if shutil.which("picotool") is None:
        sys.exit("picotool not found; run 'picodude doctor' for requirements")


def info(a):
    require_picotool()
    run(["picotool", "info", "-a"])


def reboot(a):
    require_picotool()
    command = ["picotool", "reboot"]
    if getattr(a, "bootsel", False):
        command.append("--usb")
    run(command)


def add_library(a):
    library = a.library
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", library):
        sys.exit("library names must be valid CMake target identifiers")
    cmake_file = Path("CMakeLists.txt")
    if not cmake_file.is_file():
        sys.exit("CMakeLists.txt not found; run this command in a Pico project")

    content = cmake_file.read_text(encoding="utf-8")
    project_calls = [
        call
        for call in re.findall(
            r"target_link_libraries\s*\(([^)]*)\)", content, flags=re.IGNORECASE | re.DOTALL
        )
        if "${PROJ}" in call.split()
    ]
    if not project_calls:
        sys.exit("CMakeLists.txt has no target_link_libraries(${PROJ} ...) entry")
    if any(library in call.split() for call in project_calls):
        print(f"{library} is already linked")
        return

    with cmake_file.open("a", encoding="utf-8") as cmake:
        if content and not content.endswith("\n"):
            cmake.write("\n")
        cmake.write(f"\ntarget_link_libraries(${{PROJ}} {library})\n")
    print(f"Added {library} to target_link_libraries")


def monitor(a):
    port = getattr(a, "port", None)
    if port is None:
        ports = sorted(str(path) for path in SERIAL_PORT_ROOT.glob("ttyACM*"))
        if not ports:
            sys.exit("No /dev/ttyACM* device found; connect a Pico or pass --port")
        if len(ports) > 1:
            sys.exit(f"Multiple serial devices found: {', '.join(ports)}; use --port")
        port = ports[0]
    if not Path(port).exists():
        sys.exit(f"Serial device {port} does not exist")

    baud = getattr(a, "baud", 115200)
    if baud <= 0:
        sys.exit("baud rate must be a positive integer")
    try:
        import serial
    except ImportError:
        sys.exit("Serial monitoring requires pyserial; reinstall picodude")

    print(f"Monitoring {port} at {baud} baud; press Ctrl-C to stop", flush=True)
    try:
        with serial.Serial(port, baudrate=baud, timeout=1) as connection:
            while True:
                data = connection.readline()
                if data:
                    sys.stdout.write(data.decode("utf-8", errors="replace"))
                    sys.stdout.flush()
    except KeyboardInterrupt:
        print("\nSerial monitor stopped")
    except serial.SerialException as e:
        sys.exit(f"Could not open serial device {port}: {e}")


def completion(a):
    if a.shell == "bash":
        print(BASH_COMPLETION, end="")


def _udev_picotool_rules():
    return sorted(
        rule
        for directory in UDEV_RULE_DIRS
        if directory.is_dir()
        for rule in directory.glob("*picotool*.rules")
    )


def tool_version(tool):
    result = subprocess.run(
        VERSION_COMMANDS[tool], capture_output=True, text=True, check=False
    )
    output = (result.stdout or result.stderr or "").splitlines()
    if result.returncode != 0:
        return f"version check failed (exit {result.returncode})"
    return output[0] if output else "version unavailable"


def sdk_is_valid(path):
    return (path / "external" / "pico_sdk_import.cmake").is_file()


def confirm(prompt):
    return input(f"{prompt} [y/N] ").strip().lower() in {"y", "yes"}


def add_bashrc_line(line):
    bashrc = Path.home() / ".bashrc"
    content = bashrc.read_text(encoding="utf-8") if bashrc.exists() else ""
    if line in content.splitlines():
        return
    with bashrc.open("a", encoding="utf-8") as f:
        if content and not content.endswith("\n"):
            f.write("\n")
        f.write(f"{line}\n")


def clone_pico_repo(name, *options):
    dest = Path.home() / "pico" / name
    if not dest.exists():
        if not shutil.which("git"):
            sys.exit(
                "git is required to clone Pico tools; run 'picodude setup' "
                "and approve git installation"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                *options,
                f"https://github.com/raspberrypi/{name}.git",
                str(dest),
            ]
        )
    return dest


def setup_sdk():
    configured = os.environ.get("PICO_SDK_PATH")
    if configured and sdk_is_valid(Path(configured)):
        return Path(configured)

    dest = Path.home() / "pico" / "pico-sdk"
    if dest.exists() and not sdk_is_valid(dest):
        sys.exit(f"{dest} exists but is not a valid pico-sdk checkout")

    action = "Use existing" if dest.exists() else "Clone"
    prompt = f"{action} pico-sdk at {dest} and set PICO_SDK_PATH in ~/.bashrc?"
    if not confirm(prompt):
        return None

    sdk_path = clone_pico_repo(
        "pico-sdk", "--recurse-submodules", "--shallow-submodules"
    )
    if not sdk_is_valid(sdk_path):
        sys.exit(f"{sdk_path} does not contain external/pico_sdk_import.cmake")

    os.environ["PICO_SDK_PATH"] = str(sdk_path)
    add_bashrc_line(f"export PICO_SDK_PATH={shlex.quote(str(sdk_path))}")
    print("Run: source ~/.bashrc")
    return sdk_path


def setup_picotool(sdk_path, packages_installed):
    if shutil.which("picotool"):
        return
    if not sdk_path:
        print("Skipping picotool: install or configure a valid Pico SDK first.")
        return
    if not packages_installed:
        print(
            "Skipping picotool: approve installation of its apt build "
            "dependencies and rerun setup."
        )
        return
    if not confirm("Build picotool and install it to ~/.local?"):
        return

    source = clone_pico_repo("picotool")
    build_dir = source / "build"
    local_prefix = Path.home() / ".local"
    run(
        [
            "cmake",
            "-S",
            str(source),
            "-B",
            str(build_dir),
            f"-DPICO_SDK_PATH={sdk_path}",
            f"-DCMAKE_INSTALL_PREFIX={local_prefix}",
        ]
    )
    run(["cmake", "--build", str(build_dir), "--parallel"])
    run(["cmake", "--install", str(build_dir)])

    local_bin = str(local_prefix / "bin")
    if local_bin not in os.environ.get("PATH", "").split(os.pathsep):
        add_bashrc_line('export PATH="$HOME/.local/bin:$PATH"')
        os.environ["PATH"] = os.pathsep.join(
            part for part in (local_bin, os.environ.get("PATH", "")) if part
        )
        print("Added ~/.local/bin to PATH in ~/.bashrc; run: source ~/.bashrc")


def setup(a):
    if not shutil.which("apt-get"):
        sys.exit(
            "picodude setup currently supports Debian-based systems "
            "that provide apt-get"
        )

    missing_tools = [tool for tool in APT_TOOL_PACKAGES if not shutil.which(tool)]
    packages = [APT_TOOL_PACKAGES[tool] for tool in missing_tools]
    if "arm-none-eabi-gcc" in missing_tools:
        packages.extend(ARM_GCC_PACKAGES)
    if not shutil.which("picotool"):
        packages.extend(PICOTOOL_BUILD_PACKAGES)
    packages = list(dict.fromkeys(packages))

    packages_installed = True
    if packages:
        if confirm(f"Install apt packages: {' '.join(packages)}?"):
            apt = ["sudo", "apt-get"] if shutil.which("sudo") else ["apt-get"]
            if apt[0] == "apt-get" and os.geteuid() != 0:
                sys.exit("sudo is required to install apt packages")
            run([*apt, "update"])
            run([*apt, "install", "-y", *packages])
        else:
            packages_installed = False
            print("Skipped apt package installation.")

    sdk_path = setup_sdk()
    setup_picotool(sdk_path, packages_installed)
    doctor(a)


def flash(a):
    build(a)
    uf2 = next(Path("build").glob("*.uf2"), None)
    if not uf2:
        sys.exit("no .uf2 found in build/")
    try:
        run(["picotool", "load", "-fx", str(uf2)])
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        drive = bootsel_drive()
        if drive is None:
            sys.exit(f"picotool failed ({e}) and no BOOTSEL drive was found")
        destination = drive / uf2.name
        shutil.copy2(uf2, destination)
        print(f"Copied {uf2} to {destination}")


def clean(a):
    shutil.rmtree("build", ignore_errors=True)


def doctor(a):
    missing = []
    for t in ["cmake", "ninja", "arm-none-eabi-gcc", "picotool", "git"]:
        found = shutil.which(t) is not None
        version = f" ({tool_version(t)})" if found else ""
        print(f"{'ok     ' if found else 'MISSING'} {t}{version}")
        if not found:
            missing.append(t)
    rules = _udev_picotool_rules()
    if rules:
        print(f"ok      picotool udev rules ({rules[0]})")
    else:
        print("MISSING picotool udev rules")
        print(
            "Install the rule from ~/pico/picotool/udev/ into "
            "/etc/udev/rules.d/ and reload udev."
        )
    sdk_path = os.environ.get("PICO_SDK_PATH")
    sdk_found = bool(sdk_path) and sdk_is_valid(Path(sdk_path))
    print(f"{'ok     ' if sdk_found else 'MISSING'} PICO_SDK_PATH")
    if not sdk_found:
        missing.append("PICO_SDK_PATH")
    if missing:
        print(
            "Run 'picodude setup' to install missing tools and configure the Pico SDK."
        )


def main():
    p = argparse.ArgumentParser(prog="picodude")
    s = p.add_subparsers(dest="cmd", required=True)
    n = s.add_parser("new")
    n.add_argument("name")
    n.set_defaults(f=new)
    for name, f in [
        ("build", build),
        ("flash", flash),
        ("clean", clean),
        ("doctor", doctor),
        ("setup", setup),
        ("monitor", monitor),
        ("info", info),
    ]:
        command = s.add_parser(name)
        if name in {"build", "flash"}:
            command.add_argument("--board", choices=BOARD_CHOICES)
        if name == "monitor":
            command.add_argument("--port")
            command.add_argument("--baud", type=int, default=115200)
        command.set_defaults(f=f)
    add = s.add_parser("add")
    add.add_argument("library")
    add.set_defaults(f=add_library)
    reset = s.add_parser("reboot")
    reset.add_argument("--bootsel", action="store_true")
    reset.set_defaults(f=reboot)
    comp = s.add_parser("completion")
    comp.add_argument("shell", choices=("bash",))
    comp.set_defaults(f=completion)
    a = p.parse_args()
    try:
        a.f(a)
    except subprocess.CalledProcessError as e:
        sys.exit(e.returncode)


if __name__ == "__main__":
    main()
