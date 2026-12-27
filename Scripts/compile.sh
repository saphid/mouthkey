#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build
rt=.build/onnxruntime-osx-arm64-1.32.0
if [[ ! -e "$rt/include/onnxruntime_c_api.h" ]]; then
  curl -fL --retry 2 "https://github.com/microsoft/onnxruntime/releases/download/v1.32.0/onnxruntime-osx-arm64-1.32.0.tgz" -o .build/ort.tgz
  echo "8ddca23f532b9d4fbb279ba9b08dab6c0ac94fdc9aec2eb44a1db7049216c043  .build/ort.tgz" | shasum -a 256 -c -
  tar -C .build -xzf .build/ort.tgz
fi
arch=arm64-apple-macos14.0
xcrun clang -target "$arch" -O2 -I "$rt/include" -c Sources/Runtime.c -o .build/Runtime.o
src=(Sources/Model.swift Sources/Mouth.swift)
if [[ "${1:-}" == test ]]; then
  src+=(Sources/TestMain.swift Tests/core.swift)
  out=.build/test
  rpath="@executable_path/onnxruntime-osx-arm64-1.32.0/lib"
else
  src+=(Sources/App.swift Sources/Camera.swift Sources/Keys.swift)
  out=.build/MouthKey
  rpath="@executable_path/../Frameworks"
fi
if [[ "${1:-}" == render ]]; then
  src+=(Tests/render.swift -DUI_TEST)
  out=.build/render
  rpath="@executable_path/onnxruntime-osx-arm64-1.32.0/lib"
fi
xcrun swiftc -swift-version 5 -target "$arch" -O -whole-module-optimization -parse-as-library \
  "${src[@]}" .build/Runtime.o -import-objc-header Sources/Runtime.h -L "$rt/lib" -lonnxruntime -framework Accelerate \
  -Xlinker -rpath -Xlinker "$rpath" -o "$out"
