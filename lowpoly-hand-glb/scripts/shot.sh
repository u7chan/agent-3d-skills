#!/usr/bin/env bash
# 配信中のプレビューを撮影する。 使い方: shot.sh http://localhost:3100 <出力フォルダ>
# sheet.png=左手の6方向、wire.png=同じ6方向のワイヤー、zoom.png=指の股の拡大、close.png=両手
set -euo pipefail
url=${1%/}; mkdir -p "$2"; out=$(realpath "$2"); cd "$out"
shot() {
  local s="hand-$1-$$"
  playwright-cli -s="$s" open "about:blank" >/dev/null; trap "playwright-cli -s=$s close >/dev/null 2>&1 || true" EXIT
  playwright-cli -s="$s" resize 1500 1000 >/dev/null; playwright-cli -s="$s" goto "$url/$2" >/dev/null
  for _ in $(seq 40); do playwright-cli -s="$s" eval '() => document.title' | grep -q '"ok"' && break; sleep .5; done
  playwright-cli -s="$s" eval '() => document.title' | grep -q '"ok"' || { echo "$1: モデルを表示できなかった" >&2; return 1; }
  playwright-cli -s="$s" screenshot --filename="$out/$1.png" >/dev/null; echo "$out/$1.png"
}
pids=(); (shot sheet '?sheet=1') & pids+=($!); (shot wire '?sheet=1&wire=1') & pids+=($!); (shot zoom '?sheet=1&zoom=1') & pids+=($!); (shot close '') & pids+=($!)
rc=0; for p in "${pids[@]}"; do wait "$p" || rc=1; done; exit $rc
