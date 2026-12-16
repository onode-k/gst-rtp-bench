"""受信PCの画面の録画からG2G遅延を求め、統計量を表示するコマンド。

使い方：python g2g_analyze.py <録画ファイル>... [--csv <出力先>]

録画を複数指定すると、録画ごとの統計量に加えて、全録画のサンプルを合わせた統計量と、録画ごとの平均値の一覧を表示する。
1つのステップを複数回録画し、まとめて集計するためである。

動画のデコードにはOpenCVを、QRコードの読み取りにはzxing-cppを使う。
OpenCVのQR検出器は、ぼかしやノイズの有無で読み取れる割合が大きく変わったため使わない（CLAUDE.mdを参照）。
遅延の計算と統計はg2g_core.pyで行う。
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np
import zxingcpp

from g2g_core import FrameResult, FrameStatus, LatencyCollector, LatencyStats, compute_stats

# 標準出力に表示する、判定結果ごとの名前
STATUS_LABELS = {
    FrameStatus.OK: "採用",
    FrameStatus.DUPLICATE: "重複",
    FrameStatus.RECEIVED_REPEAT: "受信映像が直前と同じ",
    FrameStatus.PREVIOUS_UNKNOWN: "直前のフレームが使えない",
    FrameStatus.TOO_FEW_QR: "QRが足りない",
    FrameStatus.TOO_MANY_QR: "QRが多すぎる",
    FrameStatus.NON_POSITIVE_LATENCY: "遅延が0以下",
}

CSV_HEADER = [
    "video",
    "video_frame",
    "status",
    "timer_frame",
    "timer_ms",
    "received_frame",
    "received_ms",
    "latency_ms",
]


def read_qr_texts(image: np.ndarray) -> list[str]:
    """画像（BGRまたはグレースケール）に写っているQRコードをすべて読み、文字列の一覧を返す。"""
    return [b.text for b in zxingcpp.read_barcodes(image, formats=zxingcpp.QRCode)]


def iter_video_frames(path: Path) -> Iterator[np.ndarray]:
    """動画を先頭から1フレームずつデコードして返す。開けなければOSErrorを送出する。"""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OSError(f"動画を開けない: {path}")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield frame
    finally:
        cap.release()


def csv_row(video: Path, video_frame: int, result: FrameResult) -> list[object]:
    """CSVの1行を作る。値がない列は空にする。"""
    t, r = result.timer, result.received
    return [
        str(video),
        video_frame,
        result.status.value,
        "" if t is None else t.frame,
        "" if t is None else t.epoch_ms,
        "" if r is None else r.frame,
        "" if r is None else r.epoch_ms,
        "" if result.latency_ms is None else result.latency_ms,
    ]


def analyze(videos: list[Path], csv_path: Path | None) -> list[LatencyCollector]:
    """録画を1本ずつ、1フレームずつ処理し、録画ごとのLatencyCollectorを返す。

    重複などの判定は録画ごとに行う。csv_pathを指定すると、全録画のフレームごとの判定結果を1つのCSVに書き出す。
    """
    collectors = []
    writer = None
    csv_file = None
    try:
        if csv_path is not None:
            csv_file = open(csv_path, "w", newline="", encoding="utf-8")
            writer = csv.writer(csv_file)
            writer.writerow(CSV_HEADER)
        for video in videos:
            collector = LatencyCollector()
            for i, frame in enumerate(iter_video_frames(video)):
                result = collector.add(read_qr_texts(frame))
                if writer is not None:
                    writer.writerow(csv_row(video, i, result))
            collectors.append(collector)
    finally:
        if csv_file is not None:
            csv_file.close()
    return collectors


def print_stats(s: LatencyStats) -> None:
    """遅延の統計量を標準出力に表示する。"""
    print(f"遅延 [ms] (n={s.count})")
    for label, value in [
        ("平均値", s.mean),
        ("標準偏差", s.std),
        ("中央値", s.median),
        ("p95", s.p95),
        ("p99", s.p99),
        ("最大値", s.max),
        ("最小値", s.min),
    ]:
        print(f"  {label}: {value:.1f}")


def print_summary(video: Path, collector: LatencyCollector) -> None:
    """1本の録画について、判定結果の内訳と、遅延の統計量を標準出力に表示する。"""
    print(f"== {video} ==")
    total = sum(collector.counts.values())
    print(f"録画フレーム数: {total}")
    for status in FrameStatus:
        print(f"  {STATUS_LABELS[status]}: {collector.counts[status]}")
    if collector.latencies_ms:
        print_stats(compute_stats(collector.latencies_ms))


def print_overall(collectors: list[LatencyCollector]) -> None:
    """全録画のサンプルを合わせた統計量と、録画ごとの平均値の一覧を標準出力に表示する。

    録画ごとの平均値は、結果が録画によってどれだけ変わるか（再現性）の目安にする。
    """
    print(f"== 全体（録画{len(collectors)}本） ==")
    means = [compute_stats(c.latencies_ms).mean for c in collectors]
    print("録画ごとの平均値 [ms]: " + " / ".join(f"{m:.1f}" for m in means))
    print_stats(compute_stats([x for c in collectors for x in c.latencies_ms]))


def main(argv: list[str] | None = None) -> int:
    """コマンドの入口。終了コードを返す（0：成功、1：入力エラーまたは有効なサンプルが0件の録画がある）。"""
    parser = argparse.ArgumentParser(description="録画からG2G遅延の統計量を求める")
    parser.add_argument("videos", type=Path, nargs="+", metavar="video", help="受信PCの画面の録画ファイル（複数指定できる）")
    parser.add_argument("--csv", type=Path, help="録画のフレームごとの判定結果を書き出すCSVファイル")
    args = parser.parse_args(argv)

    # OpenCVは存在しないファイルでも警告を出すだけなので、先に分かりやすいメッセージで止める。
    for video in args.videos:
        if not video.is_file():
            print(f"エラー: ファイルがない: {video}", file=sys.stderr)
            return 1
    try:
        collectors = analyze(args.videos, args.csv)
    except OSError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    for video, collector in zip(args.videos, collectors):
        print_summary(video, collector)
    empty = [v for v, c in zip(args.videos, collectors) if not c.latencies_ms]
    if empty:
        # 0件の録画があると、録画ごとの平均値を並べられず、全体の統計量もその録画を欠いたものになるので、全体は表示しない。
        for video in empty:
            print(f"エラー: 有効なサンプルが0件のため、統計量を求められない: {video}", file=sys.stderr)
        return 1
    if len(collectors) > 1:
        print_overall(collectors)
    return 0


if __name__ == "__main__":
    sys.exit(main())
