#!/usr/bin/env python3
"""
gw2unlock.py - GW2 Language Unlocker

Unlocks all languages in Guild Wars 2.

How it works:
  1. Finds Gw2-64.exe and locates LanguageIsPermitted() by searching for
     its assertion string in the .rdata section, then tracing LEA references
     back to the call site.
  2. Patches LanguageIsPermitted() to always return 1 (mov eax,1; ret).
  3. Sets permitted language bitmasks to 0x3F (all six languages) and
     blocked bitmasks to 0x00. NOPs all instructions that write back to
     the blocked bitmask addresses so the game cannot re-block them.
  4. When --language is supplied, resolves the active heap language object
     from multiple pointer paths and updates both it and the main selection
     value so the next map load uses the requested language.

All patches are in-memory only. They do not modify any files on disk and
must be re-applied each time the game is restarted.

Requires: Windows, Python 3.6+, administrator privileges.
Usage:    python gw2unlock.py [--language NAME] [--] [GAME COMMAND...]

MIT License

Copyright (c) 2026

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

import argparse
import ctypes as C
import struct
import subprocess
import sys
import time
from ctypes import wintypes as W

# ---------------------------------------------------------------------------
# Win32 constants
# ---------------------------------------------------------------------------

PROCESS_ALL_ACCESS = 0x1F0FFF
LANGUAGE_NAMES = {
    0: "English",
    2: "French",
    3: "German",
    4: "Spanish",
    5: "Simplified Chinese",
}
LANGUAGE_ALIASES = {
    "english": 0,
    "en": 0,
    "french": 2,
    "fr": 2,
    "german": 3,
    "de": 3,
    "spanish": 4,
    "es": 4,
    "simplified chinese": 5,
    "simplifiedchinese": 5,
    "chinese": 5,
    "chs": 5,
    "zh-chs": 5,
    "zh-cn": 5,
    "zh_cn": 5,
}
POINTER_PATHS = []

_BASES_A = [
    0x0268C1C0,
    0x0268C798,
    0x0268C8D0,
    0x028BC940,
    0x028D8050,
]
_TAILS_A = [
    [0x18, 0x20, 0x50, 0x10, 0x324],
    [0x00, 0x38, 0x50, 0x10, 0x324],
    [0x38, 0x50, 0x10, 0x324],
    [0x00, 0x18, 0x20, 0x50, 0x334],
    [0x18, 0x20, 0x50, 0x334],
    [0x00, 0x38, 0x50, 0x334],
    [0x38, 0x50, 0x334],
]
POINTER_PATHS.extend((base, tail) for base in _BASES_A for tail in _TAILS_A)

_TAILS_B = [
    [0x58, 0x38, 0x50, 0x10, 0x324],
    [0x58, 0x38, 0x50, 0x334],
    [0x58, 0x00, 0x38, 0x50, 0x334],
]
POINTER_PATHS.extend((0x028BC938, tail) for tail in _TAILS_B)

# ---------------------------------------------------------------------------
# Win32 API handle
# ---------------------------------------------------------------------------

k32 = C.WinDLL("kernel32", use_last_error=True)

# ---------------------------------------------------------------------------
# Toolhelp32 structures for process/thread/module enumeration
# ---------------------------------------------------------------------------


class PROCESSENTRY32(C.Structure):
    """Toolhelp32 process entry."""

    _fields_ = [
        ("dwSize", W.DWORD),
        ("cntUsage", W.DWORD),
        ("th32ProcessID", W.DWORD),
        ("th32DefaultHeapID", C.c_void_p),
        ("th32ModuleID", W.DWORD),
        ("cntThreads", W.DWORD),
        ("th32ParentProcessID", W.DWORD),
        ("pcPriClassBase", C.c_long),
        ("dwFlags", W.DWORD),
        ("szExeFile", C.c_char * 260),
    ]


class MODULEENTRY32(C.Structure):
    """Toolhelp32 module entry."""

    _fields_ = [
        ("dwSize", W.DWORD),
        ("th32ModuleID", W.DWORD),
        ("th32ProcessID", W.DWORD),
        ("GlblcntUsage", W.DWORD),
        ("ProccntUsage", W.DWORD),
        ("modBaseAddr", C.POINTER(C.c_byte)),
        ("modBaseSize", W.DWORD),
        ("hModule", C.c_void_p),
        ("szModule", C.c_char * 256),
        ("szExePath", C.c_char * 260),
    ]


# ---------------------------------------------------------------------------
# Low-level memory helpers
# ---------------------------------------------------------------------------


def rmem(handle, address, size):
    """Read ``size`` bytes from process memory at ``address``."""
    buf = (C.c_ubyte * size)()
    got = C.c_size_t(0)
    k32.ReadProcessMemory(
        handle, C.c_void_p(address), C.byref(buf), size, C.byref(got)
    )
    return bytes(buf[: int(got.value)])


def r32(handle, address):
    """Read a 32-bit unsigned integer from process memory."""
    data = rmem(handle, address, 4)
    return struct.unpack("<I", data)[0] if len(data) == 4 else 0


def read_u64(handle, address):
    """Read one canonical user-mode pointer, or return 0 on failure."""
    data = rmem(handle, address, 8)
    if len(data) != 8:
        return 0
    value = struct.unpack("<Q", data)[0]
    if not 0x10000 <= value < 0x0000800000000000:
        return 0
    return value


def resolve_language_pointer(handle, base, base_rva, offsets):
    """Resolve one candidate runtime language pointer path."""
    address = read_u64(handle, base + base_rva)
    if not address:
        return 0
    for offset in offsets[:-1]:
        address = read_u64(handle, address + offset)
        if not address:
            return 0
    address += offsets[-1]
    value = rmem(handle, address, 4)
    if len(value) != 4:
        return 0
    return address if struct.unpack("<I", value)[0] in LANGUAGE_NAMES else 0


def find_runtime_language_address(handle, base):
    """Resolve the current language address by consensus across pointer paths."""
    votes = {}
    for base_rva, offsets in POINTER_PATHS:
        address = resolve_language_pointer(
            handle, base, base_rva, offsets
        )
        if address:
            votes[address] = votes.get(address, 0) + 1
    if not votes:
        return 0, 0, 0
    address, vote_count = max(votes.items(), key=lambda item: item[1])
    if vote_count < 2:
        return 0, 0, 0
    tied = sum(count == vote_count for count in votes.values())
    if tied != 1:
        return 0, 0, 0
    return address, r32(handle, address), vote_count


def wprot(handle, address, data):
    """Write ``data`` bytes to process memory, temporarily making the page RWX."""
    page = address & ~0xFFF
    old_prot = W.DWORD(0)
    k32.VirtualProtectEx(
        handle, C.c_void_p(page), 0x2000, 0x40, C.byref(old_prot)
    )

    buf = (C.c_ubyte * len(data))(*data)
    got = C.c_size_t(0)
    k32.WriteProcessMemory(
        handle, C.c_void_p(address), C.byref(buf), len(data), C.byref(got)
    )

    tmp = W.DWORD(0)
    k32.VirtualProtectEx(
        handle, C.c_void_p(page), 0x2000, old_prot.value, C.byref(tmp)
    )


# ---------------------------------------------------------------------------
# Process / thread / module enumeration
# ---------------------------------------------------------------------------


def find_pid():
    """Find the PID of Gw2-64.exe using a Toolhelp32 snapshot."""
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    entry = PROCESSENTRY32()
    entry.dwSize = C.sizeof(entry)
    if not k32.Process32First(snap, C.byref(entry)):
        k32.CloseHandle(snap)
        return 0
    while True:
        if entry.szExeFile.lower() == b"gw2-64.exe":
            k32.CloseHandle(snap)
            return entry.th32ProcessID
        if not k32.Process32Next(snap, C.byref(entry)):
            break
    k32.CloseHandle(snap)
    return 0


def get_base(pid):
    """Return ``(base_address, module_size)`` for the Gw2-64.exe module."""
    snap = k32.CreateToolhelp32Snapshot(8, pid)
    entry = MODULEENTRY32()
    entry.dwSize = C.sizeof(entry)
    if not k32.Module32First(snap, C.byref(entry)):
        k32.CloseHandle(snap)
        return 0, 0
    while True:
        if entry.szModule.lower() == b"gw2-64.exe":
            k32.CloseHandle(snap)
            base = C.cast(entry.modBaseAddr, C.c_void_p).value
            return base, entry.modBaseSize
        if not k32.Module32Next(snap, C.byref(entry)):
            break
    k32.CloseHandle(snap)
    return 0, 0


def wait_for_game():
    """Wait until Gw2-64.exe and its main module are available."""
    print("  Waiting for Gw2-64.exe to start...", flush=True)
    print("  Press Ctrl+C to stop.", flush=True)
    while True:
        pid = find_pid()
        if pid:
            base, module_size = get_base(pid)
            if base and module_size:
                print(f"  Gw2-64.exe detected (PID {pid}).", flush=True)
                return pid, base, module_size
        time.sleep(1)


def wait_for_language_address(handle, pid, base):
    """Wait until the game's runtime language object is initialized."""
    print("  Waiting for the runtime language object...", flush=True)
    while find_pid() == pid:
        address, value, votes = find_runtime_language_address(handle, base)
        if address:
            return address, value, votes
        time.sleep(0.5)
    raise RuntimeError("game exited before the runtime language address was found")


# ---------------------------------------------------------------------------
# x86-64 instruction analysis helpers
# ---------------------------------------------------------------------------


def is_rip_modrm(byte):
    """Check if a ModR/M byte encodes RIP-relative addressing (mod=00, r/m=101)."""
    return (byte & 0xC7) == 0x05


def search_mod(handle, base, start, end, pattern):
    """Search module memory for all occurrences of ``pattern``.

    Returns a list of RVAs (relative to module base).
    """
    results = []
    for offset in range(start, end, 0x100000):
        chunk_size = min(0x100000 + len(pattern), end - offset)
        data = rmem(handle, base + offset, chunk_size)
        pos = 0
        while True:
            idx = data.find(pattern, pos)
            if idx == -1:
                break
            results.append(offset + idx)
            pos = idx + 1
    return results


def find_lea(handle, base, text_start, text_end, target_rva):
    """Find all LEA instructions (with REX.W prefix) that reference
    ``target_rva`` via RIP-relative addressing.

    Returns a list of RVAs of the LEA instructions.
    """
    results = []
    for chunk_off in range(text_start, text_end, 0x100000):
        chunk_size = min(0x100008, text_end - chunk_off)
        data = rmem(handle, base + chunk_off, chunk_size)
        for i in range(len(data) - 6):
            # REX.W prefix (0x48-0x4F) + 0x8D (LEA) + RIP-relative ModR/M
            if (
                0x48 <= data[i] <= 0x4F
                and data[i + 1] == 0x8D
                and is_rip_modrm(data[i + 2])
            ):
                disp = struct.unpack_from("<i", data, i + 3)[0]
                # Instruction length is 7 bytes (REX + opcode + modrm + disp32)
                if chunk_off + i + 7 + disp == target_rva:
                    results.append(chunk_off + i)
    return results


# ---------------------------------------------------------------------------
# LanguageIsPermitted function locator
# ---------------------------------------------------------------------------


def find_lang_permitted(handle, base, module_size):
    """Locate the LanguageIsPermitted() function dynamically.

    Strategy:
      1. Search for the assertion string "LanguageIsPermitted(" in .rdata.
      2. Find LEA instructions that reference that string.
      3. Walk backwards from each LEA to find ``test eax, eax / jz|jnz``
         (the assertion check).
      4. Walk further back to find a CALL instruction -- the call to the
         actual LanguageIsPermitted function.
      5. Resolve the CALL target (E8 rel32) to get the function RVA.

    Returns the function RVA, or 0 if not found.
    """
    text_end = min(module_size, 0x1A00000)

    for string_rva in search_mod(handle, base, 0, module_size,
                                  b"LanguageIsPermitted("):
        for lea_rva in find_lea(handle, base, 0x1000, text_end, string_rva):
            # Read code around the LEA instruction
            region_start = max(lea_rva - 120, 0)
            code = rmem(
                handle, base + region_start, lea_rva - region_start + 16
            )
            lea_local = lea_rva - region_start

            # Walk backwards: test eax, eax (85 C0) + conditional jump
            for i in range(lea_local - 4, max(0, lea_local - 80), -1):
                if (
                    i + 2 > len(code)
                    or code[i] != 0x85
                    or code[i + 1] != 0xC0
                ):
                    continue
                # Must be followed by jz/jnz (short or near)
                is_short_jcc = (
                    i + 3 <= len(code) and code[i + 2] in (0x74, 0x75)
                )
                is_near_jcc = (
                    i + 4 <= len(code)
                    and code[i + 2] == 0x0F
                    and code[i + 3] in (0x84, 0x85)
                )
                if not (is_short_jcc or is_near_jcc):
                    continue

                # Walk further back to find CALL (E8 rel32)
                for j in range(i - 5, max(0, i - 40), -1):
                    if code[j] != 0xE8:
                        continue
                    disp = struct.unpack_from("<i", code, j + 1)[0]
                    func_rva = region_start + j + 5 + disp
                    if 0 < func_rva < module_size:
                        return func_rva
    return 0


# ---------------------------------------------------------------------------
# Bitmask extraction
# ---------------------------------------------------------------------------


def extract_bitmasks(handle, base, func_rva, module_size):
    """Extract the RVAs of permitted and blocked language bitmasks from the
    LanguageIsPermitted function.

    The function references several global variables via RIP-relative
    addressing. These cluster into two groups: permitted bitmasks and
    blocked bitmasks. The group with the lower base address is "permitted",
    the higher is "blocked".

    Returns ``(permitted_rvas, blocked_rvas)`` as sorted lists.
    """
    # Opcodes that use RIP-relative addressing for memory operands
    MEM_OPCODES = {
        0x01, 0x03, 0x09, 0x0B, 0x21, 0x23, 0x29, 0x2B,
        0x31, 0x33, 0x39, 0x3B, 0x85, 0x87, 0x89, 0x8B,
    }

    code = rmem(handle, base + func_rva, 160)
    data_lower = module_size // 2
    targets = set()

    for i in range(len(code) - 5):
        candidates = []

        # Plain opcode + RIP-relative ModR/M
        if (
            code[i] in MEM_OPCODES
            and is_rip_modrm(code[i + 1])
            and i + 6 <= len(code)
        ):
            candidates.append((i + 2, i + 6))

        # REX prefix + opcode + RIP-relative ModR/M
        if (
            0x40 <= code[i] <= 0x4F
            and code[i + 1] in MEM_OPCODES
            and is_rip_modrm(code[i + 2])
            and i + 7 <= len(code)
        ):
            candidates.append((i + 3, i + 7))

        # Two-byte opcode (0F xx) + RIP-relative ModR/M
        if (
            code[i] == 0x0F
            and i + 7 <= len(code)
            and is_rip_modrm(code[i + 2])
        ):
            candidates.append((i + 3, i + 7))

        # REX + two-byte opcode (0F xx) + RIP-relative ModR/M
        if (
            0x40 <= code[i] <= 0x4F
            and code[i + 1] == 0x0F
            and i + 8 <= len(code)
            and is_rip_modrm(code[i + 3])
        ):
            candidates.append((i + 4, i + 8))

        for disp_off, instr_len in candidates:
            disp = struct.unpack_from("<i", code, disp_off)[0]
            target = func_rva + instr_len + disp
            if data_lower < target < module_size:
                targets.add(target)

    # Cluster targets by proximity (within 64 bytes = same variable group)
    sorted_targets = sorted(targets)
    clusters = [[sorted_targets[0]]]
    for t in sorted_targets[1:]:
        if t - clusters[-1][-1] <= 64:
            clusters[-1].append(t)
        else:
            clusters.append([t])

    # Two largest clusters; lower address = permitted, higher = blocked
    clusters.sort(key=len, reverse=True)
    a, b = clusters[0], clusters[1]
    return (a, b) if a[0] < b[0] else (b, a)


# ---------------------------------------------------------------------------
# RIP-relative write finder (for NOP patching)
# ---------------------------------------------------------------------------

# Store opcodes that write to memory via RIP-relative addressing
STORE_OPCODES = {
    0x00, 0x01, 0x08, 0x09, 0x10, 0x11, 0x18, 0x19,
    0x20, 0x21, 0x28, 0x29, 0x30, 0x31, 0x88, 0x89,
}


def find_rip_writes(handle, base, search_start, search_end, target_rva):
    """Find all instructions that perform a RIP-relative write to
    ``target_rva``.

    Returns a list of ``(rva, instruction_length)`` tuples.
    Overlapping/adjacent instructions are deduplicated.
    """
    results = []
    for chunk_off in range(search_start, search_end, 0x100000):
        chunk_size = min(0x100010, search_end - chunk_off)
        data = rmem(handle, base + chunk_off, chunk_size)
        for i in range(len(data) - 5):
            b0 = data[i]
            has_rex = 0x40 <= b0 <= 0x4F
            p = 1 if has_rex else 0
            if i + p + 6 > len(data):
                continue
            opcode = data[i + p]
            modrm = data[i + p + 1]
            if opcode not in STORE_OPCODES or not is_rip_modrm(modrm):
                continue
            instr_len = p + 6
            if i + instr_len > len(data):
                continue
            disp = struct.unpack_from("<i", data, i + p + 2)[0]
            if (chunk_off + i + instr_len + disp) & 0xFFFFFFFF == target_rva:
                results.append((chunk_off + i, instr_len))

    # Deduplicate overlapping entries
    results.sort()
    deduped = []
    for r in results:
        if not deduped or r[0] >= deduped[-1][0] + deduped[-1][1]:
            deduped.append(r)
    return deduped


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def parse_language(value):
    """Resolve a supported language name or alias to its game language ID."""
    language_id = LANGUAGE_ALIASES.get(value.strip().lower())
    if language_id is None:
        supported = ", ".join(LANGUAGE_NAMES.values())
        raise argparse.ArgumentTypeError(
            f"unsupported language {value!r}; choose one of: {supported}"
        )
    return language_id


def parse_options(argv=None):
    """Parse unlocker options while preserving a wrapped Steam command."""
    parser = argparse.ArgumentParser(
        description="Unlock Guild Wars 2 languages."
    )
    parser.add_argument(
        "--language",
        type=parse_language,
        metavar="NAME",
        help=(
            "select a runtime language after patching "
            "(English, French, German, Spanish, Simplified Chinese)"
        ),
    )
    args, command = parser.parse_known_args(argv)
    if command and command[0] == "--":
        command = command[1:]
    return args, command


def launch_command(command):
    """Start the command without invoking a separate shell."""
    try:
        subprocess.Popen(command)
    except OSError as exc:
        print(f"  ERROR: Could not start requested command: {exc}")
        return False
    return True


def main(argv=None):
    print()
    print("  GW2 Language Unlocker")
    print("  " + "=" * 40)
    print("  All patches are in-memory only.")
    print("  Re-run after each game restart.")
    print()

    args, command = parse_options(argv)
    if command:
        print(f"  Starting: {subprocess.list2cmdline(command)}", flush=True)
        if not launch_command(command):
            return
        print()

    # -- Find process and module base --

    try:
        pid, base, module_size = wait_for_game()
    except KeyboardInterrupt:
        print()
        print("  Stopped while waiting for Gw2-64.exe.")
        return

    hp = k32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
    if not hp:
        print("  ERROR: Could not open process (run as administrator).")
        return

    text_end = min(module_size, 0x1A00000)
    print(f"  PID:  {pid}")
    print(f"  Base: 0x{base:X}")
    print(f"  Size: 0x{module_size:X}")

    # -- Locate LanguageIsPermitted function --

    func_rva = find_lang_permitted(hp, base, module_size)
    if not func_rva:
        print("  FAILED: Could not find LanguageIsPermitted function.")
        k32.CloseHandle(hp)
        return

    print(f"  LanguageIsPermitted: RVA 0x{func_rva:08X}")

    # -- Extract bitmask RVAs --

    permitted_rvas, blocked_rvas = extract_bitmasks(
        hp, base, func_rva, module_size
    )
    print(f"  Permitted bitmask RVAs: {len(permitted_rvas)}")
    print(f"  Blocked bitmask RVAs:   {len(blocked_rvas)}")

    # -- Apply unlock patches --

    print()
    print("  Applying patches...")

    # Patch 1: LanguageIsPermitted -> mov eax, 1; ret
    patch_bytes = bytes([0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3])
    if rmem(hp, base + func_rva, 6) != patch_bytes:
        wprot(hp, base + func_rva, patch_bytes)
        print("    Patched LanguageIsPermitted -> always returns 1")

    # Patch 2: Set all permitted bitmasks to 0x3F (all 6 languages)
    patched_perm = 0
    for rva in permitted_rvas:
        if r32(hp, base + rva) != 0x3F:
            wprot(hp, base + rva, struct.pack("<I", 0x3F))
            patched_perm += 1
    if patched_perm:
        print(f"    Set {patched_perm} permitted bitmask(s) to 0x3F")

    # Patch 3: Clear all blocked bitmasks to 0x00
    patched_block = 0
    for rva in blocked_rvas:
        if r32(hp, base + rva) != 0:
            wprot(hp, base + rva, struct.pack("<I", 0))
            patched_block += 1
    if patched_block:
        print(f"    Cleared {patched_block} blocked bitmask(s) to 0x00")

    # Patch 4: NOP all RIP-relative writes to blocked bitmask addresses
    patched_nops = 0
    for target_rva in blocked_rvas:
        for instr_rva, instr_len in find_rip_writes(
            hp, base, 0x1000, text_end, target_rva
        ):
            orig = rmem(hp, base + instr_rva, instr_len)
            if not all(b == 0x90 for b in orig):
                wprot(hp, base + instr_rva, bytes([0x90] * instr_len))
                patched_nops += 1
    if patched_nops:
        print(f"    NOPed {patched_nops} blocked-bitmask write instruction(s)")

    if args.language is not None:
        try:
            address, current, votes = wait_for_language_address(
                hp, pid, base
            )
            print(
                f"  Runtime language address: 0x{address:X} "
                f"({votes} matching paths, {LANGUAGE_NAMES[current]})",
                flush=True,
            )
            if current != args.language:
                wprot(
                    hp,
                    address,
                    struct.pack("<I", args.language),
                )
                selector_rva = max(permitted_rvas) + 8
                wprot(
                    hp,
                    base + selector_rva,
                    struct.pack("<I", args.language),
                )
                print(
                    f"    Selected language: {LANGUAGE_NAMES[args.language]}"
                    " (takes effect after entering/re-entering a map)",
                    flush=True,
                )
            else:
                print(
                    f"    Language already set to: "
                    f"{LANGUAGE_NAMES[current]}",
                    flush=True,
                )
        except KeyboardInterrupt:
            print()
            print("  Stopped while waiting for the runtime language.")
        except RuntimeError as exc:
            print(f"  ERROR: {exc}.")

    print("  Patches applied.")
    k32.CloseHandle(hp)
    print()


if __name__ == "__main__":
    main()
