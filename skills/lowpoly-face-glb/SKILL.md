---
name: lowpoly-face-glb
description: 参考画像や要望から、アニメ調の顔（頭部・髪なし）のローポリ GLB を作る。瞳・まつ毛・眉・輪郭・肌色の変更もできる。「顔を3Dモデリングして」「ローポリで顔を作って」「この瞳にして」「このキャラの顔を GLB にして」と言われたときに使う。髪・体・リアルな人物・顔以外の物には使わない。
---

# アニメ顔のローポリ GLB

約1,200三角形・約70KB の頭部を、設定 JSON から生成する。JSON には基準の顔（`assets/default.json`）から変える項目だけを書く。リストは丸ごと置き換わる。

以下 `K` はこのスキルのフォルダ、`W` は作業フォルダ(scratchpad)。

## 手順

1. 参考画像を見て、正面・横・目の拡大があるか確かめる。複数の案や修正前後が並んでいたら、どれを使ったか最後に伝える。
2. 採寸する。画像に設定と同じ座標の目盛りを重ねて読む。
   ```
   uv run -q --script $K/scripts/measure.py ref.png $W/front.png --top 頭頂px --chin 顎先px --zero-x 顔の中心px
   uv run -q --script $K/scripts/measure.py ref.png $W/side.png  --top … --chin … --zero-x 額の最前面px   # 顔が右向きなら --flip
   uv run -q --script $K/scripts/measure.py ref.png $W/eye.png   --top … --chin … --zero-x 顔の中心px --eye 16.4,64.6
   ```
   - 背景が単色で髪がなければ、`--silhouette` で輪郭の数値が出る。正面は幅の半分を `width`、横は左端を `front`、右端を `back_*` に使う。`front` に鼻の出っ張りは含めない（`nose.height` で足す）。
   - 髪で隠れた輪郭や、写っていない向きは推測になる。基準の値を残し、推測したことを伝える。
3. `$W/face.json` を書いて生成する。
   ```
   uv run -q --script $K/scripts/build_face.py $W/face.json $W/face.glb
   ```
4. 検証とプレビュー。初回だけ npm で部品を取得する。
   ```
   $K/scripts/preview.sh $W/face.glb $W/web
   ```
   `$W/web/public` を静的配信する。ポートは先に空きを確かめる（ほかのサーバーの画面を見てしまうため）。外から見せる場合のホストとポートは、その環境の指示に従う。
   ```
   $K/scripts/shot.sh http://localhost:ポート $W/shots
   ```
5. `sheet.png`・`wire.png`・`close.png` を必ず見て、参考画像と並べて比べる。下の「崩れやすい所」を確かめ、直したら 3 から繰り返す。
6. 完成した GLB と face.json をユーザーのプロジェクトに置く。`iris.image` を使ったときは画像も一緒に置き、face.json のパスを置き場所からの相対パスに直して、そこから再生成できることを確かめる。三角形数・サイズ・参考画像と違う所・推測した所を伝える。コミットは頼まれたときだけ。

## 設定

座標は頭頂 y=0、顎先 y=100（下向き）。x は顔の中心からの距離、奥行きは額の最前面が 0 で後ろが正。左右は自動で対称になる。

| 項目 | 内容 |
|---|---|
| `head` | `width`=[y, 半幅]、`front`/`back_skull`/`back_jaw`=[y, 奥行き]、`height_m`=頭の高さ(m、有限の正数)、`origin`=原点の[y, 奥行き] |
| `landmarks` | `eye`=[x, y]、`nose_y`、`mouth_y`、`jaw_y`（首の付け根の高さ）。凹凸と頂点の列もここに付いてくる |
| `nose` / `mouth` | `height`・`width`（倍率、0 より大きく。出っ張りをなくすなら `height` を 0） / `half_width`・`thickness` |
| `eye` | `scale`=目・まつ毛・眉をまとめて拡大、`opening`=目の穴、`iris_center`・`iris_radius`、`iris_inset`=瞳の奥まり |
| `iris` | 瞳の絵。`outline`（縁の色）→`inner`→`layers` の順に塗る。`"image": "iris.png"` で正方形の画像も使える |
| `colors` | `skin` / `eyelid_rim` / `eye_white` / `mouth` |
| `parts` | まつ毛・二重線・眉など、顔に貼る部品 |

- **`eye` と `parts` の座標は `landmarks.eye` からの相対値**で、x は外側（耳側）が正。`--eye` の目盛りをそのまま書ける。
- `parts` の形は2種類。`band`=曲線 `a` と `b`（同じ向きに並べる）の間の帯、`patch`=多角形。`lift` は肌からの浮き。`segments` は帯の分割数（2〜256）。
- `parts` はリストなので、1つ変えるときも default.json から全部写して直す。
- `iris` の座標は中心 0・半径 1、y は下向き、x は正面から見て右が正（`eye`・`parts` と違い、左右の目で同じ向き）。`layers` は `oval`（`center`, `radius`）と `below`（`y` より下、`curve` で境目を曲げる）。ハイライトは両目とも同じ側に出る。`image` の絵も両目に同じ向きで貼られる。

## 瞳・まつ毛を別の画像に合わせるとき

- 目を拡大して色と配置を読み、層として描き直す。アニメの設定画の目は数十ピクセルしかなく、切り抜いて貼るとぼやける。
- その目の瞳の中心と半径を、今の `iris_center`・`iris_radius` に重ねる換算で、まつ毛の座標も移す。
- 頼まれた部品だけ変える。つり合いが崩れる部品があれば、変えずに伝える。

## 崩れやすい所

- **瞳の上が欠ける**: 白目が瞳より手前に出ている。`iris_inset` を変える。
- **まつ毛や眉の端がちらつく・欠ける**: 粗い肌の面に埋もれている。`lift` を 0.5 前後まで上げるか、`segments` を増やす。
- **まつ毛と目の穴の間に肌が見える**: 帯の下側の線を `opening` の上の縁に重ねる。
- **跳ね毛が王冠に見える**: 根元を細く、先を寝かせる。
- **鼻が欠けて見える**: 鼻影を灰色の板で貼ると背景と混ざる。鼻は立体だけで見せる。
- **口の高さに顔を横切る筋が出る**: 唇の凹凸を `front` に入れている。`front` はなめらかにする。

## 出力の仕様

- 単位は m、Y が上、正面は +Z。原点は首の付け根付近。
- 部品は `Face` の下に Head / EyelidRim / EyeWhite / Iris / Mouth と `parts` の名前で分かれる。
- 肌だけ陰影あり、目や眉は `KHR_materials_unlit` のベタ塗り。非対応のソフトでは陰影が付く。
- 首の穴、口の中、表情、ボーンはない。三角形の流れは表情アニメーション向けではない。
- プレビューの見た目は、ゲームエンジンでの見た目を保証しない。
