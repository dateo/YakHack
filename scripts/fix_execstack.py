"""
Clear the "executable stack" flag of CTranslate2's shared library.

glibc 2.41 and newer refuse to load libraries that ask for an executable
stack, and the CTranslate2 4.4.0 wheels (pinned by whisperx 3.3.4) do:

    libctranslate2-….so.4.4.0: cannot enable executable stack as shared object
    requires: Invalid argument

The flag is a leftover of how the wheel was built; CTranslate2 4.6.0 and
later ship without it. This clears it in the installed copy (one bit in the
PT_GNU_STACK program header), the same as `patchelf --clear-execstack`.
Run it again after reinstalling ctranslate2:

    venv/bin/python scripts/fix_execstack.py            # fix
    venv/bin/python scripts/fix_execstack.py --check    # only report
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

PT_GNU_STACK = 0x6474E551
PF_X = 0x1


def stack_header(data: bytes):
    """(offset of p_flags, p_flags) of the PT_GNU_STACK header of a 64-bit little-endian ELF, or None."""
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError("not a 64-bit little-endian ELF file")
    phoff = struct.unpack_from("<Q", data, 0x20)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 0x36)
    for i in range(phnum):
        offset = phoff + i * phentsize
        p_type, p_flags = struct.unpack_from("<II", data, offset)
        if p_type == PT_GNU_STACK:
            return offset + 4, p_flags
    return None


def clear_execstack(path: Path, check_only: bool = False) -> str:
    data = bytearray(path.read_bytes())
    found = stack_header(bytes(data))
    if found is None:
        return "no stack header (fine)"
    flags_at, flags = found
    if not flags & PF_X:
        return "already fine"
    if check_only:
        return "asks for an executable stack"
    struct.pack_into("<I", data, flags_at, flags & ~PF_X)
    path.write_bytes(bytes(data))
    return "fixed"


def libraries() -> list:
    import importlib.util

    spec = importlib.util.find_spec("ctranslate2")
    if spec is None or not spec.submodule_search_locations:
        return []
    package = Path(list(spec.submodule_search_locations)[0])
    found = list((package.parent / "ctranslate2.libs").glob("libctranslate2*.so*"))
    found += list(package.glob("*.so*"))
    return sorted(set(found))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only report, change nothing")
    parser.add_argument("paths", nargs="*", type=Path, help="libraries to fix (default: the installed ctranslate2)")
    args = parser.parse_args()
    targets = args.paths or libraries()
    if not targets:
        print("ctranslate2 is not installed in this environment")
        return 1
    bad = 0
    for path in targets:
        result = clear_execstack(path, check_only=args.check)
        bad += result == "asks for an executable stack"
        print(f"{path}: {result}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
