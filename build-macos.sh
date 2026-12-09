#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ "$(uname -s)" != Darwin ]; then echo "Build this app on macOS."; exit 1; fi
python -m PyInstaller --windowed --onedir --clean --name "KIRI INSV Combiner" \
  --icon "$PWD/assets/app.icns" --osx-bundle-identifier com.kiriengine.insvcombiner.preview \
  --add-data "$PWD/notices:notices" --add-data "$PWD/LICENSE:." \
  --add-data "$PWD/assets/tkinterdnd2-LICENSE.txt:assets" "$PWD/app.py"
