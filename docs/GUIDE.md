# Using NitroChill

## First run

1. Put the laptop on a hard, flat surface with the underside intake and side and rear exhausts unobstructed. Save your work. Start with a light workload.
2. Install using the [README](../README.md#install-on-ubuntu). Open **NitroChill** from the app menu. Check for **Live** beside the title. A dash indicates an unavailable sensor. The percentages and bars show utilization.
3. Select **Acer Auto** and note both RPM values. Tap **Turbo**. Listen for a rise in fan noise and check both exhausts and RPMs for 15–30 seconds. Fans already near maximum may change very little. An accepted command alone cannot verify rotation.
4. Choose **Smart Fan** for everyday use. Watch the temperatures during an ordinary workload. Never deliberately heat the laptop to test the thresholds.
5. Choose **Static**, click the four keyboard zones to pick colors, set brightness and press **Apply lighting**. Check the physical keyboard. The on-screen colors are a preview. The firmware cannot reliably confirm visible colors or Fn-key brightness changes.

If temperatures keep climbing, a fan reads zero under Turbo, the exhaust has no airflow or the system shuts down, stop the load. Return to Acer Auto, shut down if necessary and check the cooling hardware before resuming. Higher fan speed cannot repair a clogged heatsink or failed fan.

## Cooling modes

| Control | What happens |
| --- | --- |
| Smart Fan | Starts in Acer Auto. Requests both fans at maximum when any trigger below fires. |
| Acer Auto | Cancels the timer and hands cooling to Acer. Use this to clear a stall warning after checking the fans. |
| Turbo | Requests maximum immediately for five minutes. Another tap restarts the timer. Returns to the prior mode, which can still request maximum if hot. |

The service checks about every three seconds. These are chosen control settings, not manufacturer limits.

| Sensor | Start maximum | Cool enough to release |
| --- | ---: | ---: |
| Ryzen CPU | 85°C | 78°C or less |
| NVIDIA GPU | 78°C | 71°C or less |
| Radeon integrated GPU | 80°C | 73°C or less |
| Any processor load | At least 90% on two consecutive samples | All available loads below 75% |

Smart Fan can start earlier when a processor warms on three consecutive samples, rises at least 4°C over that interval, comes within 5°C of its trigger and has at least 55% load. An NVIDIA thermal slowdown also triggers maximum. A warning appears when the driver reports throttling, or when the CPU remains at 90°C or higher or the NVIDIA GPU at 85°C or higher after one minute of maximum cooling. Reduce the workload and check airflow if that happens.

Smart Fan releases maximum after 30 continuous seconds below the release thresholds. This avoids rapid switching. As a second path for light use, it returns to Auto after 90 seconds with all reported loads under 35% and temperatures at least 3°C below their triggers. This path requires CPU load and either NVIDIA load or a sleeping discrete GPU. CPU load is averaged across all logical processors. A hot single-threaded task can trigger cooling through temperature. Missing readings are excluded. If CPU temperature disappears without another trigger, control returns to Acer. A missing NVIDIA driver can leave GPU utilization unavailable. Firmware temperature is used when available. A sleeping NVIDIA GPU is skipped.

Closing the window leaves the service running. Auto or Smart Fan persists. Timed Turbo does not persist across service restarts. A sample gap over 12 seconds cancels the timer and restores saved lighting. If either fan reports exactly zero after 15 seconds at maximum, the service requests Auto and blocks further boosts until you select Acer Auto. Missing RPM is different from zero. If RPM is unavailable, verify physical airflow.

## Lighting

- **Static** lets you set four zones from left to right. To set a solid color, pick the same color for each zone.
- **Breathing**, **Shifting** and **Zoom** use a single selected color. **Neon** and **Wave** use the keyboard's palette. Direction applies to Wave and Shifting.
- Brightness runs from 0 to 100. Speed runs from 1 to 9 for effects. Use 0 brightness to turn the backlight off. Press **Apply lighting** to save.
- The last applied colors are system-wide. A firmware timeout or Fn brightness shortcut can change what you see. Apply again to restore it. Before removing the tool, select a visible static color that you want to keep. The keyboard controller may remember it even after uninstalling.

## Upgrade from 0.1.0

Pause heavy workloads, close the old window and install the new package with `sudo apt install ./nitrochill_0.2.0_amd64.deb`. Firmware controls cooling while the driver rebuilds. Reopen NitroChill. The old Adaptive setting becomes Smart Fan and `nitrochill adaptive` still works. The saved lighting setting carries over.

## Terminal shortcuts

```sh
nitrochill check
nitrochill status
nitrochill turbo
nitrochill smart
nitrochill auto
nitrochill rgb 0 4 85 1 30EAC9 38ACFF 956BFF FF5789
nitrochill rgb 3 4 75 1 FF2244 FF2244 FF2244 FF2244
```

The RGB arguments are effect ID (0 Static, 1 Breathing, 2 Neon, 3 Wave, 4 Shifting, 5 Zoom), speed, brightness, direction (1 left, 2 right), then four six-digit RGB values without #. Use normal user permissions on the active local desktop. In GNOME Settings → Keyboard → Custom Shortcuts, you can bind `nitrochill turbo` and `nitrochill auto` to spare keys.

## Troubleshooting

**Offline or no RPM.** Check the following before relying on the app.

```sh
nitrochill check
systemctl status nitrochill --no-pager
journalctl -u nitrochill -b -n 50 --no-pager
dkms status
mokutil --sb-state
```

If Secure Boot rejects the module, use [Ubuntu's Secure Boot instructions](https://wiki.ubuntu.com/UEFI/SecureBoot) to enroll the DKMS signing key. For a missing build after a kernel update, install matching headers, run `sudo dkms autoinstall -k "$(uname -r)"` and then `sudo systemctl restart nitrochill`. If compilation fails, leave the firmware in control. A newer kernel may provide Acer PWM support directly.

**Temperatures stay high.** Check the active workload and power profile. Performance mode can keep CPU power high. If desired, try `powerprofilesctl set balanced` and restore with `powerprofilesctl set performance`. NitroChill never makes that change for you. Follow [Acer's ventilation and cleaning advice](https://community.acer.com/en/en/kb/articles/546-how-can-i-reduce-the-heat-and-fan-noise-coming-from-my-computer). Shut down and disconnect power before cleaning. Seek service if a fan grinds, fails to turn, or cooling remains poor.

**Keyboard stays dark.** Verify the four-zone option, increase brightness with Fn, and try Wave at 80%. If needed, shut down fully and consult Acer support for the correct power reset for your model. Avoid raw EC writes.

**Reporting a problem.** Include model, BIOS, kernel, app version, mode, RPM and temperatures. Redact usernames, serial numbers and unrelated log entries. Do not send passwords or full system dumps.

## Stop or remove

```sh
nitrochill auto
sudo systemctl disable --now nitrochill
sudo apt purge nitrochill
```

If the app is offline, skip the first command. Stopping the service requests Auto. Purging unloads the module and removes saved settings. If fans do not return to normal, shut down fully and check the hardware. DKMS may be needed by other drivers and is left installed.
