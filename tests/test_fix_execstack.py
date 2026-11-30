"""scripts/fix_execstack.py clears only the executable-stack bit."""
import importlib.util
import struct
from pathlib import Path

spec = importlib.util.spec_from_file_location("fix_execstack", Path(__file__).resolve().parent.parent / "scripts" / "fix_execstack.py")
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


def _elf(stack_flags):
    header = bytearray(64)
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<Q", header, 0x20, 64)            # program headers right after the ELF header
    struct.pack_into("<HH", header, 0x36, 56, 2)         # two entries of 56 bytes
    load = struct.pack("<II", 1, 5) + bytes(48)          # PT_LOAD, R+X: must stay untouched
    stack = struct.pack("<II", fix.PT_GNU_STACK, stack_flags) + bytes(48)
    return bytes(header) + load + stack


def test_clears_only_the_x_bit_of_the_stack_header(tmp_path):
    lib = tmp_path / "libctranslate2.so.4.4.0"
    lib.write_bytes(_elf(0x7))  # RWX stack
    assert fix.clear_execstack(lib, check_only=True) == "asks for an executable stack"
    assert fix.clear_execstack(lib) == "fixed"
    data = lib.read_bytes()
    assert fix.stack_header(data)[1] == 0x6                     # RW, no X
    assert struct.unpack_from("<II", data, 64) == (1, 5)        # the LOAD header is unchanged
    assert fix.clear_execstack(lib) == "already fine"


def test_rejects_files_that_are_not_elf(tmp_path):
    import pytest

    junk = tmp_path / "x.so"
    junk.write_bytes(b"not elf at all" * 10)
    with pytest.raises(ValueError):
        fix.clear_execstack(junk)
