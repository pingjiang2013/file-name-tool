# File Name Tool

[中文](README.md) | **English**

Rename files in a folder in bulk: remove a piece of text or a numbered range from file names, or turn Chinese numerals into Arabic numerals. Runs on Windows and Mac, works offline, and its interface switches between Chinese and English.

## Features

| Mode | What it does |
|---|---|
| Remove text | Removes the given text from file names, e.g. `_draft` or ` (copy)` (case-sensitive) |
| Remove a numbered range | Removes a range of numbers, e.g. `-idx1` to `-idx100`: `p01fname-idx1.mp3` becomes `p01fname.mp3`, while `-idx101`, outside the range, stays |
| Chinese numerals | Turns `第十二集.mp4` into `第12集.mp4`; by default numerals inside words (such as 三国 or 十一月) are left alone, but you can choose to convert them too |

Preview first, then rename: the preview lists each file's name before and after, and nothing is renamed until you confirm. Existing files are never overwritten; conflicting items are skipped and listed. You can include subfolders; folders themselves are not renamed.

Renaming can't be undone automatically, so back up important files first.

## Download

Download from the [Releases page](https://github.com/pingjiang2013/file-name-tool/releases/latest); no Python needed.

### Windows

Download `FileNameTool.exe` and double-click it to run (64-bit Windows). The program isn't digitally signed, so Windows may show a SmartScreen warning the first time.

### Mac

Download `FileNameTool.dmg`, open it and drag 文件名工具 (File Name Tool) to the Applications folder (Mac with Apple silicon, macOS 11 or later).

The app isn't notarized by Apple, so macOS blocks it the first time. Double-click it once and close the message, then go to System Settings → Privacy & Security, click Open Anyway near the bottom of the page and confirm with your password. After that it opens normally.

## Run from source

Install [uv](https://docs.astral.sh/uv/) first; on the first run it downloads Python and the needed libraries (this step needs an internet connection). Then on Windows double-click `file-renaming-tool-gui.cmd`, or run:

    uv run file-renaming-tool-gui.py

The "中文 | English" switch at the top right changes the language, and your choice is remembered.

It also works from the command line (only Python 3.10 or later needed), for example:

    python file-renaming-tool.py ~/Downloads " (copy)" --dry-run
    python file-renaming-tool.py ~/Music --from -idx1 --to -idx100
    python file-renaming-tool.py ~/Videos --chinese-numerals

Run `python file-renaming-tool.py --help` to see all options.

To build the `.exe` yourself, run `pwsh -File packaging/build_exe.ps1` in PowerShell 7 on Windows; to build the Mac `.dmg`, run `packaging/build_app.sh` on a Mac. Read the [third-party notices](THIRD-PARTY-NOTICES.md) before distributing.

## Tests

    uv run --no-project --with "customtkinter>=6,<7" python -m unittest

## License

Copyright (C) 2026 pingjiang2013

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License version 3 as published by the Free Software Foundation (SPDX: `GPL-3.0-only`). This program comes with no warranty. See [LICENSE](LICENSE) for the full text.
