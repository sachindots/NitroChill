---
name: Request model support
about: Share read-only system information for a laptop that cannot run NitroChill yet
title: "[Model] "
---
Please include only the details below. Do not bypass the driver guard, load a module on an unsupported machine, or include serial numbers.

- Acer model and board name
- BIOS version
- Linux distribution and kernel
- Keyboard type (four-zone RGB, single color, unknown)
- Existing fan, keyboard or Linux hwmon support

These commands only read the model, board, BIOS and kernel.

```sh
cat /sys/class/dmi/id/{product_name,board_name,bios_version}
uname -r
```
