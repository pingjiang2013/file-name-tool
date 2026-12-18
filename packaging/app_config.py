"""Reads packaging/app.toml for build_app.sh and build_exe.ps1.

    python packaging/app_config.py ROOT shell   # bash assignments, for eval
    python packaging/app_config.py ROOT json    # one JSON object, for ConvertFrom-Json

Paths in app.toml are relative to the project folder; the output gives them in
full. The version is the ``VERSION = "x.y.z"`` line of the main script, so it is
written down only once. The PyInstaller arguments that both platforms share come
out ready to pass on, with this platform's separator in --add-data.

app.toml keys (only name, title and main are required):

    name           file names: <name>.exe, <name>.dmg, and the PyInstaller name
    title          the Mac app's name, as Finder shows it (default: name)
    main           the GUI script, with the PEP 723 block listing its dependencies
    bundle_id      the Mac bundle identifier
    platforms      ["mac", "windows"] (default: both)
    python         the Python version to bundle (default: 3.13)
    region         the Mac app's CFBundleDevelopmentRegion (default: zh_CN)
    icon_ico       Windows icon
    icon_png       the Mac icon is made from this when icon_icns is not given
    icon_icns      ready-made Mac icon
    data           files to put beside the main script inside the app
    collect_data   packages whose data files the app needs (PyInstaller --collect-data)
    collect_all    packages to take whole: code, data and libraries (--collect-all)
    hidden_imports modules PyInstaller can't find by itself
    paths          folders outside the main script's to find imports in, such as
                   "../standalone" (build-remote.sh copies them to the PC too)
    smoke_check    a Python file the built app runs during its smoke test, once its
                   window is up, to try what a plain start does not reach (a
                   failed assert or any error fails the build)
    extra_args     any other PyInstaller arguments, on both platforms
    mac_args       ... on the Mac only
    windows_args   ... on Windows only
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tomllib
from pathlib import Path

KNOWN = {
    "name", "title", "main", "bundle_id", "platforms", "python", "region",
    "icon_ico", "icon_png", "icon_icns", "data", "collect_data", "collect_all",
    "hidden_imports", "paths", "smoke_check", "extra_args", "mac_args", "windows_args",
}


def fail(message: str) -> None:
    print(f"app.toml: {message}", file=sys.stderr)
    sys.exit(1)


def load(root: Path) -> dict:
    path = root / "packaging" / "app.toml"
    if not path.is_file():
        fail(f"cannot find {path}")
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    unknown = sorted(set(raw) - KNOWN)
    if unknown:
        fail(f"unknown keys: {', '.join(unknown)}")
    for key in ("name", "main"):
        if not raw.get(key):
            fail(f"'{key}' is required")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", raw["name"]):
        fail("'name' may only hold letters, digits, '.', '_' and '-'")

    def file(key: str) -> str:
        value = raw.get(key, "")
        if not value:
            return ""
        full = root / value
        if not full.is_file():
            fail(f"{key}: cannot find {full}")
        return str(full)

    def files(key: str) -> list[str]:
        out = []
        for value in raw.get(key, []):
            full = root / value
            if not full.is_file():
                fail(f"{key}: cannot find {full}")
            out.append(str(full))
        return out

    main = file("main")
    match = re.search(r'^VERSION = "([^"]+)"$', Path(main).read_text(encoding="utf-8"), re.M)
    if not match:
        fail(f'cannot find a line VERSION = "x.y.z" in {main}')

    platforms = raw.get("platforms", ["mac", "windows"])
    if not set(platforms) <= {"mac", "windows"}:
        fail("platforms may only hold 'mac' and 'windows'")

    args: list[str] = []
    paths = raw.get("paths", [])
    for folder in paths:
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", folder) or not (root / folder).is_dir():
            fail(f"paths: {folder} is not a folder (letters, digits, '.', '_', '-', '/')")
        args += ["--paths", str((root / folder).resolve())]
    for data in files("data"):
        args += ["--add-data", f"{data}{os.pathsep}."]
    for package in raw.get("collect_data", []):
        args += ["--collect-data", package]
    for package in raw.get("collect_all", []):
        args += ["--collect-all", package]
    for module in raw.get("hidden_imports", []):
        args += ["--hidden-import", module]
    args += raw.get("extra_args", [])
    args += raw.get("mac_args" if sys.platform == "darwin" else "windows_args", [])

    return {
        "name": raw["name"],
        "title": raw.get("title", raw["name"]),
        "main": main,
        "version": match.group(1),
        "bundle_id": raw.get("bundle_id", ""),
        "platforms": platforms,
        "python": str(raw.get("python", "3.13")),
        "region": raw.get("region", "zh_CN"),
        "icon_ico": file("icon_ico"),
        "icon_png": file("icon_png"),
        "icon_icns": file("icon_icns"),
        "smoke_check": file("smoke_check"),
        "paths": paths,
        "pyinstaller_args": args,
    }


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[2] not in ("shell", "json"):
        fail("usage: app_config.py ROOT shell|json")
    config = load(Path(sys.argv[1]).resolve())
    if sys.argv[2] == "json":
        print(json.dumps(config, ensure_ascii=False))
        return
    for key, value in config.items():
        if isinstance(value, list):
            print(f"{key}=({' '.join(shlex.quote(v) for v in value)})")
        else:
            print(f"{key}={shlex.quote(value)}")


if __name__ == "__main__":
    main()
