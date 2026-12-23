import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

BOOTSEL_MOUNT_ROOTS = (Path("/media"), Path("/run/media"))
APT_TOOL_PACKAGES = {
    "cmake": "cmake",
    "ninja": "ninja-build",
    "arm-none-eabi-gcc": "gcc-arm-none-eabi",
    "git": "git",
}
ARM_GCC_PACKAGES = ["libnewlib-arm-none-eabi", "libstdc++-arm-none-eabi-newlib"]
PICOTOOL_BUILD_PACKAGES = ["build-essential", "pkg-config", "libusb-1.0-0-dev"]


def run(cmd):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def sdk():
    p = os.environ.get("PICO_SDK_PATH")
    if not p:
        sys.exit("PICO_SDK_PATH is not set")
    return Path(p)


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

    board = getattr(a, "board", None)
    sources = sorted(str(path) for path in Path("src").glob("*.c"))
    build_dir = Path("build")
    cache = build_dir / "CMakeCache.txt"
    source_manifest = build_dir / ".picodude-sources.json"

    needs_configure = not cache.is_file() or not source_manifest.is_file()
    if not needs_configure:
        needs_configure = json.loads(
            source_manifest.read_text(encoding="utf-8")
        ) != sources
    if not needs_configure and board:
        cache_board = next(
            (
                line.partition("=")[2]
                for line in cache.read_text(encoding="utf-8").splitlines()
                if line.startswith("PICO_BOARD:")
            ),
            None,
        )
        needs_configure = cache_board != board

    if needs_configure:
        cmake = [
            "cmake",
            "-B",
            "build",
            "-G",
            "Ninja",
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
        ]
        if board:
            cmake.append(f"-DPICO_BOARD={board}")
        run(cmake)
        source_manifest.write_text(json.dumps(sources), encoding="utf-8")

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
        print(f"{'ok     ' if found else 'MISSING'} {t}")
        if not found:
            missing.append(t)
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
    ]:
        command = s.add_parser(name)
        if name in {"build", "flash"}:
            command.add_argument("--board", choices=("pico", "pico_w", "pico2"))
        command.set_defaults(f=f)
    a = p.parse_args()
    try:
        a.f(a)
    except subprocess.CalledProcessError as e:
        sys.exit(e.returncode)


if __name__ == "__main__":
    main()
