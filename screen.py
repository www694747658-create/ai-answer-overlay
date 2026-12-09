"""屏幕截图。"""
from __future__ import annotations

import mss
from PIL import Image

from logging_utils import get_logger

log = get_logger("screen")


def _overlaps(a: dict, b: dict) -> bool:
    return not (
        a["left"] + a["width"] <= b["left"]
        or b["left"] + b["width"] <= a["left"]
        or a["top"] + a["height"] <= b["top"]
        or b["top"] + b["height"] <= a["top"]
    )


def pick_monitor(scope: str, anchor: tuple[int, int] | None = None) -> dict:
    """返回 mss 的显示器区域。anchor 是悬浮窗中心点（物理像素）。"""
    with mss.mss() as sct:
        if scope == "all" or len(sct.monitors) <= 2:
            return dict(sct.monitors[0])

        monitors = sct.monitors[1:]
        if anchor:
            point = {
                "left": anchor[0],
                "top": anchor[1],
                "width": 1,
                "height": 1,
            }
            for mon in monitors:
                if _overlaps(point, mon):
                    return dict(mon)
        return dict(sct.monitors[1])


def capture(scope: str = "monitor", anchor: tuple[int, int] | None = None) -> tuple[Image.Image, dict]:
    """截取指定屏幕，返回 RGB 图像与屏幕区域。"""
    monitor = pick_monitor(scope, anchor)
    with mss.mss() as sct:
        shot = sct.grab(monitor)
        image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    log.info("截图完成：scope=%s region=%s size=%sx%s", scope, monitor, image.width, image.height)
    return image, monitor
