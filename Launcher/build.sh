#!/bin/sh
# Builds Launcher/Bin/VisionStart on macOS or Linux. On Windows use Build.ps1, which also holds the version and checksum of Velopack.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
version=$(sed -n "s/^\$velopack = '\(.*\)'.*/\1/p" "$here/Build.ps1" | tr -d '\r')
sum=$(sed -n "s/^\$sum = '\(.*\)'.*/\1/p" "$here/Build.ps1" | tr -d '\r')
root="$here/Velopack/$version"
if [ ! -f "$root/include/Velopack.hpp" ]; then
    mkdir -p "$root"
    zip="$here/Velopack/velopack_libc_$version.zip"
    curl -fL -sS --proto '=https' -o "$zip" "https://github.com/velopack/velopack/releases/download/$version/velopack_libc_$version.zip"
    if command -v sha256sum >/dev/null; then got=$(sha256sum "$zip" | cut -d' ' -f1); else got=$(shasum -a 256 "$zip" | cut -d' ' -f1); fi
    [ "$got" = "$sum" ] || { rm "$zip"; echo 'The Velopack download is not the expected file' >&2; exit 1; }
    unzip -q "$zip" -d "$root"
fi
cmake -S "$here" -B "$here/Build" -DCMAKE_BUILD_TYPE=Release "-DVELOPACK_ROOT=$root"
cmake --build "$here/Build" --parallel 4
mkdir -p "$here/Bin"
cp "$here/Build/VisionStart" "$here/Bin/"
echo "Built $here/Bin/VisionStart"
