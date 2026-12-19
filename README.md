# GW2 Language Unlocker

Unlocks all 6 languages (English, Korean, French, German, Spanish, Simplified Chinese) on any Guild Wars 2 regional client.

Normally, each regional client only allows a subset of languages. This tool removes that restriction.

## How It Works

### Language Unlocking

Guild Wars 2 uses a function called `LanguageIsPermitted` to control which languages are available. It checks two layers of bitmasks:

1. **Permitted mask** — a bitmask in `.data` where each bit represents a language (bit 0 = English, ..., bit 5 = Chinese). If the bit is not set, the language is hidden.
2. **Blocked mask** — a bitmask in `.bss` that the server sets at runtime to further restrict languages.

The tool patches the running process to:
- **Patch `LanguageIsPermitted`** → always returns `true` (`mov eax, 1; ret`)
- **Set permitted masks to `0x3F`** (all 6 languages enabled)
- **Clear blocked masks to `0x00`** and **NOP their writers** (prevents the server from re-blocking)

### Dynamic Address Resolution

All addresses are found dynamically:
- `LanguageIsPermitted` is located via its assertion string reference in `.rdata`
- Bitmask RVAs are extracted by parsing x86-64 machine code for RIP-relative memory operands

This means the tool survives game updates without hardcoded offsets.

## Usage

### Pre-built executable (recommended)

1. Run `gw2unlock.exe` as a normal user. It can be started before Guild Wars 2 and will wait until the client opens.
2. Start Guild Wars 2 and log in normally.
3. Go to **Options > Language** and select any language.
4. The tool exits automatically after applying the patches; they remain active until the game exits.

### Steam launch option

Configure the Guild Wars 2 Steam launch options to:

```text
"C:\path\to\gw2unlock.exe" %command%
```

The unlocker starts the original Guild Wars 2 command, waits for `Gw2-64.exe`, and applies the patches without leaving a separate `cmd.exe` window. A `--` separator is also supported:

```text
"C:\path\to\gw2unlock.exe" -- %command%
```

### Python version

Requires Python 3.6+ and Windows. No third-party packages needed.

```
python gw2unlock.py
```

Administrator privileges are not required. If the game is not running, the tool waits for `Gw2-64.exe` to start. It exits after applying the patches.

The Python version can also launch the game command directly:

```text
python gw2unlock.py "C:\path\to\Gw2-64.exe" -clientport 80
```

### Building from source

```text
python -m PyInstaller --onefile --clean --noconfirm --name gw2unlock gw2unlock.py
```

## Files

| File | Description |
|------|-------------|
| `gw2unlock.py` | Python version (identical functionality) |

## Known Issues

- **Korean may crash** — Korean content may not be served on NA/EU servers.
- **In-memory only** — patches do not modify any files on disk. Re-run the tool each time you start the game.

## Antivirus Warning

The compiled exe may be flagged by antivirus software due to its use of process memory writes. There is no malicious behavior in the code — the full source is available for review. You can compile it yourself after reviewing, use the Python version instead, or choose not to use the tool at all.

## Disclaimer

This tool is provided for educational and personal use. It modifies running process memory and does not alter any game files on disk. Use at your own risk.

This project is not affiliated with, endorsed by, or associated with ArenaNet or NCSOFT. Guild Wars 2 is a trademark of NCSOFT Corporation.

The author is not responsible for any consequences resulting from the use of this tool, including but not limited to account actions or game instability.

## License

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
