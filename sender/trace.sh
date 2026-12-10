#!/usr/bin/env bash
#
# ステップのスクリプトを、GStreamerの`latency`トレーサーを有効にして決まった時間だけ実行し、ログをファイルに書き出す。
# エレメントごとの遅延を、ステップごとに同じ条件（実行時間、ログの書き出し方）で測るためのラッパーである。
#
# 使い方：
#   ./sender/trace.sh <ステップのスクリプト> [実行時間（秒）] [ログファイル]
#   例：./sender/trace.sh ./sender/steps/01_udpsink_sync_false.sh
#
# 実行時間のデフォルトは70秒である。集計では、起動直後の10秒を除いた60秒を使う（--skip-secondsを10にする）。
#   cd analyzer && .venv/bin/python trace_analyze.py <ログファイル> --skip-seconds 10
# ログファイルのデフォルトは、カレントディレクトリの「trace_<スクリプト名>_<日時>.log」である。
#
# トレーサーを有効にすると処理が増えるので、G2G遅延はトレーサーを有効にせずに、別の実行で測る。

set -euo pipefail

if [ $# -lt 1 ]; then
  echo "使い方：$0 <ステップのスクリプト> [実行時間（秒）] [ログファイル]" >&2
  exit 1
fi

STEP_SCRIPT="$1"
DURATION="${2:-70}"
LOG_FILE="${3:-trace_$(basename "${STEP_SCRIPT}" .sh)_$(date +%Y%m%d-%H%M%S).log}"

# ステップのスクリプトは状態の確認でsudoを使う。パスワードの入力で実行時間が削られないように、先に認証しておく。
sudo -v

echo "実行：${STEP_SCRIPT}（${DURATION}秒）" >&2
echo "ログ：${LOG_FILE}" >&2

# timeoutは、決まった時間が経つとSIGINTを送る。ステップのスクリプトはexecでgst-launch-1.0に置き換わるので、
# gst-launch-1.0がSIGINTを受け取り、-eの指定によってEOSを流してから終了する。
# 時間切れで終わったときのtimeoutの終了コード（124）は、正常な終了として扱う。
status=0
GST_TRACERS="latency(flags=element)" GST_DEBUG="GST_TRACER:7" GST_DEBUG_FILE="${LOG_FILE}" \
  timeout -s INT "${DURATION}" "${STEP_SCRIPT}" || status=$?
if [ "${status}" -ne 0 ] && [ "${status}" -ne 124 ]; then
  echo "エラー：ステップのスクリプトが終了コード${status}で終わった。" >&2
  exit "${status}"
fi

echo "完了：$(grep -c 'element-latency' "${LOG_FILE}") 行のelement-latencyを記録した。" >&2
