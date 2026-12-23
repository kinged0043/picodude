# picodude

Tiny CLI to scaffold, build and flash Raspberry Pi Pico (RP2040/RP2350) C SDK projects from the terminal.

## Install with pipx

```bash
pipx install picodude
```

## Build or install from source

Use this if you want to work from a local checkout; `pipx` builds and installs
the project in an isolated environment, and editable mode applies your changes
immediately.

```bash
git clone https://github.com/kinged0043/picodude.git
cd picodude
pipx install -e .
```

## Requirements

`cmake`, `ninja`, `arm-none-eabi-gcc`, `picotool`, `git`, and a valid
`PICO_SDK_PATH`. Run `picodude doctor` to check tool availability and versions,
SDK configuration, and picotool udev rules. Serial monitoring uses pyserial,
which is installed with picodude.

On Debian-based Linux distributions such as Linux Mint, `picodude setup` interactively offers to install missing apt packages, clone the Pico SDK into `~/pico/pico-sdk`, configure `PICO_SDK_PATH` in `~/.bashrc`, and build picotool into `~/.local`. It requires internet access and may ask for `sudo` approval. After setup, run `source ~/.bashrc`.

If picotool cannot access the board, install its udev rules from `~/pico/picotool/udev/` into `/etc/udev/rules.d/` and reload the rules.

## Usage

```bash
picodude setup         # install tools on Debian-based Linux
picodude doctor        # check tools and env
picodude new blink     # scaffold ./blink from the template
cd blink
picodude build         # cmake + ninja, links compile_commands.json for clangd
picodude build --board pico_w  # select pico, pico_w, or pico2
picodude flash         # build, flash with picotool or copy UF2 to BOOTSEL
picodude flash --board pico2   # select the target board and flash
picodude monitor       # monitor the Pico's USB serial output
picodude add hardware_i2c  # link an additional Pico SDK library
picodude info          # show picotool device information
picodude reboot --bootsel  # reboot the board into BOOTSEL
picodude clean         # remove build/
```

`build` automatically reruns CMake when the `src/*.c` file list changes or when
the requested board differs from the current configuration.

Projects scaffolded with the current template can use an optional
`picodude.toml` to configure the board, additional libraries, and standard I/O:

```toml
board = "pico_w"
libraries = ["hardware_i2c", "hardware_spi"]
stdio_usb = true
stdio_uart = false
```

The `--board` argument overrides the configured board. `picodude add <library>`
adds a CMake library link and is safe to repeat. `monitor` automatically uses a
single `/dev/ttyACM*` device; use `--port` if more than one Pico is connected,
and `--baud` to change the default 115200 baud rate.

Enable Bash completions for future shells by adding this line to `~/.bashrc`:

```bash
eval "$(picodude completion bash)"
```
