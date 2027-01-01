#!/usr/bin/env bash
# GLB を検証し、プレビュー用フォルダを用意する。 使い方: preview.sh model.glb wire.json <作業フォルダ>/web
# 2回目以降は GLB とワイヤーの差し替えと検証だけ行う。配信は <作業フォルダ>/web/public だけにする
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); glb=$(realpath "$1"); wire=$(realpath "$2"); mkdir -p "$3/public"; cd "$3"
if [ ! -f public/b.js ] || [ ! -d node_modules/gltf-validator ]; then
  [ -f package.json ] || echo '{"private":true}' > package.json
  npm i --silent --no-audit --no-fund three@0.170.0 esbuild@0.24.0 gltf-validator@2.0.0-dev.3.10
  cp "$here/viewer/main.js" . && cp "$here/viewer/index.html" public/
  npx esbuild main.js --bundle --minify --outfile=public/b.js --log-level=error
fi
cp "$glb" public/model.glb; cp "$wire" public/wire.json
node -e '
const b=require("fs").readFileSync("public/model.glb");
require("gltf-validator").validateBytes(new Uint8Array(b)).then(r=>{const i=r.issues;console.log(`errors ${i.numErrors} / warnings ${i.numWarnings} / ${r.info.totalTriangleCount} tris / ${Math.round(b.length/1024)}KB`);if(i.numErrors||i.numWarnings){console.log(JSON.stringify(i.messages.slice(0,8),null,1))}process.exit(i.numErrors?1:0)})'
