import os
import subprocess
import sys
from pathlib import Path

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