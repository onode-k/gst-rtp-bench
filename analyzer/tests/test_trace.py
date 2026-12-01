"""trace_core.py（`latency`トレーサーのログの解析）と、trace_analyze.py（CLI）のテスト。"""

import pytest

from trace_analyze import main
from trace_core import ElementLatency, group_by_element, parse_line

# GST_DEBUG_FILEに書き出されるログの行の先頭（時刻、プロセスID、スレッド、レベル、カテゴリ）
PREFIX = "0:00:01.123456789 12345 0x5581a3b2c0 TRACE GST_TRACER :0:: "


def rec(element: str, time_ns: int, ts_ns: int, pad: str = "src") -> str:
    return (
        f"{PREFIX}element-latency, element-id=(string)0x5581a3b2d0, element=(string){element}, "
        f"src=(string){pad}, time=(guint64){time_ns}, ts=(guint64){ts_ns};"
    )


# ---- parse_line ----

def test_parse_line_reads_element_latency():
    assert parse_line(rec("nvvidconv0", 1234567, 9000000000)) == ElementLatency(
        "nvvidconv0", "src", 1234567, 9000000000
    )


def test_parse_line_reads_quoted_value():
    line = (
        'element-latency, element-id=(string)0x1, element=(string)"my conv", '
        "src=(string)src, time=(guint64)5, ts=(guint64)6;"
    )
    assert parse_line(line) == ElementLatency("my conv", "src", 5, 6)


@pytest.mark.parametrize("line", [
    # パイプライン全体の遅延の行
    PREFIX + "latency, src-element-id=(string)0x1, src-element=(string)v4l2src0, src=(string)src, "
    "sink-element-id=(string)0x2, sink-element=(string)udpsink0, sink=(string)sink, "
    "time=(guint64)5, ts=(guint64)6;",
    # エレメントが申告する遅延の行
    PREFIX + "element-reported-latency, element-id=(string)0x1, element=(string)nvvidconv0, "
    "live=(boolean)1, min=(guint64)0, max=(guint64)0, ts=(guint64)6;",
    # timeがない
    PREFIX + "element-latency, element-id=(string)0x1, element=(string)nvvidconv0, src=(string)src, ts=(guint64)6;",
    # timeが整数でない
    PREFIX + "element-latency, element-id=(string)0x1, element=(string)nvvidconv0, src=(string)src, "
    "time=(guint64)abc, ts=(guint64)6;",
    # トレーサー以外のログ
    "0:00:00.000000000 12345 0x1 INFO GST_INIT gst.c:1:init_pre: Initializing GStreamer Core Library",
    "",
])
def test_parse_line_ignores_other_lines(line):
    assert parse_line(line) is None


# ---- group_by_element ----

def test_group_by_element_keeps_first_appearance_order_and_converts_to_ms():
    records = [
        ElementLatency("nvvidconv0", "src", 1_000_000, 1),
        ElementLatency("enc0", "src", 10_000_000, 2),
        ElementLatency("nvvidconv0", "src", 2_500_000, 3),
    ]
    groups = group_by_element(records)
    assert list(groups) == [("nvvidconv0", "src"), ("enc0", "src")]
    assert groups[("nvvidconv0", "src")] == [1.0, 2.5]
    assert groups[("enc0", "src")] == [10.0]


def test_group_by_element_separates_pads():
    records = [
        ElementLatency("tee0", "src_0", 1_000_000, 1),
        ElementLatency("tee0", "src_1", 2_000_000, 2),
    ]
    assert group_by_element(records) == {("tee0", "src_0"): [1.0], ("tee0", "src_1"): [2.0]}


def test_group_by_element_skips_records_before_threshold():
    # 最初の記録は1.0秒。skip_seconds=1.0なら、2.0秒より前（1.0秒と1.5秒）を除く
    records = [
        ElementLatency("a", "src", 1_000_000, 1_000_000_000),
        ElementLatency("a", "src", 2_000_000, 1_500_000_000),
        ElementLatency("a", "src", 3_000_000, 2_000_000_000),
        ElementLatency("a", "src", 4_000_000, 3_000_000_000),
    ]
    assert group_by_element(records, skip_seconds=1.0) == {("a", "src"): [3.0, 4.0]}


def test_group_by_element_empty():
    assert group_by_element([]) == {}


# ---- main ----

def write_log(tmp_path, name, lines):
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_main_prints_stats_per_element(tmp_path, capsys):
    log = write_log(tmp_path, "latency.log", [
        "0:00:00.000000000 12345 0x1 INFO GST_INIT gst.c:1:init_pre: Initializing GStreamer Core Library",
        rec("nvvidconv0", 1_000_000, 1),
        rec("enc0", 10_000_000, 2),
        rec("nvvidconv0", 2_000_000, 3),
        rec("enc0", 14_000_000, 4),
        rec("nvvidconv0", 3_000_000, 5),
    ])
    assert main([str(log)]) == 0
    out = capsys.readouterr().out
    # 期待値は手で計算した値である。
    # nvvidconv0：[1, 2, 3]。標準偏差はsqrt(((1−2)² + 0 + (3−2)²) / 3) = 0.816…。
    #   p95の位置は(3 − 1) × 0.95 = 1.9番目なので2 + 0.9 × 1 = 2.9。p99は2 + 0.98 × 1 = 2.98。
    # enc0：[10, 14]。標準偏差は2。p95は10 + 0.95 × 4 = 13.8、p99は10 + 0.99 × 4 = 13.96。
    assert out == (
        f"== {log} ==\n"
        "エレメントの遅延 [ms]\n"
        "  nvvidconv0 (src): n=3 平均値 2.000 標準偏差 0.816 中央値 2.000 "
        "p95 2.900 p99 2.980 最大値 3.000 最小値 1.000\n"
        "  enc0 (src): n=2 平均値 12.000 標準偏差 2.000 中央値 12.000 "
        "p95 13.800 p99 13.960 最大値 14.000 最小値 10.000\n"
    )


def test_main_skip_seconds(tmp_path, capsys):
    log = write_log(tmp_path, "latency.log", [
        rec("a", 100_000_000, 1_000_000_000),  # 起動直後の大きな遅延（除く）
        rec("a", 1_000_000, 3_000_000_000),
        rec("a", 3_000_000, 4_000_000_000),
    ])
    assert main([str(log), "--skip-seconds", "1"]) == 0
    assert "  a (src): n=2 平均値 2.000 標準偏差 1.000 " in capsys.readouterr().out


def test_main_fails_when_log_has_no_records(tmp_path, capsys):
    good = write_log(tmp_path, "good.log", [rec("a", 1_000_000, 1)])
    empty = write_log(tmp_path, "empty.log", ["no tracer output"])
    assert main([str(good), str(empty)]) == 1
    captured = capsys.readouterr()
    # 行がないログがあっても、ほかのログの結果は表示する
    assert f"== {good} ==\n" in captured.out
    assert "  a (src): n=1 " in captured.out
    assert f"エラー: エレメントごとの遅延の行がない: {empty}" in captured.err


def test_main_fails_when_file_is_missing(tmp_path, capsys):
    assert main([str(tmp_path / "missing.log")]) == 1
    assert "エラー: ファイルがない:" in capsys.readouterr().err
