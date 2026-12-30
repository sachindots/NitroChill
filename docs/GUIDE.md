# Using NitroChill

## Model support

Full controls require the Nitro AN515-45 with Scala_CAS. The AN515-58, Predator PH16-72, PHN16-72 and PT14-51 support monitoring, Smart Fan, Turbo and Auto only if Linux exposes both fan controls and both RPM sensors through acer-wmi. They skip the bundled driver and lack its expiry timer. These native paths are experimental and have only been tested against simulated devices. The installer refuses all unlisted models.

## First run

1. Put the laptop on a hard, flat surface with the underside intake and side and rear exhausts unobstructed. Save your work. Start with a light workload.
2. Install using the [README](../README.md#install-on-ubuntu). Open **NitroChill** from the app menu. Check for **Live** beside the title. A dash indicates an unavailable sensor. The percentages and bars show utilization.
3. Select **Acer Auto** and note both RPM values. Tap **Turbo**. Listen for a rise in fan noise and check both exhausts and RPMs for 15–30 seconds. Fans already near maximum may change very little. An accepted command alone cannot verify rotation.
4. Choose **Smart Fan** for everyday use. Watch the temperatures during an ordinary workload. Never deliberately heat the laptop to test the thresholds.
5. On four-zone keyboards open **Keyboard**, choose **Static**, click the four keyboard zones to pick colors, set brightness and press **Apply lighting**. Check the physical keyboard. The on-screen colors are a preview. The firmware cannot reliably confirm visible colors or Fn-key brightness changes.

If temperatures keep climbing, a fan reads zero under Turbo, the exhaust has no airflow or the system shuts down, stop the load. Return to Acer Auto, shut down if necessary and check the cooling hardware before resuming. Higher fan speed cannot repair a clogged heatsink or failed fan.

## History

Open **History**. Use the left menu to switch between temperature and fan speed. Select a maximum of one minute, five minutes, fifteen minutes or one hour on the right. The horizontal axis shows elapsed time relative to the newest sample. The graph grows as readings arrive. Hover over a line to see the values at that time. Peak is the highest available value across the series in view.

Orange marks along the top indicate that NVIDIA reported thermal throttling. Gaps mean a sensor was unavailable, the GPU was asleep or samples were interrupted. The X axis includes time spent asleep. No artificial zeroes are added. The service stores up to 1,201 samples in a rolling file in /run, with no network upload. Restarting the service or rebooting clears it. The history is readable locally by other users on this computer.

To save the available readings, run `nitrochill history > sensors.csv`. The timestamp counts seconds since boot, including suspend time. Fan speed is RPM. Temperatures are degrees Celsius. Requests are Auto, Turbo or a percent. A request is not a measured RPM.

Have an older NitroChill service and a busy laptop? Download **NitroChill-Monitor.pyz** and run `python3 NitroChill-Monitor.pyz` in the download directory. It reads the existing service without changing any settings. With version 0.2, history builds only while this window is open. No driver installation is needed for this viewer.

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

Smart Fan releases maximum after 30 continuous seconds below the release thresholds. This avoids rapid switching. As a second path for light use, it releases maximum after 90 seconds with all reported loads under 35% and temperatures at least 3°C below their triggers. This path requires CPU load and either NVIDIA load or a sleeping discrete GPU. CPU load is averaged across all logical processors. A hot single-threaded task can trigger cooling through temperature. Missing readings are excluded. If CPU temperature disappears without another trigger, control returns to Acer. A missing NVIDIA driver can leave GPU utilization unavailable. Firmware temperature is used when available. A sleeping NVIDIA GPU is skipped.

Closing the window leaves the service running. Auto or Smart Fan persists. Timed Turbo does not persist across service restarts. A sample gap over 12 seconds cancels the timer and restores saved lighting. If either fan reports exactly zero after 15 seconds under software control, the service requests Auto and blocks further boosts until you select Acer Auto. Missing RPM is different from zero. If RPM is unavailable, verify physical airflow.

## Optional smooth curve

On the AN515-45, select **Smart Fan**, open **Fan curve**, then choose **Enable smooth curve**. This setting persists. It starts disabled. Switch back with **Disable smooth curve** or choose **Acer Auto** for immediate firmware control. Only try the new intermediate settings while the machine is cool and supervised. Physical response has not yet been verified. Avoid running a second controller.

Both fans take the highest target from these three sensor columns. Hover over the graph to inspect the mapping. Percentages are requested duty, not measured speed.

| CPU | NVIDIA | Radeon | Target |
| ---: | ---: | ---: | ---: |
| 67°C | 60°C | 62°C | 70% |
| 70°C | 63°C | 65°C | 75% |
| 73°C | 66°C | 68°C | 80% |
| 76°C | 69°C | 71°C | 85% |
| 79°C | 72°C | 74°C | 90% |
| 82°C | 75°C | 77°C | 95% |
| 85°C | 78°C | 80°C | Maximum |

Smart Fan waits for two warm samples before taking over from Auto. If either fan is already at 3,900 RPM or above under Auto, it skips the intermediate takeover. It can rise immediately to a higher step. The maximum triggers above take priority. After cooldown the curve descends by at most five points every six seconds. A one-degree margin reduces switching at boundaries. It releases the 70% step to Auto below the curve or after sustained light use with at least 10°C of headroom.

Intermediate control requires valid temperatures and both tachometers. A sleeping NVIDIA GPU is exempt. Sensor loss releases intermediate control, while a maximum trigger can still take precedence. A rejected duty command disables the curve and requests Auto. The kernel requests Auto after eight seconds without a duty refresh, or fifteen seconds without a Turbo refresh. Firmware failures can prevent recovery. If RPM falls unexpectedly, use Acer Auto and stop heavy work.

## Lighting

- **Static** lets you set four zones from left to right. To set a solid color, pick the same color for each zone.
- **Breathing**, **Shifting** and **Zoom** use a single selected color. **Neon** and **Wave** use the keyboard's palette. Direction applies to Wave and Shifting.
- Brightness runs from 0 to 100. Speed runs from 1 to 9 for effects. Use 0 brightness to turn the backlight off. Press **Apply lighting** to save.
- The last applied colors are system-wide. A firmware timeout or Fn brightness shortcut can change what you see. Apply again to restore it. Before removing the tool, select a visible static color that you want to keep. The keyboard controller may remember it even after uninstalling.

## Upgrade from 0.1 or 0.2

Pause heavy workloads, close the old window and install the new package with `sudo apt install ./nitrochill_0.3.0_amd64.deb`. Firmware controls cooling while the driver rebuilds. Reopen NitroChill. The old Adaptive setting becomes Smart Fan and `nitrochill adaptive` still works. The saved lighting setting carries over.

The optional AN515-45 setting is also available as `nitrochill curve on` or `nitrochill curve off`.

## Terminal shortcuts

```sh
nitrochill check
nitrochill status
nitrochill history > sensors.csv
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
