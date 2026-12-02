#!/usr/bin/env bash
#
# ステップ00：ベースライン
#
# 追加するTip：なし（低遅延化のTipsを適用していない、基準のパイプライン）
# 比較元のステップとの差分：なし（最初のステップ）
# 記事で対応する節：「ベースラインのパイプライン」の章
#
# カメラの映像をVIC（nvvidconv）でNV12に変換し、ハードウェアエンコーダーでH.265に圧縮して、
# RTPでUDP送信する。エンコーダーはビットレート以外を、udpsinkは宛先以外を、デフォルト値のままにしている。
# 解像度・fps・ビットレートなどの条件は、sender/config.shで指定する。
#
# エレメントごとの遅延を測るときは、`latency`トレーサーを有効にして実行する。
# GST_DEBUG_FILEで、ログを標準エラー出力ではなくファイルに書き出す。
# トレーサーを有効にすると処理が増えるので、G2G遅延はトレーサーを有効にせずに、別の実行で測る。
# ログの集計はanalyzer/trace_analyze.pyで行う（analyzer/README.mdを参照）。
#   GST_TRACERS="latency(flags=element)" GST_DEBUG="GST_TRACER:7" GST_DEBUG_FILE=latency.log ./sender/steps/00_baseline.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../config.sh"

gst-launch-1.0 -e \
  v4l2src device="${VIDEO_DEVICE}" ! \
  "video/x-raw,format=${VIDEO_FORMAT},width=${WIDTH},height=${HEIGHT},framerate=${FRAMERATE}/1" ! \
  nvvidconv ! 'video/x-raw(memory:NVMM),format=NV12' ! \
  nvv4l2h265enc bitrate="${BITRATE}" ! \
  h265parse ! \
  rtph265pay config-interval=-1 ! \
  udpsink host="${HOST}" port="${PORT}"
