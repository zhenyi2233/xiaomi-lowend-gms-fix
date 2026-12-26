# tools

这些是本次从真机逆向到 v6 成品时实际使用的脚本，保留原样供审计/复现参考。

- `axml_dump.py <apk>` — 读取二进制 AndroidManifest.xml 的 chunk、元素、属性、字符串池。
- `make_extshared_clone.py` — 需要把系统 `/system/app/ExtShared/ExtShared.apk` 保存为同目录的 `ExtShared-original.apk`；输出 `ExtSharedRenamed.apk`（包名改为 `com.miui.ext.shared.helper`，保留 `android.ext.shared` library 与原 APK Signing Block）。
- `check_pulled_dex.py` — 对 `device-apks/` 下的 GmsCore/Phonesky/GSF 检查 ZIP CRC、DEX 头 adler32 等。
- `build_v6.py` — 从作者工作区的 `v5_module/` 出发，在 GMS 权限白名单添加 5 个权限并生成 `gmsfix-v6.zip`。

`build_v6.py` / `check_pulled_dex.py` 中的目录是作者本机路径（`C:\Users\zheny\Documents\deepseek-harness\...`），不是一键构建。要重新构建：

1. 准备输入 APK：
   - GmsCore 26.50.31 / Phonesky 54.2.12-31：从本机已安装 data app 的 `/data/app/.../base.apk` 拉取并校验 DEX 头。
   - GSF 14-10347885：从 ROM `/system_ext/priv-app/GoogleServicesFramework/` 拉取；在二进制 manifest 中把唯一一条 `androidx.core.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`（UTF-16LE）等长改成 `androidX...`，重压缩 ZIP 时保留原 APK Signing Block。
   - ExtShared：`make_extshared_clone.py`。
2. 用这些 APK 替换 `module/` 对应的占位路径（`module/` 当前不包含 APK）。
3. 在权限 XML 中添加 5 个权限（实际成品 XML 已包含在 `module/` 中，可以直接复用）。
4. 按 `module/` 的目录结构打包；确保 `post-fs-data.sh`、`service.sh` 可执行。
5. 安装到 `/data/adb/modules/gmsfix-v6/` 后执行 `chcon -R u:object_r:system_file:s0 .../system`，清 `/data/system/package_cache/*`，重启。

Google 专有 APK 不在本仓库内。Release 资产是完整可刷机 zip。
