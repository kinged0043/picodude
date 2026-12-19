import argparse
import os
import shutil
import subprocess
import sys
from importlib.resources import files
from pathlib import Path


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
    shutil.copytree(str(files("picodude") / "template"), dest)
    # packaged as "gitignore" so build tools don't treat it as a real ignore file
    (dest / "gitignore").rename(dest / ".gitignore")
    shutil.copy(sdk() / "external" / "pico_sdk_import.cmake", dest)
    subprocess.run(["git", "init", "-q"], cwd=dest)
    print(f"Created {dest}. Next: cd {dest} && picodude build")


def build(a):
    run(["cmake", "-B", "build", "-G", "Ninja", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"])
    run(["ninja", "-C", "build"])
    link = Path("compile_commands.json")
    if not link.exists():
        link.symlink_to("build/compile_commands.json")


def flash(a):
    build(a)
    uf2 = next(Path("build").glob("*.uf2"), None)
    if not uf2:
        sys.exit("no .uf2 found in build/")
    run(["picotool", "load", "-fx", str(uf2)])


def clean(a):
    shutil.rmtree("build", ignore_errors=True)


def doctor(a):
    for t in ["cmake", "ninja", "arm-none-eabi-gcc", "picotool", "git"]:
        print(f"{'ok     ' if shutil.which(t) else 'MISSING'} {t}")
    print(f"{'ok     ' if os.environ.get('PICO_SDK_PATH') else 'MISSING'} PICO_SDK_PATH")


def main():
    p = argparse.ArgumentParser(prog="picodude")
    s = p.add_subparsers(dest="cmd", required=True)
    n = s.add_parser("new")
    n.add_argument("name")
    n.set_defaults(f=new)
    for name, f in [("build", build), ("flash", flash), ("clean", clean), ("doctor", doctor)]:
        s.add_parser(name).set_defaults(f=f)
    a = p.parse_args()
    try:
        a.f(a)
    except subprocess.CalledProcessError as e:
        sys.exit(e.returncode)


if __name__ == "__main__":
    main()
