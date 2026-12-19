# picodude

Tiny CLI to scaffold, build and flash Raspberry Pi Pico (RP2040/RP2350) C SDK projects from the terminal.

## Install

```bash
pipx install git+https://github.com/kinged0043/picodude
# or, from a local clone (editable):
pipx install -e .
```

## Requirements

`cmake`, `ninja`, `arm-none-eabi-gcc`, `picotool`, `git`, and `PICO_SDK_PATH` set. Run `picodude doctor` to check.

## Usage

```bash
picodude doctor        # check tools and env
picodude new blink     # scaffold ./blink from the template
cd blink
picodude build         # cmake + ninja, links compile_commands.json for clangd
picodude flash         # build, then picotool load -fx
picodude clean         # remove build/
```

Sources go in `src/*.c`. Re-run `picodude clean && picodude build` after adding new files (glob runs at configure time).
