# 第三方声明

## 使用的库

本仓库不包含这些库；图形界面首次运行时由 `uv` 下载。命令行版 `file-renaming-tool.py` 只用 Python 标准库。

| 库 | 许可证 |
|---|---|
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) 6 | MIT |
| [darkdetect](https://github.com/albertosottile/darkdetect) | BSD-3-Clause |
| [packaging](https://github.com/pypa/packaging) | Apache-2.0 或 BSD-2-Clause |

用 `packaging/build_exe.ps1` 或 `packaging/build_app.sh` 生成的程序则包含这些库，以及 Python、Tcl/Tk 和 CustomTkinter 自带的 Roboto 字体。分发这种程序时，必须附上它们的许可证声明，并按 GPL 的要求提供文件名工具本身的源代码。
