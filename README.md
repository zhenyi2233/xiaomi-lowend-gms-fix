# 小米国行低端机 GMS 修复模块 · gmsfix-v6

面向 **小米 / 红米国行低端机 HyperOS CN** 的 GMS 修复模块：绕过 MIUI 对 GSF 的启动扫描忽略，让 GSF、GMS Core 和 Play 商店重新作为特权系统应用被注册，恢复 Google 登录。

> **全程 AI 完成**：从日志分析、反编译定位、模块编写、真机反复重启排错，到最终验证、截图、源码仓库和酷安文案，均由 AI agent 在 DeepSeek Harness 中完成；人类只负责授权、提供设备和连接数据线。

> [!WARNING]
> **这不是通用刷机包。** [Release](https://github.com/zhenyi2233/xiaomi-lowend-gms-fix/releases/tag/v6.0) 里的 `gmsfix-v6.zip` **只在一台** Redmi Note 12 5G 国行 HyperOS `1.0.4.0.UMQCNXM` Android 14 上实测。不同机型 / 系统版本 / GMS 版本不要直接刷；请用下面的生成模块脚本，从**你自己机器提取的 APK** 重新生成并验证。

![Google 登录页](docs/images/02-google-sign-in.png)

## 测试环境

| 项目 | 值 |
|---|---|
| 机型 | Redmi Note 12 5G（`sunstone`，22101317C） |
| 系统 | HyperOS `1.0.4.0.UMQCNXM`，Android 14（SDK 34） |
| Root | FolkPatch / APatch 115478 |
| 相关环境 | Zygisk Next、LSPosed；GSM/GMS 修复过程只依赖 APatch 模块挂载 |
| 最终模块 | `gmsfix-v6.zip`（约 408 MB） |

> 不同机型、系统版本、ROM 分区结构可能不同，请先备份 boot 与数据，并确认 APatch 安全模式可用。

## 为什么国行低端机装不上 Google？

MIUI 的 `PackageManagerServiceImpl.initIgnoreApps()`（Android 14 / HyperOS）里有这段逻辑：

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

- 小米国行旗舰机出厂就有 `/product/priv-app/GmsCore`，走“有 GmsCore”分支，GSF 不会被忽略，所以能运行 Google。
- 这台低端机出厂没有 GmsCore 目录，于是 `com.google.android.gsf` 被加入 `mIgnorePackages`；启动扫描日志出现 `Skip scanning package: com.google.android.gsf ... reason: boot scanning`，GSF 根本不注册。
- **把手机伪装成 Global build 是行不通的**：HyperOS 的 `SystemServerI` 会发现“CN hardware can't run Global build”，连续失败后 BootMonitor 把手机送进 Recovery。别改 `ro.product.mod_device`。

详细定位过程见 [docs/ROOT_CAUSE.md](docs/ROOT_CAUSE.md)。

## v6 做了什么

1. **保持国行系统属性**，不伪装 Global；`ro.product.mod_device` 仍为 `sunstone`。
2. 在模块里提供 `/product/priv-app/GmsCore/GmsCore.apk`，让系统进入“有 GmsCore”分支，不再忽略 GSF。
3. **补上被连带忽略的 `android.ext.shared` 共享库**：把系统原版 `ExtShared.apk` 的包名改成 `com.miui.ext.shared.helper`，保留 `<library android:name="android.ext.shared">` 和原 APK 签名块，作为不被忽略的共享库提供者。
4. **修复 SELinux 上下文**：模块 `system/` 树必须标记为 `u:object_r:system_file:s0`，否则 system_server 读取挂载的 APK 会报 AVC 拒绝。
5. **补全新版 GMS 的特权权限白名单**：在 GMS 的 privapp allowlist 中加入 5 个缺失权限：
   `INSTALL_LOCATION_PROVIDER`、`PACKET_KEEPALIVE_OFFLOAD`、`LOG_COMPAT_CHANGE`、`READ_COMPAT_CHANGE_CONFIG`、`SATELLITE_COMMUNICATION`。
6. **修掉旧缓存**：首次启动后清掉 PackageManager 的旧扫描缓存，强制它重新读取新版 APK 的组件和版本，否则会出现旧 manifest 配新 DEX 的 `ClassNotFoundException`。
7. **GSF 权限冲突修补**：把 GSF manifest 里的 `androidx.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` 改成等长的 `androidX...`，保留 Google 签名块，避免与 HtmlViewer 的重复权限。
8. **启动守卫**：`post-fs-data.sh` 记录启动次数，若第二次尝试仍未完成启动，自动为下一次启动写入 `disable`；`service.sh` 在 `sys.boot_completed=1` 后清零。避免无限卡米。
9. **HtmlViewer 完全不动。**

## 验证结果

```text
pm path com.google.android.gsf  -> /system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk
pm path com.google.android.gms  -> /product/priv-app/GmsCore/GmsCore.apk
pm path com.android.vending     -> /product/priv-app/Phonesky/Phonesky.apk
```

- GSF 版本 `14-10347885`，`PRIVILEGED SYSTEM_EXT`，与 GMS/Store 共享 `com.google.uid.shared`。
- GMS `26.50.31`、Play 商店 `54.2.12-31`，均为 `PRIVILEGED PRODUCT`。
- GSF 的 `MANAGE_USERS`、`READ_DEVICE_CONFIG`、`INTERACT_ACROSS_USERS` 等权限已授予。
- 打开 Play 商店显示登录页；连接代理后点击登录进入 Google 账号输入页（见上图）。

## 安装

从 [Releases](https://github.com/zhenyi2233/xiaomi-lowend-gms-fix/releases) 下载 `gmsfix-v6.zip`。

1. 备份数据，确认 APatch/FolkPatch 安全模式可用。
2. 若之前装过用户版 GMS / Play 商店，先卸载，避免 `/data/app` 版本覆盖系统版本：

   ```bash
   adb shell pm uninstall com.google.android.gms
   adb shell pm uninstall com.android.vending
   ```

3. 用 APatch/FolkPatch 安装 `gmsfix-v6.zip`（或解压到 `/data/adb/modules/gmsfix-v6/`）。
4. **设置 SELinux 上下文（关键）**：

   ```bash
   adb shell su -c 'chcon -R u:object_r:system_file:s0 /data/adb/modules/gmsfix-v6/system'
   ```

5. 建议清一次旧的 PackageManager 缓存，再重启：

   ```bash
   adb shell su -c 'rm -rf /data/system/package_cache/*'
   adb reboot
   ```

6. 开机后确认：

   ```bash
   adb shell pm path com.google.android.gsf
   adb shell getprop ro.product.mod_device     # 应该仍是 sunstone
   ```

7. 登录 Google 需要可访问 Google 的网络（例如 Clash Meta）；恢复登录页后第一次可能提示“与 Google 服务器通信时出现问题”，等代理连上后再点一次即可。

### 如果卡米

- 等它自动进入下一次启动：模块的启动守卫会在第二次失败后 `disable` 自己。
- 或在 Recovery / APatch 安全模式中删除 `/data/adb/modules/gmsfix-v6/system`，或创建 `/data/adb/modules/gmsfix-v6/disable` 后重启。
- 不要在国行机把 `ro.product.mod_device` 改成 `*_global`。

## 其他机型：用脚本重新生成模块

仓库提供纯 Python 标准库脚本，把你从**自己的手机/ROM** 提取的 APK 变成一个可测试的 APatch/Magisk 模块：

### 一条命令：从手机提取 + 修补 + 打包

```bash
python tools/build_from_device.py \
  --adb "C:/platform-tools/adb.exe" \
  --inputs-dir inputs \
  --module-dir build/gmsfix-custom-module \
  --output dist/gmsfix-custom.zip
```

`build_from_device.py` 会先调用 `extract_from_device.py`：用 `pm path` 找 GMS Core / Play 商店 / GSF，GSF 未被注册时回退到 `/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk` 等常见分区路径，再从 `/system/app/ExtShared/ExtShared.apk` 提取 ExtShared。需要 **手机已开 USB 调试并授权、adb 可用、手机已 root（su）**；`--adb` 不填就用 PATH 里的 `adb`，多设备用 `--serial`。提取后自动执行下面的修补和打包。

> 如果手机本身完全没有安装 GMS/Play 商店，脚本无法凭空提取不存在的 APK；需另外准备对应 Android 版本的国际版 GmsCore.apk 与 Phonesky.apk，再从手动流程传入。

### 手动传入 APK 构建

```bash
python tools/build_module.py \
  --gmscore   inputs/GmsCore.apk \
  --phonesky  inputs/Phonesky.apk \
  --gsf       inputs/GoogleServicesFramework.apk \
  --extshared inputs/ExtShared.apk \
  --module-dir build/gmsfix-custom-module \
  --output dist/gmsfix-custom.zip
```

脚本做这些事：

1. 校验输入 APK 的 ZIP CRC 和每个 DEX 头内部 adler32（损坏/被改过的 APK 会直接报错，不让你刷进系统）。
2. 把 GmsCore / Phonesky 放到模块的 `product/priv-app/...` 对应目录。
3. 调 `patch_gsf.py`：等长改掉与 HtmlViewer 冲突的 `androidx.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`，并保留原 APK Signing Block。
4. 调 `make_extshared_clone.py`：改 ExtShared 包名但保留 `android.ext.shared` 共享库声明，作为不被 MIUI 忽略的共享库提供者。
5. 打包成 `dist/gmsfix-custom.zip`，同时保留 `build/gmsfix-custom-module/` 方便你检查或打补丁。

不同 GMS 版本可能还需要更多特权权限。第一次启动后如果卡米/系统服务报：

```text
Privileged permission ... for package com.google.android.gms ... not in privapp-permissions allowlist
```

抓日志后让脚本自动补白名单并重新打包：

```bash
adb logcat -d > boot.log
python tools/build_module.py --repack \
  --module-dir build/gmsfix-custom-module \
  --logcat boot.log --output dist/gmsfix-custom.zip
```

也可以用 `tools/patch_privapp_allowlist.py --module ... --logcat ...` 单独补权限。完整适配步骤、从哪提取 APK、启动检查和风险见 **[docs/PORTING.md](docs/PORTING.md)**。

> 说明：脚本生成的是核心 4 个 APK 的模块；v6 Release 里另外附带的可选 Google 伴随应用（GooglePartnerSetup、GoogleCalendarSyncAdapter、EmergencyInfoGms、GoogleFeedback）不在本脚本输入中，可按需从原包复制到对应 `system/.../priv-app` 或 `app` 目录后 `--repack`。

## 仓库结构

```text
module/                最终模块里的文本文件（module.prop、system.prop、权限 XML、sysconfig、启动守卫）
tools/                 可移植的生成/修补脚本（只用 Python 标准库）
  build_module.py      从你机器的 GmsCore/Phonesky/GSF/ExtShared 生成模块 zip
  build_from_device.py 一条命令：adb 从手机提取四个 APK，再调用 build_module 生成 zip
  extract_from_device.py 单独从手机/ROM 提取 GmsCore/Phonesky/GSF/ExtShared 到 inputs/
  patch_gsf.py         修补 GSF 的重复权限声明（保留 APK Signing Block）
  make_extshared_clone.py  生成改包名但保留 android.ext.shared 库声明的 ExtShared 克隆
  patch_privapp_allowlist.py  从启动日志自动补 privileged permissions 白名单
  apkpatch.py          重打包/签名块保留/CRC 与 DEX 校验公共函数
  axml_dump.py         二进制 AndroidManifest 查看器
docs/
  ROOT_CAUSE.md        根因分析（含失败方案复盘）
  EVIDENCE.md          关键日志摘录
  PORTING.md           其他机型适配 / 自己提取 APK / 构建、首启、补权限
  images/              真机验证截图
```

### 为什么仓库里没有 APK？

`GmsCore.apk`（约 283 MB）、`Phonesky.apk`（约 112 MB）等是 Google/小米的专有二进制，不适合放进 Git 源码历史（GitHub 普通文件限制 100 MB）。完整可刷机包作为 Release 资产提供；源码仓库只放自有脚本、配置和验证记录。提取、校验、修补方法见 [docs/PORTING.md](docs/PORTING.md)。

## 开发中的失败尝试（供参考）

| 版本 | 结果 | 根因 |
|---|---|---|
| v3 | 卡米 | 模块文件挂载为 `adb_data_file`，system_server 读 GSF 被 SELinux 拒；同时 `android.ext.shared` 被忽略导致 `Missing required shared library:android.ext.shared` |
| v4 | 卡米 → Recovery | 误加了 `ro.product.mod_device=sunstone_global`，触发 `SystemServerI: CN hardware can't run Global build; reboot into recovery!!!`，BootMonitor 计数 3 次进 Recovery |
| v5 | 系统启动完成，但 GMS 进程崩溃 | v3/v4 文件缺 SELinux 上下文之外，GMS 26.50 还缺 5 个 privileged 权限，系统服务抛 `Signature\|privileged permissions not in privapp-permissions allowlist` |
| v6 | ✅ 正常开机，GMS/Store/GSF 注册成功，Google 登录页正常弹出 | 修复上下文 + ExtShared 克隆 + 权限白名单 + 清缓存 |

## 免责声明

- 仅供学习、研究和自己设备的维修备份使用；请遵守所在地法律与软件许可。
- 修改系统分区、安装 Root 模块有变砖/丢数据风险；作者不承担任何损失。
- Google、Android、HyperOS、MIUI 等商标归各自所有者；本项目与 Google、小米无关联。
- 真机验证仅 Redmi Note 12 5G 国行 HyperOS 1.0.4.0 Android 14 一台，不保证所有机型。

## License

自有脚本与文档采用 [MIT License](LICENSE)；`module/system/` 下来自 Android/Google 的权限 XML 仅作配置参考，版权归原权利人。
