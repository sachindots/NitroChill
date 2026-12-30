<img src="docs/logo.svg" width="92" alt="">

# NitroChill

Automatic cooling, one-click fan Turbo and four-zone keyboard lighting for the **Acer Nitro AN515-45** on Linux.

![NitroChill GTK dashboard showing sample sensor data and a four-zone keyboard](docs/preview.png)

*Preview with simulated readings.* [User guide](docs/GUIDE.md) · [Releases](https://github.com/sachindots/NitroChill/releases) · [Report an issue](https://github.com/sachindots/NitroChill/issues)

## Supported models

| Acer laptop | Status | Fan and lighting coverage |
| --- | --- | --- |
| **Nitro AN515-45 · Scala_CAS · V1.14** | Hardware tested | Ryzen 7 5800H and RTX 3060 Laptop GPU. Dual RPM, Turbo requests and rainbow Wave confirmed on one unit. |
| AN515-45 · Scala_CAS with other BIOS or GPU variants | Same model, unverified | Model check can pass. Behavior may differ and RGB requires the four-zone option. |
| AN515-45 with another board | Blocked | No hardware writes. |
| AN515-44, AN515-46, AN515-55, AN515-57, AN515-58, AN517, Nitro V, Predator and all other models | Unsupported | Installation and driver checks reject them. |

Check the chassis before downloading. These commands do not require sudo.

```sh
cat /sys/class/dmi/id/{product_name,board_name,bios_version}
uname -r
```

[Request another model](https://github.com/sachindots/NitroChill/issues/new?template=model-request.md) · [Engineering review](docs/REVIEW.md) · [Download version 0.2.0](https://github.com/sachindots/NitroChill/releases/tag/v0.2.0)

## Compatibility

Experimental, unofficial community software. The installer and driver check for Acer, Nitro AN515-45 and the Scala_CAS board. The target environment is Ubuntu 26.04 x86-64 with a 7.0 kernel and matching headers. The first build targets BIOS V1.14, Ryzen 7 5800H, Radeon graphics and the RTX 3060 Laptop GPU. See the release notes for actual hardware test coverage. Other firmware versions may behave differently. RGB requires the optional four-zone keyboard. A red-only backlight cannot display other colors.

**Read before installing.** This package installs a locally compiled kernel module and starts a system service. A driver or firmware bug can cause a hang, unwanted fan behavior or persistent lighting changes. Review the [driver](driver/nitrochill.c) and [service](app/chill.py). Use only one fan or lighting controller. If Linux already exposes working Acer PWM controls, prefer that driver. Never bypass the model guard.

## Install on Ubuntu

Upgrading from 0.1.0? Pause heavy workloads first. The installer temporarily returns to firmware control while DKMS rebuilds. Close and reopen the app after upgrading. Your lighting and Auto preference carry over. Adaptive becomes Smart Fan.

Download the .deb and SHA256SUMS from the same [release](https://github.com/sachindots/NitroChill/releases). In the download directory, run

```sh
sha256sum --check SHA256SUMS
sudo apt install build-essential linux-headers-$(uname -r)
sudo apt install ./nitrochill_0.2.0_amd64.deb
nitrochill check
nitrochill
```

DKMS rebuilds the module for supported kernel updates. With Secure Boot, follow Ubuntu's module signing and MOK enrollment process. Keep Secure Boot enabled if you use it. [Troubleshooting and removal](docs/GUIDE.md#troubleshooting).

## Controls

- **Smart Fan** uses Acer Auto until a sustained temperature rise near a trigger, high temperature, NVIDIA thermal throttling or sustained load calls for both fans at maximum. After sustained cooling, it hands control back to Acer. This is the initial mode.
- **Turbo** requests maximum on both fans immediately for five minutes. Press Smart Fan or Acer Auto to end it early. Turbo changes fan behavior only. CPU boost clocks, GPU power and the desktop power profile stay untouched.
- **Acer Auto** leaves speed selection to the firmware.
- **Keyboard** supports four static colors and five firmware effects. The keyboard is left alone until you apply a setting. The service remembers the last setting across reboots.

The desktop app runs as your user. A systemd service accepts a small set of commands from root and the active local seat, and limits hardware requests through a model-specific WMI driver. The driver keeps the stock acer_wmi module in place. It exposes no arbitrary EC writes or low fan duty settings. Each maximum-speed request expires after 15 seconds without renewal. The driver attempts Auto on expiration, sleep, unload and shutdown. Firmware errors and kernel hangs can still prevent recovery. Check actual RPM and airflow.

## Develop and verify

```sh
python3 app/chill.py check       # read-only hardware checks
python3 app/chill.py status      # read-only values
python3 app/gui.py --preview     # simulated data, no control commands
python3 -m unittest discover -s tests -v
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
