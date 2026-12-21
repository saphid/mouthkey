#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
Scripts/compile.sh
rt=.build/onnxruntime-osx-arm64-1.32.0
app=.build/MouthKey.app
dir="$app/Contents"
mkdir -p "$dir/MacOS" "$dir/Frameworks" "$dir/Resources" .build/MouthKey.iconset
cp Resources/Info.plist "$dir/"
cp .build/MouthKey "$dir/MacOS/"
cp -L "$rt/lib/libonnxruntime.1.dylib" "$dir/Frameworks/libonnxruntime.1.dylib"
cp "$rt/LICENSE" "$dir/Resources/ONNXRuntime-LICENSE"
cp "$rt/ThirdPartyNotices.txt" "$dir/Resources/"
cp NOTICE.md "$dir/Resources/"
xcrun swift Scripts/icon.swift .build/MouthKey.iconset
iconutil -c icns .build/MouthKey.iconset -o "$dir/Resources/MouthKey.icns"
identity="${SIGN_IDENTITY:--}"
flags=(--force --sign "$identity")
if [[ "$identity" != - ]]; then flags+=(--options runtime --timestamp); fi
codesign "${flags[@]}" "$dir/Frameworks/libonnxruntime.1.dylib"
codesign "${flags[@]}" --entitlements Resources/Entitlements.plist "$app"
codesign --verify --deep --strict "$app"
