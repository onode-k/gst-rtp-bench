"""G2G遅延の解析ロジック。

録画の1フレームから読み取ったQRコードの文字列を受け取り、遅延を求めて統計を取る。
動画の読み込みやQRコードの読み取り（OpenCV・zxing-cpp）には依存しないので、単体でテストできる。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

import numpy as np

# タイマーが表示するQRコードの中身は`G2G,<frame>,<epoch_ms>`である（timer/README.mdの「QRペイロード仕様」）。
# `\d`がASCII以外の数字（全角数字など）に一致しないように、re.ASCIIを指定する。
_PAYLOAD_RE = re.compile(r"G2G,(\d+),(\d+)", re.ASCII)


@dataclass(frozen=True)
class TimerReading:
    """タイマーのQRコード1つから読み取った値。"""

    frame: int
    epoch_ms: int


def parse_payload(text: str) -> TimerReading | None:
    """QRコードの文字列を解析する。タイマーのQRコードでなければNoneを返す。"""
    m = _PAYLOAD_RE.fullmatch(text)
    if m is None:
        return None
    return TimerReading(frame=int(m.group(1)), epoch_ms=int(m.group(2)))


class FrameStatus(Enum):
    """録画の1フレームの判定結果。値はCSVの`status`列に出力する文字列である。"""

    OK = "ok"  # 統計に採用した
    DUPLICATE = "duplicate"  # 同じタイマーのフレームを、録画の前のフレームですでに採用した
    TOO_FEW_QR = "too_few_qr"  # タイマーのQRコードが0個または1個
    TOO_MANY_QR = "too_many_qr"  # タイマーのQRコードが3個以上
    NON_POSITIVE_LATENCY = "non_positive_latency"  # 遅延が0以下


@dataclass(frozen=True)
class FrameResult:
    """録画の1フレームの判定結果。

    timerとreceivedは、QRコードがちょうど2つ読めたときだけ値を持つ。
    latency_msは、statusがOKのときだけ値を持つ。
    """

    status: FrameStatus
    timer: TimerReading | None = None
    received: TimerReading | None = None
    latency_ms: int | None = None


def judge_frame(texts: list[str]) -> FrameResult:
    """録画の1フレームから読み取ったQRコードの文字列から、遅延を求める。

    タイマーのQRコードがちょうど2つあるときだけ遅延を求める。
    受信映像に写るタイマーは必ず過去の時刻を表示しているので、時刻の大きい方をタイマー側とする。
    画面上の位置は使わない。重複の判定はしない（LatencyCollectorが行う）。
    """
    readings = [r for r in (parse_payload(t) for t in texts) if r is not None]
    if len(readings) < 2:
        return FrameResult(FrameStatus.TOO_FEW_QR)
    if len(readings) > 2:
        return FrameResult(FrameStatus.TOO_MANY_QR)

    received, timer = sorted(readings, key=lambda r: r.epoch_ms)
    latency_ms = timer.epoch_ms - received.epoch_ms
    if latency_ms <= 0:
        return FrameResult(FrameStatus.NON_POSITIVE_LATENCY, timer, received)
    return FrameResult(FrameStatus.OK, timer, received, latency_ms)


class LatencyCollector:
    """録画のフレームを順に受け取り、重複を除いて遅延を集める（このモジュールで定義した自作クラス）。

    画面録画のfpsがモニタのリフレッシュより高いときなどは、同じタイマーのフレームが録画の複数のフレームに写る。
    録画のfpsによって統計が偏らないように、タイマー側のQRコードが同じものは最初の1つだけを採用する。
    タイマーはリセットするとフレーム番号が0に戻るので、フレーム番号と時刻の組で同じかどうかを判定する。
    """

    def __init__(self) -> None:
        self.latencies_ms: list[int] = []
        self.counts: dict[FrameStatus, int] = {s: 0 for s in FrameStatus}
        self._seen: set[TimerReading] = set()

    def add(self, texts: list[str]) -> FrameResult:
        """録画の1フレームから読み取ったQRコードの文字列を追加し、判定結果を返す。"""
        result = judge_frame(texts)
        if result.status is FrameStatus.OK:
            if result.timer in self._seen:
                result = FrameResult(FrameStatus.DUPLICATE, result.timer, result.received)
            else:
                self._seen.add(result.timer)
                self.latencies_ms.append(result.latency_ms)
        self.counts[result.status] += 1
        return result


@dataclass(frozen=True)
class LatencyStats:
    """遅延の統計量（単位はms）。"""

    count: int
    mean: float
    std: float
    median: float
    p95: float
    p99: float
    max: float
    min: float


def compute_stats(latencies_ms: list[float]) -> LatencyStats:
    """遅延の統計量を求める。サンプルが0件ならValueErrorを送出する。

    標準偏差は、nで割る母標準偏差（numpy.stdの既定、ddof=0）である。
    1本の録画で数千のサンプルがあり、n−1で割る標本標準偏差との違いは無視できるので、numpyの既定のままにしている。
    中央値・p95・p99は、numpy.percentileの既定の方法（線形補間）で求める。
    """
    if not latencies_ms:
        raise ValueError("サンプルが0件のため、統計量を求められない")
    a = np.asarray(latencies_ms, dtype=float)
    p50, p95, p99 = np.percentile(a, [50, 95, 99])
    return LatencyStats(
        count=len(a),
        mean=float(a.mean()),
        std=float(a.std()),
        median=float(p50),
        p95=float(p95),
        p99=float(p99),
        max=float(a.max()),
        min=float(a.min()),
    )
