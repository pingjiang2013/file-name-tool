# 文件名工具

**中文** | [English](README.en.md)

批量修改文件夹中的文件名：删除文件名里的指定文字或一段编号，或把中文数字转换为阿拉伯数字。支持 Windows 和 Mac，离线运行，界面可在中文和英文之间切换。

## 功能

| 方式 | 作用 |
|---|---|
| 删除文字 | 从文件名中删除指定文字，例如 `_draft` 或 ` (copy)`（区分大小写） |
| 删除序号范围 | 删除一段编号，例如 `-idx1` 到 `-idx100`：`p01fname-idx1.mp3` 变为 `p01fname.mp3`，范围以外的 `-idx101` 保持不变 |
| 转换中文数字 | 把 `第十二集.mp4` 变为 `第12集.mp4`；默认不改词语里的数字（如“三国”“十一月”），也可以选择一并转换 |

先预览再重命名：预览列出每个文件改名前后的名称，确认后才会改名。已有的文件不会被覆盖，冲突的项目会被跳过并列出。可以选择包含子文件夹；文件夹本身不会被改名。

改名无法自动撤销，处理重要文件前请先备份。

## 下载

在 [Releases 页面](https://github.com/pingjiang2013/file-name-tool/releases/latest)下载，无需安装 Python。

### Windows

下载 `FileNameTool.exe`，双击即可运行（适用于 64 位 Windows）。程序没有数字签名，首次运行时 Windows 可能会弹出 SmartScreen 提示。

### Mac

下载 `FileNameTool.dmg`，打开后把“文件名工具”拖到“应用程序”文件夹（适用于搭载 Apple 芯片的 Mac，macOS 11 或更高版本）。

程序没有经过 Apple 公证，首次打开时会被 macOS 拦截。请先双击打开一次并关闭提示，再到“系统设置”→“隐私与安全性”，在页面下方点按“仍要打开”，然后输入密码确认。以后就可以正常打开。

## 从源代码运行

先安装 [uv](https://docs.astral.sh/uv/)，首次运行时它会自动下载 Python 和所需的库（这一步需要联网）。然后在 Windows 上双击 `file-renaming-tool-gui.cmd`，或者运行：

    uv run file-renaming-tool-gui.py

界面右上角的“中文 | English”用来切换语言，选择会被记住。

也可以在命令行中使用（只需要 Python 3.10 或更高版本），例如：

    python file-renaming-tool.py ~/Downloads " (copy)" --dry-run
    python file-renaming-tool.py ~/Music --from -idx1 --to -idx100
    python file-renaming-tool.py ~/Videos --chinese-numerals

运行 `python file-renaming-tool.py --help` 查看全部选项。

要自己生成 `.exe`，请在 Windows 上用 PowerShell 7 运行 `pwsh -File packaging/build_exe.ps1`；要生成 Mac 版的 `.dmg`，请在 Mac 上运行 `packaging/build_app.sh`。分发之前请先阅读[第三方声明](THIRD-PARTY-NOTICES.md)。

## 测试

    uv run --no-project --with "customtkinter>=6,<7" python -m unittest

## 许可证

Copyright (C) 2026 pingjiang2013

本程序是自由软件：你可以依据自由软件基金会发布的 GNU 通用公共许可证第 3 版（SPDX：`GPL-3.0-only`）的条款，重新分发和修改它。本程序不提供任何担保。许可证全文（英文）见 [LICENSE](LICENSE)。
