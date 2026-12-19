# GW2 Language Unlocker / 激战2语言解锁器

Unlocks all 6 languages (English, Korean, French, German, Spanish, Simplified Chinese) on any Guild Wars 2 regional client.

在任意《激战2》区域客户端中解锁全部 6 种语言（英语、韩语、法语、德语、西班牙语、简体中文）。

Normally, each regional client only allows a subset of languages. This tool removes that restriction.

通常，每个区域客户端只允许使用部分语言。本工具可以移除这一限制。

## How It Works / 工作原理

### Language Unlocking / 语言解锁

Guild Wars 2 uses a function called `LanguageIsPermitted` to control which languages are available. It checks two layers of bitmasks:

《激战2》使用名为 `LanguageIsPermitted` 的函数来控制可用语言。该函数会检查两层位掩码：

1. **Permitted mask** — a bitmask in `.data` where each bit represents a language (bit 0 = English, ..., bit 5 = Chinese). If the bit is not set, the language is hidden.

   **允许掩码**：位于 `.data` 中，每一位代表一种语言（第 0 位 = 英语，…，第 5 位 = 中文）。如果对应位未设置，该语言将被隐藏。

2. **Blocked mask** — a bitmask in `.bss` that the server sets at runtime to further restrict languages.

   **阻止掩码**：位于 `.bss` 中，由服务器在运行时设置，用于进一步限制可用语言。

The tool patches the running process to:

本工具会对运行中的进程进行以下修改：

- **Patch `LanguageIsPermitted`** → always returns `true` (`mov eax, 1; ret`)
- **Set permitted masks to `0x3F`** (all 6 languages enabled)
- **Clear blocked masks to `0x00`** and **NOP their writers** (prevents the server from re-blocking)

- **修改 `LanguageIsPermitted`** → 始终返回 `true`（`mov eax, 1; ret`）
- **将允许掩码设为 `0x3F`**（启用全部 6 种语言）
- **将阻止掩码清零为 `0x00`** 并 **NOP 其写入指令**（防止服务器再次阻止语言）

### Dynamic Address Resolution / 动态地址解析

All addresses are found dynamically:

所有地址均通过动态方式查找：

- `LanguageIsPermitted` is located via its assertion string reference in `.rdata`
- Bitmask RVAs are extracted by parsing x86-64 machine code for RIP-relative memory operands

- 通过 `.rdata` 中对断言字符串的引用定位 `LanguageIsPermitted`
- 通过解析 x86-64 机器码中的 RIP 相对内存操作数提取位掩码 RVA

This means the tool survives game updates without hardcoded offsets.

因此，本工具无需硬编码偏移量，可兼容游戏更新。

## Usage / 使用方法

### Pre-built executable (recommended) / 预编译程序（推荐）

1. Run `gw2unlock.exe` as a normal user. It can be started before Guild Wars 2 and will wait until the client opens.

   以普通用户身份运行 `gw2unlock.exe`。它可以先于《激战2》启动，并会等待客户端打开。

2. Start Guild Wars 2 and log in normally.

   启动《激战2》并正常登录。

3. Go to **Options > Language** and select any language.

   前往 **选项 > 语言**，选择任意语言。

   To select a language automatically, run the unlocker with `--language`.
   Supported values are `English`, `French`, `German`, `Spanish`, and
   `Simplified Chinese` (aliases such as `en`, `fr`, `de`, `es`, `chs` and
   `zh-cn` are also accepted). The game uses the new language after entering
   or re-entering a map.

   如需自动选择语言，可为解锁器添加 `--language`。支持 `English`、
   `French`、`German`、`Spanish` 和 `Simplified Chinese`，也可使用 `en`、
   `fr`、`de`、`es`、`chs`、`zh-cn` 等别名。工具会同时更新实际运行时
   语言地址和游戏主选择值；进入或重新进入地图后生效。

4. The tool exits automatically after applying the patches; they remain active until the game exits.

   修改应用后，本工具会自动退出；修改效果会持续到游戏退出。

### Steam launch option / Steam 启动选项

Configure the Guild Wars 2 Steam launch options to:

将《激战2》的 Steam 启动选项配置为：

```text
"C:\path\to\gw2unlock.exe" --language chs %command%
```

The unlocker starts the original Guild Wars 2 command, waits for `Gw2-64.exe`, and applies the patches without leaving a separate `cmd.exe` window. A `--` separator is also supported:

解锁器会启动原始的《激战2》命令，等待 `Gw2-64.exe`，然后应用修改，不会额外留下单独的 `cmd.exe` 窗口。也支持使用 `--` 分隔符：

```text
"C:\path\to\gw2unlock.exe" --language chs -- %command%
```

### Python version / Python 版本

Requires Python 3.6+ and Windows. No third-party packages needed.

需要 Python 3.6+ 和 Windows，无需第三方软件包。

```text
python gw2unlock.py
python gw2unlock.py --language "Simplified Chinese"
```

Administrator privileges are not required. If the game is not running, the tool waits for `Gw2-64.exe` to start. It exits after applying the patches.

不需要管理员权限。如果游戏尚未运行，本工具会等待 `Gw2-64.exe` 启动。修改应用完成后会自动退出。

The Python version can also launch the game command directly:

Python 版本也可以直接启动游戏命令：

```text
python gw2unlock.py "C:\path\to\Gw2-64.exe" -clientport 80
```

### Building from source / 从源码构建

```text
python -m PyInstaller --onefile --clean --noconfirm --name gw2unlock gw2unlock.py
```

## Files / 文件

| File / 文件 | Description / 说明 |
|-------------|-------------------|
| `gw2unlock.py` | Python version (identical functionality) / Python 版本（功能相同） |

## Known Issues / 已知问题

- **Korean may crash** — Korean content may not be served on NA/EU servers.

  **韩语可能导致崩溃**：北美/欧洲服务器可能不提供韩语内容。

- **In-memory only** — patches do not modify any files on disk. Re-run the tool each time you start the game.

  **仅修改内存**：补丁不会修改磁盘上的任何文件。每次启动游戏时都需要重新运行本工具。

## Antivirus Warning / 杀毒软件警告

The compiled exe may be flagged by antivirus software due to its use of process memory writes. There is no malicious behavior in the code — the full source is available for review. You can compile it yourself after reviewing, use the Python version instead, or choose not to use the tool at all.

由于程序会写入进程内存，编译后的 EXE 可能被杀毒软件标记。代码中没有恶意行为，完整源代码可供审查。你可以在审查后自行编译，也可以改用 Python 版本，或者选择不使用本工具。

## Disclaimer / 免责声明

This tool is provided for educational and personal use. It modifies running process memory and does not alter any game files on disk. Use at your own risk.

本工具仅供教育和个人使用。它会修改运行中进程的内存，但不会修改磁盘上的任何游戏文件。使用风险由你自行承担。

This project is not affiliated with, endorsed by, or associated with ArenaNet or NCSOFT. Guild Wars 2 is a trademark of NCSOFT Corporation.

本项目不隶属于 ArenaNet 或 NCSOFT，也未获得二者的认可或授权，与二者不存在任何关联。《激战2》是 NCSOFT Corporation 的商标。

The author is not responsible for any consequences resulting from the use of this tool, including but not limited to account actions or game instability.

作者不对因使用本工具而产生的任何后果负责，包括但不限于账号处理或游戏不稳定。

## License / 许可证

MIT License

MIT 许可证

> The English text below is the original license. The Chinese translation is provided for reference only.
>
> 以下英文文本为原始许可证文本；中文译文仅供参考。

Copyright (c) 2026

版权所有 (c) 2026

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

特此免费授予获得本软件及相关文档文件（“软件”）副本的任何人不受限制地处理本软件的权限，包括但不限于使用、复制、修改、合并、发布、分发、再许可和/或销售本软件的副本，并允许向其提供本软件的人员行使上述权利，但须遵守以下条件：

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

上述版权声明和本许可声明应包含在本软件的所有副本或实质性部分中。

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

本软件按“原样”提供，不作任何明示或暗示的保证，包括但不限于适销性、特定用途适用性和不侵权保证。在任何情况下，作者或版权持有人均不对因本软件或本软件的使用或其他交易而产生的任何索赔、损害或其他责任负责，无论该责任源于合同、侵权或其他诉因。
