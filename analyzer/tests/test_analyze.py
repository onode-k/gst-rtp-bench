"""g2g_analyze.py（QRコードの読み取り、動画の処理、CLI）のテスト。"""

import csv

import cv2
import numpy as np
import pytest

from g2g_analyze import main, read_qr_texts
from synth import frame_with_qrs, payload, write_video

# ---- read_qr_texts ----

TWO = [payload(10, 1793462457809), payload(3, 1793462457692)]


def test_read_two_qrs():
    assert sorted(read_qr_texts(frame_with_qrs(TWO))) == sorted(TWO)


def test_read_grayscale_image():
    gray = cv2.cvtColor(frame_with_qrs(TWO), cv2.COLOR_BGR2GRAY)
    assert sorted(read_qr_texts(gray)) == sorted(TWO)


def test_read_blurred():
    img = cv2.GaussianBlur(frame_with_qrs(TWO), (0, 0), sigmaX=2.0)
    assert sorted(read_qr_texts(img)) == sorted(TWO)


def test_read_noisy():
    rng = np.random.default_rng(0)
    img = frame_with_qrs(TWO).astype(np.int16)
    img += rng.normal(0, 30, img.shape).astype(np.int16)
    img = np.clip(img, 0, 255).astype(np.uint8)
    assert sorted(read_qr_texts(img)) == sorted(TWO)


def test_read_no_qr():
    assert read_qr_texts(frame_with_qrs([])) == []


# ---- main（合成動画を使った結合テスト） ----

# 録画のフレームごとの、画面に写すQRコードの中身・期待する判定結果・期待する遅延
SCENARIO = [
    ([payload(0, 1000), payload(0, 900)], "previous_unknown", None),  # 録画の最初のフレーム
    ([payload(0, 1000), payload(0, 900)], "duplicate", None),         # 録画の重複フレーム
    ([payload(1, 1017), payload(1, 917)], "ok", 100),
    ([payload(2, 1033), payload(1, 917)], "received_repeat", None),   # 受信フレーム1の2回目の表示
    ([payload(3, 1050), payload(2, 933)], "ok", 117),
    ([], "too_few_qr", None),                                         # QRコードが写っていない
    ([payload(5, 1083)], "too_few_qr", None),
    ([payload(6, 1100), payload(3, 950)], "previous_unknown", None),  # 直前のフレームが読めなかった
    ([payload(4, 984), payload(7, 1117)], "ok", 133),                 # タイマー側が右にある
    ([payload(8, 1133), payload(4, 984), payload(0, 900)], "too_many_qr", None),
    ([payload(9, 1150), payload(5, 1150)], "non_positive_latency", None),
    ([payload(0, 5000), payload(9, 4850)], "previous_unknown", None),  # リセット後（フレーム番号0が再び現れる）
    (["hello", payload(1, 5017), payload(10, 4867)], "ok", 150),      # タイマー以外のQRコードが混ざる
    ([payload(2, 5033), payload(11, 4866)], "ok", 167),
]


@pytest.fixture
def scenario_video(tmp_path):
    path = tmp_path / "rec.avi"
    write_video(path, [frame_with_qrs(texts) for texts, _, _ in SCENARIO])
    return path


def test_main_prints_breakdown_and_stats(scenario_video, capsys):
    assert main([str(scenario_video)]) == 0
    out = capsys.readouterr().out
    # 遅延は100, 117, 133, 150, 167。p95の位置は4*0.95 = 3.8番目なので150 + 0.8*17 = 163.6
    # 標準偏差：平均133.4からの差の2乗は1115.56, 268.96, 0.16, 275.56, 1128.96。和2789.2を5で割って557.84、その平方根は23.62
    for line in [
        f"== {scenario_video} ==",
        "録画フレーム数: 14",
        "  採用: 5",
        "  重複: 1",
        "  受信映像が直前と同じ: 1",
        "  直前のフレームが使えない: 3",
        "  QRが足りない: 2",
        "  QRが多すぎる: 1",
        "  遅延が0以下: 1",
        "遅延 [ms] (n=5)",
        "  平均値: 133.4",
        "  標準偏差: 23.6",
        "  中央値: 133.0",
        "  p95: 163.6",
        "  p99: 166.3",
        "  最大値: 167.0",
        "  最小値: 100.0",
    ]:
        assert line in out.splitlines()
    assert "== 全体" not in out  # 録画が1本なら全体は表示しない


def test_main_writes_csv_with_all_frames(scenario_video, tmp_path):
    csv_path = tmp_path / "out.csv"
    assert main([str(scenario_video), "--csv", str(csv_path)]) == 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == len(SCENARIO)
    for i, (row, (_, status, latency)) in enumerate(zip(rows, SCENARIO)):
        assert row["video"] == str(scenario_video)
        assert row["video_frame"] == str(i)
        assert row["status"] == status
        assert row["latency_ms"] == ("" if latency is None else str(latency))

    # 2つ読めたフレームはタイマー側と受信映像側の値を出し、読めなかったフレームは空にする
    keys = ("timer_frame", "timer_ms", "received_frame", "received_ms")
    assert [rows[8][k] for k in keys] == ["7", "1117", "4", "984"]
    assert [rows[1][k] for k in keys] == ["0", "1000", "0", "900"]  # 重複も値は出す
    assert [rows[3][k] for k in keys] == ["2", "1033", "1", "917"]  # 受信映像が直前と同じものも値は出す
    assert [rows[5][k] for k in keys] == ["", "", "", ""]


# 2本目の録画。1本目のSCENARIOと同じタイマーの値を含むが、重複の判定は録画ごとに行うので重複としない
SECOND = [
    ([payload(0, 1000), payload(0, 800)], "previous_unknown", None),
    ([payload(1, 1017), payload(1, 817)], "ok", 200),
    ([payload(2, 1067), payload(2, 834)], "ok", 233),
    ([payload(2, 1067), payload(2, 834)], "duplicate", None),
]


@pytest.fixture
def second_video(tmp_path):
    path = tmp_path / "rec2.avi"
    write_video(path, [frame_with_qrs(texts) for texts, _, _ in SECOND])
    return path


def test_main_prints_each_video_and_overall(scenario_video, second_video, capsys):
    assert main([str(scenario_video), str(second_video)]) == 0
    lines = capsys.readouterr().out.splitlines()
    # 2本目：遅延は200, 233。平均216.5、差の2乗は272.25, 272.25で平均272.25、その平方根は16.5
    i = lines.index(f"== {second_video} ==")
    assert lines[i + 1:i + 9] == [
        "録画フレーム数: 4",
        "  採用: 2",
        "  重複: 1",
        "  受信映像が直前と同じ: 0",
        "  直前のフレームが使えない: 1",
        "  QRが足りない: 0",
        "  QRが多すぎる: 0",
        "  遅延が0以下: 0",
    ]
    assert "  標準偏差: 16.5" in lines[i:]
    # 全体：遅延は100, 117, 133, 150, 167, 200, 233の7件。和1100なので平均1100/7 = 157.14
    # 標準偏差：2乗の平均186056/7 = 26579.43から平均の2乗24693.88を引いて1885.55、その平方根は43.42
    # p95の位置は6*0.95 = 5.7番目なので200 + 0.7*33 = 223.1。p99は5.94番目なので200 + 0.94*33 = 231.02
    j = lines.index("== 全体（録画2本） ==")
    assert lines[j + 1:] == [
        "録画ごとの平均値 [ms]: 133.4 / 216.5",
        "遅延 [ms] (n=7)",
        "  平均値: 157.1",
        "  標準偏差: 43.4",
        "  中央値: 150.0",
        "  p95: 223.1",
        "  p99: 231.0",
        "  最大値: 233.0",
        "  最小値: 100.0",
    ]


def test_main_writes_csv_of_all_videos(scenario_video, second_video, tmp_path):
    csv_path = tmp_path / "out.csv"
    assert main([str(scenario_video), str(second_video), "--csv", str(csv_path)]) == 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == len(SCENARIO) + len(SECOND)
    tail = rows[len(SCENARIO):]
    assert [r["video"] for r in tail] == [str(second_video)] * len(SECOND)
    assert [r["video_frame"] for r in tail] == ["0", "1", "2", "3"]  # 録画ごとに0から数える
    assert [r["status"] for r in tail] == [status for _, status, _ in SECOND]


def test_main_fails_when_one_video_has_no_valid_sample(scenario_video, tmp_path, capsys):
    empty = tmp_path / "empty.avi"
    write_video(empty, [frame_with_qrs([])])
    assert main([str(scenario_video), str(empty)]) == 1
    captured = capsys.readouterr()
    assert f"== {empty} ==" in captured.out.splitlines()  # 内訳は表示する
    assert "== 全体" not in captured.out
    assert f"有効なサンプルが0件のため、統計量を求められない: {empty}" in captured.err


def test_main_fails_when_no_valid_sample(tmp_path, capsys):
    path = tmp_path / "empty.avi"
    write_video(path, [frame_with_qrs([]), frame_with_qrs([payload(1, 1000)])])
    assert main([str(path)]) == 1
    captured = capsys.readouterr()
    assert "  QRが足りない: 2" in captured.out.splitlines()  # 内訳は表示する
    assert "遅延 [ms]" not in captured.out
    assert "有効なサンプルが0件" in captured.err


def test_main_fails_on_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "no_such.mov")]) == 1
    assert "ファイルがない" in capsys.readouterr().err


def test_main_fails_on_non_video_file(tmp_path, capsys):
    path = tmp_path / "not_video.mov"
    path.write_text("this is not a video")
    assert main([str(path)]) == 1
    assert "動画を開けない" in capsys.readouterr().err
