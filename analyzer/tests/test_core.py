"""g2g_core.py（遅延の計算と統計）の単体テスト。"""

import pytest

from g2g_core import (
    FrameStatus,
    LatencyCollector,
    TimerReading,
    compute_stats,
    judge_frame,
    parse_payload,
)


def p(frame: int, epoch_ms: int) -> str:
    return f"G2G,{frame},{epoch_ms}"


# ---- parse_payload ----

def test_parse_payload_reads_frame_and_time():
    assert parse_payload("G2G,4043,1793462457809") == TimerReading(4043, 1793462457809)


@pytest.mark.parametrize("text", [
    "XYZ,1,1000",          # 接頭辞が違う
    "g2g,1,1000",          # 接頭辞の大文字・小文字が違う
    "G2G,1",               # フィールドが足りない
    "G2G,1,1000,5",        # フィールドが多い
    "G2G,a,1000",          # 整数でない
    "G2G,1,10.5",          # 整数でない
    "G2G,-1,1000",         # 負の値
    "G2G,1,-1000",         # 負の値
    "G2G,１,1000",          # 全角数字
    " G2G,1,1000",         # 前後に余分な文字がある
    "",
    "https://example.com",
])
def test_parse_payload_rejects_non_timer_text(text):
    assert parse_payload(text) is None


# ---- judge_frame ----

@pytest.mark.parametrize("texts", [
    [p(10, 1200), p(3, 1100)],  # タイマー側が先
    [p(3, 1100), p(10, 1200)],  # 受信映像側が先
])
def test_judge_frame_treats_later_time_as_timer_regardless_of_order(texts):
    r = judge_frame(texts)
    assert r.status is FrameStatus.OK
    assert r.timer == TimerReading(10, 1200)
    assert r.received == TimerReading(3, 1100)
    assert r.latency_ms == 100


def test_judge_frame_uses_time_not_frame_number_to_pick_timer():
    # リセット直後は、タイマー側の方がフレーム番号が小さくなる
    r = judge_frame([p(500, 1100), p(2, 1200)])
    assert r.timer == TimerReading(2, 1200)
    assert r.latency_ms == 100


@pytest.mark.parametrize("texts", [[], [p(1, 1000)]])
def test_judge_frame_too_few(texts):
    r = judge_frame(texts)
    assert r.status is FrameStatus.TOO_FEW_QR
    assert (r.timer, r.received, r.latency_ms) == (None, None, None)


def test_judge_frame_too_many():
    r = judge_frame([p(1, 1000), p(2, 1017), p(3, 1033)])
    assert r.status is FrameStatus.TOO_MANY_QR
    assert r.latency_ms is None


def test_judge_frame_ignores_non_timer_qr():
    r = judge_frame(["hello", p(10, 1200), "G2G,x,1", p(3, 1100)])
    assert r.status is FrameStatus.OK
    assert r.latency_ms == 100


def test_judge_frame_non_timer_qr_does_not_complete_a_pair():
    r = judge_frame(["hello", p(10, 1200)])
    assert r.status is FrameStatus.TOO_FEW_QR


def test_judge_frame_zero_latency_is_excluded():
    # 同じQRコードが2回読まれた場合など
    r = judge_frame([p(1, 1000), p(1, 1000)])
    assert r.status is FrameStatus.NON_POSITIVE_LATENCY
    assert r.latency_ms is None
    assert r.timer == r.received == TimerReading(1, 1000)


# ---- LatencyCollector ----

def test_collector_keeps_first_of_duplicate_timer_frames():
    c = LatencyCollector()
    assert c.add([p(10, 1200), p(3, 1100)]).status is FrameStatus.OK
    assert c.add([p(10, 1200), p(3, 1100)]).status is FrameStatus.DUPLICATE
    # 受信映像側が違っても、タイマー側が同じなら重複とする（最初のものを残す）
    dup = c.add([p(10, 1200), p(4, 1117)])
    assert dup.status is FrameStatus.DUPLICATE
    assert dup.latency_ms is None
    assert dup.timer == TimerReading(10, 1200)
    assert c.latencies_ms == [100]


def test_collector_treats_same_frame_number_with_different_time_as_new_sample():
    # タイマーをリセットすると、フレーム番号が同じで時刻が違うQRコードが現れる
    c = LatencyCollector()
    c.add([p(0, 1000), p(0, 900)])
    r = c.add([p(0, 5000), p(0, 4850)])
    assert r.status is FrameStatus.OK
    assert c.latencies_ms == [100, 150]


def test_collector_counts_each_status():
    c = LatencyCollector()
    c.add([p(10, 1200), p(3, 1100)])  # OK
    c.add([p(10, 1200), p(3, 1100)])  # DUPLICATE
    c.add([])                          # TOO_FEW_QR
    c.add([p(1, 1)])                   # TOO_FEW_QR
    c.add([p(1, 1), p(2, 2), p(3, 3)])  # TOO_MANY_QR
    c.add([p(1, 1), p(1, 1)])          # NON_POSITIVE_LATENCY
    assert c.counts == {
        FrameStatus.OK: 1,
        FrameStatus.DUPLICATE: 1,
        FrameStatus.TOO_FEW_QR: 2,
        FrameStatus.TOO_MANY_QR: 1,
        FrameStatus.NON_POSITIVE_LATENCY: 1,
    }


def test_collector_excluded_frame_does_not_mark_timer_as_seen():
    # 遅延が0以下で除外したタイマーのフレームは、後で正しく読めたときに採用する
    c = LatencyCollector()
    c.add([p(10, 1200), p(10, 1200)])
    assert c.add([p(10, 1200), p(3, 1100)]).status is FrameStatus.OK


# ---- compute_stats ----
# 期待値は手で計算した値である。numpyで期待値を計算すると、実装と同じ計算をなぞるだけになるためである。

def test_stats_odd_count():
    # 線形補間：p95の位置は(5-1)*0.95 = 3.8番目なので、40 + 0.8*(50-40) = 48
    s = compute_stats([30, 10, 50, 20, 40])  # 並び順によらない
    assert s.count == 5
    assert s.mean == pytest.approx(30)
    # 平均30からの差の2乗は400, 100, 0, 100, 400。和1000を5で割って200、その平方根
    assert s.std == pytest.approx(14.142136)
    assert s.median == pytest.approx(30)
    assert s.p95 == pytest.approx(48)
    assert s.p99 == pytest.approx(49.6)
    assert s.max == 50
    assert s.min == 10


def test_stats_even_count_median_is_midpoint():
    s = compute_stats([10, 20, 30, 40])
    assert s.median == pytest.approx(25)
    assert s.mean == pytest.approx(25)
    # 平均25からの差の2乗は225, 25, 25, 225。和500をn=4で割って125（n−1で割ると166.7）、その平方根
    assert s.std == pytest.approx(11.180340)


def test_stats_single_sample():
    s = compute_stats([117])
    assert s.count == 1
    assert (s.mean, s.median, s.p95, s.p99, s.max, s.min) == (117, 117, 117, 117, 117, 117)
    assert s.std == 0


def test_stats_empty_raises():
    with pytest.raises(ValueError):
        compute_stats([])
