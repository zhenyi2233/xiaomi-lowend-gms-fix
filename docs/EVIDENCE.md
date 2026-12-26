# 关键证据摘录

均来自真机 `adb logcat`；不包含账号、手机号或设备序列号。

## 1. GSF 被忽略（原始国行状态）

```text
I PKMSImpl: Skip scanning package: com.google.android.gsf, path=/system_ext/priv-app/GoogleServicesFramework, reason: boot scanning
```

同样的提示也出现在 `com.miui.dmregservice` 等内置包上；关键不是这一行单独存在，而是 `initIgnoreApps()` 的 `mIgnorePackages` 只在没有 `/product/priv-app/GmsCore` 时无条件加入 GSF。

## 2. v3 SELinux 上下文错误

```text
W system_server: type=1400 audit: avc: denied { getattr } for path="/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk"
  scontext=u:r:system_server:s0 tcontext=u:object_r:adb_data_file:s0 tclass=file permissive=0
W PackageManager: Failed to scan /system_ext/priv-app/GoogleServicesFramework: Failed to collect certificates from ... using APK Signature Scheme v3
```

## 3. v3 缺少 android.ext.shared

```text
I PKMSImpl: Skip scanning package: android.ext.shared, path=/system/app/ExtShared, reason: boot scanning
I PKMSImpl: Skip scanning package: com.android.printservice.recommendation, path=/system/app/PrintRecommendationService, reason: boot scanning
E System: java.lang.IllegalStateException: Missing required shared library:android.ext.shared
  at com.android.server.pm.PackageManagerService.getRequiredSharedLibrary(PackageManagerService.java:2605)
```

## 4. v4 伪 Global 触发国行硬件守卫

```text
E SystemServerI: CN hardware can't run Global build; reboot into recovery!!!
```

BootMonitor：

```text
I BootMonitor: note boot count: 3
recovery: reason is [BootMonitor]
```

## 5. v5 新 GMS 缺少特权权限

```text
W PermissionManager: Privileged permission android.permission.INSTALL_LOCATION_PROVIDER for package com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist
W PermissionManager: Privileged permission android.permission.PACKET_KEEPALIVE_OFFLOAD for package com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist
W PermissionManager: Privileged permission android.permission.LOG_COMPAT_CHANGE for package com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist
W PermissionManager: Privileged permission android.permission.READ_COMPAT_CHANGE_CONFIG for package com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist
W PermissionManager: Privileged permission android.permission.SATELLITE_COMMUNICATION for package com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist
E System: java.lang.IllegalStateException: Signature|privileged permissions not in privapp-permissions allowlist: {com.google.android.gms (/product/priv-app/GmsCore): ...}
```

## 6. v6 验证（开机成功）

```text
$ adb shell pm path com.google.android.gsf
package:/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk

$ adb shell pm path com.google.android.gms
package:/product/priv-app/GmsCore/GmsCore.apk

$ adb shell pm path com.android.vending
package:/product/priv-app/Phonesky/Phonesky.apk

$ adb shell getprop ro.product.mod_device
sunstone
```

GSF dumpsys 关键项：

```text
codePath=/system_ext/priv-app/GoogleServicesFramework
versionCode=34 minSdk=34 targetSdk=34
versionName=14-10347885
privateFlags=[ ... PRIVILEGED SYSTEM_EXT ...]
sharedUser=SharedUserSetting{... com.google.uid.shared/...}
android.permission.MANAGE_USERS: granted=true
android.permission.READ_DEVICE_CONFIG: granted=true
android.permission.INTERACT_ACROSS_USERS: granted=true
```

界面验证见 [images/01-play-store-login.png](images/01-play-store-login.png) 与 [images/02-google-sign-in.png](images/02-google-sign-in.png)。
