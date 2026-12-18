# -*- coding: utf-8 -*-
"""Run ``uv run --no-project --with "customtkinter>=6,<7" python -m unittest`` here.

The GUI tests build a real window, kept withdrawn, and are skipped if Tk has no
display to use.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import time
import tkinter
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load(module_name: str, file_name: str):
    spec = importlib.util.spec_from_file_location(module_name, HERE / file_name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


gui = load("file_renaming_tool_gui", "file-renaming-tool-gui.py")
core = gui.core


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.dir = Path(holder.name).resolve()

    def touch(self, *names: str) -> None:
        for name in names:
            path = self.dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf-8")

    def names(self, subdir: str = ".") -> list[str]:
        return sorted(os.listdir(self.dir / subdir))


class IsValidNameTest(unittest.TestCase):
    def test_always_invalid(self) -> None:
        for name in ("", ".", ".."):
            for windows in (False, True):
                self.assertFalse(core.is_valid_name(name, windows=windows), name)

    def test_windows_rejects_names_it_would_alter_or_refuse(self) -> None:
        for name in ("e.", "e ", "CON", "con.txt", "NUL.tar.gz", "COM1", "lpt9.log", "aux .txt"):
            self.assertFalse(core.is_valid_name(name, windows=True), name)
            self.assertTrue(core.is_valid_name(name, windows=False), name)

    def test_ordinary_names_pass_on_windows(self) -> None:
        for name in ("a.txt", "console.txt", "COM0.txt", "COM10", "报告.docx", ".hidden"):
            self.assertTrue(core.is_valid_name(name, windows=True), name)


class SequenceRemoverTest(unittest.TestCase):
    def test_example_from_the_feature_request(self) -> None:
        remove = core.sequence_remover("-idx1", "-idx100")
        for name, expected in (
            ("p01fname-idx1.mp3", "p01fname.mp3"),
            ("p02fname-idx2.mp3", "p02fname.mp3"),
            ("p100fname-idx100.mp3", "p100fname.mp3"),
        ):
            self.assertEqual(remove(name), expected)

    def test_numbers_outside_the_range_stay(self) -> None:
        remove = core.sequence_remover("-idx5", "-idx10")
        for name in ("a-idx4.mp3", "a-idx11.mp3", "a-idx100.mp3", "a-idx.mp3", "a.mp3"):
            self.assertEqual(remove(name), name)
        self.assertEqual(remove("a-idx5.mp3"), "a.mp3")
        self.assertEqual(remove("a-idx10.mp3"), "a.mp3")

    def test_whole_numbers_only(self) -> None:
        remove = core.sequence_remover("-idx1", "-idx100")
        self.assertEqual(remove("a-idx1000.mp3"), "a-idx1000.mp3")

    def test_unpadded_range_ignores_padded_numbers(self) -> None:
        remove = core.sequence_remover("-idx1", "-idx100")
        self.assertEqual(remove("a-idx007.mp3"), "a-idx007.mp3")

    def test_padded_range_needs_matching_padding(self) -> None:
        remove = core.sequence_remover("-idx001", "-idx100")
        self.assertEqual(remove("a-idx007.mp3"), "a.mp3")
        self.assertEqual(remove("a-idx100.mp3"), "a.mp3")
        self.assertEqual(remove("a-idx7.mp3"), "a-idx7.mp3")

    def test_padding_grows_past_the_width(self) -> None:
        remove = core.sequence_remover("-idx01", "-idx100")
        self.assertEqual(remove("a-idx07.mp3"), "a.mp3")
        self.assertEqual(remove("a-idx100.mp3"), "a.mp3")

    def test_text_after_the_number_and_a_fixed_number(self) -> None:
        remove = core.sequence_remover("v2-part1-end", "v2-part9-end")
        self.assertEqual(remove("a v2-part3-end.txt"), "a .txt")
        self.assertEqual(remove("a v3-part3-end.txt"), "a v3-part3-end.txt")

    def test_regex_characters_are_literal(self) -> None:
        remove = core.sequence_remover("(1)", "(9)")
        self.assertEqual(remove("a(2).txt"), "a.txt")
        self.assertEqual(remove("a2.txt"), "a2.txt")

    def test_empty_prefix_does_not_split_a_number(self) -> None:
        remove = core.sequence_remover("1", "9")
        self.assertEqual(remove("a 25 b5.txt"), "a 25 b.txt")

    def test_every_occurrence_is_removed(self) -> None:
        remove = core.sequence_remover("-idx1", "-idx9")
        self.assertEqual(remove("a-idx1-idx2-idx10.mp3"), "a-idx10.mp3")

    def test_unusable_patterns(self) -> None:
        for start, end, code in (
            ("-idx", "-idx100", core.SEQUENCE_NO_NUMBER),
            ("-a", "-b", core.SEQUENCE_NO_NUMBER),
            ("-idx1", "-num100", core.SEQUENCE_MISMATCH),
            ("v1-idx1", "v2-idx100", core.SEQUENCE_MISMATCH),
            ("-idx1", "-idx1", core.SEQUENCE_MISMATCH),
            ("-idx1", "-idx2-x3", core.SEQUENCE_MISMATCH),
            ("-idx100", "-idx1", core.SEQUENCE_ORDER),
            ("-idx01", "-idx1", core.SEQUENCE_ORDER),
            ("-idx1", "-idx010", core.SEQUENCE_PADDING),
        ):
            with self.assertRaises(core.SequenceError, msg=(start, end)) as caught:
                core.sequence_remover(start, end)
            self.assertEqual(caught.exception.args[0], code, (start, end))


class ChineseNumeralTest(unittest.TestCase):
    def test_numerals_with_units_are_read_by_value(self) -> None:
        for text, expected in (
            ("十", "10"),
            ("十二", "12"),
            ("二十", "20"),
            ("一百零五", "105"),
            ("一千零十", "1010"),
            ("两百", "200"),
            ("贰拾叁", "23"),
            ("十万", "100000"),
            ("一万五千", "15000"),
            ("一万零五", "10005"),
            ("一亿二千万", "120000000"),
        ):
            self.assertEqual(core.parse_chinese_numeral(text), expected, text)

    def test_digits_alone_are_read_digit_by_digit(self) -> None:
        for text, expected in (("一", "1"), ("二〇二四", "2024"), ("零七", "07"), ("两", "2")):
            self.assertEqual(core.parse_chinese_numeral(text), expected, text)

    def test_unclear_numerals_are_refused(self) -> None:
        for text in ("三百五", "三万五", "百", "万", "一一十", "十百", "万万", "两两", "一万零"):
            self.assertIsNone(core.parse_chinese_numeral(text), text)

    def test_default_converts_after_di_and_standing_apart(self) -> None:
        convert = core.chinese_numeral_converter()
        for name, expected in (
            ("第十二集.mp4", "第12集.mp4"),
            ("三国演义 第一百二十回.txt", "三国演义 第120回.txt"),
            ("歌 - 十二.mp3", "歌 - 12.mp3"),
            ("二〇二四 总结.docx", "2024 总结.docx"),
            ("Track 三.mp3", "Track 3.mp3"),
            ("十一月.txt", "十一月.txt"),
            ("一些.txt", "一些.txt"),
            ("第三百五章.txt", "第三百五章.txt"),
        ):
            self.assertEqual(convert(name), expected, name)

    def test_anywhere_converts_inside_words(self) -> None:
        convert = core.chinese_numeral_converter(anywhere=True)
        self.assertEqual(convert("三国 十一月 第二回.txt"), "3国 11月 第2回.txt")
        self.assertEqual(convert("第三百五章.txt"), "第三百五章.txt")


class PlanRenamesTest(TempDirTest):
    def plan(self, text: str, recursive: bool = False) -> list:
        return core.plan_renames(str(self.dir), core.text_remover(text), recursive)

    def test_removes_every_occurrence_and_changes_nothing_on_disk(self) -> None:
        self.touch("a_x_x.txt", "keep.txt")
        plan = self.plan("_x")
        self.assertEqual(
            plan, [core.Rename(str(self.dir / "a_x_x.txt"), str(self.dir / "a.txt"))]
        )
        self.assertEqual(self.names(), ["a_x_x.txt", "keep.txt"])

    def test_match_is_case_sensitive(self) -> None:
        self.touch("a_X.txt")
        self.assertEqual(self.plan("_x"), [])

    def test_existing_target_is_a_problem(self) -> None:
        self.touch("c_x.txt", "c.txt")
        self.assertEqual(self.plan("_x")[0].problem, core.PROBLEM_EXISTS)

    def test_two_sources_claiming_one_target_conflict(self) -> None:
        self.touch("pXXq", "pXq")
        problems = [item.problem for item in self.plan("X")]
        self.assertCountEqual(problems, [None, core.PROBLEM_EXISTS])

    def test_name_reduced_to_nothing_is_invalid(self) -> None:
        self.touch("_x")
        self.assertEqual(self.plan("_x")[0].problem, core.PROBLEM_INVALID)

    def test_recursion_is_opt_in_and_directories_keep_their_names(self) -> None:
        self.touch("top_x.txt", "sub_x/deep_x.txt")
        self.assertEqual(len(self.plan("_x")), 1)
        targets = [item.target for item in self.plan("_x", recursive=True)]
        self.assertEqual(
            targets,
            [str(self.dir / "top.txt"), str(self.dir / "sub_x" / "deep.txt")],
        )

    def test_unreadable_directory_is_reported(self) -> None:
        def walk(top, onerror=None):
            onerror(PermissionError(13, "denied", str(self.dir / "locked")))
            return iter(())

        with mock.patch.object(core.os, "walk", walk):
            plan = self.plan("_x", recursive=True)
        self.assertEqual([item.problem for item in plan], [core.PROBLEM_UNREADABLE])

    def test_non_ascii_names(self) -> None:
        self.touch("报告（副本）.docx")
        rename = self.plan("（副本）")[0]
        self.assertEqual(os.path.basename(rename.target), "报告.docx")


class ApplyRenameTest(TempDirTest):
    def test_renames(self) -> None:
        self.touch("a_x")
        rename = core.Rename(str(self.dir / "a_x"), str(self.dir / "a"))
        self.assertIsNone(core.apply_rename(rename))
        self.assertEqual(self.names(), ["a"])

    def test_target_created_after_planning_is_not_overwritten(self) -> None:
        self.touch("a_x")
        rename = core.plan_renames(str(self.dir), core.text_remover("_x"))[0]
        self.touch("a")
        self.assertIsNotNone(core.apply_rename(rename))
        self.assertEqual((self.dir / "a").read_text(encoding="utf-8"), "a")
        self.assertEqual(self.names(), ["a", "a_x"])

    def test_source_gone_is_reported(self) -> None:
        rename = core.Rename(str(self.dir / "gone_x"), str(self.dir / "gone"))
        self.assertIsNotNone(core.apply_rename(rename))


class CommandLineTest(TempDirTest):
    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        out.reconfigure = err.reconfigure = lambda **_: None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = core.main(list(args))
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_changes_nothing(self) -> None:
        self.touch("a_x.txt")
        code, out, _ = self.run_cli(str(self.dir), "_x", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Would rename 1", out)
        self.assertEqual(self.names(), ["a_x.txt"])

    def test_rename_and_problem_exit_status(self) -> None:
        self.touch("a_x.txt", "c_x.txt", "c.txt")
        code, out, err = self.run_cli(str(self.dir), "_x")
        self.assertEqual(code, 1)
        self.assertIn("Renamed 1", out)
        self.assertIn("c_x.txt", err)
        self.assertEqual(self.names(), ["a.txt", "c.txt", "c_x.txt"])

    def test_bad_arguments(self) -> None:
        here = str(self.dir)
        for args in (
            (here, ""),
            (here, "a/b"),
            (str(self.dir / "no"), "x"),
            (here,),
            (here, "x", "--from", "a1", "--to", "a2"),
            (here, "--from", "a1"),
            (here, "--to", "a2"),
            (here, "--from"),
            (here, "--from", "", "--to", "a2"),
            (here, "--from", "a/1", "--to", "a/2"),
            (here, "--from", "a2", "--to", "a1"),
        ):
            self.assertEqual(self.run_cli(*args)[0], 2, args)

    def test_sequence_with_values_starting_with_a_hyphen(self) -> None:
        self.touch("p01fname-idx1.mp3", "p100fname-idx100.mp3", "p101fname-idx101.mp3")
        code, out, _ = self.run_cli(str(self.dir), "--from", "-idx1", "--to", "-idx100")
        self.assertEqual(code, 0)
        self.assertIn("Renamed 2", out)
        self.assertEqual(
            self.names(), ["p01fname.mp3", "p100fname.mp3", "p101fname-idx101.mp3"]
        )

    def test_chinese_numerals(self) -> None:
        self.touch("第一集.mp4", "十一月.txt")
        code, out, _ = self.run_cli(str(self.dir), "--chinese-numerals")
        self.assertEqual(code, 0)
        self.assertIn("Renamed 1", out)
        self.assertEqual(self.names(), ["十一月.txt", "第1集.mp4"])
        code, _, _ = self.run_cli(str(self.dir), "--chinese-numerals", "--anywhere")
        self.assertEqual(code, 0)
        self.assertEqual(self.names(), ["11月.txt", "第1集.mp4"])

    def test_chinese_numeral_option_conflicts(self) -> None:
        here = str(self.dir)
        for args in (
            (here, "--anywhere"),
            (here, "x", "--chinese-numerals"),
            (here, "--chinese-numerals", "--from", "a1", "--to", "a2"),
            (str(self.dir / "no"), "--chinese-numerals"),
        ):
            self.assertEqual(self.run_cli(*args)[0], 2, args)

    def test_sequence_collapsing_to_one_name_keeps_every_file(self) -> None:
        self.touch("a-idx1.mp3", "a-idx2.mp3")
        code, _, err = self.run_cli(str(self.dir), "--from=-idx1", "--to=-idx2")
        self.assertEqual(code, 1)
        self.assertIn("a-idx2.mp3", err)
        self.assertEqual(self.names(), ["a-idx2.mp3", "a.mp3"])


class BuildRemoverTest(TempDirTest):
    def error(self, directory: str, mode: str, text="", start="", end="") -> str:
        with self.assertRaises(gui.FormError) as caught:
            gui.build_remover(directory, mode, text, start, end)
        return caught.exception.args[0]

    def test_folder_problems(self) -> None:
        self.assertEqual(self.error("", gui.MODE_TEXT, "x"), "请选择文件夹")
        self.assertEqual(self.error(str(self.dir / "no"), gui.MODE_TEXT, "x"), "文件夹不存在")

    def test_text_mode(self) -> None:
        here = str(self.dir)
        self.assertEqual(self.error(here, gui.MODE_TEXT), "请输入要删除的文字")
        self.assertIn("路径分隔符", self.error(here, gui.MODE_TEXT, "a/b"))
        remove = gui.build_remover(here, gui.MODE_TEXT, " (copy)", "", "")
        self.assertEqual(remove("a (copy).txt"), "a.txt")

    def test_sequence_mode(self) -> None:
        here = str(self.dir)
        self.assertEqual(
            self.error(here, gui.MODE_SEQUENCE, start="-idx1"), "请输入起始和结束"
        )
        self.assertEqual(
            self.error(here, gui.MODE_SEQUENCE, start="-idx9", end="-idx1"),
            "起始数字必须小于结束数字",
        )
        remove = gui.build_remover(here, gui.MODE_SEQUENCE, "ignored", "-idx1", "-idx9")
        self.assertEqual(remove("a-idx2.mp3"), "a.mp3")

    def test_numeral_mode_needs_no_text(self) -> None:
        here = str(self.dir)
        convert = gui.build_remover(here, gui.MODE_NUMERALS, "", "", "")
        self.assertEqual(convert("三国 第二回.txt"), "三国 第2回.txt")
        convert = gui.build_remover(here, gui.MODE_NUMERALS, "", "", "", anywhere=True)
        self.assertEqual(convert("三国 第二回.txt"), "3国 第2回.txt")
        self.assertEqual(self.error("", gui.MODE_NUMERALS), "请选择文件夹")

    def test_every_sequence_error_has_a_label(self) -> None:
        self.assertEqual(set(gui.SEQUENCE_LABELS), set(core.SEQUENCE_MESSAGES))

    def test_errors_follow_the_language(self) -> None:
        gui.set_language("en")
        self.addCleanup(gui.set_language, "zh")
        self.assertEqual(self.error("", gui.MODE_TEXT, "x"), "Choose a folder")
        self.assertEqual(
            self.error(str(self.dir), gui.MODE_SEQUENCE, start="-idx9", end="-idx1"),
            "The start number must be smaller than the end number",
        )


class LanguageTest(TempDirTest):
    def test_every_language_has_every_text(self) -> None:
        keys = set(gui.STRINGS[gui.DEFAULT_LANGUAGE])
        for language, strings in gui.STRINGS.items():
            self.assertEqual(set(strings), keys, language)
        self.assertEqual(set(gui.LANGUAGES), set(gui.STRINGS))
        used = (
            set(gui.PROBLEM_LABELS.values())
            | set(gui.SEQUENCE_LABELS.values())
            | {f"{kind}.{mode}" for kind in ("mode", "pattern", "hint") for mode in gui.MODES}
        )
        self.assertLessEqual(used, keys)

    def test_english_plurals(self) -> None:
        gui.set_language("en")
        self.addCleanup(gui.set_language, "zh")
        self.assertEqual(gui.tr("rename_count", count=1), "Rename 1 file")
        self.assertEqual(gui.tr("rename_count", count=3), "Rename 3 files")
        self.assertEqual(
            gui.tr("renamed_failed", count=2, failed=1), "Renamed 2 files, 1 item not renamed"
        )

    def test_saved_language_round_trip(self) -> None:
        path = self.dir / "settings" / "settings.json"
        self.assertEqual(gui.load_language(path), gui.DEFAULT_LANGUAGE)
        gui.save_language(path, "en")
        self.assertEqual(gui.load_language(path), "en")
        self.assertEqual(gui.load_language(None), gui.DEFAULT_LANGUAGE)

    def test_unreadable_or_unknown_settings_fall_back(self) -> None:
        path = self.dir / "settings.json"
        for content in ("not json", "[1]", '{"language": "fr"}'):
            path.write_text(content, encoding="utf-8")
            self.assertEqual(gui.load_language(path), gui.DEFAULT_LANGUAGE, content)
        path.write_text("[1]", encoding="utf-8")
        gui.save_language(path, "en")  # Replaces settings it can't use.
        self.assertEqual(gui.load_language(path), "en")

    def test_rename_time_problem_is_translated(self) -> None:
        message = core.PROBLEM_MESSAGES[core.PROBLEM_EXISTS]
        self.assertEqual(gui.problem_label(message), "新文件名已存在")
        self.assertEqual(gui.problem_label("Permission denied"), "Permission denied")


class AppTest(TempDirTest):
    def setUp(self) -> None:
        super().setUp()
        try:
            self.root = gui.ctk.CTk()
        except tkinter.TclError as error:
            self.skipTest(f"no display: {error}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.addCleanup(gui.set_language, gui.DEFAULT_LANGUAGE)
        self.settings = self.dir / "settings.json"
        self.app = gui.App(self.root, self.settings)

    def fill(self, text: str, recursive: bool = False) -> None:
        self.app.directory.set(str(self.dir))
        self.app.text.set(text)
        self.app.recursive.set(recursive)

    def wait_idle(self) -> None:
        deadline = time.monotonic() + 10
        while self.app.busy:
            self.assertLess(time.monotonic(), deadline, "timed out")
            self.root.update()
            time.sleep(0.01)

    def results(self) -> str:
        return self.app.results_box.get("1.0", "end")

    def rename_enabled(self) -> bool:
        return self.app.rename_button.cget("state") == "normal"

    def status(self) -> str:
        return self.app.status_label.cget("text")

    def test_preview_then_rename(self) -> None:
        self.touch("a_x.txt", "keep.txt")
        self.fill("_x")
        self.assertFalse(self.rename_enabled())

        self.app.preview()
        self.wait_idle()
        self.assertEqual(self.names(), ["a_x.txt", "keep.txt"])
        self.assertIn("a_x.txt  →  a.txt", self.results())
        self.assertTrue(self.rename_enabled())
        self.assertEqual(self.app.rename_button.cget("text"), "重命名 1 个文件")

        self.app.rename()
        self.wait_idle()
        self.assertEqual(self.names(), ["a.txt", "keep.txt"])
        self.assertEqual(self.status(), "已重命名 1 个文件")
        self.assertFalse(self.rename_enabled())

    def test_editing_any_input_discards_the_preview(self) -> None:
        self.touch("a_x.txt", "b_y.txt")
        for edit in (
            lambda: self.app.text.set("_y"),
            lambda: self.app.recursive.set(True),
            lambda: self.app.directory.set(str(self.dir / "sub")),
        ):
            self.fill("_x")
            self.app.preview()
            self.wait_idle()
            self.assertTrue(self.rename_enabled())
            edit()
            self.assertFalse(self.rename_enabled())
            self.assertEqual(self.results().strip(), "")
            self.assertEqual(self.status(), "输入已更改，请重新预览")
            self.app.rename()  # Must do nothing even if called anyway.
            self.wait_idle()
            self.assertEqual(self.names(), ["a_x.txt", "b_y.txt"])

    def test_problems_are_shown_and_not_renamed(self) -> None:
        self.touch("a_x.txt", "c_x.txt", "c.txt")
        self.fill("_x")
        self.app.preview()
        self.wait_idle()
        self.assertIn("跳过 c_x.txt：新文件名已存在", self.results())
        self.assertEqual(self.status(), "可重命名 1 个文件，跳过 1 项")

        self.app.rename()
        self.wait_idle()
        self.assertEqual(self.names(), ["a.txt", "c.txt", "c_x.txt"])
        self.assertEqual(self.status(), "已重命名 1 个文件，1 项未处理")
        self.assertIn("未处理 c_x.txt：新文件名已存在", self.results())

    def test_no_match_leaves_rename_disabled(self) -> None:
        self.touch("keep.txt")
        self.fill("_x")
        self.app.preview()
        self.wait_idle()
        self.assertEqual(self.status(), "没有需要更改的文件名")
        self.assertFalse(self.rename_enabled())

    def test_invalid_input_shows_a_message_without_scanning(self) -> None:
        self.fill("")
        self.app.preview()
        self.assertFalse(self.app.busy)
        self.assertEqual(self.status(), "请输入要删除的文字")

    def test_invalid_input_clears_earlier_results(self) -> None:
        self.touch("a_x.txt")
        self.fill("_x")
        self.app.preview()
        self.wait_idle()
        self.app.rename()
        self.wait_idle()
        self.assertIn("a.txt", self.results())
        self.app.text.set("")
        self.app.preview()
        self.assertEqual(self.results().strip(), "")

    def test_rename_button_only_looks_active_when_it_is(self) -> None:
        self.touch("a_x.txt")
        self.fill("_x")
        self.assertEqual(self.app.rename_button.cget("fg_color"), gui.HOVER)
        self.app.preview()
        self.wait_idle()
        self.assertEqual(self.app.rename_button.cget("fg_color"), gui.ACCENT)
        self.app.text.set("_y")
        self.assertEqual(self.app.rename_button.cget("fg_color"), gui.HOVER)

    def test_fields_stay_put_when_the_mode_changes(self) -> None:
        for language in gui.LANGUAGES.values():
            self.app._choose_language(language)
            widths = set()
            for mode in gui.MODES:
                self.app.mode.set(mode)
                self.root.update_idletasks()
                widths.add(self.app.form.grid_bbox(0, 0)[2])
            self.assertEqual(len(widths), 1, language)

    def test_mode_button_sets_the_mode(self) -> None:
        self.app._choose_mode("删除序号范围")
        self.assertEqual(self.app.mode.get(), gui.MODE_SEQUENCE)
        self.app.mode.set(gui.MODE_NUMERALS)
        self.assertEqual(self.app.mode_button.get(), "转换中文数字")

    def test_switching_language_rewords_everything_and_keeps_the_preview(self) -> None:
        self.touch("a_x.txt", "c_x.txt", "c.txt")
        self.fill("_x")
        self.app.mode.set(gui.MODE_TEXT)
        self.app.preview()
        self.wait_idle()
        self.assertEqual(self.root.title(), "文件名工具")

        self.app._choose_language("English")
        self.assertEqual(self.root.title(), "File Name Tool")
        self.assertEqual(self.app.title_label.cget("text"), "File Name Tool")
        self.assertEqual(self.app.pattern_label.cget("text"), "Text")
        self.assertEqual(self.app.mode_button.get(), "Remove text")
        self.assertEqual(self.app.preview_button.cget("text"), "Preview")
        self.assertEqual(self.status(), "Ready to rename 1 file, skipping 1 item")
        self.assertIn("Skipped c_x.txt: the new name already exists", self.results())
        self.assertTrue(self.rename_enabled())
        self.assertEqual(self.app.rename_button.cget("text"), "Rename 1 file")
        self.assertEqual(self.app.text.get(), "_x")
        self.assertEqual(gui.load_language(self.settings), "en")

        self.app.rename()
        self.wait_idle()
        self.assertEqual(self.status(), "Renamed 1 file, 1 item not renamed")
        self.app._choose_language("中文")
        self.assertEqual(self.status(), "已重命名 1 个文件，1 项未处理")
        self.assertIn("未处理 c_x.txt：新文件名已存在", self.results())
        self.assertEqual(gui.load_language(self.settings), "zh")

    def test_saved_language_is_used_at_start(self) -> None:
        gui.save_language(self.settings, "en")
        root = gui.ctk.CTk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app = gui.App(root, self.settings)
        self.assertEqual(root.title(), "File Name Tool")
        self.assertEqual(app.language_button.get(), "English")
        self.assertEqual(app.status_label.cget("text"), gui.tr("ready"))

    def test_sequence_mode_previews_and_renames(self) -> None:
        self.touch("p01fname-idx1.mp3", "p100fname-idx100.mp3", "p101fname-idx101.mp3")
        self.app.directory.set(str(self.dir))
        self.app.mode.set(gui.MODE_SEQUENCE)
        self.app.start.set("-idx1")
        self.app.end.set("-idx100")
        self.app.preview()
        self.wait_idle()
        self.assertIn("p01fname-idx1.mp3  →  p01fname.mp3", self.results())
        self.assertNotIn("p101", self.results())
        self.assertEqual(self.app.rename_button.cget("text"), "重命名 2 个文件")

        self.app.rename()
        self.wait_idle()
        self.assertEqual(
            self.names(), ["p01fname.mp3", "p100fname.mp3", "p101fname-idx101.mp3"]
        )

    def test_numeral_mode_previews_and_renames(self) -> None:
        self.touch("第十二集.mp4", "十一月.txt")
        self.app.directory.set(str(self.dir))
        self.app.mode.set(gui.MODE_NUMERALS)
        self.assertTrue(self.app.anywhere_check.grid_info())
        self.assertFalse(self.app.text_entry.grid_info())
        self.assertFalse(self.app.sequence_fields.grid_info())
        self.app.preview()
        self.wait_idle()
        self.assertIn("第十二集.mp4  →  第12集.mp4", self.results())
        self.assertNotIn("十一月", self.results())

        self.app.anywhere.set(True)
        self.assertFalse(self.rename_enabled())
        self.app.preview()
        self.wait_idle()
        self.assertEqual(self.app.rename_button.cget("text"), "重命名 2 个文件")
        self.app.rename()
        self.wait_idle()
        self.assertEqual(self.names(), ["11月.txt", "第12集.mp4"])

    def test_sequence_error_is_shown(self) -> None:
        self.app.directory.set(str(self.dir))
        self.app.mode.set(gui.MODE_SEQUENCE)
        self.app.start.set("-idx9")
        self.app.end.set("-idx1")
        self.app.preview()
        self.assertFalse(self.app.busy)
        self.assertEqual(self.status(), "起始数字必须小于结束数字")

    def test_mode_switch_swaps_fields_and_discards_the_preview(self) -> None:
        self.touch("a_x.txt")
        self.fill("_x")
        self.assertTrue(self.app.text_entry.grid_info())
        self.assertFalse(self.app.sequence_fields.grid_info())
        self.app.preview()
        self.wait_idle()
        self.assertTrue(self.rename_enabled())

        self.app.mode.set(gui.MODE_SEQUENCE)
        self.assertFalse(self.rename_enabled())
        self.assertFalse(self.app.text_entry.grid_info())
        self.assertTrue(self.app.sequence_fields.grid_info())
        self.assertFalse(self.app.anywhere_check.grid_info())
        self.assertEqual(self.app.hint_label.cget("text"), gui.tr("hint.sequence"))

    def test_editing_a_sequence_end_discards_the_preview(self) -> None:
        self.touch("a-idx1.txt")
        self.app.directory.set(str(self.dir))
        self.app.mode.set(gui.MODE_SEQUENCE)
        self.app.start.set("-idx1")
        self.app.end.set("-idx9")
        self.app.preview()
        self.wait_idle()
        self.assertTrue(self.rename_enabled())
        self.app.end.set("-idx8")
        self.assertFalse(self.rename_enabled())

    def test_leading_space_in_text_is_kept(self) -> None:
        self.touch("a (copy).txt")
        self.fill(" (copy)")
        self.app.preview()
        self.wait_idle()
        self.assertIn("→  a.txt", self.results())

    def test_recursive_shows_relative_paths(self) -> None:
        self.touch("sub/deep_x.txt")
        self.fill("_x", recursive=True)
        self.app.preview()
        self.wait_idle()
        self.assertIn(f"sub{os.sep}deep_x.txt  →  deep.txt", self.results())

    def test_controls_are_locked_while_busy(self) -> None:
        self.touch("a_x.txt")
        self.fill("_x")
        self.app.preview()
        self.assertTrue(self.app.busy)
        self.assertEqual(self.app.preview_button.cget("state"), "disabled")
        self.assertEqual(self.app.text_entry.cget("state"), "disabled")
        self.wait_idle()
        self.assertEqual(self.app.preview_button.cget("state"), "normal")
        self.assertEqual(self.app.text_entry.cget("state"), "normal")


if __name__ == "__main__":
    unittest.main()
