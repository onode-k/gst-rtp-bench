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
    ([payload(0, 1000), payload(0, 900)], "ok", 100),
    ([payload(0, 1000), payload(0, 900)], "duplicate", None),       # 録画の重複フレーム
    ([payload(1, 1017), payload(0, 900)], "ok", 117),
    ([], "too_few_qr", None),                                       # QRコードが写っていない
    ([payload(2, 1033)], "too_few_qr", None),
    ([payload(2, 1033), payload(1, 917), payload(0, 900)], "too_many_qr", None),
    ([payload(2, 1033), payload(5, 1033)], "non_positive_latency", None),
    ([payload(1, 917), payload(3, 1050)], "ok", 133),                # タイマー側が右にある
    ([payload(0, 5000), payload(9, 4850)], "ok", 150),               # リセット後（フレーム番号0が再び現れる）
    (["hello", payload(1, 5017), payload(0, 4850)], "ok", 167),      # タイマー以外のQRコードが混ざる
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
    for line in [
        "録画フレーム数: 10",
        "  採用: 5",
        "  重複: 1",
        "  QRが足りない: 2",
        "  QRが多すぎる: 1",
        "  遅延が0以下: 1",
        "遅延 [ms] (n=5)",
        "  平均値: 133.4",
        "  中央値: 133.0",
        "  p95: 163.6",
        "  p99: 166.3",
        "  最大値: 167.0",
        "  最小値: 100.0",
    ]:
        assert line in out.splitlines()


def test_main_writes_csv_with_all_frames(scenario_video, tmp_path):
    csv_path = tmp_path / "out.csv"
    assert main([str(scenario_video), "--csv", str(csv_path)]) == 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == len(SCENARIO)
    for i, (row, (_, status, latency)) in enumerate(zip(rows, SCENARIO)):
        assert row["video_frame"] == str(i)
        assert row["status"] == status
        assert row["latency_ms"] == ("" if latency is None else str(latency))

    # 2つ読めたフレームはタイマー側と受信映像側の値を出し、読めなかったフレームは空にする
    keys = ("timer_frame", "timer_ms", "received_frame", "received_ms")
    assert [rows[7][k] for k in keys] == ["3", "1050", "1", "917"]
    assert [rows[1][k] for k in keys] == ["0", "1000", "0", "900"]  # 重複も値は出す
    assert [rows[3][k] for k in keys] == ["", "", "", ""]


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
