# Changelog

## v6.0 — 2026-12-25

- Add missing GMS 26.50 privileged permissions: INSTALL_LOCATION_PROVIDER, PACKET_KEEPALIVE_OFFLOAD, LOG_COMPAT_CHANGE, READ_COMPAT_CHANGE_CONFIG, SATELLITE_COMMUNICATION.
- Verified boot on Redmi Note 12 5G (sunstone) HyperOS 1.0.4.0 Android 14 with stock CN properties.
- Clear stale `/data/system/package_cache` after first boot; GSF/GMS/Play Store become `PRIVILEGED`.
- Confirmed Play Store login and Google account entry UI load after enabling a proxy.

## v5.0 (testing)

- Keep `ro.product.mod_device=sunstone`.
- Add renamed `ExtSharedHelper.apk` (package `com.miui.ext.shared.helper`) that still provides shared library `android.ext.shared`.
- Proper system_file SELinux labels on module tree.
- Add boot-attempt guard scripts.

## v4.0 (failed)

- Tried `ro.product.mod_device=sunstone_global`. Rejected by MIUI: `CN hardware can't run Global build; reboot into recovery!!!`, BootMonitor recovery. Do not use.

## v3.0 (failed)

- Full GMS package module. Failed due to adb_data_file SELinux labels and missing required shared library android.ext.shared.
