#!/usr/bin/env bash
# Release build of the Android app, as small as it gets: one APK per ABI plus an app bundle for the stores.
# Dart debug info goes to build/symbols (keep it per release: `flutter symbolize` turns crash stack traces back into
# readable ones). Extra arguments are passed to both builds, e.g. --dart-define=OLY_DEMO=true.
set -euo pipefail
cd "$(dirname "$0")/.."

flags=(--release --obfuscate --split-debug-info=build/symbols "$@")
flutter build apk --split-per-abi "${flags[@]}"   # build/app/outputs/flutter-apk/app-<abi>-release.apk
flutter build appbundle "${flags[@]}"             # build/app/outputs/bundle/release/app-release.aab
