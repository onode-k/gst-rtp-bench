#!/usr/bin/env bash
#
# ステップ05：エンコーダのtuning infoをUltra-low latencyにする（tuning-info-id=3）
#
# 追加するTip：nvv4l2h265encのtuning-info-idを3（UltraLowLatencyPreset）にする
# 比較元のステップとの差分：ステップ04。nvv4l2h265encにtuning-info-id=3を追加した
# 記事で対応する節：「ステップ5：エンコーダのtuning infoをUltra-low latencyにする」の章
#
# 前提の状態：ステップ04と同じ（MAXN、jetson_clocks実行済み、VICのgovernorはperformance）。
#
# ステップ01〜04のTipsは、測定の結果、どれも遅延が悪化しなかったので、すべて採用している。
# 悪化したTipを以降のステップから外す方針は、記事の「本記事の進め方」を参照。
# ステップ05のTipも悪化しなかったので、このスクリプトのパイプラインが、記事の最終的なパイプラインである。
#
# エレメントごとの遅延は、sender/trace.shで`latency`トレーサーを有効にして測る（G2G遅延とは別の実行で測る）。
#   ./sender/trace.sh ./sender/steps/05_tuning_info_ultra_low_latency.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../config.sh"
source "${SCRIPT_DIR}/../state.sh"

require_power_mode MAXN
require_jetson_clocks on
require_vic_governor performance
show_state

# execで、このシェルをgst-launch-1.0に置き換える。
# sender/trace.shがtimeoutで送るSIGINTを、gst-launch-1.0が直接受け取り、EOSを流してから終了できるようにするためである。
exec gst-launch-1.0 -e \
  v4l2src device="${VIDEO_DEVICE}" ! \
  "video/x-raw,format=${VIDEO_FORMAT},width=${WIDTH},height=${HEIGHT},framerate=${FRAMERATE}/1" ! \
  nvvidconv ! 'video/x-raw(memory:NVMM),format=NV12' ! \
  nvv4l2h265enc bitrate="${BITRATE}" tuning-info-id=3 ! \
  h265parse ! \
  rtph265pay ! \
  udpsink host="${HOST}" port="${PORT}" sync=false
