#!/usr/bin/env bash
#
# ステップ01：シンクエレメントで待たずに送る（udpsink sync=false）
#
# 追加するTip：udpsinkのsyncをfalseにする
# 比較元のステップとの差分：ステップ00。udpsinkにsync=falseを追加した
# 記事で対応する節：「ステップ1：シンクエレメントで待たずに送る」の章
#
# 前提の状態：ステップ00と同じ（120W、jetson_clocksなし、VICのgovernorはtegra_wmark）。
#
# エレメントごとの遅延は、sender/trace.shで`latency`トレーサーを有効にして測る（G2G遅延とは別の実行で測る）。
#   ./sender/trace.sh ./sender/steps/01_udpsink_sync_false.sh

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
  udpsink host="${HOST}" port="${PORT}" sync=false
