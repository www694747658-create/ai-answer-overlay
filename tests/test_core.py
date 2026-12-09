"""核心逻辑单元测试：python -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from ai import DeepSeekClient, AiError, parse_questions  # noqa: E402
from ocr import OcrLine, _build_lines, _render  # noqa: E402


class ParseQuestionsTest(unittest.TestCase):
    def test_plain_json(self) -> None:
        raw = json.dumps(
            {
                "questions": [
                    {"number": "2", "type": "多选", "question": "Q2", "answer": "A、C", "explanation": "e"},
                    {"number": "1", "type": "单选", "question": "Q1", "answer": "B", "explanation": ""},
                ]
            },
            ensure_ascii=False,
        )
        items = parse_questions(raw)
        self.assertEqual([i.number for i in items], ["1", "2"])
        self.assertEqual(items[0].answer, "B")

    def test_code_fence_and_letter_space(self) -> None:
        raw = """```json
        {"questions":[{"number":"第 1 题","answer":"A. 推翻了清王朝的统治","type":"单选"}]}
        ```"""
        items = parse_questions(raw)
        self.assertEqual(items[0].number, "1")
        self.assertEqual(items[0].answer, "A.推翻了清王朝的统治")

    def test_single_object_and_chinese_keys(self) -> None:
        raw = json.dumps({"题号": "3", "答案": "正确", "解析": "ok"}, ensure_ascii=False)
        items = parse_questions(raw)
        self.assertEqual(items[0].number, "3")
        self.assertEqual(items[0].answer, "正确")

    def test_invalid_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_questions("这不是 JSON")


class EndpointTest(unittest.TestCase):
    def test_endpoint_variants(self) -> None:
        self.assertEqual(
            DeepSeekClient("k", "https://api.deepseek.com", "m")._endpoint(),
            "https://api.deepseek.com/chat/completions",
        )
        self.assertEqual(
            DeepSeekClient("k", "https://api.deepseek.com/v1/", "m")._endpoint(),
            "https://api.deepseek.com/v1/chat/completions",
        )
        self.assertEqual(
            DeepSeekClient("k", "https://api.deepseek.com/chat/completions", "m")._endpoint(),
            "https://api.deepseek.com/chat/completions",
        )

    def test_missing_key(self) -> None:
        with self.assertRaises(AiError):
            DeepSeekClient("", "https://api.deepseek.com", "m")._headers()


class ConfigTest(unittest.TestCase):
    def test_save_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            old = os.environ.get("ANSWER_OVERLAY_CONFIG")
            os.environ["ANSWER_OVERLAY_CONFIG"] = str(path)
            try:
                cfg = config.load_config()
                cfg["api_key"] = "dummy-value"
                cfg["window"]["x"] = 123
                config.save_config(cfg)
                loaded = config.load_config()
                self.assertEqual(loaded["api_key"], "dummy-value")
                self.assertEqual(loaded["window"]["x"], 123)
                self.assertEqual(loaded["model"], "deepseek-chat")
            finally:
                if old is None:
                    os.environ.pop("ANSWER_OVERLAY_CONFIG", None)
                else:
                    os.environ["ANSWER_OVERLAY_CONFIG"] = old


class OcrLayoutTest(unittest.TestCase):
    def test_line_grouping_and_order(self) -> None:
        boxes = [
            OcrLine("B", 0.9, 100, 40, 110, 60),
            OcrLine("A", 0.9, 20, 40, 30, 60),
            OcrLine("第二行", 0.9, 20, 100, 80, 120),
        ]
        lines = _build_lines(boxes)
        self.assertEqual(_render(lines), "A B\n\n第二行")


if __name__ == "__main__":
    unittest.main()
