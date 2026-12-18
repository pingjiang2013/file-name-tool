#!/bin/bash
# shellcheck disable=SC2154  # the settings come from app.toml through eval
# Builds dist/<name>.dmg: the app named in packaging/app.toml, with Python and
# every dependency inside, to drag to Applications. Run on a Mac with Apple silicon:
#
#     packaging/build_app.sh             # build, check that the app starts, make the .dmg
#     packaging/build_app.sh --no-smoke  # without starting the app
#
# Needs only uv (https://docs.astral.sh/uv/); it fetches Python and PyInstaller
# itself. The app runs on Apple silicon only. It is signed ad hoc, not notarized,
# so macOS blocks the first opening of a downloaded copy.
#
# This file is the same in every project; the project's own settings are in
# app.toml beside it (app_config.py describes them).
set -euo pipefail

smoke=1
case "${1-}" in
    "") ;;
    --no-smoke) smoke=0 ;;
    *) echo "usage: $0 [--no-smoke]" >&2; exit 2 ;;
esac

[ "$(uname)" = Darwin ] || { echo "A Mac app can only be built on a Mac." >&2; exit 1; }
[ "$(uname -m)" = arm64 ] || { echo "The Mac app is built for Apple silicon only." >&2; exit 1; }
command -v uv >/dev/null || { echo "Cannot find uv. Install it from https://docs.astral.sh/uv/" >&2; exit 1; }

here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
dist=$root/dist
build=$root/build

# The app includes a record of where Python was installed, so keep the home folder,
# and with it the user's name, out of that path.
export UV_PYTHON_INSTALL_DIR=/private/tmp/app-packaging-python

config=$(uv run --quiet --no-project --managed-python --python 3.13 python "$here/app_config.py" "$root" shell)
# Sets name, title, main, version, bundle_id, platforms, python, region, icon_ico,
# icon_png, icon_icns, smoke_check and pyinstaller_args.
eval "$config"
case " ${platforms[*]} " in *" mac "*) ;; *) echo "app.toml: $name has no Mac version (platforms)." >&2; exit 1 ;; esac
[ -n "$bundle_id" ] || { echo "app.toml: bundle_id is needed for the Mac app." >&2; exit 1; }

rm -rf "$build"
mkdir -p "$build" "$dist"

icns=$icon_icns
if [ -z "$icns" ]; then
    # Make the Mac icon from the PNG, in every size the .icns holds.
    [ -n "$icon_png" ] || { echo "app.toml: give icon_icns or icon_png for the Mac icon." >&2; exit 1; }
    iconset=$build/$name.iconset
    mkdir -p "$iconset"
    for size in 16 32 128 256 512; do
        sips -s format png -z $size $size "$icon_png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
        sips -s format png -z $((size * 2)) $((size * 2)) "$icon_png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
    done
    icns=$build/$name.icns
    iconutil -c icns -o "$icns" "$iconset"
fi

# The app's own dependencies come from the list at the top of its main script.
uv run --quiet --no-project --managed-python --python "$python" --with-requirements "$main" --with 'pyinstaller>=6.15,<7' \
    pyinstaller --noconfirm --clean --log-level WARN --windowed --onedir --name "$name" \
    --icon "$icns" --osx-bundle-identifier "$bundle_id" \
    --distpath "$dist" --workpath "$build" --specpath "$build" \
    --runtime-hook "$here/smoke_hook.py" \
    ${pyinstaller_args[@]+"${pyinstaller_args[@]}"} \
    "$main"

stage=$build/dmg
app=$stage/$title.app
rm -rf "$stage"
mkdir -p "$stage"
mv "$dist/$name.app" "$app"
rm -rf "${dist:?}/$name"

# The newest macOS that any part of the app needs is the oldest it can run on.
minimum=$(find "$app" -type f \( -perm +111 -o -name '*.so' -o -name '*.dylib' \) -exec otool -l {} + 2>/dev/null |
    awk '$1 == "minos" { print $2 } $2 == "LC_VERSION_MIN_MACOSX" { old = 1 } old && $1 == "version" { print $2; old = 0 }' |
    sort -V | tail -1)
[ -n "$minimum" ] || { echo "Cannot tell which macOS the app needs" >&2; exit 1; }

plist=$app/Contents/Info.plist
set_key() { plutil -replace "$1" -string "$2" "$plist"; }
set_key CFBundleName "$title"
set_key CFBundleDisplayName "$title"
set_key CFBundleShortVersionString "$version"
set_key CFBundleVersion "$version"
set_key CFBundleDevelopmentRegion "$region"
set_key LSMinimumSystemVersion "$minimum"

# Changing Info.plist broke PyInstaller's signature, and macOS calls an app with a
# broken one damaged.
xattr -cr "$app"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"

if [ $smoke = 1 ]; then
    # Start the app as it is, wait until its window is up, and check that it quit
    # cleanly by itself (smoke_hook.py).
    result=$build/smoke.txt
    rm -f "$result"
    APP_SMOKE_TEST=$result APP_SMOKE_CHECK=$smoke_check "$app/Contents/MacOS/$name" &
    pid=$!
    for _ in $(seq 120); do
        kill -0 $pid 2>/dev/null || break
        sleep 1
    done
    if kill -0 $pid 2>/dev/null; then
        kill $pid
        echo "Smoke test: the app did not finish within 120 s" >&2
        exit 1
    fi
    wait $pid || true
    if [ "$(head -1 "$result" 2>/dev/null)" != ok ]; then
        echo "Smoke test failed:" >&2
        cat "$result" >&2 2>/dev/null || echo "(the app wrote no result)" >&2
        exit 1
    fi
    echo "Smoke test: the app started and quit cleanly."
    codesign --verify --deep --strict "$app"
fi

ln -s /Applications "$stage/Applications"
hdiutil create -quiet -ov -volname "$title" -srcfolder "$stage" -fs HFS+ -format UDZO "$dist/$name.dmg"
hdiutil verify -quiet "$dist/$name.dmg"

echo "Built: $dist/$name.dmg ($(du -h "$dist/$name.dmg" | cut -f1 | tr -d ' ')), version $version, macOS $minimum or later, Apple silicon"
