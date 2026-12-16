#!/usr/bin/env python3
"""Package the load probe into an IPA copy without altering the supplied IPA."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from macho import add_load_command, is_arm64_macho

BUNDLE_ID = "app.reeder"
MIN_IOS = "17.0"
DYLIB_NAME = "libReederVocabProbe.dylib"
INSTALL_NAME = f"@executable_path/Frameworks/{DYLIB_NAME}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def find_app(archive: zipfile.ZipFile) -> tuple[str, dict]:
    candidates = [
        name[: -len("Info.plist")]
        for name in archive.namelist()
        if name.startswith("Payload/") and name.endswith(".app/Info.plist")
    ]
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one Payload/*.app, found {len(candidates)}")
    import plistlib

    info = plistlib.loads(archive.read(candidates[0] + "Info.plist"))
    if info.get("CFBundleIdentifier") != BUNDLE_ID:
        raise ValueError(f"Unexpected bundle identifier: {info.get('CFBundleIdentifier')!r}")
    if str(info.get("MinimumOSVersion")) != MIN_IOS:
        raise ValueError(f"Unexpected minimum iOS version: {info.get('MinimumOSVersion')!r}")
    executable = info.get("CFBundleExecutable")
    if not executable:
        raise ValueError("Info.plist does not specify CFBundleExecutable")
    return candidates[0], info


def package(input_path: Path, dylib_path: Path, output_path: Path) -> dict:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Output must be a separate file; the original IPA is never modified")
    if not input_path.is_file() or not dylib_path.is_file():
        raise FileNotFoundError("Input IPA or compiled dylib is missing")
    if not is_arm64_macho(dylib_path.read_bytes()[:16]):
        raise ValueError("Compiled plugin must be a thin arm64 Mach-O dylib")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(input_path, "r") as source:
        bad_entry = source.testzip()
        if bad_entry:
            raise ValueError(f"Input IPA CRC check failed at {bad_entry}")
        app_root, info = find_app(source)
        executable = info["CFBundleExecutable"]
        binary_name = f"{app_root}{executable}"
        framework_dir = f"{app_root}Frameworks/"
        dylib_entry = framework_dir + DYLIB_NAME
        if binary_name not in source.namelist():
            raise ValueError(f"App executable not found: {binary_name}")
        if framework_dir not in source.namelist():
            raise ValueError("Expected existing app Frameworks directory; refusing to invent bundle layout")
        if dylib_entry in source.namelist():
            raise ValueError(f"Input IPA already contains {DYLIB_NAME}")
        main_binary = source.read(binary_name)
        if not is_arm64_macho(main_binary):
            raise ValueError("Reeder main executable is not a thin arm64 Mach-O")
        updated_binary = add_load_command(main_binary, INSTALL_NAME)

        with tempfile.NamedTemporaryFile(prefix="reeder-stage2-", suffix=".ipa", dir=output_path.parent, delete=False) as temp:
            temp_path = Path(temp.name)
        try:
            with zipfile.ZipFile(temp_path, "w") as target:
                target.comment = source.comment
                for entry in source.infolist():
                    content = updated_binary if entry.filename == binary_name else source.read(entry.filename)
                    target.writestr(entry, content)
                new_entry = zipfile.ZipInfo(dylib_entry, date_time=datetime.now().timetuple()[:6])
                new_entry.compress_type = zipfile.ZIP_DEFLATED
                new_entry.external_attr = (stat.S_IFREG | 0o755) << 16
                target.writestr(new_entry, dylib_path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            with zipfile.ZipFile(temp_path, "r") as check:
                bad_entry = check.testzip()
                if bad_entry:
                    raise ValueError(f"Output IPA CRC check failed at {bad_entry}")
            os.replace(temp_path, output_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()

    return {
        "bundle_id": BUNDLE_ID,
        "minimum_ios": MIN_IOS,
        "version": str(info.get("CFBundleShortVersionString", "unknown")),
        "build": str(info.get("CFBundleVersion", "unknown")),
        "executable": executable,
        "dylib_entry": dylib_entry,
        "install_name": INSTALL_NAME,
        "input_sha256": sha256(input_path),
        "output_sha256": sha256(output_path),
        "input_bytes": input_path.stat().st_size,
        "output_bytes": output_path.stat().st_size,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--dylib", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = package(args.input, args.dylib, args.output)
    for key, value in result.items():
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
