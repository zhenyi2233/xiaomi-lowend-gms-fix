# Changelog

## Unreleased — 通用生成脚本 / 适配指南

- 新增 `tools/build_module.py`：从自己机器提取的 GmsCore / Phonesky / GSF / ExtShared 生成模块 zip。
- 新增 `tools/patch_gsf.py`、`tools/apkpatch.py`，以及带 CLI 的 `tools/make_extshared_clone.py`：实际修补 APK 而不是依赖写死的成品输入。
- 新增 `tools/patch_privapp_allowlist.py`：从 `adb logcat` 的缺失权限警告自动补权限 XML，支持 `--repack --logcat`。
- 新增 `tools/extract_from_device.py`（adb + su 提取 GmsCore/Phonesky/GSF/ExtShared）和 `tools/build_from_device.py`（一条命令完成提取→修补→打模块 zip）。
- 移除写死作者路径的 `build_v6.py` / `check_pulled_dex.py`。
- README 顶部明确“非通用刷机包”；新增 `docs/PORTING.md`，补充其他机型提取、构建、首启、补权限的流程。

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
