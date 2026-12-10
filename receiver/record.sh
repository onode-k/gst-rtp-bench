#!/usr/bin/env bash
#
# 受信側（macOS）の画面を、G2G遅延の解析用に決まった時間だけ録画する。
# タイマーと受信した映像を並べた画面を録画し、analyzer/g2g_analyze.pyで解析する。
# 記事の「測定の手順」の手順8で使う。ffmpegのオプションの説明は、記事の「ffmpegのオプションの説明」を参照。
#
# 使い方：
#   ./receiver/record.sh <出力ファイル> [録画時間（秒）]
#   例：./receiver/record.sh step00_rec1.mov
#
# 録画時間のデフォルトは30秒である。
# 送信側のスクリプトを起動してから10秒待ってから録画を始める。
#
# 初回は、このスクリプトを実行するターミナルに画面収録の権限を与える（システム設定 → プライバシーとセキュリティ → 画面収録）。
# 録画する画面は、AVFoundationのデバイス名で指定する。内蔵ディスプレイ以外を録画するときは、環境変数SCREENで変える。
# デバイス名の一覧は、次のコマンドで確認できる。
#   ffmpeg -f avfoundation -list_devices true -i ""

set -euo pipefail

if [ $# -lt 1 ]; then
  echo "使い方：$0 <出力ファイル> [録画時間（秒）]" >&2
  exit 1
fi

OUTPUT="$1"
DURATION="${2:-30}"
SCREEN="${SCREEN:-Capture screen 0}"

# -nで、同じ名前のファイルがあるときは上書きせずに終了する。録画した結果を誤って消さないためである。
ffmpeg -hide_banner -n \
  -thread_queue_size 64 \
  -f avfoundation -framerate 60 -capture_cursor 0 -pixel_format nv12 \
  -i "${SCREEN}:none" \
  -t "${DURATION}" \
  -c:v prores_videotoolbox -profile:v hq \
  -fps_mode passthrough \
  "${OUTPUT}"
