#!/usr/bin/env python3
"""Validate the staged IPA and its arm64 load-probe dependency."""

from __future__ import annotations

import argparse
import plistlib
import struct
import zipfile
from pathlib import Path

from macho import is_arm64_macho
from package_ipa import BUNDLE_ID, DYLIB_NAME, INSTALL_NAME, find_app


def dylib_dependencies(binary: bytes) -> list[str]:
    if len(binary) < 32 or binary[:4] != b"\xcf\xfa\xed\xfe":
        raise ValueError("Expected little-endian 64-bit Mach-O")
    ncmds, sizeofcmds = struct.unpack_from("<II", binary, 16)
    end = 32 + sizeofcmds
    if end > len(binary):
        raise ValueError("Load-command table exceeds Mach-O size")
    offset = 32
    result: list[str] = []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", binary, offset)
        if cmdsize < 8 or offset + cmdsize > end:
            raise ValueError("Malformed Mach-O load command")
        if cmd in {0xC, 0x80000018, 0x8000001F, 0x80000020, 0x80000023} and cmdsize >= 24:
            name_offset = struct.unpack_from("<I", binary, offset + 8)[0]
            if 0 <= name_offset < cmdsize:
                name = binary.find(b"\0", offset + name_offset, offset + cmdsize)
                if name >= 0:
                    result.append(binary[offset + name_offset : name].decode("utf-8", errors="replace"))
        offset += cmdsize
    if offset != end:
        raise ValueError("Load-command count does not match sizeofcmds")
    return result


def verify(path: Path, require_probe: bool) -> list[str]:
    messages: list[str] = []
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f"IPA CRC test failed: {bad}")
        app_root, info = find_app(archive)
        if info.get("CFBundleIdentifier") != BUNDLE_ID:
            raise ValueError("Unexpected app bundle identifier")
        executable = info["CFBundleExecutable"]
        main_path = app_root + executable
        main = archive.read(main_path)
        if not is_arm64_macho(main):
            raise ValueError("Main executable is not arm64")
        messages.append(f"Bundle ID: {BUNDLE_ID}")
        messages.append(f"Minimum iOS: {info.get('MinimumOSVersion')}")
        messages.append(f"Main executable: {executable} (arm64)")
        if require_probe:
            dylib_path = app_root + "Frameworks/" + DYLIB_NAME
            if dylib_path not in archive.namelist():
                raise ValueError(f"Missing embedded plugin: {dylib_path}")
            dylib = archive.read(dylib_path)
            if not is_arm64_macho(dylib):
                raise ValueError("Embedded plugin is not arm64")
            dependencies = dylib_dependencies(main)
            if INSTALL_NAME not in dependencies:
                raise ValueError("Main executable does not load the embedded probe")
            messages.append(f"Embedded plugin: {DYLIB_NAME} (arm64)")
            messages.append(f"Load command: {INSTALL_NAME}")
        messages.append("IPA ZIP CRC integrity: OK")
    return messages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipa", required=True, type=Path)
    parser.add_argument("--require-probe", action="store_true")
    args = parser.parse_args()
    for message in verify(args.ipa, args.require_probe):
        print(message)


if __name__ == "__main__":
    main()
