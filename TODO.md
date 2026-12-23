# TODO

## Next (do these first)
- [ ] Verify `picodude new` / `picodude build` / `picodude flash` end to end on a real Pico
- [x] `picodude build`: handle an existing broken `compile_commands.json` symlink
- [x] `picodude build`: friendly error if cmake/ninja missing (point to `picodude doctor`)
- [x] `picodude flash`: fall back to copying the `.uf2` to the BOOTSEL drive if picotool fails
- [x] `picodude new`: refuse to run if PICO_SDK_PATH is unset before creating the folder
- [x] Add `--board` option (pico, pico_w, pico2) passed as `-DPICO_BOARD=...` to cmake
- [x] Auto re-run cmake when `src/` file list changes (glob only runs at configure time)

## Features
- [x] `picodude monitor`: serial console for `/dev/ttyACM*`
- [x] `picodude add <lib>`: append libraries to `target_link_libraries`
- [x] `picodude info`: wrap `picotool info -a`
- [x] `picodude reboot [--bootsel]`: wrap `picotool reboot`
- [x] `picodude doctor`: check udev rules for picotool and report versions
- [x] Optional `picodude.toml` per project for board, extra libs, stdio settings
- [x] Shell completions (bash)

## Packaging
- [x] Add LICENSE
- [x] Push to GitHub (kinged0043/picodude), tag v0.1.0
- [x] Confirm `pipx install git+https://github.com/kinged0043/picodude` works from a clean machine
- [x] GitHub Actions: run pytest on push

## Tests
- [x] Mock subprocess to test `build` and `flash` command sequences
- [x] Test `new` fails cleanly when PICO_SDK_PATH is unset
