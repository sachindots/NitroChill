<img src="docs/logo.svg" width="92" alt="">

# NitroChill

A compact Linux dashboard and desktop widget for Smart Fan, temperature history, Turbo and four-zone RGB on **Acer Nitro AN515-45**. Four additional Acer models have experimental support through the Linux acer-wmi driver.

![NitroChill GTK dashboard showing sample temperature histories and both fan speeds](docs/preview.png)

*Preview with simulated readings.* [User guide](docs/GUIDE.md) · [Releases](https://github.com/sachindots/NitroChill/releases) · [Report an issue](https://github.com/sachindots/NitroChill/issues)

## Dashboard and widget

Open **NitroChill Widget** from the app menu or click **Widget** on the dashboard. Drag the top bar to position the widget. It shows CPU and NVIDIA temperatures, both fan speeds, thermal warnings and a five-minute Turbo button.

![Compact widget with simulated temperatures and both RPMs](docs/widget.png)

[Dark theme](docs/dark.png) · [Keyboard editor](docs/keyboard.png) · [Fan curve](docs/curve.png) · [RPM graph](docs/fans.png)

**Already running NitroChill 0.2 or 0.3?** Keep the controller running. Download [NitroChill.pyz](https://github.com/sachindots/NitroChill/releases/download/v0.4.0/NitroChill.pyz) and run `/usr/bin/python3 -Es NitroChill.pyz` as your regular user. Append `--widget` for the compact view. The [read-only monitor](https://github.com/sachindots/NitroChill/releases/download/v0.4.0/NitroChill-Monitor.pyz) supports the same widget. Both clients require the installed service for live readings. Version 0.2 collects history only while the client is open and cannot apply intermediate fan speeds.

## Supported models

| Acer laptop | Status | Fan and lighting coverage |
| --- | --- | --- |
| **Nitro AN515-45 · Scala_CAS · V1.14** | Hardware tested | Ryzen 7 5800H and RTX 3060 Laptop GPU. RPM, Turbo, Wave and high-load monitoring confirmed on one unit. New intermediate speeds are software-tested only. |
| AN515-45 · Scala_CAS with other BIOS or GPU variants | Same model, unverified | Model check can pass. Behavior may differ and RGB requires the four-zone option. |
| AN515-45 with another board | Blocked | No hardware writes. |
| **Nitro AN515-58** | Experimental native controls | Both Acer PWM channels and both tachometers required. Auto, Turbo, Smart Fan with two modes and graphs. No RGB or intermediate settings. |
| **Predator PH16-72, PHN16-72, PT14-51** | Experimental native controls | Same requirements and features as AN515-58. No testing on physical units yet. |
| AN515-44, AN515-46, AN515-55, AN515-57, AN517, Nitro V and other unlisted models | Unsupported | Installation and driver checks reject them. |

The four native models must expose `fan1_input`, `fan2_input`, `pwm1_enable` and `pwm2_enable` in the kernel's `/sys/devices/platform/acer-wmi/hwmon/hwmon*/` directory. Their model names and automatic and maximum mode mappings come from [Linux 7.0 acer-wmi.c](https://github.com/torvalds/linux/blob/v7.0/drivers/platform/x86/acer-wmi.c). These paths were tested with simulated devices only.

Check the chassis before downloading. These commands do not require sudo.

```sh
cat /sys/class/dmi/id/{product_name,board_name,bios_version}
uname -r
```

[Request another model](https://github.com/sachindots/NitroChill/issues/new?template=model-request.md) · [Engineering review](docs/REVIEW.md) · [Download version 0.4.0](https://github.com/sachindots/NitroChill/releases/tag/v0.4.0)

## Compatibility

Experimental, unofficial community software. The installer checks the model and hardware interfaces. Only AN515-45 with Scala_CAS uses the bundled driver. The target environment is Ubuntu 26.04 x86-64 with a 7.0 kernel and matching headers. The first build targets BIOS V1.14, Ryzen 7 5800H, Radeon graphics and the RTX 3060 Laptop GPU. See the release notes for actual hardware test coverage. Other firmware versions may behave differently. RGB requires the optional four-zone keyboard. A red-only backlight cannot display other colors.

**Read before installing.** The package starts a system service. The AN515-45 also loads a locally compiled kernel driver. A driver or firmware bug can cause a hang, unwanted fan behavior or persistent lighting changes. Review the [driver](driver/nitrochill.c) and [service](app/chill.py). Use only one fan or lighting controller. The AN515-45 installer refuses to replace existing Acer PWM controls. Never bypass the model guard.

## Install on Ubuntu

Upgrading from an earlier release? Pause heavy workloads first. The installer temporarily returns to firmware control while DKMS rebuilds. Close and reopen the app after upgrading. Your lighting and Auto preference carry over. Adaptive becomes Smart Fan.

Download the .deb and SHA256SUMS from the same [release](https://github.com/sachindots/NitroChill/releases). In the download directory, run

```sh
sha256sum --check --ignore-missing SHA256SUMS
sudo apt install build-essential linux-headers-$(uname -r)
sudo apt install ./nitrochill_0.4.0_amd64.deb
nitrochill check
nitrochill
```

DKMS rebuilds the module for supported kernel updates. With Secure Boot, follow Ubuntu's module signing and MOK enrollment process. Keep Secure Boot enabled if you use it. [Troubleshooting and removal](docs/GUIDE.md#troubleshooting).

## New in 0.4.0

- **Overview** groups temperatures, utilization, fan RPM, cooling modes and a five-minute graph. **Cooling** shows how Smart Fan chooses speed and whether intermediate speeds are available.
- **History** charts up to one hour of temperatures or fan RPM. Inspect samples, see peaks, spot NVIDIA throttling and export the available samples to CSV.
- **Keyboard** has a four-zone color picker, editable hex values and a shortcut to copy a solid color across the keys. Effects only show the color and direction options they support.
- **Settings** remembers light or dark appearance and which window opens first. The widget and dashboard can run independently or together.

## Controls

- **Smart Fan** starts in Auto. With the optional curve it adds 70–95% intermediate requests. In either case, a sustained temperature rise near a trigger, high temperature, NVIDIA thermal throttling or sustained load calls for both fans at maximum. After sustained cooling, it hands control back to Acer. This is the initial mode.
- **Turbo** requests maximum on both fans immediately for five minutes. Press Smart Fan or Acer Auto to end it early. Turbo changes fan behavior only. CPU boost clocks, GPU power and the desktop power profile stay untouched.
- **Acer Auto** leaves speed selection to the firmware.
- **Keyboard** supports four static colors and five firmware effects. The keyboard is left alone until you apply a setting. The service remembers the last setting across reboots.

The desktop app runs as your user. A systemd service accepts a small set of commands from root and the active local seat. On the AN515-45 it uses a model-specific WMI driver. The driver keeps the stock acer_wmi module in place. It exposes no arbitrary EC writes or low fan duty settings. The module expires an intermediate request after 8 seconds and maximum after 15 seconds without renewal. Native hwmon models have systemd cleanup but no kernel expiry. The driver attempts Auto on expiration, sleep, unload and shutdown. Firmware errors and kernel hangs can still prevent recovery. Check actual RPM and airflow.

## Develop and verify

```sh
python3 app/chill.py check       # read-only hardware checks
python3 app/chill.py status      # read-only values
python3 app/gui.py --preview     # simulated data, no control commands
python3 -m unittest discover -s tests -v
xvfb-run -a python3 tests/ui_smoke.py  # GTK controls and simulated service
cc -Wall -Werror tests/fan_commands.c -o dist-fan-test && ./dist-fan-test
make -C driver W=1              # compile only
./build.sh                      # package source for DKMS in dist/
```

The unit tests use temporary files and local Unix sockets. They do not test the firmware. For a hardware check, follow the [first-run procedure](docs/GUIDE.md#first-run).

## Implementation references

- [Linux 7.0 acer-wmi.c](https://github.com/torvalds/linux/blob/v7.0/drivers/platform/x86/acer-wmi.c) defines the WMI fan bitmap, mode fields and sensor IDs. [Linux WMI API](https://docs.kernel.org/driver-api/wmi.html) documents bus binding.
- [AN515-45 kernel patch](https://lkml.iu.edu/2612.2/13735.html) reports successful RPM, temperature and PWM testing on BIOS V1.13. It describes issues with gaming power profiles. This project leaves those profiles alone.
- [MeetSolanki530's BIOS V1.14 findings](https://github.com/MeetSolanki530/NitroSense-Linux-AN515-45/blob/main/docs-rgb-findings.md) and [driver patch](https://github.com/MeetSolanki530/NitroSense-Linux-AN515-45/blob/main/patches/linuwu-sense-an515-45-rgb.patch) document the keyboard wake sequence, effect flags and four-byte zone writes.
- [NitroPenguin](https://github.com/Creepyrishi/NitroPenguin/tree/336d0506faef1089168d515a3cce372a80487507/driver), [facer](https://github.com/JafarAkhondali/acer-predator-turbo-and-rgb-keyboard-linux-module), [Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense) and [AN515-45 field tests](https://github.com/itsdavidmandal/nitro-an515-45-linux) provide model-specific protocol references.
- [NVIDIA's Optimus guide](https://docs.nvidia.com/datacenter/tesla/driver-installation-guide/620/optimus-laptops-and-multi-gpu-desktop-systems.html) covers runtime power management. NitroChill skips nvidia-smi when PCI runtime status indicates sleep.

GPL-2.0-only. Developed with AI assistance. No affiliation with Acer or NVIDIA.
