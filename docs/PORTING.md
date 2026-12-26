# 其他机型适配指南（不是通用包）

> v6 Release 只在 Redmi Note 12 5G（sunstone，国行 HyperOS 1.0.4.0.UMQCNXM，Android 14，FolkPatch/APatch 115478）真机验证。
> 其他小米/红米国行机可能 ROM 版本不同、已带 GMS、没有 GSF 忽略逻辑、路径不同、GMS 版本更旧/更新。**务必先备份 boot 与数据，并确认能进 APatch/Magisk 安全模式或恢复。**

## 0. 先判断是否值得做

在手机 shell（root）或 `adb shell` 里先查：

```bash
pm path com.google.android.gsf
pm path com.google.android.gms
pm path com.android.vending
ls -ld /product/priv-app/GmsCore
```

- 如果 GSF/GMS/Store 已经是 `/system...`、`/product...` 路径，说明该机已经有 GMS 预装，**不需要本模块**。
- 如果 `/product/priv-app/GmsCore` 已存在但仍不能登录，先查已有 GMS/GSF 权限和版本，不要直接覆盖 v6。
- 只有“三件套缺失、`/product/priv-app/GmsCore` 不存在、GSF 在 `/system_ext/priv-app/GoogleServicesFramework`”这类情况与本案接近。

## 1. 从自己的设备提取输入 APK

**最省事：用集成脚本自动提取 + 修补 + 生成模块**（手机需已开 USB 调试并授权、已 root）：

```bash
python tools/build_from_device.py \
  --adb "C:/platform-tools/adb.exe" \
  --inputs-dir inputs \
  --module-dir build/gmsfix-custom-module \
  --output dist/gmsfix-custom.zip --force
```

提取脚本会优先用 `pm path` 定位已经注册的 GmsCore / Play 商店 / GSF；GSF 在国行低端机可能被忽略而未注册（`pm path` 为空），此时回退找 `/system_ext/priv-app/GoogleServicesFramework/...` 等常见路径；ExtShared 从 `/system/app/ExtShared/ExtShared.apk` 提取。如果你只想先看提取出了哪些 APK：`python tools/extract_from_device.py --adb ... --inputs-dir inputs`。脚本用 `su` 复制到 `/data/local/tmp` 再 `adb pull`，随后清理临时文件。

如果手机完全没有 GMS/Play 商店（`pm path` 为空、常见系统路径也没有），脚本会失败并报出找不到哪个 APK；这时需要你另外提供对应版本 APK，使用下面手动流程。

以下目录/文件名以本机型为例；其他机型先用 `find /system /system_ext /product -iname '*GmsCore*.apk' -o -iname '*Phonesky*.apk' -o -iname '*GoogleServicesFramework*.apk'` 确认。

```bash
# 1) GSF：即使系统不扫描它，APK 也通常还在
adb pull /system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk inputs/GoogleServicesFramework.apk

# 2) ExtShared：系统共享库提供者
adb pull /system/app/ExtShared/ExtShared.apk inputs/ExtShared.apk

# 3) GMS / Play 商店：如果之前已作为 data app 装过，可从 pm path 的 base.apk 拉取
adb shell pm path com.google.android.gms        # -> /data/app/.../base.apk
adb shell pm path com.android.vending           # -> /data/app/.../base.apk
adb pull <上述路径> inputs/GmsCore.apk
adb pull <上述路径> inputs/Phonesky.apk
```

> 没有 data app 版本时，也可以用该机型对应 Android 版本的国际版 ROM 里 `product/priv-app/GmsCore/GmsCore.apk`、`product/priv-app/Phonesky/Phonesky.apk`。**别用 DEX 内部校验错误的包**，`build_module.py` 会拒绝。

### 检查输入是否干净

```bash
python tools/patch_gsf.py --check inputs/GoogleServicesFramework.apk
python - <<'PY'
import pathlib,sys
sys.path.insert(0,'tools')
from apkpatch import check_zip, check_dex_adler
for p in ['inputs/GmsCore.apk','inputs/Phonesky.apk','inputs/GoogleServicesFramework.apk','inputs/ExtShared.apk']:
    print(p, 'zip_bad=', check_zip(p), 'dex=', check_dex_adler(p))
PY
```

`check_zip` 失败或 DEX `adler_ok=False` 的包不要用。此前本机 `gms_module.zip` 里的 GmsCore/Phonesky 就是有坏 CRC 的旧包，换用干净 data app APK 才成功。

## 2. 生成自定义模块

```bash
python tools/build_module.py \
  --gmscore   inputs/GmsCore.apk \
  --phonesky  inputs/Phonesky.apk \
  --gsf       inputs/GoogleServicesFramework.apk \
  --extshared inputs/ExtShared.apk \
  --module-dir build/gmsfix-custom-module \
  --output dist/gmsfix-custom.zip
```

脚本会对 GSF 打的补丁：只改 `androidx...DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` 为等长 `androidX...`，其余 manifest 属性、所有 DEX/资源 entry 原样保留，重新拼回原 APK Signing Block。因此可用于避开与 `com.android.htmlviewer` 的重复权限；输出 SHA 不再匹配 Google 原签名，仅能作为 system app overlay。

脚本对 ExtShared 的处理：将包名改为 `com.miui.ext.shared.helper`，保留 `<library android:name="android.ext.shared">`。如果你机器上已经有别的包名占用，用 `--extshared-package` 换名。

## 3. 安装与 SELinux

1. 先卸载已有用户版 GMS / Play Store（避免 `/data/app` 覆盖系统版本）：
   ```bash
   adb shell pm uninstall com.google.android.gms
   adb shell pm uninstall com.android.vending
   ```
2. 用 APatch/FolkPatch/Magisk 安装 `dist/gmsfix-custom.zip`，或解压到 `/data/adb/modules/gmsfix-v6/`。
3. **关键**：模块 `system/` 文件必须能被 system_server 以 `system_file` 上下文读取（APatch 手工解压尤其需要；Magisk 通常自行处理但未实测）：
   ```bash
   adb shell su -c 'chcon -R u:object_r:system_file:s0 /data/adb/modules/gmsfix-v6/system'
   ```
4. 清旧的 PackageManager 扫描缓存（以前装过旧版本模块/APK 时尤其必要）：
   ```bash
   adb shell su -c 'rm -rf /data/system/package_cache/*'
   adb reboot
   ```

**绝对不要**改 `ro.product.mod_device` 为 `*_global`。国行硬件会触发 `SystemServerI: CN hardware can't run Global build; reboot into recovery!!!`，BootMonitor 计数后进 Recovery。

## 4. 第一次启动后验证

```bash
adb shell getprop sys.boot_completed
adb shell getprop ro.product.mod_device    # 应为机型原值，如 sunstone
adb shell pm path com.google.android.gsf
adb shell pm path com.google.android.gms
adb shell pm path com.android.vending
adb shell dumpsys package com.google.android.gsf | grep -E 'codePath|privateFlags|sharedUser|MANAGE_USERS|READ_DEVICE_CONFIG'
```

期望：GSF 在 `/system_ext/priv-app/GoogleServicesFramework`（或你的 ROM 路径），GMS 在 `/product/priv-app/GmsCore`，vending 在 `/product/priv-app/Phonesky`，flags 含 `PRIVILEGED`。

## 5. 遇到 `not in privapp-permissions allowlist`

不同 GMS/Play 版本的特权权限集合不同。第一次启动如果卡在启动动画/Recovery，抓 `logcat`：

```bash
adb logcat -d > boot.log
grep 'not in privapp-permissions allowlist' boot.log | head
```

然后自动补白名单并重打包：

```bash
python tools/build_module.py --repack \
  --module-dir build/gmsfix-custom-module \
  --logcat boot.log \
  --output dist/gmsfix-custom.zip
```

重装/覆盖模块、重启再验证。也可以加 `--dry-run` 单独看 `patch_privapp_allowlist.py` 的修改。不同 ROM 的权限 XML 文件名/路径可能不同，脚本只修改模块模板里已有的 `<privapp-permissions package="...">` 块；缺块则需从 ROM 的 `/product/etc/permissions`、`/system_ext/etc/permissions` 找出对应 XML 补进模板。

## 6. 旧缓存 / 类找不到

如果 `pm path` 正常但 Play 商店或 LINE 等应用报 `ClassNotFoundException`，并且 dumpsys 显示旧版本，通常是旧的 `/data/system/package_cache/` 缓存（旧 manifest + 新 DEX）。清 `package_cache` 重启即可。本机已遇到并验证。

## 7. 不能保证的情况

- 不同 HyperOS 版本可能没有 `initIgnoreApps` 的 GSF 忽略逻辑，或有额外签名/白名单/分区限制。
- 已经内置 GMS 的机型（包括国行旗舰）不要用本模块覆盖原有版本。
- Android 15/16 的权限名单、共享库、APK 布局可能变化；脚本的 AXML 修补仅验证过 Android 14 ExtShared/GSF 的格式，其他版本请先用 `python tools/axml_dump.py <apk>` 看输出，不要盲刷。
- 本仓库脚本不修改内核、不绕过 Play Integrity/TEE，也不处理 Magisk/APatch 的隐藏检测。
- 本机测试用 APatch/FolkPatch；Magisk/KernelSU 理论上同模块格式可加载但未实测。
