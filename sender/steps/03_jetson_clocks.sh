#!/usr/bin/env bash
#
# ステップ03：クロックを最大に固定する（jetson_clocks）
#
# 追加するTip：jetson_clocksでクロックを上限に固定する
# 比較元のステップとの差分：ステップ02。パイプラインは同じで、jetson_clocksを実行した状態で動かす
# 記事で対応する節：「ステップ2・3：電源モードとクロックを最大にする」の章の「ステップ3」
#
# 前提の状態：電源モードはMAXN、jetson_clocksは実行済み、VICのgovernorはtegra_wmark。
# 実行する前に、次のコマンドを実行しておく。元に戻すには再起動する。
#   sudo jetson_clocks
#
# ステップ01〜02のTipsをすべて採用した前提で書いている。測定の結果、悪化して採用しなかったTipがあれば、
# このスクリプトからそのTipを外す（記事の「この記事の進め方」を参照）。
#
# エレメントごとの遅延は、sender/trace.shで`latency`トレーサーを有効にして測る（G2G遅延とは別の実行で測る）。
#   ./sender/trace.sh ./sender/steps/03_jetson_clocks.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../config.sh"
source "${SCRIPT_DIR}/../state.sh"

require_power_mode MAXN
require_jetson_clocks on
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
