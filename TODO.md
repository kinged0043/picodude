# TODO

## Next (do these first)
- [ ] Verify `picodude new` / `picodude build` / `picodude flash` end to end on a real Pico
- [x] `picodude build`: handle an existing broken `compile_commands.json` symlink
- [x] `picodude build`: friendly error if cmake/ninja missing (point to `picodude doctor`)
- [x] `picodude flash`: fall back to copying the `.uf2` to the BOOTSEL drive if picotool fails
- [ ] `picodude new`: refuse to run if PICO_SDK_PATH is unset before creating the folder (currently creates after copytree)
- [ ] Add `--board` option (pico, pico_w, pico2) passed as `-DPICO_BOARD=...` to cmake
- [ ] Auto re-run cmake when `src/` file list changes (glob only runs at configure time)

## Features
- [ ] `picodude monitor`: serial console (find `/dev/ttyACM*`, use picotool or minicom/screen)
- [ ] `picodude add <lib>`: append hardware_i2c, hardware_spi, pico_stdio_usb, etc. to `target_link_libraries`
- [ ] `picodude info`: wrap `picotool info -a`
- [ ] `picodude reboot [--bootsel]`: wrap `picotool reboot`
- [ ] `picodude doctor`: also check udev rules for picotool and report versions
- [ ] Optional `picodude.toml` per project for board, extra libs, stdio settings
- [ ] Shell completions (bash)

## Packaging
- [ ] Add LICENSE
- [ ] Push to GitHub (kinged0043/picodude), tag v0.1.0
- [ ] Confirm `pipx install git+https://github.com/kinged0043/picodude` works from a clean machine
- [ ] GitHub Actions: run pytest on push

## Tests
- [ ] Mock subprocess to test `build` and `flash` command sequences
- [ ] Test `new` fails cleanly when PICO_SDK_PATH is unset
