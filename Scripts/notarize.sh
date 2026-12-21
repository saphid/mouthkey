#!/bin/bash
# Build a Developer ID release. Set SIGN_IDENTITY and NOTARY_PROFILE locally.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SIGN_IDENTITY:?Set the Developer ID Application certificate name or digest}"
: "${NOTARY_PROFILE:?Set a notarytool keychain profile}"
export SIGN_IDENTITY
Scripts/build.sh
cd .build
app=MouthKey.app
zip=MouthKey-macOS-arm64.zip
ditto -c -k --keepParent "$app" submit.zip
xcrun notarytool submit submit.zip --keychain-profile "$NOTARY_PROFILE" --wait
xcrun stapler staple "$app"
xcrun stapler validate "$app"
spctl --assess --type execute "$app"
ditto -c -k --keepParent "$app" "$zip"
shasum -a 256 "$zip" > SHA256SUMS
