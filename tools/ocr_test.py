"""OCR 独立测试：python tools/ocr_test.py [图片路径]"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from ocr import OcrEngine  # noqa: E402


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runtime" / "sample_quiz.png"
    image = Image.open(path)
    engine = OcrEngine()
    started = time.perf_counter()
    result = engine.recognize(image)
    print(f"load+ocr: {time.perf_counter() - started:.2f}s, lines={result.line_count}")
    out = ROOT / "runtime" / "ocr_test.txt"
    out.write_text(result.text, encoding="utf-8")
    print(f"文字已写入：{out}")
    print(result.text)


if __name__ == "__main__":
    main()
