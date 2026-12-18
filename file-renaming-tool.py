#!/usr/bin/env python3
"""Remove a string from the names of all files in a directory, or turn the
Chinese numerals in them into Arabic digits.

Examples:
    file-renaming-tool.py ~/Downloads " (copy)" --dry-run
    file-renaming-tool.py ~/Downloads " (copy)"
    file-renaming-tool.py ~/Downloads "_draft" --recursive
    file-renaming-tool.py ~/Music --from -idx1 --to -idx100
    file-renaming-tool.py ~/Videos --chinese-numerals

--from and --to remove a numbered sequence: they must be identical except for
one number, and only numbers inside that range are removed. The example above
turns p01fname-idx1.mp3 into p01fname.mp3 but leaves p01fname-idx101.mp3 alone.
Zero padding must match: -idx001 to -idx100 matches -idx007, not -idx7.

--chinese-numerals turns 第十二集.mp4 into 第12集.mp4. It changes numerals
after 第 and numerals standing apart from other Chinese characters, so 三国 and
十一月 stay; add --anywhere to change those as well. Numerals with units are
read by value (一百零五 is 105), digits alone digit by digit (二〇二四 is 2024),
and unclear ones such as 三百五 are left as they are.

The extension counts as part of the name. Directories are never renamed, and
existing files are never overwritten: a conflicting rename is skipped and
reported, and the exit status is 1.

file-renaming-tool-gui.py is the graphical front end for the same functions.
"""

import argparse
import os
import re
import sys
from typing import NamedTuple, Optional

PROBLEM_INVALID = "invalid"
PROBLEM_EXISTS = "exists"
PROBLEM_UNREADABLE = "unreadable"

PROBLEM_MESSAGES = {
    PROBLEM_INVALID: "new name would be invalid",
    PROBLEM_EXISTS: "new name already exists",
    PROBLEM_UNREADABLE: "could not read this directory",
}

WINDOWS_RESERVED_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + [f"{port}{digit}" for port in ("COM", "LPT") for digit in "123456789"]
)


SEQUENCE_NO_NUMBER = "no_number"
SEQUENCE_MISMATCH = "mismatch"
SEQUENCE_ORDER = "order"
SEQUENCE_PADDING = "padding"

SEQUENCE_MESSAGES = {
    SEQUENCE_NO_NUMBER: "start and end must both contain a number",
    SEQUENCE_MISMATCH: "start and end must be identical except for one number",
    SEQUENCE_ORDER: "the start number must be smaller than the end number",
    SEQUENCE_PADDING: "start and end must use the same zero padding, like 001 and 100",
}


class SequenceError(ValueError):
    """Unusable start and end patterns. The argument is a SEQUENCE_* code."""


class Rename(NamedTuple):
    """One planned rename. A set problem means it must not be carried out."""

    source: str
    target: str
    problem: Optional[str] = None


def is_valid_name(name, windows=os.name == "nt"):
    # "." and ".." are reachable: removing "a" from "a." leaves ".".
    if name in ("", ".", ".."):
        return False
    if windows:
        # Windows silently drops trailing dots and spaces, so the file would
        # get a different name from the one shown, and it refuses device names
        # such as CON.txt whatever the extension.
        if name[-1] in ". ":
            return False
        if name.split(".")[0].rstrip(" ").upper() in WINDOWS_RESERVED_NAMES:
            return False
    return True


def text_remover(text):
    """Return a function that removes every occurrence of text from a name."""
    return lambda name: name.replace(text, "")


def sequence_remover(start, end):
    """Return a function that removes numbered text between start and end.

    Raises SequenceError if the two patterns don't describe a single range.
    """
    # Splitting on a captured group puts the numbers at the odd indexes.
    start_parts = re.split("([0-9]+)", start)
    end_parts = re.split("([0-9]+)", end)
    if len(start_parts) < 2 or len(end_parts) < 2:
        raise SequenceError(SEQUENCE_NO_NUMBER)
    if len(start_parts) != len(end_parts):
        raise SequenceError(SEQUENCE_MISMATCH)
    differing = [
        index
        for index, (ours, theirs) in enumerate(zip(start_parts, end_parts))
        if ours != theirs
    ]
    if len(differing) != 1 or differing[0] % 2 == 0:
        raise SequenceError(SEQUENCE_MISMATCH)

    index = differing[0]
    low, high = int(start_parts[index]), int(end_parts[index])
    width = len(start_parts[index])
    if low >= high:
        raise SequenceError(SEQUENCE_ORDER)
    if str(high).zfill(width) != end_parts[index]:
        raise SequenceError(SEQUENCE_PADDING)

    # The lookarounds match whole numbers only, so -idx100 isn't found in
    # -idx1000, and an empty prefix can't start partway through a number.
    pattern = re.compile(
        re.escape("".join(start_parts[:index]))
        + "(?<![0-9])([0-9]+)(?![0-9])"
        + re.escape("".join(start_parts[index + 1 :]))
    )

    def replace(match):
        digits = match.group(1)
        number = int(digits)
        if low <= number <= high and digits == str(number).zfill(width):
            return ""
        return match.group(0)

    return lambda name: pattern.sub(replace, name)


CHINESE_DIGITS = {
    "零": 0, "〇": 0,
    "一": 1, "壹": 1,
    "二": 2, "贰": 2, "貳": 2, "两": 2, "兩": 2,
    "三": 3, "叁": 3, "參": 3,
    "四": 4, "肆": 4,
    "五": 5, "伍": 5,
    "六": 6, "陆": 6, "陸": 6,
    "七": 7, "柒": 7,
    "八": 8, "捌": 8,
    "九": 9, "玖": 9,
}
CHINESE_SMALL_UNITS = {"十": 10, "拾": 10, "百": 100, "佰": 100, "千": 1000, "仟": 1000}
CHINESE_LARGE_UNITS = (("亿億", 10**8), ("万萬", 10**4))
CHINESE_NUMERAL_RUN = re.compile(
    "[" + "".join(CHINESE_DIGITS) + "".join(CHINESE_SMALL_UNITS)
    + "".join(chars for chars, _ in CHINESE_LARGE_UNITS) + "]+"
)
# CJK ideographs, including the extension A and compatibility blocks.
HAN_CHARACTER = re.compile("[㐀-䶿一-鿿豈-﫿]")


def _parse_chinese_below_10000(text):
    """Read text like 三百零五 or 十二; return None unless it is unambiguous."""
    value = 0
    last_unit = 10000
    pending = None  # A digit still waiting for its unit.
    zero_seen = False
    for char in text:
        if char in CHINESE_DIGITS:
            if pending is not None:
                return None
            digit = CHINESE_DIGITS[char]
            if digit == 0:
                zero_seen = True
            else:
                pending = digit
        elif char in CHINESE_SMALL_UNITS:
            unit = CHINESE_SMALL_UNITS[char]
            if unit >= last_unit:
                return None
            if pending is None:
                if unit != 10:  # 十二 means 12; a bare 百 means nothing.
                    return None
                pending = 1
            value += pending * unit
            pending = None
            last_unit = unit
            zero_seen = False
        else:
            return None
    if pending is not None:
        # 三百五 is spoken for 350 but could be read as 305, so leave it.
        if last_unit > 10 and last_unit != 10000 and not zero_seen:
            return None
        value += pending
    return value


def parse_chinese_numeral(text):
    """Return the Arabic digits for a Chinese numeral, or None if unclear.

    Numerals with units are read by value (一百零五 is 105); numerals made of
    digits alone are read digit by digit (二〇二四 is 2024, 零七 is 07).
    """
    if all(char in CHINESE_DIGITS for char in text):
        if len(text) > 1 and any(char in "两兩" for char in text):
            return None
        return "".join(str(CHINESE_DIGITS[char]) for char in text)
    total = 0
    rest = text
    for chars, unit in CHINESE_LARGE_UNITS:
        positions = [index for index, char in enumerate(rest) if char in chars]
        if len(positions) > 1:
            return None
        if positions:
            head, rest = rest[: positions[0]], rest[positions[0] + 1 :]
            count = _parse_chinese_below_10000(head) if head else None
            if not count:
                return None
            total += count * unit
            # 三万五 is spoken for 35000; a lone digit after 万 is unclear.
            if len(rest) == 1 and CHINESE_DIGITS.get(rest, 0):
                return None
    if rest:
        if rest == "零":
            return None
        value = _parse_chinese_below_10000(rest)
        if value is None:
            return None
        total += value
    return str(total)


def chinese_numeral_converter(anywhere=False):
    """Return a function that turns Chinese numerals in a name into digits.

    By default only numerals after 第, or not touching other Chinese
    characters, change: 第十二集 and 歌 - 十二.mp3 do, 三国 and 十一月 don't.
    With anywhere set, every numeral that reads unambiguously changes.
    """

    def replace(match):
        digits = parse_chinese_numeral(match.group(0))
        if digits is None:
            return match.group(0)
        if not anywhere:
            name, start, end = match.string, match.start(), match.end()
            after_di = start > 0 and name[start - 1] == "第"
            before = start > 0 and HAN_CHARACTER.match(name[start - 1])
            after = end < len(name) and HAN_CHARACTER.match(name[end])
            if not after_di and (before or after):
                return match.group(0)
        return digits

    return lambda name: CHINESE_NUMERAL_RUN.sub(replace, name)


def plan_renames(directory, remove, recursive=False):
    """Return a Rename for every file that remove(name) changes; change nothing."""
    plan = []
    # normcase makes names differing only by case collide on Windows.
    claimed = set()

    def report_unreadable(error):
        path = error.filename or directory
        plan.append(Rename(path, path, PROBLEM_UNREADABLE))

    for root, dirs, files in os.walk(directory, onerror=report_unreadable):
        dirs.sort()
        for name in sorted(files):
            new_name = remove(name)
            if new_name == name:
                continue
            source = os.path.join(root, name)
            target = os.path.join(root, new_name)
            if not is_valid_name(new_name):
                plan.append(Rename(source, target, PROBLEM_INVALID))
            # lexists also catches broken symlinks, which rename would replace.
            elif os.path.lexists(target) or os.path.normcase(target) in claimed:
                plan.append(Rename(source, target, PROBLEM_EXISTS))
            else:
                claimed.add(os.path.normcase(target))
                plan.append(Rename(source, target))
        if not recursive:
            break
    return plan


def apply_rename(rename):
    """Carry out one rename. Return None, or the reason it failed."""
    # The disk may have changed since planning, and POSIX rename overwrites.
    if os.path.lexists(rename.target):
        return PROBLEM_MESSAGES[PROBLEM_EXISTS]
    try:
        os.rename(rename.source, rename.target)
    except OSError as error:
        return str(error)
    return None


def run(directory, remove, recursive=False, dry_run=False):
    """Rename matching files, print the outcome, return (renamed, problems)."""
    renamed = problems = 0
    for rename in plan_renames(directory, remove, recursive):
        failure = PROBLEM_MESSAGES.get(rename.problem)
        if failure is None and not dry_run:
            failure = apply_rename(rename)
        if failure is not None:
            print(f"SKIP  {rename.source}: {failure}", file=sys.stderr)
            problems += 1
            continue
        print(f"{rename.source} -> {os.path.basename(rename.target)}")
        renamed += 1
    return renamed, problems


def attach_option_values(argv):
    """Rewrite "--from -idx1" as "--from=-idx1".

    argparse otherwise takes a value starting with a hyphen for an option.
    """
    result = []
    arguments = iter(argv)
    for argument in arguments:
        if argument in ("--from", "--to"):
            value = next(arguments, None)
            result.append(argument if value is None else f"{argument}={value}")
        else:
            result.append(argument)
    return result


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Remove a string or a numbered sequence from the names of "
        "all files in a directory, or turn their Chinese numerals into digits.",
        epilog='Text starting with a hyphen goes after "--": DIRECTORY -- -old',
        allow_abbrev=False,
    )
    parser.add_argument("directory", help="directory containing the files")
    parser.add_argument(
        "text", nargs="?", help="string to remove (case-sensitive)"
    )
    parser.add_argument(
        "--from", dest="start", metavar="START", help="first item of a sequence, like -idx1"
    )
    parser.add_argument(
        "--to", dest="end", metavar="END", help="last item of a sequence, like -idx100"
    )
    parser.add_argument(
        "--chinese-numerals",
        action="store_true",
        help="turn Chinese numerals after 第 or standing apart into digits",
    )
    parser.add_argument(
        "--anywhere",
        action="store_true",
        help="with --chinese-numerals, also convert numerals inside words",
    )
    parser.add_argument(
        "-r", "--recursive", action="store_true", help="include subdirectories"
    )
    parser.add_argument(
        "-n", "--dry-run", action="store_true", help="show changes without renaming"
    )
    args = parser.parse_args(
        attach_option_values(sys.argv[1:] if argv is None else argv)
    )

    if args.anywhere and not args.chinese_numerals:
        parser.error("--anywhere needs --chinese-numerals")
    uses_sequence = args.start is not None or args.end is not None
    if args.chinese_numerals:
        if uses_sequence or args.text is not None:
            parser.error("--chinese-numerals takes no text, --from or --to")
        args.remove = chinese_numeral_converter(args.anywhere)
    else:
        if uses_sequence and args.text is not None:
            parser.error("give either text or --from and --to, not both")
        if uses_sequence and (args.start is None or args.end is None):
            parser.error("--from and --to must be used together")
        if not uses_sequence and args.text is None:
            parser.error(
                "give the text to remove, --from and --to, or --chinese-numerals"
            )
        values = (args.start, args.end) if uses_sequence else (args.text,)
        if not all(values):
            parser.error("text must not be empty")
        if any("/" in value or os.sep in value for value in values):
            parser.error("text must not contain a path separator")
        if uses_sequence:
            try:
                args.remove = sequence_remover(args.start, args.end)
            except SequenceError as error:
                parser.error(SEQUENCE_MESSAGES[error.args[0]])
        else:
            args.remove = text_remover(args.text)
    if not os.path.isdir(args.directory):
        parser.error(f"not a directory: {args.directory}")
    return args


def main(argv=None):
    # A name the console's code page can't show must not abort a run midway.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    args = parse_args(argv)
    renamed, problems = run(args.directory, args.remove, args.recursive, args.dry_run)
    verb = "Would rename" if args.dry_run else "Renamed"
    print(f"{verb} {renamed} file(s); {problems} problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
