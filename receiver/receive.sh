#!/usr/bin/env bash
#
# 受信側のパイプライン（全ステップで共通）
#
# 送信側（sender/steps/*.sh）が送るH.265のRTPを受け取り、デコードして画面に表示する。
# 送信側のTipの効果だけを比べるため、受信側はステップによって変えない。
# 受信側で、映像を決まった時刻までバッファリングすると、送信側のTipで映像が早く届いても、
# 受信側で待つ時間が延びるだけで、表示される時刻は変わらないことがある。そうなるとTipの効果がG2G遅延に表れない。
# そのため、受信側は低遅延寄りの設定で固定している。
#
# 低遅延のためにデフォルトから変えた設定
#   - avdec_h265 thread-type=slice：
#       FFmpegのデコーダーは、フレーム単位でスレッドを分けると、スレッドの数だけフレームをバッファリングしてから出力する。
#       スライス単位のスレッドに限定し、フレーム単位のスレッドでバッファリングされる分の遅延をなくす。
#   - queue max-size-buffers=1 leaky=downstream：
#       デコードと表示を別のスレッドに分け、表示が終わるのを待たずに、次のフレームのデコードを始められるようにする。
#       表示が追いつかないときは古いフレームを捨て、最新のフレームを表示に回す。
#   - glimagesink sync=false：
#       sync=true（デフォルト）では、フレームのタイムスタンプ（PTS）にパイプライン全体の遅延（latency）を足した時刻まで、
#       パイプラインのクロックで待ってから表示する。sync=falseにして、この待ちをやめ、届いたフレームをすぐ表示する。
#
# 使っていないエレメント
#   - vtdec_hw（macOSのVideoToolboxを使うハードウェアデコーダー）：
#       ストリームの内容によらず、16フレーム分（30fpsで約533ms）をバッファリングしてから出力するため使わない。
#       ストリームの設定（SPS）を読まずに、H.265の規格で許される最大の枚数をバッファリングするものと見なす（1080pでは16枚）。
#       この挙動は、macOS 27.0.1とGStreamer 1.28.9の組み合わせで確かめた。
#   - rtpjitterbuffer（パケットを並べ直すバッファー）：
#       送信側と受信側が同じLANにあり、パケットの順番が入れ替わることはほとんどないと考えて入れていない。
#
# ポート番号は、送信側のsender/config.shのPORTと同じ値にする。環境変数で上書きできる。
#   例：PORT=5002 ./receiver/receive.sh
#
# エレメントごとの遅延を測るときは、`latency`トレーサーを有効にして実行する。
# GST_DEBUG_FILEで、ログを標準エラー出力ではなくファイルに書き出す。
# トレーサーを有効にすると処理が増えるので、G2G遅延はトレーサーを有効にせずに、別の実行で測る。
# ログの集計はanalyzer/trace_analyze.pyで行う（analyzer/README.mdを参照）。
#   GST_TRACERS="latency(flags=element)" GST_DEBUG="GST_TRACER:7" GST_DEBUG_FILE=latency.log ./receiver/receive.sh

set -euo pipefail

PORT="${PORT:-5000}"

gst-launch-1.0 \
  udpsrc port="${PORT}" \
    caps="application/x-rtp,media=video,clock-rate=90000,encoding-name=H265,payload=96" ! \
  rtph265depay ! \
  h265parse ! \
  avdec_h265 thread-type=slice ! \
  queue max-size-buffers=1 max-size-bytes=0 max-size-time=0 leaky=downstream ! \
  glimagesink sync=false
