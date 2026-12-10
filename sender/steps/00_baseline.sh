#!/usr/bin/env bash
#
# ステップ00：ベースライン
#
# 追加するTip：なし（低遅延化のTipsを適用していない、基準のパイプライン）
# 比較元のステップとの差分：なし（最初のステップ）
# 記事で対応する節：「ベースラインのパイプライン」の章
#
# カメラの映像をVIC（nvvidconv）でNV12に変換し、ハードウェアエンコーダーでH.265に圧縮して、
# RTPでUDP送信する。エンコーダーはビットレート以外を、udpsinkは宛先（IPアドレスとポート番号）以外を、デフォルト値のままにしている。
# 解像度・fps・ビットレートなどの条件は、sender/config.shで指定する。
#
# 前提の状態：電源モードは120W（デフォルト）、jetson_clocksは実行しない、VICのgovernorはtegra_wmark（デフォルト）。
# 再起動した直後の状態である。
#
# エレメントごとの遅延は、sender/trace.shで`latency`トレーサーを有効にして測る（G2G遅延とは別の実行で測る）。
#   ./sender/trace.sh ./sender/steps/00_baseline.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../config.sh"
source "${SCRIPT_DIR}/../state.sh"

require_power_mode 120W
require_jetson_clocks off
require_vic_governor tegra_wmark
show_state

# execで、このシェルをgst-launch-1.0に置き換える。
# sender/trace.shがtimeoutで送るSIGINTを、gst-launch-1.0が直接受け取り、EOSを流してから終了できるようにするためである。
exec gst-launch-1.0 -e \
  v4l2src device="${VIDEO_DEVICE}" ! \
  "video/x-raw,format=${VIDEO_FORMAT},width=${WIDTH},height=${HEIGHT},framerate=${FRAMERATE}/1" ! \
  nvvidconv ! 'video/x-raw(memory:NVMM),format=NV12' ! \
  nvv4l2h265enc bitrate="${BITRATE}" ! \
  h265parse ! \
  rtph265pay ! \
  udpsink host="${HOST}" port="${PORT}"
