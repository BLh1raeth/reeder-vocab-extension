# Reeder 划词收录墨墨插件（阶段二加载验证）

这是一个最小化的 iOS arm64 动态库加载探针项目，只验证初始化日志和包内加载命令。当前不实现划词菜单、词形处理、设置界面或墨墨 API。

## 工程结构

- `src/Plugin/LoadProbe.m`：动态库初始化函数；启动时仅输出 `[ReederVocabLoadProbe] initialized; version=0.1.0`。
- `scripts/macho.py`：受限的 arm64 Mach-O 加载命令操作。
- `scripts/package_ipa.py`：从输入 IPA 读取内容并生成独立输出包，不会改写输入文件。
- `scripts/verify_ipa.py`：校验 app 信息、IPA CRC、插件架构及加载命令。
- `scripts/build_and_package.sh`：运行单元测试、编译 arm64 dylib、打包并生成报告。
- `.github/workflows/build.yml`：手动触发的 macOS Actions 构建，构建产物保留 7 天。

## 私有构建输入

仓库应保持 **Private**。工作流从同一私有仓库的 GitHub Release 下载名为 `reeder-input.ipa` 的资产（默认 Release tag 为 `stage2-input`）。IPA 不应提交到普通 Git 历史；`.gitignore` 已排除 `*.ipa` 与构建目录。Actions 仅将输入用于当前 job，下载到 runner 后会删除；产物只包含待重签 IPA、动态库和报告。

私有 Release 资产应在第一次构建后删除，以免留存原 IPA。不要在仓库或构建参数中放置墨墨 Token、证书或密码。工作流权限限于读取仓库内容。

## 构建内容

macOS runner 记录 Xcode 与 iPhoneOS SDK 版本，使用 iPhoneOS SDK 编译 arm64 动态库，并将 `@executable_path/Frameworks/libReederVocabProbe.dylib` 作为 `LC_LOAD_DYLIB` 加入 Reeder 主程序副本。工作流校验 IPA ZIP CRC、主程序架构、插件架构与依赖项。

产物 `Reeder-stage2-needs-resign.ipa` 已修改主程序，原签名不再有效，必须由用户按自己的签名流程重签后安装。项目不包含证书或签名密钥，也不自动重签。

## iPhone 真机测试

1. 从私有仓库 Actions 的本次 run 下载 `reeder-stage2-build-*` artifact。
2. 使用自己的流程重签 `Reeder-stage2-needs-resign.ipa` 并安装到 iPhone。
3. 启动 Reeder，确认应用能进入主界面；如方便，再打开一篇文章确认没有立即崩溃。
4. 通过 macOS Console 连接 iPhone，按进程 Reeder 或消息文本 `ReederVocabLoadProbe` 过滤日志。
5. 预期看到：`[ReederVocabLoadProbe] initialized; version=0.1.0`。这条日志出现且 Reeder 正常启动，才说明真机加载探针初步通过。

请反馈：iPhone 型号、iOS 版本、Reeder 是否正常启动，以及是否看到完整日志行。若应用闪退，请提供对应时间附近与 Reeder 相关的崩溃日志；不要发送账号 Token 或证书文件。

## 状态与限制

构建成功只证明编译、包结构及加载命令检查通过，不证明动态库已在真实 iPhone 上加载。还未检查 Reeder 阅读视图实现，也未修改选择菜单；只有用户完成真机测试后，才决定是否进入下一阶段。此次项目不会声称真机加载已验证。
