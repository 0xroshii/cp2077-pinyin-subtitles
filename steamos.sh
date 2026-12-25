#!/usr/bin/env bash
# One-step setup + build for SteamOS (Steam Deck, Legion Go S, ...) and other x86-64 Linux.
# Everything is kept inside this folder: no sudo, no pacman, no changes to the read-only system.
# All arguments are passed on to build_pinyin_subs.py, e.g. ./steamos.sh --use 2
set -euo pipefail
start_dir="$PWD"
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
root="$PWD"

WKIT_VERSION=9.1.1
WKIT_SHA256=e6b7bcd109318e6762294bbf859bae31ab907c344815afe007b61a0abb80c2cc
WKIT_URL="https://github.com/WolvenKit/WolvenKit/releases/download/$WKIT_VERSION/WolvenKit.ConsoleLinux-$WKIT_VERSION.zip"
DOTNET_CHANNEL=10.0
# Noto Sans SC (SIL Open Font License), pinned to a google/fonts commit
FONT_URL="https://raw.githubusercontent.com/google/fonts/a85815a42757630ce188fdad368c2dfc444d4773/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf"

die() { echo "[ERROR] $*" >&2; exit 1; }
fetch() { curl -fL --retry 3 --progress-bar -o "$2" "$1" || die "Download failed: $1"; }

[[ "$(uname -s)-$(uname -m)" == Linux-x86_64 ]] || die "This script is for x86-64 Linux / SteamOS."
[[ $EUID -ne 0 ]] || die "Run this as your normal user, not with sudo."
for tool in curl python3 sha256sum; do
    command -v "$tool" >/dev/null || die "Missing required tool: $tool"
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10+ is required."

tmp="$(mktemp -d "$PWD/.setup.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT

# Each part is built aside and moved into place last, so an interrupted run can simply be repeated.
if [[ ! -f .venv/.ready ]]; then
    echo "[SETUP] Python packages"
    rm -rf .venv
    python3 -m venv .venv || die "Could not create a Python virtual environment."
    .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt "fonttools>=4.50"
    touch .venv/.ready
fi

if [[ ! -x .dotnet/dotnet ]]; then
    echo "[SETUP] .NET $DOTNET_CHANNEL runtime"
    fetch https://dot.net/v1/dotnet-install.sh "$tmp/dotnet-install.sh"
    bash "$tmp/dotnet-install.sh" --runtime dotnet --channel "$DOTNET_CHANNEL" \
        --install-dir "$tmp/dotnet" --no-path
    rm -rf .dotnet
    mv "$tmp/dotnet" .dotnet
fi

[[ ! -f WolvenKit/WolvenKit.CLI.exe ]] ||
    die "$root/WolvenKit is the Windows version of WolvenKit. Delete that folder and run this again."
if [[ ! -f WolvenKit/WolvenKit.CLI.dll ]]; then
    echo "[SETUP] WolvenKit $WKIT_VERSION (Linux console)"
    fetch "$WKIT_URL" "$tmp/wkit.zip"
    echo "$WKIT_SHA256  $tmp/wkit.zip" | sha256sum --check --quiet || die "WolvenKit download is corrupt."
    python3 -m zipfile -e "$tmp/wkit.zip" "$tmp/wkit"
    rm -rf WolvenKit
    mv "$tmp/wkit" WolvenKit
fi

if [[ ! -f fonts/NotoSansSC-Bold.ttf ]]; then
    echo "[SETUP] Noto Sans SC Bold font"
    fetch "$FONT_URL" "$tmp/noto.ttf"
    # The download is a variable font whose default weight is Thin; make a plain Bold one from it.
    .venv/bin/fonttools varLib.instancer --quiet --static -o "$tmp/bold.ttf" "$tmp/noto.ttf" wght=700
    mkdir -p fonts
    mv "$tmp/bold.ttf" fonts/NotoSansSC-Bold.ttf
fi

rm -rf "$tmp"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
cd "$start_dir"  # so relative --game / --font paths work
exec "$root/.venv/bin/python" "$root/build_pinyin_subs.py" "$@"
