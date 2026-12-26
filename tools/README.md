# tools · 生成/修补脚本

全部只用 Python 3 标准库，不需要额外 pip 包。把仓库根目录当作当前目录运行。

## 一键从自己机器的 APK 生成模块

```bash
python tools/build_module.py \
  --gmscore   inputs/GmsCore.apk \
  --phonesky  inputs/Phonesky.apk \
  --gsf       inputs/GoogleServicesFramework.apk \
  --extshared inputs/ExtShared.apk \
  --module-dir build/gmsfix-custom-module \
  --output dist/gmsfix-custom.zip
```

输出 `gmsfix-custom.zip` + 可检查的 `build/gmsfix-custom-module/`。需重新生成时加 `--force`；已有构建想补权限并重打包用 `--repack`（不会碰输入 APK）。

## 各脚本职责

| 文件 | 作用 |
|---|---|
| `apkpatch.py` | 公共库：ZIP/DEX 完整性检查、保留 APK Signing Block 重打包、SHA-256 |
| `patch_gsf.py` | 修补 GSF APK 的 AndroidManifest：把 `androidx.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` 等长改为 `androidX...`。支持 `--check` 查看计数 |
| `make_extshared_clone.py` | 修补系统 ExtShared APK 的 AXML 包名（默认改为 `com.miui.ext.shared.helper`），保留 `<library android:name="android.ext.shared">` 和原签名块。支持 `--check` |
| `patch_privapp_allowlist.py` | 从 `adb logcat` 文本提取 `Privileged permission ... not in privapp-permissions allowlist`，向模块中对应 `<privapp-permissions package="...">` 添加权限 |
| `build_module.py` | 串联以上步骤，从输入 APK 生成完整模块 zip；支持 `--repack --logcat`；输入 APK 的 DEX 内部校验失败会拒绝构建 |
| `axml_dump.py` | 只读查看 APK 的二进制 AndroidManifest.xml，调试 AXML/字符串池用 |

## 单独修补 APK

```bash
python tools/patch_gsf.py --input inputs/GoogleServicesFramework.apk --output work/GSF_patched.apk
python tools/make_extshared_clone.py --input inputs/ExtShared.apk --output work/ExtSharedHelper.apk --package com.miui.ext.shared.helper
python tools/patch_privapp_allowlist.py --module build/gmsfix-custom-module --logcat boot.log
python tools/build_module.py --repack --module-dir build/gmsfix-custom-module --logcat boot.log --output dist/gmsfix-custom.zip
```

## 注意

- 改过 manifest 的 APK **不再匹配原签名摘要**，只适用于 root 模块里的 system/priv-app 覆盖（系统扫描 skipVerify，只取证书）；不是通用可安装 APK，也不要当普通 app 装。
- `patch_privapp_allowlist.py` 依赖 v6 模板里已有的 allowlist 包名块。别的机型如果连包名块都没有，需要从对应 ROM 的权限 XML 补。
- 本仓库没有包含 Google/MIUI 的 APK；请从自己手机/ROM 提取合法副本。`build_module.py` 只生成核心四个 APK 的模块，Release v6 的四个可选伴随 app 需自行决定是否加回。
