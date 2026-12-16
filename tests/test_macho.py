import struct
import unittest

from macho import add_load_command, is_arm64_macho


INSTALL_NAME = "@executable_path/Frameworks/libReederVocabProbe.dylib"


def synthetic_macho(cpu_type=0x0100000C, padding=4096):
    header = struct.pack("<IiiIIIII", 0xFEEDFACF, cpu_type, 0, 2, 0, 0, 0, 0)
    return header + b"\0" * padding


class MachOLoadCommandTests(unittest.TestCase):
    def test_adds_one_arm64_load_command(self):
        original = synthetic_macho()
        updated = add_load_command(original, INSTALL_NAME)
        self.assertNotEqual(original, updated)
        self.assertEqual(struct.unpack_from("<I", updated, 16)[0], 1)
        sizeofcmds = struct.unpack_from("<I", updated, 20)[0]
        self.assertEqual(sizeofcmds % 8, 0)
        self.assertIn(INSTALL_NAME.encode() + b"\0", updated[32 : 32 + sizeofcmds])
        self.assertTrue(is_arm64_macho(updated))

    def test_rejects_duplicate_load_command(self):
        once = add_load_command(synthetic_macho(), INSTALL_NAME)
        with self.assertRaisesRegex(ValueError, "already present"):
            add_load_command(once, INSTALL_NAME)

    def test_rejects_non_arm64(self):
        with self.assertRaisesRegex(ValueError, "Expected arm64"):
            add_load_command(synthetic_macho(cpu_type=0x01000007), INSTALL_NAME)

    def test_refuses_nonzero_header_padding(self):
        padding = bytearray(128)
        padding[1] = 0x7F
        header = struct.pack("<IiiIIIII", 0xFEEDFACF, 0x0100000C, 0, 2, 0, 0, 0, 0)
        with self.assertRaisesRegex(ValueError, "not all zero"):
            add_load_command(header + padding, INSTALL_NAME)

    def test_rejects_bad_input(self):
        with self.assertRaisesRegex(ValueError, "64-bit Mach-O"):
            add_load_command(b"not a macho", INSTALL_NAME)


if __name__ == "__main__":
    unittest.main()
