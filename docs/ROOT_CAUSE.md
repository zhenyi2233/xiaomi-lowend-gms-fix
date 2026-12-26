# 根因分析与排错记录

以下内容来自一台 Redmi Note 12 5G（sunstone，22101317C，HyperOS 1.0.4.0.UMQCNXM，Android 14，FolkPatch/APatch 115478）的真机日志与反编译结论。

## 1. GSF 为什么被跳过

反编译的 HyperOS `PackageManagerServiceImpl.initIgnoreApps()`：

```java
if (!IS_INTERNATIONAL_BUILD) {
    if (new File("/product/priv-app/GmsCore").exists()) {
        this.mIgnorePackages.add("android.ext.shared");
        this.mIgnorePackages.add("com.android.printservice.recommendation");
    } else {
        this.mIgnorePackages.add("com.google.android.gsf");
    }
}
```

`shouldIgnoreApp()` 命中忽略名单时打印：

```text
Skip scanning package: com.google.android.gsf, path=..., reason: boot scanning
```

所以它不是 APK 解析失败，也不是安装阶段的 `INSTALL_FAILED_DUPLICATE_PERMISSION`，而是启动扫描前被 MIUI 主动忽略。该分支只对 `!IS_INTERNATIONAL_BUILD` 生效；国行旗舰能跑 Google 是出厂已有 `/product/priv-app/GmsCore` 与配套组件，不是靠改地区属性。

参考反编译源：<https://github.com/raghavt20/miui-services/blob/master/sources/com/android/server/pm/PackageManagerServiceImpl.java>

## 2. 第一版模块（v3）为何卡米

把全套 GMS 按 Magisk 模块布局挂载后，日志给出两个独立问题：

### 2.1 SELinux 上下文

```text
W system_server: avc: denied { getattr } ... path="/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk"
  scontext=u:r:system_server:s0 tcontext=u:object_r:adb_data_file:s0
W PackageManager: Failed to collect certificates from .../GoogleServicesFramework.apk using APK Signature Scheme v3
```

手工解压到 `/data/adb/modules/...` 的文件继承了 `adb_data_file` 上下文。必须在启动前：

```bash
chcon -R u:object_r:system_file:s0 /data/adb/modules/gmsfix-v6/system
```

### 2.2 Android 14 强制共享库 android.ext.shared

一旦 `/product/priv-app/GmsCore` 存在，MIUI 会把 `android.ext.shared` 也加入忽略名单。Android 14 的 PackageManagerService 对 `SYSTEM_SHARED_LIBRARY_SHARED` 有必需检查，结果：

```text
E System: java.lang.IllegalStateException: Missing required shared library:android.ext.shared
  at com.android.server.pm.PackageManagerService.getRequiredSharedLibrary
```

解决：`tools/make_extshared_clone.py` 将系统 `/system/app/ExtShared/ExtShared.apk` 的 AndroidManifest 包名改为 `com.miui.ext.shared.helper`，只改 `package` 属性，`<library android:name="android.ext.shared">` 原样保留；再用 ZIP 重打包并把原 APK Signing Block 拼回，原证书保留。新的包名不在忽略名单中，系统扫描它并注册 `android.ext.shared` 共享库。原签名摘要已失效，但系统分区模块走 skipVerify，只用于取证书；这在真机验证通过。

克隆 APK 的 SHA-256：`352b2a0f1e53e57b88cb7d862477c10c9a5767e59288a21182a1a7d9442abce4`。

## 3. 伪装 Global 的 v4 为何进 Recovery

v3 失败后曾尝试：

```properties
ro.product.mod_device=sunstone_global
```

重启后系统服务在启动 PackageManager 前即终止：

```text
E SystemServerI: CN hardware can't run Global build; reboot into recovery!!!
```

MIUI BootMonitor 在启动失败计数达到 3 次后主动进入 Recovery：

```text
BootMonitor: note boot count: 3
recovery: reason is [BootMonitor]
```

**不要在国际化检查上伪装国行硬件。** v5 起恢复 `ro.product.mod_device=sunstone`。

## 4. v5 为何能开机但 GMS 仍崩溃

修复 SELinux、新增 ExtSharedHelper 后在 CN 属性下启动成功。GMS 26.50.31 比原 ROM 权限白名单新，缺少 5 个特权权限：

```text
W PermissionManager: Privileged permission android.permission.INSTALL_LOCATION_PROVIDER for package com.google.android.gms (/product/priv-app/GmsCore) not in privapp-permissions allowlist
... PACKET_KEEPALIVE_OFFLOAD
... LOG_COMPAT_CHANGE
... READ_COMPAT_CHANGE_CONFIG
... SATELLITE_COMMUNICATION
E System: java.lang.IllegalStateException: Signature|privileged permissions not in privapp-permissions allowlist
```

v6 在 `system/etc/permissions/privapp-permissions-gms-international-product.xml` 和 `system/product/etc/permissions/` 副本的 `com.google.android.gms` 小节补入上述 5 条，GMS allowlist 条目从 112 增至 117。

## 5. 最后的坑：PackageManager 旧缓存

v6 首次开机后 `pm path` 已有系统应用，但启动 LINE 时 GSF provider / Play 商店类 `ClassNotFoundException`，而且 dumpsys 显示旧版本号。原因是之前多次失败/旧模块扫描在 `/data/system/package_cache/` 留了旧包信息（旧 GSF manifest + 新 GSF DEX）。清缓存重启后版本正确：

- GSF versionName `14-10347885`，versionCode 34
- GMS versionName `26.50.31`，versionCode 265031013
- vending versionName `54.2.12-31`，versionCode 85421230

## 6. 最终组成

| 路径 | 来源 | 作用 |
|---|---|---|
| `system/product/priv-app/GmsCore/GmsCore.apk` | 真机已装 data app 拉取（干净 DEX，SHA `81a7cb9d...`） | 让 MIUI 进入有 GmsCore 分支 |
| `system/product/priv-app/Phonesky/Phonesky.apk` | 真机已装 data app 拉取（SHA `f9a3a621...`） | Play 商店，特权系统应用 |
| `system/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk` | ROM 原版 GSF 14，manifest 等长替换 `androidx`→`androidX`，保留签名块 | GSF 特权系统应用 |
| `system/product/priv-app/ExtSharedHelper/ExtSharedHelper.apk` | 系统 ExtShared 改包名克隆 | 提供必需共享库 `android.ext.shared` |
| `system/etc/permissions/*`、`system/product/etc/...`、`system/system_ext/etc/...` | 原国际版模块提取 + 5 权限补丁 | privileged allowlist / sysconfig |
| `module.prop`、`system.prop` | 本项目编写 | 模块描述、启动初期属性 |

被忽略的 `android.ext.shared` 原包仍会被跳过，但它的库名由新的 `com.miui.ext.shared.helper` 提供，互不冲突。
