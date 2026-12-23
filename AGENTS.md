# AGENTS.md

Context for coding agents working on `picodude`.

## What this is

A small Python CLI (`picodude`) installed with pipx. It scaffolds, builds and flashes Raspberry Pi Pico C SDK projects. It replaces a hand-copied CMakeLists.txt + Makefile workflow.

## Owner context

- Owner is Ed, an electronics engineer coming from AVR (avrdude/avr-gcc/avr-libc). Mental map: picotool ~ avrdude, arm-none-eabi-gcc ~ avr-gcc, pico-sdk + newlib ~ avr-libc.
- Uses Linux Mint with **bash** (not zsh), and the **Zed** editor (clangd for completion). No VS Code.
- Prefers concise answers and simple lists over long explanations.

## Layout

```
picodude/cli.py            all commands
picodude/template/         files copied by `picodude new` (CMakeLists.txt, gitignore, src/main.c)
tests/test_cli.py    pytest tests
pyproject.toml       hatchling build, entry point `picodude = picodude.cli:main`
.github/workflows/test.yml  GitHub Actions pytest workflow
TODO.md              roadmap and open tasks
```

## Rules

- Standard library only unless there is a strong reason. Python >= 3.9.
- Runtime dependencies: `pyserial` powers `monitor`; `tomli` supports
  `picodude.toml` on Python < 3.11. Both are declared in `pyproject.toml` and
  pinned in `requirements.txt`.
- Keep build/flash commands thin wrappers over cmake, ninja and picotool. `setup` may orchestrate apt-get, git, and cmake with explicit confirmation.
- Template CMakeLists.txt must stay drop-in: project name = folder name, sources globbed from `src/*.c`. Do not add per-project edits.
- The template ignore file is stored as `gitignore` (no dot) and renamed to `.gitignore` by `picodude new`. Keep it that way.
- `pico_sdk_import.cmake` is copied from `$PICO_SDK_PATH/external/` at scaffold time, not bundled.
- Errors: use `sys.exit("message")` for user errors, propagate subprocess exit codes.
- `picodude build` should direct users to `picodude doctor` when cmake or ninja is missing, and repair a dangling `compile_commands.json` symlink.
- `picodude flash` should try picotool first, then copy the UF2 only to a detected `RPI-RP2` BOOTSEL volume if picotool fails.
- `picodude doctor` is check-only and suggests `picodude setup` when requirements are missing.
- `picodude setup` uses `apt-get` and is limited to Debian-based Linux. It prompts before installing packages, cloning the Pico SDK to `~/pico/pico-sdk`, or building picotool; SDK configuration is persisted in `~/.bashrc`.
- Never assume zsh. Shell snippets in docs use bash and `~/.bashrc`.
- Keep the README usage section in sync with any command change.

## Dev workflow

```bash
pipx install -e .          # editable install, changes apply instantly
pip install pytest         # inside a venv: python3 -m venv .venv && . .venv/bin/activate
pytest
picodude doctor
```

Use `picodude setup` on Debian-based Linux to install missing toolchain components.
GitHub Actions runs pytest on pushes and pull requests using Python 3.9.

Manual end-to-end check (needs the toolchain and a board): `picodude new t && cd t && picodude build && picodude flash`.

## Definition of done

- `pytest` passes.
- The GitHub Actions pytest workflow passes.
- `picodude doctor`, `picodude setup`, `picodude new`, `picodude build`, and `picodude flash` behave as documented in README.
- No new dependencies without a note in this file.
