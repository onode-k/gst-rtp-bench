"""テスト用の合成画像・合成動画を作る関数。

QRコードはzxing-cppで生成する。解析ツール本体と同じライブラリなので、テストのための依存は増えない。
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import zxingcpp

FRAME_W, FRAME_H = 640, 360


def payload(frame: int, epoch_ms: int) -> str:
    """タイマーが表示するQRコードの中身を作る（timer/README.mdの「QRペイロード仕様」）。"""
    return f"G2G,{frame},{epoch_ms}"


def qr_image(text: str, scale: int = 6) -> np.ndarray:
    """QRコードのグレースケール画像を作る。周囲に白い余白（クワイエットゾーン）を4セル分付ける。"""
    img = np.asarray(zxingcpp.create_barcode(text, zxingcpp.QRCode).to_image(scale=scale))
    return cv2.copyMakeBorder(img, 4 * scale, 4 * scale, 4 * scale, 4 * scale,
                              cv2.BORDER_CONSTANT, value=255)


def frame_with_qrs(texts: list[str]) -> np.ndarray:
    """白い背景に、QRコードを左から順に横に並べたBGR画像を作る。"""
    canvas = np.full((FRAME_H, FRAME_W), 255, dtype=np.uint8)
    if texts:
        scale = 6 if len(texts) <= 2 else 4
        x = 10
        for text in texts:
            q = qr_image(text, scale)
            h, w = q.shape
            y = (FRAME_H - h) // 2
            canvas[y:y + h, x:x + w] = q
            x += w + 10
    return cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR)


def write_video(path: Path, frames: list[np.ndarray], fps: float = 30.0) -> None:
    """フレームの一覧をMJPG形式のAVIとして書き出す。

    MJPGはopencv-pythonの配布物に含まれる書き出し機能で扱えるので、環境によらず書き出せる。
    """
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (FRAME_W, FRAME_H))
    assert writer.isOpened(), "テスト用の動画を書き出せない"
    for f in frames:
        writer.write(f)
    writer.release()
