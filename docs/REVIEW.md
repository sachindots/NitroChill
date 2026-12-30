# NitroChill engineering review

## Current evidence

A single AN515-45 with BIOS V1.14 provided live CPU, Radeon and NVIDIA readings, two fan tachometers, an accepted Acer Turbo command and a visually verified rainbow wave. The five-minute timer and temperature triggers have software tests. One model and BIOS combination cannot establish support across the Nitro family.

## Highest priorities

1. **Prove physical cooling performance.** With both tachometers above 5,000 RPM, the test machine still reported a GPU thermal slowdown under a sustained workload. RPM verifies motion, not airflow or heat transfer. Check the vents, heatsinks and cooling assembly. To measure an improvement, compare similar workloads at the same room temperature, profile and power draw after maintenance. Stop if throttling persists. There is no verified temperature reduction claim.
2. **Validate recovery on hardware.** The service and kernel try to return to Auto on exit, sleep and loss of the refresh signal. Test suspend, hibernate, abrupt service failure and uninstall on an idle machine across several boots. Verify the actual RPM response. An ACPI error or kernel hang can prevent recovery.
3. **Reduce unnecessary noise.** Smart Fan uses firmware Auto and maximum, so transitions are audible. The thresholds and cooldowns are engineering choices. Calibrate them using sustained tests before offering more profiles. Intermediate duty settings would need a verified firmware fallback and evidence they never reduce needed cooling.
4. **Improve monitoring.** RPM can be missing or stale. Detect implausible, unchanged readings during controlled speed changes. Compare NVIDIA command-line sampling overhead with a short-lived NVML session and verify the discrete GPU continues entering runtime sleep.
5. **Expand compatibility carefully.** Collect model-specific WMI evidence for each additional board and test with both single-color and RGB keyboards. Prefer upstream hwmon control once the target kernel supports the board. Keep hardware writes disabled on unverified models.
6. **Strengthen release verification.** Add kernel build coverage, reproducible builds and signed release artifacts. A checksum verifies file integrity only when obtained from a trusted source. The current package is a community preview.
