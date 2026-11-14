"""受信PCの画面の録画からG2G遅延を求め、統計量を表示するコマンド。

使い方：python g2g_analyze.py <録画ファイル> [--csv <出力先>]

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

from g2g_core import FrameResult, FrameStatus, LatencyCollector, compute_stats

# 標準出力に表示する、判定結果ごとの名前
STATUS_LABELS = {
    FrameStatus.OK: "採用",
    FrameStatus.DUPLICATE: "重複",
    FrameStatus.TOO_FEW_QR: "QRが足りない",
    FrameStatus.TOO_MANY_QR: "QRが多すぎる",
    FrameStatus.NON_POSITIVE_LATENCY: "遅延が0以下",
}

CSV_HEADER = [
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


def csv_row(video_frame: int, result: FrameResult) -> list[object]:
    """CSVの1行を作る。値がない列は空にする。"""
    t, r = result.timer, result.received
    return [
        video_frame,
        result.status.value,
        "" if t is None else t.frame,
        "" if t is None else t.epoch_ms,
        "" if r is None else r.frame,
        "" if r is None else r.epoch_ms,
        "" if result.latency_ms is None else result.latency_ms,
    ]


def analyze(video: Path, csv_path: Path | None) -> LatencyCollector:
    """録画を1フレームずつ処理する。csv_pathを指定すると、フレームごとの判定結果を書き出す。"""
    collector = LatencyCollector()
    writer = None
    csv_file = None
    try:
        if csv_path is not None:
            csv_file = open(csv_path, "w", newline="", encoding="utf-8")
            writer = csv.writer(csv_file)
            writer.writerow(CSV_HEADER)
        for i, frame in enumerate(iter_video_frames(video)):
            result = collector.add(read_qr_texts(frame))
            if writer is not None:
                writer.writerow(csv_row(i, result))
    finally:
        if csv_file is not None:
            csv_file.close()
    return collector


def print_summary(collector: LatencyCollector) -> None:
    """判定結果の内訳と、遅延の統計量を標準出力に表示する。"""
    total = sum(collector.counts.values())
    print(f"録画フレーム数: {total}")
    for status in FrameStatus:
        print(f"  {STATUS_LABELS[status]}: {collector.counts[status]}")

    if not collector.latencies_ms:
        return
    s = compute_stats(collector.latencies_ms)
    print(f"遅延 [ms] (n={s.count})")
    for label, value in [
        ("平均値", s.mean),
        ("中央値", s.median),
        ("p95", s.p95),
        ("p99", s.p99),
        ("最大値", s.max),
        ("最小値", s.min),
    ]:
        print(f"  {label}: {value:.1f}")


def main(argv: list[str] | None = None) -> int:
    """コマンドの入口。終了コードを返す（0：成功、1：入力エラーまたは有効なサンプルが0件）。"""
    parser = argparse.ArgumentParser(description="録画からG2G遅延の統計量を求める")
    parser.add_argument("video", type=Path, help="受信PCの画面の録画ファイル")
    parser.add_argument("--csv", type=Path, help="録画のフレームごとの判定結果を書き出すCSVファイル")
    args = parser.parse_args(argv)

    # OpenCVは存在しないファイルでも警告を出すだけなので、先に分かりやすいメッセージで止める。
    if not args.video.is_file():
        print(f"エラー: ファイルがない: {args.video}", file=sys.stderr)
        return 1
    try:
        collector = analyze(args.video, args.csv)
    except OSError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    print_summary(collector)
    if not collector.latencies_ms:
        print("エラー: 有効なサンプルが0件のため、統計量を求められない", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
