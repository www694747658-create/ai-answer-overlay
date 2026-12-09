"""屏幕文字识别（RapidOCR / ONNX，本地运行）。"""
from __future__ import annotations

import re
import statistics
import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from logging_utils import get_logger

log = get_logger("ocr")


class OcrError(RuntimeError):
    pass


@dataclass
class OcrLine:
    text: str
    score: float
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def height(self) -> float:
        return max(1.0, self.y1 - self.y0)

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class OcrResult:
    text: str
    lines: list[OcrLine] = field(default_factory=list)
    elapsed: float = 0.0

    @property
    def line_count(self) -> int:
        return len(self.lines)


def _normalise_raw(result: Any) -> list[tuple[Any, str, float]]:
    """兼容 RapidOCR 不同版本的返回格式。"""
    if result is None:
        return []
    # 新版返回对象，带 boxes/txts/scores
    if hasattr(result, "boxes") and hasattr(result, "txts"):
        boxes = result.boxes or []
        txts = result.txts or []
        scores = getattr(result, "scores", None) or [1.0] * len(txts)
        return [(b, t, float(s)) for b, t, s in zip(boxes, txts, scores)]
    items: list[tuple[Any, str, float]] = []
    for item in result:
        if not item or len(item) < 3:
            continue
        box, text, score = item[0], item[1], item[2]
        try:
            items.append((box, str(text), float(score)))
        except (TypeError, ValueError):
            continue
    return items


def _to_line(box: Any, text: str, score: float) -> OcrLine | None:
    try:
        pts = list(box)
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
    except (TypeError, ValueError, IndexError):
        return None
    text = text.strip()
    if not text:
        return None
    return OcrLine(
        text=text,
        score=score,
        x0=min(xs),
        y0=min(ys),
        x1=max(xs),
        y1=max(ys),
    )


def _build_lines(boxes: list[OcrLine]) -> list[list[OcrLine]]:
    """按纵向重叠把文字块聚成行。"""
    lines: list[list[OcrLine]] = []
    for item in sorted(boxes, key=lambda b: (b.cy, b.x0)):
        best: list[OcrLine] | None = None
        best_overlap = 0.0
        for line in lines:
            ly0 = min(b.y0 for b in line)
            ly1 = max(b.y1 for b in line)
            overlap = min(ly1, item.y1) - max(ly0, item.y0)
            ratio = overlap / max(1.0, min(item.height, ly1 - ly0))
            if ratio > best_overlap:
                best_overlap = ratio
                best = line
        if best is not None and best_overlap >= 0.45:
            best.append(item)
        else:
            lines.append([item])

    for line in lines:
        line.sort(key=lambda b: b.x0)
    lines.sort(key=lambda line: (min(b.y0 for b in line), min(b.x0 for b in line)))
    return lines


def _render(lines: list[list[OcrLine]]) -> str:
    heights = [max(b.height for b in line) for line in lines]
    median_h = statistics.median(heights) if heights else 16.0
    parts: list[str] = []
    prev_bottom: float | None = None
    for line in lines:
        top = min(b.y0 for b in line)
        if prev_bottom is not None and top - prev_bottom > median_h * 1.25:
            parts.append("")
        text = " ".join(b.text for b in line)
        parts.append(text)
        prev_bottom = max(b.y1 for b in line)
    return "\n".join(parts).strip()


class OcrEngine:
    def __init__(self) -> None:
        self._engine: Any = None
        self._lock = threading.Lock()
        self._error: str | None = None

    def load(self) -> None:
        with self._lock:
            if self._engine is not None:
                return
            if self._error:
                raise OcrError(self._error)
            try:
                from rapidocr_onnxruntime import RapidOCR

                self._engine = RapidOCR()
                # 先跑一张小图，初始化 ONNX 线程，避免第一次读题额外等 1~2 秒。
                try:
                    warm = Image.new("RGB", (720, 220), "white")
                    draw = ImageDraw.Draw(warm)
                    try:
                        warm_font = ImageFont.load_default(size=32)
                    except TypeError:
                        warm_font = ImageFont.load_default()
                    draw.text((30, 80), "Warm up OCR 12345", fill="black", font=warm_font)
                    warm_arr = np.asarray(warm)[:, :, ::-1].copy()
                    self._engine(warm_arr, use_cls=False)
                except Exception:
                    log.debug("OCR 预热失败（不影响使用）", exc_info=True)
                log.info("OCR 引擎加载完成")
            except Exception as exc:  # noqa: BLE001
                self._error = f"OCR 引擎加载失败：{exc}"
                log.exception("OCR 引擎加载失败")
                raise OcrError(self._error) from exc

    def is_loaded(self) -> bool:
        return self._engine is not None

    def recognize(self, image: Image.Image) -> OcrResult:
        import time

        started = time.perf_counter()
        self.load()
        rgb = image.convert("RGB")
        # RapidOCR/OpenCV 使用 BGR；彩色文字时避免红蓝通道颠倒。
        arr = np.asarray(rgb)[:, :, ::-1].copy()
        try:
            # 屏幕文字都是正向的，关闭方向分类可节省约一半时间。
            raw_result, elapse = self._engine(arr, use_cls=False)
        except Exception as exc:  # noqa: BLE001
            log.exception("OCR 识别失败")
            raise OcrError(f"文字识别失败：{exc}") from exc

        boxes: list[OcrLine] = []
        left_noise_limit = rgb.width * 0.13
        for box, text, score in _normalise_raw(raw_result):
            if score < 0.35:
                continue
            line = _to_line(box, text, score)
            if line is None:
                continue
            # 学习通左侧答题卡里的孤立数字，先按单个文字块丢掉，
            # 否则它会被合并进右侧题干，变成“3 下列哪一项...”。
            if line.x1 <= left_noise_limit and re.fullmatch(r"\d{1,3}[.、]?", line.text):
                continue
            boxes.append(line)

        grouped = _build_lines(boxes)
        text = _render(grouped)
        elapsed = time.perf_counter() - started
        log.info("OCR 完成：%d 行，%.2fs", len(grouped), elapsed)
        return OcrResult(text=text, lines=[b for line in grouped for b in line], elapsed=elapsed)
