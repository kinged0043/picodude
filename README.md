# picodude

Tiny CLI to scaffold, build and flash Raspberry Pi Pico (RP2040/RP2350) C SDK projects from the terminal.

## Install

```bash
pipx install git+https://github.com/kinged0043/picodude
# or, from a local clone (editable):
pipx install -e .
```

## Requirements

`cmake`, `ninja`, `arm-none-eabi-gcc`, `picotool`, `git`, and a valid `PICO_SDK_PATH`. Run `picodude doctor` to check.

On Debian-based Linux distributions such as Linux Mint, `picodude setup` interactively offers to install missing apt packages, clone the Pico SDK into `~/pico/pico-sdk`, configure `PICO_SDK_PATH` in `~/.bashrc`, and build picotool into `~/.local`. It requires internet access and may ask for `sudo` approval. After setup, run `source ~/.bashrc`.

If picotool cannot access the board, install its udev rules from `~/pico/picotool/udev/` into `/etc/udev/rules.d/` and reload the rules.

## Usage

```bash
picodude setup         # install tools on Debian-based Linux
picodude doctor        # check tools and env
picodude new blink     # scaffold ./blink from the template
cd blink
picodude build         # cmake + ninja, links compile_commands.json for clangd
picodude flash         # build, flash with picotool or copy UF2 to BOOTSEL
picodude clean         # remove build/
```
