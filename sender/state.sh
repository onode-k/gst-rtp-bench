# Jetsonの状態（電源モード、jetson_clocks、VICのgovernor）が、ステップの前提と合っているかを確かめる関数である。
# 各ステップのスクリプト（sender/steps/*.sh）が読み込み、パイプラインを起動する前に呼ぶ。
#
# ステップ2〜4はパイプラインが同じで、違うのはJetsonの状態だけである。
# 状態を間違えたまま測定すると、気づかないまま別のステップの値を比べてしまうので、違っていたら止める。
#
# 電源モードの確認にはsudoを使うので、パスワードを聞かれることがある。

# 電源モードが、引数の名前（例：120W、MAXN）と同じかを確かめる。
require_power_mode() {
  local expected="$1" actual
  actual="$(sudo nvpmodel -q | sed -n 's/^NV Power Mode: //p')"
  if [ "${actual}" != "${expected}" ]; then
    echo "エラー：電源モードが${expected}ではない（現在：${actual}）。" >&2
    echo "  sudo nvpmodel -m <モードID> で切り替える（120Wは1、MAXNは0）。" >&2
    exit 1
  fi
}

# jetson_clocksを実行済みか（on）、実行していないか（off）を確かめる。
# jetson_clocksは、NVD（ハードウェアエンコーダを含むクロックのドメイン）のmin_freqをmax_freqと同じ値にするので、
# 2つの値が同じかどうかで判断する。
require_jetson_clocks() {
  local expected="$1" min max actual
  min="$(cat /sys/class/devfreq/gpu-nvd-0/min_freq)"
  max="$(cat /sys/class/devfreq/gpu-nvd-0/max_freq)"
  if [ "${min}" = "${max}" ]; then actual="on"; else actual="off"; fi
  if [ "${actual}" != "${expected}" ]; then
    echo "エラー：jetson_clocksの状態が${expected}ではない（現在：${actual}、NVDのmin_freq=${min}、max_freq=${max}）。" >&2
    echo "  onにするには sudo jetson_clocks を実行する。offに戻すには再起動する。" >&2
    exit 1
  fi
}

# VICのgovernorが、引数の名前（tegra_wmarkまたはperformance）と同じかを確かめる。
require_vic_governor() {
  local expected="$1" actual
  actual="$(cat /sys/class/devfreq/8188050000.vic/governor)"
  if [ "${actual}" != "${expected}" ]; then
    echo "エラー：VICのgovernorが${expected}ではない（現在：${actual}）。" >&2
    echo "  echo ${expected} | sudo tee /sys/class/devfreq/8188050000.vic/governor で切り替える。" >&2
    exit 1
  fi
}

# 確かめた状態を1行で表示する。測定の記録に残すためである。
show_state() {
  echo "状態：電源モード=$(sudo nvpmodel -q | sed -n 's/^NV Power Mode: //p')" \
    "NVD min/max=$(cat /sys/class/devfreq/gpu-nvd-0/min_freq)/$(cat /sys/class/devfreq/gpu-nvd-0/max_freq)" \
    "VIC governor=$(cat /sys/class/devfreq/8188050000.vic/governor)" >&2
}
