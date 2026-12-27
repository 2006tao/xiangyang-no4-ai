#!/usr/bin/env bash
# Linux hybrid graphics. Isolate this Chrome process so existing browsers keep their settings.
set -eu
cd "$(dirname "$0")/.."
url=http://127.0.0.1:5173/viewer/
if ! curl -fsI "$url" >/dev/null; then
  systemd-run --user --unit=xiangyang-campus-viewer --collect --working-directory="$PWD" "$(command -v npm)" --prefix viewer start
  for i in {1..40}; do curl -fsI "$url" >/dev/null && break; sleep .25; done
fi
curl -fsI "$url" >/dev/null
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
exec google-chrome --user-data-dir="${XDG_DATA_HOME:-$HOME/.local/share}/xiangyang-viewer" \
  --no-first-run --no-default-browser-check --ozone-platform=x11 --use-angle=gl --app="$url"
