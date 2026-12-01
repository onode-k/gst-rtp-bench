"""GStreamerの`latency`トレーサーのログから、エレメントごとの遅延を集める解析ロジック。

ログは、GST_TRACERS="latency(flags=element)"とGST_DEBUG="GST_TRACER:7"を指定して
gst-launch-1.0を実行したときに出力されるものである。
ファイルの読み込みには依存しないので、ログの行を文字列で渡して単体でテストできる。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# エレメントごとの遅延の行は、次の形式である（GStreamerのplugins/tracers/gstlatency.c）。
#   element-latency, element-id=(string)0x…, element=(string)nvvidconv0, src=(string)src, time=(guint64)1234567, ts=(guint64)…;
# 行の先頭には、GST_DEBUGのログの時刻やスレッドなどが付く。
# パイプライン全体の遅延の行（`latency, …`）と、エレメントが申告する遅延の行（`element-reported-latency, …`）は対象にしない。
# この2種類の行は`element-latency,`を含まず、`element`・`src`・`time`・`ts`のフィールドもそろわないので、どちらの条件でも除外される。
_RECORD_RE = re.compile(r"element-latency,(.*)")
# フィールドは`名前=(型)値`の形式で、値は`,`か`;`で終わる。値に空白などが含まれると`"`で囲まれる。
_FIELD_RE = re.compile(r'\s*([\w-]+)=\([\w]+\)("(?:[^"\\]|\\.)*"|[^,;]*)')


@dataclass(frozen=True)
class ElementLatency:
    """`latency`トレーサーが記録した、エレメントの遅延の1件。"""

    element: str  # エレメントの名前（例：nvvidconv0）
    pad: str  # バッファーを渡したパッドの名前（例：src）
    time_ns: int  # 上流のエレメントがバッファーを渡し始めてから、このエレメントがバッファーを渡し始めるまでの時間
    ts_ns: int  # トレーサーが記録した時刻


def parse_line(line: str) -> ElementLatency | None:
    """ログの1行を解析する。エレメントごとの遅延の行でなければNoneを返す。"""
    m = _RECORD_RE.search(line)
    if m is None:
        return None
    fields = {}
    for name, value in _FIELD_RE.findall(m.group(1)):
        if value.startswith('"'):
            value = value[1:-1]
        fields[name] = value
    try:
        return ElementLatency(
            element=fields["element"],
            pad=fields["src"],
            time_ns=int(fields["time"]),
            ts_ns=int(fields["ts"]),
        )
    except (KeyError, ValueError):
        return None


def group_by_element(
    records: list[ElementLatency], skip_seconds: float = 0.0
) -> dict[tuple[str, str], list[float]]:
    """遅延を、エレメントとパッドの組ごとにまとめる。値は遅延（ms）の一覧である。

    キーの順番は、ログに最初に現れた順である。パイプラインの上流から順に並ぶことが多い。
    skip_secondsを指定すると、最初の記録の時刻から、その秒数より前に記録されたものを除く。
    起動直後は、エンコーダーの初期化などで遅延が一時的に大きくなることがあるためである。
    """
    if not records:
        return {}
    start_ns = min(r.ts_ns for r in records)
    threshold_ns = start_ns + skip_seconds * 1e9
    groups: dict[tuple[str, str], list[float]] = {}
    for r in records:
        if r.ts_ns < threshold_ns:
            continue
        groups.setdefault((r.element, r.pad), []).append(r.time_ns / 1e6)
    return groups
