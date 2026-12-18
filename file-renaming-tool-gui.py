#!/usr/bin/env python
# -*- coding: utf-8 -*-
# /// script
# requires-python = ">=3.10"
# dependencies = ["customtkinter>=6,<7"]
# ///
"""Graphical front end for file-renaming-tool.py.

Run with ``uv run file-renaming-tool-gui.py``. Nothing is renamed until the
user has seen a preview, and editing any input discards that preview.
"""

from __future__ import annotations

import importlib.util
import json
import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

SCRIPT_DIR = Path(__file__).resolve().parent
# The build scripts in packaging/ read the app's version from here.
VERSION = "1.0.0"
ICON_ICO = SCRIPT_DIR / "file-renaming-tool.ico"
ICON_PNG = SCRIPT_DIR / "file-renaming-tool.png"
WINDOWS_APP_ID = "file-name-tool.gui"
POLL_INTERVAL_MS = 50
# Long enough for CustomTkinter to finish redrawing the Windows title bar.
PRESENT_WINDOW_DELAY_MS = 250
RAISE_ABOVE_OTHERS_MS = 200
MODE_TEXT = "text"
MODE_SEQUENCE = "sequence"
MODE_NUMERALS = "numerals"
MODES = (MODE_TEXT, MODE_SEQUENCE, MODE_NUMERALS)
SETTINGS_FOLDER = "file-name-tool"


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


# Every piece of interface text, per language. A value is a format string, or a
# function of the same keyword arguments where English needs plurals.
STRINGS = {
    "zh": {
        "title": "文件名工具",
        "folder": "文件夹",
        "browse": "浏览…",
        "mode": "方式",
        "mode.text": "删除文字",
        "mode.sequence": "删除序号范围",
        "mode.numerals": "转换中文数字",
        "pattern.text": "删除内容",
        "pattern.sequence": "删除范围",
        "pattern.numerals": "转换范围",
        "hint.text": "区分大小写，例如 _draft",
        "hint.sequence": "两端只能有一个数字不同，范围外的序号会保留，例如 -idx1 到 -idx100",
        "hint.numerals": "默认只转换“第”后面的和单独的中文数字，例如 第十二集 → 第12集",
        "to": "到",
        "anywhere": "也转换词语里的数字，例如 三国、十一月",
        "recursive": "包含子文件夹",
        "preview": "预览",
        "rename": "重命名",
        "rename_count": "重命名 {count} 个文件",
        "ready": "预览后才会重命名，已有文件不会被覆盖",
        "scanning": "正在扫描…",
        "renaming": "正在重命名…",
        "scan_failed": "扫描失败：{error}",
        "inputs_changed": "输入已更改，请重新预览",
        "no_changes": "没有需要更改的文件名",
        "can_rename": "可重命名 {count} 个文件",
        "can_rename_skip": "可重命名 {count} 个文件，跳过 {skipped} 项",
        "renamed": "已重命名 {count} 个文件",
        "renamed_failed": "已重命名 {count} 个文件，{failed} 项未处理",
        "line.skipped": "跳过 {source}：{reason}",
        "line.failed": "未处理 {source}：{reason}",
        "problem.invalid": "新文件名无效",
        "problem.exists": "新文件名已存在",
        "problem.unreadable": "无法读取此文件夹",
        "error.no_folder": "请选择文件夹",
        "error.folder_missing": "文件夹不存在",
        "error.no_ends": "请输入起始和结束",
        "error.no_text": "请输入要删除的文字",
        "error.separator": "要删除的内容不能包含路径分隔符",
        "sequence.no_number": "起始和结束都必须包含数字",
        "sequence.mismatch": "起始和结束只能有一个数字不同",
        "sequence.order": "起始数字必须小于结束数字",
        "sequence.padding": "起始和结束的补零方式必须一致，例如 001 和 100",
    },
    "en": {
        "title": "File Name Tool",
        "folder": "Folder",
        "browse": "Browse…",
        "mode": "Mode",
        "mode.text": "Remove text",
        "mode.sequence": "Remove a numbered range",
        "mode.numerals": "Chinese numerals",
        "pattern.text": "Text",
        "pattern.sequence": "Range",
        "pattern.numerals": "Scope",
        "hint.text": "Case-sensitive, e.g. _draft",
        "hint.sequence": "Only one number may differ; numbers outside the range stay, e.g. -idx1 to -idx100",
        "hint.numerals": "By default only numerals after 第 and standalone ones, e.g. 第十二集 → 第12集",
        "to": "to",
        "anywhere": "Also convert numerals inside words, e.g. 三国, 十一月",
        "recursive": "Include subfolders",
        "preview": "Preview",
        "rename": "Rename",
        "rename_count": lambda count: f"Rename {_plural(count, 'file')}",
        "ready": "Nothing is renamed before a preview, and no file is overwritten",
        "scanning": "Scanning…",
        "renaming": "Renaming…",
        "scan_failed": "Scan failed: {error}",
        "inputs_changed": "Inputs changed, preview again",
        "no_changes": "No file names need changing",
        "can_rename": lambda count: f"Ready to rename {_plural(count, 'file')}",
        "can_rename_skip": lambda count, skipped: (
            f"Ready to rename {_plural(count, 'file')}, skipping {_plural(skipped, 'item')}"
        ),
        "renamed": lambda count: f"Renamed {_plural(count, 'file')}",
        "renamed_failed": lambda count, failed: (
            f"Renamed {_plural(count, 'file')}, {_plural(failed, 'item')} not renamed"
        ),
        "line.skipped": "Skipped {source}: {reason}",
        "line.failed": "Not renamed {source}: {reason}",
        "problem.invalid": "the new name is invalid",
        "problem.exists": "the new name already exists",
        "problem.unreadable": "can't read this folder",
        "error.no_folder": "Choose a folder",
        "error.folder_missing": "The folder doesn't exist",
        "error.no_ends": "Enter the start and the end",
        "error.no_text": "Enter the text to remove",
        "error.separator": "What to remove can't contain a path separator",
        "sequence.no_number": "The start and the end must both contain a number",
        "sequence.mismatch": "The start and the end may differ in one number only",
        "sequence.order": "The start number must be smaller than the end number",
        "sequence.padding": "The start and the end must be zero-padded alike, e.g. 001 and 100",
    },
}
LANGUAGES = {"zh": "中文", "en": "English"}  # Each named in its own language.
DEFAULT_LANGUAGE = "zh"
_language = DEFAULT_LANGUAGE


def set_language(language: str) -> None:
    global _language
    if language not in STRINGS:
        raise ValueError(f"unknown language: {language}")
    _language = language


def current_language() -> str:
    return _language


def tr(key: str, **values) -> str:
    """The text for key in the current language."""
    text = STRINGS[_language][key]
    return text(**values) if callable(text) else text.format(**values)


def settings_path() -> Path:
    """Where the app keeps its settings, in the usual place for each system."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / SETTINGS_FOLDER / "settings.json"


def load_language(path: Path | None) -> str:
    """The saved language, or the default if none is saved or it can't be read."""
    if path is None:
        return DEFAULT_LANGUAGE
    try:
        language = json.loads(path.read_text(encoding="utf-8")).get("language")
    except (OSError, ValueError, AttributeError):
        return DEFAULT_LANGUAGE
    return language if language in STRINGS else DEFAULT_LANGUAGE


def save_language(path: Path | None, language: str) -> None:
    """Remember the language. Failing to save must not stop the app."""
    if path is None:
        return
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    settings["language"] = language
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _load_core():
    # The hyphen in the CLI's file name rules out a plain import statement.
    path = SCRIPT_DIR / "file-renaming-tool.py"
    spec = importlib.util.spec_from_file_location("file_renaming_tool", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


core = _load_core()

# (light, dark) pairs, the same palette as the 视频下载 app.
BACKGROUND = ("#F4F5F8", "#131418")
CARD = ("#FFFFFF", "#1D1F24")
FIELD = ("#F4F5F8", "#131418")
BORDER = ("#DFE1E7", "#32353D")
HOVER = ("#E8EAF0", "#2A2D34")
TEXT = ("#1B1D22", "#ECEDF1")
MUTED = ("#646975", "#A0A4AF")
SELECTED = ("#D6E2FC", "#2E3D5E")
SELECTED_HOVER = ("#C7D7FA", "#384A70")
ACCENT = ("#2563EB", "#2F6FED")
ACCENT_HOVER = ("#1D4FC4", "#4A84F2")
DANGER = ("#C93434", "#E5534B")
SUCCESS = ("#15803D", "#3FB968")
WARNING = ("#B45309", "#E3A23B")

if sys.platform == "win32":
    UI_FONT = "Microsoft YaHei UI"
elif sys.platform == "darwin":
    UI_FONT = "PingFang SC"
else:
    UI_FONT = "Noto Sans CJK SC"

# Core codes to STRINGS keys.
PROBLEM_LABELS = {
    core.PROBLEM_INVALID: "problem.invalid",
    core.PROBLEM_EXISTS: "problem.exists",
    core.PROBLEM_UNREADABLE: "problem.unreadable",
}
SEQUENCE_LABELS = {
    core.SEQUENCE_NO_NUMBER: "sequence.no_number",
    core.SEQUENCE_MISMATCH: "sequence.mismatch",
    core.SEQUENCE_ORDER: "sequence.order",
    core.SEQUENCE_PADDING: "sequence.padding",
}
# apply_rename reports a problem found at rename time by its English message.
PROBLEM_BY_MESSAGE = {message: code for code, message in core.PROBLEM_MESSAGES.items()}


def problem_label(reason: str) -> str:
    """Translate a problem code or core message; show any other reason as it is."""
    code = PROBLEM_BY_MESSAGE.get(reason, reason)
    return tr(PROBLEM_LABELS[code]) if code in PROBLEM_LABELS else reason


class FormError(ValueError):
    """The inputs can't be used. The argument is the message to show, and key
    its STRINGS key, so the message can be shown again in another language."""

    def __init__(self, key: str) -> None:
        super().__init__(tr(key))
        self.key = key


def build_remover(
    directory: str, mode: str, text: str, start: str, end: str, anywhere: bool = False
):
    """Return the function that edits names, or raise FormError. Text is not
    stripped: a leading space, as in " (copy)", is usually part of what to remove."""
    if not directory.strip():
        raise FormError("error.no_folder")
    if not os.path.isdir(directory):
        raise FormError("error.folder_missing")
    if mode == MODE_NUMERALS:
        return core.chinese_numeral_converter(anywhere)
    values = (start, end) if mode == MODE_SEQUENCE else (text,)
    if not all(values):
        raise FormError("error.no_ends" if mode == MODE_SEQUENCE else "error.no_text")
    if any("/" in value or os.sep in value for value in values):
        raise FormError("error.separator")
    if mode != MODE_SEQUENCE:
        return core.text_remover(text)
    try:
        return core.sequence_remover(start, end)
    except core.SequenceError as error:
        raise FormError(SEQUENCE_LABELS[error.args[0]]) from error


def relative_label(path: str, directory: str) -> str:
    """Show a path relative to the chosen folder, which the window already names."""
    try:
        return os.path.relpath(path, directory)
    except ValueError:  # Different drives on Windows.
        return path


class App:
    def __init__(self, root: ctk.CTk, settings_file: Path | None = None) -> None:
        """settings_file keeps the chosen language; None keeps nothing."""
        self.root = root
        self.settings_file = settings_file
        set_language(load_language(settings_file))
        self.events: queue.Queue = queue.Queue()
        self.plan: list = []  # Only ever holds a plan matching the inputs shown.
        self.plan_directory = ""
        self.busy = False
        # What the status line and results show, kept as keys and values rather
        # than text so that switching language can show them again.
        self.status = ("ready", {}, MUTED)
        self.result_lines = lambda: []

        root.geometry("760x600")
        root.minsize(620, 480)
        root.configure(fg_color=BACKGROUND)
        self._set_window_icon()

        self.title_font = ctk.CTkFont(family=UI_FONT, size=22, weight="bold")
        self.body_font = ctk.CTkFont(family=UI_FONT, size=13)
        self.small_font = ctk.CTkFont(family=UI_FONT, size=12)
        self.strong_font = ctk.CTkFont(family=UI_FONT, size=13, weight="bold")
        self.action_font = ctk.CTkFont(family=UI_FONT, size=15, weight="bold")

        self.directory = tk.StringVar()
        self.mode = tk.StringVar(value=MODE_TEXT)
        self.text = tk.StringVar()
        self.start = tk.StringVar()
        self.end = tk.StringVar()
        self.anywhere = tk.BooleanVar(value=False)
        self.recursive = tk.BooleanVar(value=False)
        self._build_layout()
        self._apply_language()

        self.mode.trace_add("write", lambda *_: self._show_mode())
        for variable in (
            self.directory,
            self.mode,
            self.text,
            self.start,
            self.end,
            self.anywhere,
            self.recursive,
        ):
            variable.trace_add("write", lambda *_: self._discard_preview())
        self.root.after(POLL_INTERVAL_MS, self._drain_events)

    def _set_window_icon(self) -> None:
        if sys.platform == "darwin" and getattr(sys, "frozen", False):
            return  # The .app has a sharper icon of its own, which this would replace.
        # A missing icon must not stop the app from opening.
        try:
            if os.name == "nt":
                # Calling this also stops CustomTkinter applying its own icon.
                self.root.iconbitmap(str(ICON_ICO))
            else:
                # Tk drops the image unless a reference to it is kept.
                self.icon_image = tk.PhotoImage(file=str(ICON_PNG))
                self.root.iconphoto(True, self.icon_image)
        except tk.TclError:
            pass

    def _build_layout(self) -> None:
        root = self.root
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)
        self.title_label = ctk.CTkLabel(
            header, text="", font=self.title_font, text_color=TEXT
        )
        self.title_label.grid(row=0, column=0, sticky="w")
        self.language_button = ctk.CTkSegmentedButton(
            header,
            values=list(LANGUAGES.values()),
            command=self._choose_language,
            font=self.small_font,
            selected_color=SELECTED,
            selected_hover_color=SELECTED_HOVER,
            unselected_color=FIELD,
            unselected_hover_color=HOVER,
            fg_color=FIELD,
            text_color=TEXT,
        )
        self.language_button.grid(row=0, column=1, sticky="e")

        form = ctk.CTkFrame(
            root, fg_color=CARD, border_color=BORDER, border_width=1, corner_radius=10
        )
        form.grid(row=1, column=0, sticky="ew", padx=20)
        form.grid_columnconfigure(1, weight=1)
        self.form = form

        self.folder_label = self._form_label(form, 0)
        self.directory_entry = self._entry(form, self.directory)
        self.directory_entry.grid(row=0, column=1, sticky="ew", pady=(14, 6))
        self.browse_button = ctk.CTkButton(
            form,
            text="",
            width=72,
            height=34,
            font=self.body_font,
            fg_color="transparent",
            hover_color=HOVER,
            text_color=TEXT,
            border_color=BORDER,
            border_width=1,
            command=self.browse,
        )
        self.browse_button.grid(row=0, column=2, padx=14, pady=(14, 6))

        self.mode_label = self._form_label(form, 1)
        # The button shows each mode's name; self.mode holds the MODE_* code.
        self.mode_button = ctk.CTkSegmentedButton(
            form,
            values=[""],
            command=self._choose_mode,
            font=self.body_font,
            # One text colour serves both states, so the fill must stay light.
            selected_color=SELECTED,
            selected_hover_color=SELECTED_HOVER,
            unselected_color=FIELD,
            unselected_hover_color=HOVER,
            fg_color=FIELD,
            text_color=TEXT,
        )
        self.mode_button.grid(row=1, column=1, sticky="w", pady=6)

        self.pattern_label = self._form_label(form, 2)
        self.text_entry = self._entry(form, self.text)
        self.text_entry.grid(
            row=2, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=6
        )
        self.sequence_fields = ctk.CTkFrame(form, fg_color="transparent")
        self.sequence_fields.grid(
            row=2, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=6
        )
        self.sequence_fields.grid_columnconfigure((0, 2), weight=1, uniform="ends")
        self.start_entry = self._entry(self.sequence_fields, self.start)
        self.start_entry.grid(row=0, column=0, sticky="ew")
        self.to_label = ctk.CTkLabel(
            self.sequence_fields, text="", font=self.body_font, text_color=TEXT
        )
        self.to_label.grid(row=0, column=1, padx=10)
        self.end_entry = self._entry(self.sequence_fields, self.end)
        self.end_entry.grid(row=0, column=2, sticky="ew")
        for entry in (self.text_entry, self.start_entry, self.end_entry):
            entry.bind("<Return>", lambda _event: self.preview())
        self.anywhere_check = self._checkbox(form, self.anywhere)
        self.anywhere_check.grid(row=2, column=1, columnspan=2, sticky="w", pady=6)

        self.hint_label = ctk.CTkLabel(
            form, text="", font=self.small_font, text_color=MUTED, anchor="w", height=18
        )
        self.hint_label.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(0, 14))

        self.recursive_check = self._checkbox(form, self.recursive)
        self.recursive_check.grid(row=4, column=1, sticky="w", pady=(6, 14))

        results = ctk.CTkFrame(
            root, fg_color=CARD, border_color=BORDER, border_width=1, corner_radius=10
        )
        results.grid(row=2, column=0, sticky="nsew", padx=20, pady=12)
        results.grid_columnconfigure(0, weight=1)
        results.grid_rowconfigure(1, weight=1)

        self.status_label = ctk.CTkLabel(
            results, text="", font=self.strong_font, text_color=MUTED, anchor="w"
        )
        self.status_label.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))

        self.results_box = ctk.CTkTextbox(
            results,
            font=self.body_font,
            fg_color=FIELD,
            text_color=TEXT,
            border_color=BORDER,
            border_width=1,
            wrap="none",
            state="disabled",
        )
        self.results_box.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        # Tags need one colour per appearance mode, unlike CTk's own widgets.
        dark = ctk.get_appearance_mode() == "Dark"
        for tag, colour in (("bad", DANGER), ("warn", WARNING), ("good", SUCCESS)):
            self.results_box.tag_config(tag, foreground=colour[int(dark)])

        actions = ctk.CTkFrame(root, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="e", padx=20, pady=(0, 16))
        self.preview_button = ctk.CTkButton(
            actions,
            text="",
            width=110,
            height=40,
            font=self.action_font,
            fg_color="transparent",
            hover_color=HOVER,
            text_color=TEXT,
            border_color=BORDER,
            border_width=1,
            command=self.preview,
        )
        self.preview_button.pack(side="left", padx=(0, 10))
        self.rename_button = ctk.CTkButton(
            actions,
            text="",
            width=170,
            height=40,
            font=self.action_font,
            fg_color=HOVER,
            hover_color=ACCENT_HOVER,
            text_color="#FFFFFF",
            text_color_disabled=MUTED,
            state="disabled",
            command=self.rename,
        )
        self.rename_button.pack(side="left")

    def _form_label(self, parent, row: int) -> ctk.CTkLabel:
        label = ctk.CTkLabel(parent, text="", font=self.body_font, text_color=TEXT)
        label.grid(
            row=row, column=0, sticky="w", padx=14, pady=(14 if row == 0 else 6, 6)
        )
        return label

    def _checkbox(self, parent, variable: tk.BooleanVar) -> ctk.CTkCheckBox:
        return ctk.CTkCheckBox(
            parent,
            text="",
            variable=variable,
            font=self.body_font,
            text_color=TEXT,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            border_color=MUTED,
            checkbox_width=20,
            checkbox_height=20,
        )

    def _entry(self, parent, variable: tk.StringVar) -> ctk.CTkEntry:
        return ctk.CTkEntry(
            parent,
            textvariable=variable,
            font=self.body_font,
            height=34,
            fg_color=FIELD,
            border_color=BORDER,
            border_width=1,
            text_color=TEXT,
        )

    # Language

    def _choose_language(self, name: str) -> None:
        language = next(code for code, label in LANGUAGES.items() if label == name)
        if language == current_language():
            return
        set_language(language)
        save_language(self.settings_file, language)
        self._apply_language()

    def _apply_language(self) -> None:
        """Show every piece of text in the current language. Inputs, the mode
        and any preview are kept: only their wording changes."""
        title = tr("title")
        self.root.title(title)
        self.title_label.configure(text=title)
        self.language_button.set(LANGUAGES[current_language()])
        self.folder_label.configure(text=tr("folder"))
        self.browse_button.configure(text=tr("browse"))
        self.mode_label.configure(text=tr("mode"))
        self.mode_button.configure(values=[tr(f"mode.{mode}") for mode in MODES])
        self.to_label.configure(text=tr("to"))
        self.anywhere_check.configure(text=tr("anywhere"))
        self.recursive_check.configure(text=tr("recursive"))
        self.preview_button.configure(text=tr("preview"))
        # Wide enough for every label column 0 can show, so that switching mode
        # doesn't move the fields beside it.
        labels = ["folder", "mode"] + [f"pattern.{mode}" for mode in MODES]
        widest = max(self.body_font.measure(tr(key)) for key in labels)
        self.form.grid_columnconfigure(0, minsize=widest + 28)  # Both paddings.
        self._show_mode()
        self._set_rename_button(sum(1 for item in self.plan if item.problem is None))
        self._show_status()
        self._set_results(self.result_lines())

    def _choose_mode(self, name: str) -> None:
        self.mode.set(next(mode for mode in MODES if tr(f"mode.{mode}") == name))

    def _show_mode(self) -> None:
        mode = self.mode.get()
        self.mode_button.set(tr(f"mode.{mode}"))
        self.pattern_label.configure(text=tr(f"pattern.{mode}"))
        self.hint_label.configure(text=tr(f"hint.{mode}"))
        shown = {
            MODE_TEXT: self.text_entry,
            MODE_SEQUENCE: self.sequence_fields,
            MODE_NUMERALS: self.anywhere_check,
        }
        for widget_mode, widget in shown.items():
            if widget_mode == mode:
                widget.grid()
            else:
                widget.grid_remove()

    # Actions

    def browse(self) -> None:
        chosen = filedialog.askdirectory(
            parent=self.root, initialdir=self.directory.get() or None
        )
        if chosen:
            self.directory.set(os.path.normpath(chosen))

    def preview(self) -> None:
        if self.busy:
            return
        directory = self.directory.get()
        try:
            remove = build_remover(
                directory,
                self.mode.get(),
                self.text.get(),
                self.start.get(),
                self.end.get(),
                self.anywhere.get(),
            )
        except FormError as error:
            self._discard_preview()
            self._set_results([])
            self._set_status(error.key, WARNING)
            return
        directory = os.path.abspath(directory)
        recursive = self.recursive.get()

        def work() -> None:
            try:
                plan = core.plan_renames(directory, remove, recursive)
            except OSError as error:
                self.events.put(("scan_failed", str(error)))
            else:
                self.events.put(("planned", directory, plan))

        self._start(work, "scanning")

    def rename(self) -> None:
        ready = [item for item in self.plan if item.problem is None]
        if self.busy or not ready:
            return
        problems = [item for item in self.plan if item.problem is not None]
        directory = self.plan_directory

        def work() -> None:
            failures = [(item.source, item.problem) for item in problems]
            done = []
            for item in ready:
                failure = core.apply_rename(item)
                if failure is None:
                    done.append(item)
                else:
                    failures.append((item.source, failure))
            self.events.put(("renamed", directory, done, failures))

        self._start(work, "renaming")

    def _start(self, work, status: str) -> None:
        self._set_busy(True)
        self._set_status(status, MUTED)
        threading.Thread(target=work, daemon=True).start()

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        for widget in (
            self.directory_entry,
            self.browse_button,
            self.mode_button,
            self.text_entry,
            self.start_entry,
            self.end_entry,
            self.anywhere_check,
            self.recursive_check,
            self.preview_button,
        ):
            widget.configure(state=state)
        if busy:
            self._set_rename_button(0)

    def _drain_events(self) -> None:
        try:
            while True:
                kind, *payload = self.events.get_nowait()
                self._set_busy(False)
                if kind == "planned":
                    self._show_plan(*payload)
                elif kind == "renamed":
                    self._show_outcome(*payload)
                else:
                    self._discard_preview()
                    self._set_status("scan_failed", DANGER, error=payload[0])
        except queue.Empty:
            pass
        self.root.after(POLL_INTERVAL_MS, self._drain_events)

    # Display

    def _discard_preview(self) -> None:
        """Whatever was previewed no longer matches the inputs, so forget it."""
        if self.plan:
            self._set_results([])
            self._set_status("inputs_changed", MUTED)
        self.plan = []
        self._set_rename_button(0)

    def _set_rename_button(self, count: int) -> None:
        if count:
            self.rename_button.configure(
                state="normal", text=tr("rename_count", count=count), fg_color=ACCENT
            )
        else:
            self.rename_button.configure(
                state="disabled", text=tr("rename"), fg_color=HOVER
            )

    def _show_plan(self, directory: str, plan: list) -> None:
        self.plan = plan
        self.plan_directory = directory
        ready = sum(1 for item in plan if item.problem is None)
        problems = len(plan) - ready
        if not plan:
            self._set_status("no_changes", MUTED)
        elif problems:
            self._set_status("can_rename_skip", WARNING, count=ready, skipped=problems)
        else:
            self._set_status("can_rename", TEXT, count=ready)

        def lines() -> list:
            shown = []
            for item in plan:
                source = relative_label(item.source, directory)
                if item.problem is None:
                    target = os.path.basename(item.target)
                    shown.append((f"{source}  →  {target}\n", None))
                else:
                    line = tr(
                        "line.skipped", source=source, reason=problem_label(item.problem)
                    )
                    shown.append((line + "\n", "warn"))
            return shown

        self._set_results(lines)
        self._set_rename_button(ready)

    def _show_outcome(self, directory: str, done: list, failures: list) -> None:
        self.plan = []
        self._set_rename_button(0)
        if failures:
            self._set_status(
                "renamed_failed", WARNING, count=len(done), failed=len(failures)
            )
        else:
            self._set_status("renamed", SUCCESS, count=len(done))

        def lines() -> list:
            shown = []
            for source, reason in failures:
                line = tr(
                    "line.failed",
                    source=relative_label(source, directory),
                    reason=problem_label(reason),
                )
                shown.append((line + "\n", "bad"))
            for item in done:
                source = relative_label(item.source, directory)
                target = os.path.basename(item.target)
                shown.append((f"{source}  →  {target}\n", "good"))
            return shown

        self._set_results(lines)

    def _set_status(self, key: str, colour, **values) -> None:
        self.status = (key, values, colour)
        self._show_status()

    def _show_status(self) -> None:
        key, values, colour = self.status
        self.status_label.configure(text=tr(key, **values), text_color=colour)

    def _set_results(self, lines) -> None:
        """Show lines, a list of (text, tag), or a function that makes them in
        the current language."""
        self.result_lines = lines if callable(lines) else (lambda: lines)
        box = self.results_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        for text, tag in self.result_lines():
            box.insert("end", text, tag)
        box.configure(state="disabled")

    def present_window(self) -> None:
        """Show the window in front of whatever opened it.

        The launcher chain (shortcut, cmd, uvw, uv, python) can lose the right
        to take the foreground, leaving only a flashing taskbar button.
        """
        root = self.root
        try:
            if root.state() == "iconic":
                root.deiconify()
            root.lift()
            root.attributes("-topmost", True)
            root.after(
                RAISE_ABOVE_OTHERS_MS, lambda: root.attributes("-topmost", False)
            )
            root.focus_force()
            take_windows_foreground(root.winfo_id())
        except tk.TclError:
            pass  # Closed already; nothing to show.


def take_windows_foreground(window_id: int) -> None:
    """Take the foreground, which lift and focus_force can't do alone on Windows."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")  # Private: argtypes here affect nobody else.
    kernel32 = ctypes.WinDLL("kernel32")
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPVOID]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    # Tk's window id is a child of the native top-level window.
    window = user32.GetParent(window_id)
    foreground = user32.GetForegroundWindow()
    if not window or window == foreground:
        return
    current_thread = kernel32.GetCurrentThreadId()
    foreground_thread = (
        user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
    )
    attached = bool(foreground_thread) and bool(
        user32.AttachThreadInput(current_thread, foreground_thread, True)
    )
    try:
        user32.SetForegroundWindow(window)
    finally:
        if attached:
            user32.AttachThreadInput(current_thread, foreground_thread, False)


def main() -> int:
    if os.name == "nt":
        import ctypes

        # Group under this app so the taskbar shows its icon, not Python's.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)
    ctk.set_appearance_mode("system")
    root = ctk.CTk()
    app = App(root, settings_path())
    root.after(PRESENT_WINDOW_DELAY_MS, app.present_window)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
