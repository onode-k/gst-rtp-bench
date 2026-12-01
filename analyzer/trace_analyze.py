"""GStreamerの`latency`トレーサーのログから、エレメントごとの遅延の統計量を表示するコマンド。

使い方：python trace_analyze.py <ログファイル>... [--skip-seconds <秒>]

ログは、送信側や受信側のスクリプトを次の環境変数を指定して実行したときに書き出されるものである。
  GST_TRACERS="latency(flags=element)" GST_DEBUG="GST_TRACER:7" GST_DEBUG_FILE=latency.log

ログを複数指定すると、ログごとに統計量を表示する。
ログの解析はtrace_core.pyで、統計量の計算はg2g_core.pyのcompute_statsで行う。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from g2g_core import LatencyStats, compute_stats
from trace_core import ElementLatency, group_by_element, parse_line


def read_records(path: Path) -> list[ElementLatency]:
    """ログファイルを読み、エレメントごとの遅延の行をすべて返す。"""
    with open(path, encoding="utf-8", errors="replace") as f:
        return [r for r in (parse_line(line) for line in f) if r is not None]


def format_stats(s: LatencyStats) -> str:
    """統計量を1行の文字列にする。エレメントの遅延は1ms未満のことが多いので、小数点以下3桁（1µs）まで表示する。"""
    return (
        f"n={s.count} 平均値 {s.mean:.3f} 標準偏差 {s.std:.3f} 中央値 {s.median:.3f} "
        f"p95 {s.p95:.3f} p99 {s.p99:.3f} 最大値 {s.max:.3f} 最小値 {s.min:.3f}"
    )


def main(argv: list[str] | None = None) -> int:
    """コマンドの入口。終了コードを返す（0：成功、1：ファイルがない、またはエレメントごとの遅延の行がないログがある）。"""
    parser = argparse.ArgumentParser(description="`latency`トレーサーのログから、エレメントごとの遅延の統計量を求める")
    parser.add_argument("logs", type=Path, nargs="+", metavar="log", help="`latency`トレーサーのログファイル（複数指定できる）")
    parser.add_argument(
        "--skip-seconds", type=float, default=0.0,
        help="最初の記録から、この秒数より前の記録を除く（既定：0）",
    )
    args = parser.parse_args(argv)

    for log in args.logs:
        if not log.is_file():
            print(f"エラー: ファイルがない: {log}", file=sys.stderr)
            return 1

    status = 0
    for log in args.logs:
        groups = group_by_element(read_records(log), args.skip_seconds)
        print(f"== {log} ==")
        if not groups:
            # 環境変数の指定を忘れると、トレーサーの行が1つもないログになる。
            print(
                f"エラー: エレメントごとの遅延の行がない: {log}"
                '（GST_TRACERS="latency(flags=element)"とGST_DEBUG="GST_TRACER:7"を指定したか確認する）',
                file=sys.stderr,
            )
            status = 1
            continue
        print("エレメントの遅延 [ms]")
        for (element, pad), latencies_ms in groups.items():
            print(f"  {element} ({pad}): {format_stats(compute_stats(latencies_ms))}")
    return status


if __name__ == "__main__":
    sys.exit(main())
