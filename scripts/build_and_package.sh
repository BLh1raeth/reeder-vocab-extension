#!/bin/bash
set -euo pipefail

INPUT_IPA="${1:?usage: build_and_package.sh INPUT.ipa OUTPUT_DIR}"
OUTPUT_DIR="${2:?usage: build_and_package.sh INPUT.ipa OUTPUT_DIR}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD_DIR="$OUTPUT_DIR/derived"
mkdir -p "$BUILD_DIR" "$OUTPUT_DIR"

SDK_PATH="$(xcrun --sdk iphoneos --show-sdk-path)"
SDK_VERSION="$(xcrun --sdk iphoneos --show-sdk-version)"
XCODE_VERSION="$(xcodebuild -version | tr '\n' '; ' | sed 's/; $//')"
DYLIB="$BUILD_DIR/libReederVocabProbe.dylib"
IPA_OUT="$OUTPUT_DIR/Reeder-stage2-needs-resign.ipa"

PYTHONPATH="$ROOT/scripts${PYTHONPATH:+:$PYTHONPATH}" python3 -m unittest discover -s "$ROOT/tests" -v

xcrun --sdk iphoneos clang \
  -dynamiclib \
  -arch arm64 \
  -isysroot "$SDK_PATH" \
  -miphoneos-version-min=17.0 \
  -fobjc-arc \
  -fvisibility=hidden \
  -Wall -Wextra -Werror \
  -framework Foundation \
  -Wl,-install_name,@executable_path/Frameworks/libReederVocabProbe.dylib \
  "$ROOT/src/Plugin/LoadProbe.m" \
  -o "$DYLIB"

lipo -verify_arch arm64 "$DYLIB"
python3 "$ROOT/scripts/package_ipa.py" --input "$INPUT_IPA" --dylib "$DYLIB" --output "$IPA_OUT" | tee "$OUTPUT_DIR/package-metadata.txt"
python3 "$ROOT/scripts/verify_ipa.py" --ipa "$IPA_OUT" --require-probe | tee "$OUTPUT_DIR/verification.txt"

INPUT_SHA="$(shasum -a 256 "$INPUT_IPA" | awk '{print $1}')"
OUTPUT_SHA="$(shasum -a 256 "$IPA_OUT" | awk '{print $1}')"
DYLIB_SHA="$(shasum -a 256 "$DYLIB" | awk '{print $1}')"

python3 - "$OUTPUT_DIR" "$INPUT_SHA" "$OUTPUT_SHA" "$DYLIB_SHA" "$XCODE_VERSION" "$SDK_VERSION" <<'PY'
import pathlib, sys
out = pathlib.Path(sys.argv[1])
in_sha, out_sha, lib_sha, xcode, sdk = sys.argv[2:]
metadata = dict(line.split('=', 1) for line in (out / 'package-metadata.txt').read_text().splitlines() if '=' in line)
verification = (out / 'verification.txt').read_text().strip()
report = f'''# Reeder 划词收录墨墨插件：阶段二构建报告

- 范围：仅初始化、无敏感信息日志与动态库加载探针；不包含划词菜单或墨墨 API。
- Reeder：{metadata['version']}（build {metadata['build']}），Bundle ID `{metadata['bundle_id']}`，最低 iOS {metadata['minimum_ios']}。
- 编译环境：{xcode}；iPhoneOS SDK {sdk}；插件架构 arm64。
- 检查：单元测试通过；IPA CRC 完整性通过；主程序含 `{metadata['install_name']}` 加载命令；包内插件为 arm64。
- 输入 SHA-256：`{in_sha}`
- 输出 IPA SHA-256：`{out_sha}`
- 动态库 SHA-256：`{lib_sha}`
- 签名：输出包需要由用户重签；此流水线未使用任何证书或签名密钥。
- 真机状态：尚未验证插件是否在 iPhone 上实际加载或 Reeder 是否正常启动，需用户安装测试。

## 产物

- `Reeder-stage2-needs-resign.ipa`：已加入 arm64 加载探针，待重签。
- `derived/libReederVocabProbe.dylib`：arm64 动态库。

## 详细检查

```text
{verification}
```
'''
(out / 'build-report.md').write_text(report)
PY

printf '%s\n' "Xcode: $XCODE_VERSION" "iPhoneOS SDK: $SDK_VERSION" "IPA SHA-256: $OUTPUT_SHA" "dylib SHA-256: $DYLIB_SHA"
