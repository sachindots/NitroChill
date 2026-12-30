# NitroChill 0.4.0 engineering review

## What was verified

- One Acer Nitro AN515-45, Scala_CAS, BIOS V1.14, Ubuntu 26.04 and kernel 7.0.0-56-generic provided real high-load CPU and GPU temperatures, NVIDIA thermal flags and two tachometer readings. The candidate policy ran read-only alongside the installed 0.2 controller. It correctly called for maximum during sustained heat. The installed controller handled the live fan writes. The existing workload was left running.
- The 0.4 dashboard and desktop widget were rendered on an isolated display with live measurements and simulated data. The portable clients were tested with the installed 0.2 service. Only simulated previews are included in this repository. The earlier 0.2 service demonstrated both RPM readings, a timed boost and the rainbow Wave effect.
- GTK checks with a simulated service cover the five pages, themes, startup window, CSV export, keyboard fields, Turbo and cancellation, missing readings, a fan stall, read-only controls and the previous service. Opening the dashboard and widget in the same session was tested with the packaged client.
- The kernel module compiled against Ubuntu 7.0.0-42, -43, -48 and -56 headers. Compilation is separate from testing a loaded driver.
- Automated tests cover high load, bounded duty, cooldown, stale readings, graph retention, resume, timer cancellation, simulated stalls, partial command failures, rollback and native-model checks. The C test uses a fake transport to check the same fan commands that the driver sends.
- The Ubuntu package and AppStream entry are validated offline. Keep the current controller running during intensive work. Upgrade when idle.

## Remaining risks

1. **No demonstrated temperature improvement.** High fan speeds and thermal throttling can occur together. Check vents and heatsinks before comparing similar workloads, room temperatures and power profiles. Never defeat temperature limits to benchmark cooling.
2. **Intermediate duty remains experimental.** These settings use the Acer fan methods described by [Linux 7.0](https://github.com/torvalds/linux/blob/v7.0/drivers/platform/x86/acer-wmi.c) and the [AN515-45 kernel patch](https://lkml.iu.edu/2612.2/13735.html). The new steps were tested in software only. Firmware may ignore a request or select a different RPM. The 3,900 RPM takeover guard is a conservative heuristic. It cannot guarantee that Auto would not have chosen a higher speed later. Keep the curve off until a supervised, cool first run.
3. **Recovery needs physical coverage.** Test suspend, hibernation, shutdown, service loss and expiry while idle on a spare machine. A module timeout, service cleanup or ACPI request cannot guarantee recovery if firmware hangs. The native backend has no module timeout and never requests intermediate speeds.
4. **Additional models are provisional.** Native mode is restricted to named machines with both fan channels in Acer's kernel hwmon driver. It has been tested on fake sysfs devices only. Verify real Auto, Turbo and both tachometers separately for every model and BIOS.
5. **Widget limitations.** Window placement and stacking depend on the desktop compositor. This is a GTK window. Adding GNOME panel integration would require another component.
6. **Distribution and monitoring.** A kernel update can require driver changes. File checksums protect against corruption when compared with trusted copies. Future work includes signed release artifacts, offline build automation, testing NVIDIA polling overhead and more hardware reports.
