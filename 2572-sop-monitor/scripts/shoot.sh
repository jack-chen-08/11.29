#!/usr/bin/env bash
# 截图契约：shoot.sh <url> <out.png> [width] [height]
# 成功输出 "OK <path> <bytes>"，失败非零退出。
set -euo pipefail

CHROME="${CHROME:-$HOME/.cache/ms-playwright/chromium-1148/chrome-linux/chrome}"
URL="${1:?usage: shoot.sh <url> <out.png> [w] [h]}"
OUT="${2:?usage: shoot.sh <url> <out.png> [w] [h]}"
W="${3:-1440}"
H="${4:-900}"

if [ ! -x "$CHROME" ]; then
  echo "ERR chromium not found: $CHROME" >&2
  exit 2
fi

mkdir -p "$(dirname "$OUT")"
rm -f "$OUT"

"$CHROME" --headless=new --disable-gpu --no-sandbox --hide-scrollbars \
  --force-device-scale-factor=1 --window-size="${W},${H}" \
  --virtual-time-budget=5000 \
  --screenshot="$OUT" "$URL" >/dev/null 2>&1 || true

if [ ! -s "$OUT" ]; then
  echo "ERR screenshot empty: $OUT" >&2
  exit 3
fi

echo "OK $OUT $(stat -c%s "$OUT") bytes"
