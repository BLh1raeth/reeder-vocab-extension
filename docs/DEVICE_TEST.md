# 阶段二 iPhone 加载验证

## 操作

1. 在本次 GitHub Actions run 下载 `reeder-stage2-build-*` 构建产物。
2. 按用户自己的签名方式重签 `Reeder-stage2-needs-resign.ipa` 并安装。
3. 启动 Reeder；确认它进入主界面，并确认打开文章时没有崩溃。
4. 连接 iPhone 到 macOS Console，按进程 Reeder 或 `ReederVocabLoadProbe` 过滤日志。

## 预期

- Reeder 正常启动。
- 日志出现 `[ReederVocabLoadProbe] initialized; version=0.1.0`。

## 反馈

请回报 iPhone 型号、iOS 版本、Reeder 启动是否正常、是否出现完整日志行。若闪退，请提供对应时间附近的 Reeder 崩溃日志。不要分享墨墨 Token、证书或密码。

仅当上述真机现象确认后，才将阶段二加载验证标为通过。
