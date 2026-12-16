"""Minimal, bounded Mach-O load-command editing for the stage-two test build."""

from __future__ import annotations

import struct

MH_MAGIC_64_LE = b"\xcf\xfa\xed\xfe"
CPU_TYPE_ARM64 = 0x0100000C
MH_EXECUTE = 2
LC_LOAD_DYLIB = 0x0000000C
LC_SEGMENT_64 = 0x00000019

_DYLIB_LOAD_COMMANDS = {
    LC_LOAD_DYLIB,
    0x80000018,  # LC_LOAD_WEAK_DYLIB
    0x8000001F,  # LC_REEXPORT_DYLIB
    0x80000020,  # LC_LAZY_LOAD_DYLIB
    0x80000023,  # LC_LOAD_UPWARD_DYLIB
}
_LINKEDIT_DATA_COMMANDS = {
    0x0000001D,  # LC_CODE_SIGNATURE
    0x0000001E,  # LC_SEGMENT_SPLIT_INFO
    0x00000026,  # LC_FUNCTION_STARTS
    0x00000029,  # LC_DATA_IN_CODE
    0x0000002B,  # LC_DYLIB_CODE_SIGN_DRS
    0x0000002E,  # LC_LINKER_OPTIMIZATION_HINT
    0x80000033,  # LC_DYLD_EXPORTS_TRIE
    0x80000034,  # LC_DYLD_CHAINED_FIXUPS
}


def _load_commands(data: bytes | bytearray) -> tuple[int, int, list[tuple[int, int, int]]]:
    if len(data) < 32 or data[:4] != MH_MAGIC_64_LE:
        raise ValueError("Expected a little-endian 64-bit Mach-O executable")
    magic, cputype, _cpusubtype, filetype, ncmds, sizeofcmds, _flags, _reserved = struct.unpack_from(
        "<IiiIIIII", data, 0
    )
    if magic != 0xFEEDFACF:
        raise ValueError("Unsupported Mach-O magic")
    if cputype & 0xFFFFFFFF != CPU_TYPE_ARM64:
        raise ValueError(f"Expected arm64 Mach-O, got CPU type 0x{cputype & 0xFFFFFFFF:08x}")
    if filetype != MH_EXECUTE:
        raise ValueError("Only an app's MH_EXECUTE main binary can be modified")
    end = 32 + sizeofcmds
    if end > len(data):
        raise ValueError("Mach-O load-command table extends past end of file")

    commands: list[tuple[int, int, int]] = []
    offset = 32
    for _ in range(ncmds):
        if offset + 8 > end:
            raise ValueError("Truncated Mach-O load command")
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmdsize < 8 or offset + cmdsize > end:
            raise ValueError("Invalid Mach-O load-command size")
        commands.append((cmd, cmdsize, offset))
        offset += cmdsize
    if offset != end:
        raise ValueError("Mach-O load-command count does not match sizeofcmds")
    return ncmds, sizeofcmds, commands


def _first_file_data_offset(data: bytes | bytearray, commands: list[tuple[int, int, int]]) -> int:
    """Find the earliest referenced file-backed byte after the Mach-O header."""
    offsets: list[int] = [len(data)]
    for cmd, cmdsize, offset in commands:
        if cmd == LC_SEGMENT_64:
            if cmdsize < 72:
                raise ValueError("Malformed LC_SEGMENT_64 command")
            fileoff, filesize = struct.unpack_from("<QQ", data, offset + 40)
            if fileoff and filesize:
                offsets.append(fileoff)
            nsects = struct.unpack_from("<I", data, offset + 64)[0]
            if 72 + nsects * 80 > cmdsize:
                raise ValueError("Malformed LC_SEGMENT_64 section table")
            for index in range(nsects):
                section = offset + 72 + index * 80
                section_size = struct.unpack_from("<Q", data, section + 40)[0]
                section_fileoff = struct.unpack_from("<I", data, section + 48)[0]
                section_flags = struct.unpack_from("<I", data, section + 64)[0]
                section_type = section_flags & 0xFF
                if section_size and section_fileoff and section_type not in {0x01, 0x0C, 0x12}:
                    offsets.append(section_fileoff)
        elif cmd in _LINKEDIT_DATA_COMMANDS and cmdsize >= 16:
            dataoff, datasize = struct.unpack_from("<II", data, offset + 8)
            if dataoff and datasize:
                offsets.append(dataoff)
        elif cmd == 0x00000002 and cmdsize >= 24:  # LC_SYMTAB
            symoff, nsyms, stroff, strsize = struct.unpack_from("<IIII", data, offset + 8)
            if symoff and nsyms:
                offsets.append(symoff)
            if stroff and strsize:
                offsets.append(stroff)
    return min(offsets)


def add_load_command(data: bytes, dylib_path: str) -> bytes:
    """Return a copy with one LC_LOAD_DYLIB in validated zero-filled header padding."""
    path = dylib_path.encode("utf-8")
    if not path or b"\0" in path:
        raise ValueError("Invalid dylib install name")
    ncmds, sizeofcmds, commands = _load_commands(data)
    for cmd, cmdsize, offset in commands:
        if cmd not in _DYLIB_LOAD_COMMANDS:
            continue
        name_offset = struct.unpack_from("<I", data, offset + 8)[0]
        if name_offset < 24 or name_offset >= cmdsize:
            continue
        end = data.find(b"\0", offset + name_offset, offset + cmdsize)
        existing = data[offset + name_offset : end if end >= 0 else offset + cmdsize]
        if existing.decode("utf-8", errors="replace") == dylib_path:
            raise ValueError("The requested dylib load command is already present")

    raw_size = 24 + len(path) + 1
    cmdsize = (raw_size + 7) & ~7
    command = bytearray(cmdsize)
    struct.pack_into("<IIIIII", command, 0, LC_LOAD_DYLIB, cmdsize, 24, 0, 0, 0)
    command[24 : 24 + len(path)] = path

    header_end = 32 + sizeofcmds
    data_limit = _first_file_data_offset(data, commands)
    new_end = header_end + cmdsize
    if new_end > data_limit or new_end > len(data):
        raise ValueError("Insufficient Mach-O header padding for an LC_LOAD_DYLIB command")
    if any(data[header_end:new_end]):
        raise ValueError("Mach-O header padding is not all zero; refusing to overwrite data")
    if ncmds >= 0xFFFFFFFF or sizeofcmds + cmdsize >= 0xFFFFFFFF:
        raise ValueError("Mach-O load-command table is too large")

    result = bytearray(data)
    result[header_end:new_end] = command
    struct.pack_into("<I", result, 16, ncmds + 1)
    struct.pack_into("<I", result, 20, sizeofcmds + cmdsize)
    return bytes(result)


def is_arm64_macho(data: bytes) -> bool:
    return len(data) >= 8 and data[:4] == MH_MAGIC_64_LE and (struct.unpack_from("<i", data, 4)[0] & 0xFFFFFFFF) == CPU_TYPE_ARM64
