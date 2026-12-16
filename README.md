# gst-rtp-bench

Jetson AGX ThorでGStreamerの低遅延化のTipsを1つずつ試し、どのTipで遅延がどれだけ減るかを測る実験のリポジトリである。
Qiitaの記事「Jetson AGX ThorでGStreamerの低遅延化Tipsを1つずつ試し、Glass to Glass遅延を239 ms → 84 msまで削った全記録」で使ったスクリプトと測定ツールを置いている。
記事と同じ手順で、ステップごとのパイプラインを実行し、遅延を測れる。

<!-- TODO: 記事を公開したら、記事のURLへのリンクを加える -->

測る遅延は次の2つである。

- **Glass to Glass（G2G）遅延**：カメラが撮影した瞬間から、受信側の画面に表示されるまでの遅延。映像を見る人が実際に感じる遅延なので、Tipの効果はまずG2G遅延で確かめる。
- **エレメントごとの遅延**：GStreamerの`latency`トレーサーで測る、エレメントごとの処理時間。G2G遅延のどこが減ったのかを調べるために使う。

測定結果は記事に載せており、このリポジトリには含めない。

## 目次

- [gst-rtp-bench](#gst-rtp-bench)
  - [目次](#目次)
  - [実験の構成](#実験の構成)
  - [ディレクトリ構成](#ディレクトリ構成)
  - [ステップの一覧](#ステップの一覧)
  - [動作を確認した環境](#動作を確認した環境)
  - [使い方](#使い方)
    - [1. 準備する](#1-準備する)
    - [2. Jetsonの状態をステップに合わせる](#2-jetsonの状態をステップに合わせる)
    - [3. パイプラインを起動する](#3-パイプラインを起動する)
    - [4. G2G遅延を測る](#4-g2g遅延を測る)
    - [5. エレメントごとの遅延を測る](#5-エレメントごとの遅延を測る)
  - [注意](#注意)
  - [ライセンス](#ライセンス)

## 実験の構成

送信側のJetsonでカメラの映像をH.265でエンコードし、RTPで送る。受信側のMacで受け取ってデコードし、画面に表示する。

送信側には、Tipを1つずつ足していく。ステップNは、ステップN−1にTipを1つ追加したものである（累積式）。
そのため、ステップN−1との遅延の差を、それまでのTipsを適用した状態でのそのTipの効果と見なせる。
受信側のパイプラインは、送信側のTipの効果だけを比べるため、全ステップで同じものを使う。

G2G遅延は、受信側の画面に表示したタイマーを送信側のカメラで撮影し、受信した映像をタイマーの隣に並べて録画して測る。
録画の1フレームには、現在のタイマーと、カメラが少し前に撮ったタイマーの2つが写るので、2つの時刻の差がG2G遅延になる。
2つの時刻はどちらも受信側の同じ時計から来ているので、送信側と受信側の時計を合わせる必要はない。

![G2G遅延の測定方法](img/g2g_measurement_method.svg)

時刻はQRコードで表示し、録画からプログラムで読み取る。仕組みの詳細は[timer/README.md](timer/README.md)を参照。

## ディレクトリ構成

| ディレクトリ | 内容 | 動かすマシン |
|---|---|---|
| [`sender/`](sender/) | 送信側のステップごとのシェルスクリプトと、共通の設定 | Jetson |
| [`receiver/`](receiver/) | 受信側のパイプラインと、G2G遅延の解析用に画面を録画するシェルスクリプト | Mac |
| [`timer/`](timer/) | G2G遅延の測定用のタイマーを表示するWebアプリケーション（[README](timer/README.md)） | Mac（ブラウザ） |
| [`analyzer/`](analyzer/) | 録画からG2G遅延の統計量を、`latency`トレーサーのログからエレメントごとの遅延の統計量を求める解析ツール（[README](analyzer/README.md)） | Macまたは任意のPC |
| [`img/`](img/) | ドキュメント用の図 | ― |

`sender/`の中身は次のとおりである。

```
sender/
  config.sh   # 宛先のIPアドレス・ポート・カメラの形式・ビットレートなど、全ステップで共通の設定
  state.sh    # Jetsonの状態（電源モード、jetson_clocks、VICのgovernor）がステップの前提と合っているかを確かめる関数
  trace.sh    # ステップのスクリプトをlatencyトレーサーを有効にして決まった時間だけ実行するラッパー
  steps/      # ステップごとのスクリプト（ステップの一覧を参照）
```

## ステップの一覧

各スクリプトの冒頭のコメントに、追加するTip、比較元のステップとの差分、記事で対応する章を書いている。

| ステップ | スクリプト | 追加するTip | 電源モード | `jetson_clocks` | VICのgovernor |
|---|---|---|---|---|---|
| 0 | [`00_baseline.sh`](sender/steps/00_baseline.sh) | なし（ベースライン） | 120W | 実行しない | `tegra_wmark` |
| 1 | [`01_udpsink_sync_false.sh`](sender/steps/01_udpsink_sync_false.sh) | `udpsink`を`sync=false`にする | 120W | 実行しない | `tegra_wmark` |
| 2 | [`02_nvpmodel_maxn.sh`](sender/steps/02_nvpmodel_maxn.sh) | 電源モードをMAXNにする | MAXN | 実行しない | `tegra_wmark` |
| 3 | [`03_jetson_clocks.sh`](sender/steps/03_jetson_clocks.sh) | `jetson_clocks`でクロックを最大に固定する | MAXN | 実行する | `tegra_wmark` |
| 4 | [`04_vic_governor_performance.sh`](sender/steps/04_vic_governor_performance.sh) | VICのgovernorを`performance`にする | MAXN | 実行する | `performance` |
| 5 | [`05_tuning_info_ultra_low_latency.sh`](sender/steps/05_tuning_info_ultra_low_latency.sh) | エンコーダの`tuning-info-id`を`3`（Ultra-low latency）にする | MAXN | 実行する | `performance` |

ステップ2〜4は、パイプラインが同じで、Jetsonの状態だけが違う。
そのため、各スクリプトは起動時にJetsonの状態を確かめ、前提と違っていればエラーで止まる。状態を間違えたまま測定し、気づかないまま別のステップの値を比べてしまうのを防ぐためである。

最後のステップ5のスクリプトが、採用したTipsをすべて適用した最終的なパイプラインである。

## 動作を確認した環境

記事の測定に使った環境である。ほかの環境での動作は確かめていない。

| | 送信側 | 受信側 |
|---|---|---|
| 機種 | Jetson AGX Thor Developer Kit（Jetson T5000） | MacBook Air（M5） |
| ソフトウェア | JetPack 7.2.1（Jetson Linux R39.2.1）、GStreamer 1.24.2 | macOS 27.0.1、GStreamer 1.28.9、Google Chrome 154、ffmpeg 9.0.2 |
| そのほか | UVCカメラ（USB接続。UYVYの1920x1280・30fpsで出力） | 内蔵ディスプレイ（60Hz） |

送信側と受信側は、同じLANに有線でつないでいる。

電源モードの種類やVICのdevfreqのパスは、Jetsonの機種によって違う。Jetson AGX Thor以外では、そのまま使えないスクリプトがある。

## 使い方

ここでは1つのステップを測る流れを示す。記事の測定では、1つのステップにつき録画を3本と、トレーサーの実行を1回行った。

### 1. 準備する

1. このリポジトリを、送信側のJetsonと受信側のMacの両方に置く。Jetsonでは`sender/`だけを使う。
2. 送信側の[`sender/config.sh`](sender/config.sh)を、自分の環境に合わせて書き換える。
   - `HOST`：受信側のMacのIPアドレス。環境変数でも上書きできる（例：`HOST=192.168.0.20 ./sender/steps/00_baseline.sh`）。
   - `VIDEO_FORMAT`・`WIDTH`・`HEIGHT`・`FRAMERATE`：カメラが出力できる形式に合わせる。カメラが対応している形式は、`v4l2-ctl -d /dev/video0 --list-formats-ext`で確認できる。
3. 受信側で解析ツールを使えるようにする。手順は[analyzer/README.mdの「セットアップ」](analyzer/README.md#セットアップ)を参照。

### 2. Jetsonの状態をステップに合わせる

[ステップの一覧](#ステップの一覧)の電源モード、`jetson_clocks`、VICのgovernorを、次のコマンドで設定する。

```bash
sudo nvpmodel -m 1     # 電源モードを120Wにする（Jetson T5000のデフォルト）
sudo nvpmodel -m 0     # 電源モードをMAXNにする
sudo jetson_clocks     # クロックを、その時点の電源モードの上限に固定する
echo performance | sudo tee /sys/class/devfreq/8188050000.vic/governor   # VICのgovernorをperformanceにする
```

`jetson_clocks`を実行した後は、再起動しないと元の状態に戻せない。
そのため、ステップは0・1（120W）→ 2（MAXN）→ 3（MAXN＋`jetson_clocks`）→ 4・5（VICのgovernorも`performance`）の順に進める。

### 3. パイプラインを起動する

受信側を先に起動してから、送信側を起動する。
送信側のエンコーダは、デコードを始められるフレーム（IDRフレーム）を約8.5秒ごとにしか送らないため、受信側を後から起動すると、映像が出るまで時間がかかる。

```bash
# 受信側（Mac）
./receiver/receive.sh

# 送信側（Jetson）。状態の確認でsudoを使うので、パスワードを聞かれることがある
./sender/steps/00_baseline.sh
```

### 4. G2G遅延を測る

1. 受信側で[`timer/index.html`](timer/index.html)をブラウザで開く。`file://`で直接開いて使える。
2. 受信した映像のウィンドウを、タイマーの隣に並べる。
3. 送信側のカメラの画角を、タイマーの部分だけに合わせる。受信した映像まで写すと、合わせ鏡のように過去の映像が繰り返し写り込むためである。
4. 送信側のスクリプトを起動してから10秒待ち、受信側の画面を30秒録画する。起動直後は、エンコーダの初期化などで遅延が一時的に大きくなることがあるためである。

   ```bash
   ./receiver/record.sh step00_rec1.mov
   ```

   初回は、ターミナルに画面収録の権限を与える必要がある（システム設定 → プライバシーとセキュリティ → 画面収録）。
5. 録画を解析する。録画を複数指定すると、全録画のサンプルを合わせた統計量と、録画ごとの平均値も表示する。

   ```bash
   cd analyzer
   .venv/bin/python g2g_analyze.py ../step00_rec1.mov ../step00_rec2.mov ../step00_rec3.mov
   ```

解析の仕組み（読み取れなかったフレームや、受信したフレームの2回目以降の表示を除く理由）は、[analyzer/README.md](analyzer/README.md)を参照。

### 5. エレメントごとの遅延を測る

トレーサーを有効にすると処理が増えるので、エレメントごとの遅延は、G2G遅延の録画とは別に実行して測る。

送信側では、[`sender/trace.sh`](sender/trace.sh)でステップのスクリプトを70秒実行し、ログをファイルに書き出す。

```bash
./sender/trace.sh ./sender/steps/00_baseline.sh
```

受信側は全ステップで同じなので、一度だけ測ればよい。

```bash
GST_TRACERS="latency(flags=element)" GST_DEBUG="GST_TRACER:7" GST_DEBUG_FILE=latency.log ./receiver/receive.sh
```

ログは`analyzer/trace_analyze.py`で集計する。記事では、起動直後の10秒を除いて集計した。

```bash
cd analyzer
.venv/bin/python trace_analyze.py <ログファイル> --skip-seconds 10
```

## 注意

- ステップ2〜4の設定（MAXN、`jetson_clocks`、VICのgovernor）は、クロックの上限を上げて固定するので、消費電力と発熱が増えると考えられる（測定はしていない）。
- MAXNは、NVIDIAのドキュメントで、重い処理を長時間続けることは推奨されていないとされている（[Supported Modes and Power Efficiency](https://docs.nvidia.com/jetson/archives/r39.2.1/DeveloperGuide/SD/PlatformPowerAndPerformance/JetsonThor.html#supported-modes-and-power-efficiency)）。
- 測定が終わったら、Jetsonを再起動して`jetson_clocks`とVICのgovernorの設定を戻し、`sudo nvpmodel -m 1`で電源モードを120Wに戻す。

## ライセンス

[MIT License](LICENSE)で公開する。

ただし、`timer/vendor/qrcode-generator/`に同梱したqrcode-generatorは、作者のKazuhiko Arase氏によるMIT Licenseで提供されている（[timer/vendor/qrcode-generator/LICENSE](timer/vendor/qrcode-generator/LICENSE)）。
