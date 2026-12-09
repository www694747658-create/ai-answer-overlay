"""本地配置：保存在程序目录下的 config.json。"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

DEFAULTS: dict[str, Any] = {
    "api_key": "",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "hotkey": "F8",
    "capture_scope": "monitor",  # monitor = 悬浮窗所在屏幕，all = 全部屏幕
    "opacity": 1.0,
    "window": {"width": 430, "height": 620, "x": None, "y": None},
}

_ENV_MAP = {
    "ANSWER_OVERLAY_API_KEY": "api_key",
    "ANSWER_OVERLAY_API_BASE": "base_url",
    "ANSWER_OVERLAY_MODEL": "model",
}


def config_path() -> Path:
    override = os.environ.get("ANSWER_OVERLAY_CONFIG")
    return Path(override).expanduser() if override else CONFIG_PATH


def _merge(defaults: dict[str, Any], loaded: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(defaults)
    for key, value in loaded.items():
        if key not in result:
            continue
        if isinstance(result[key], dict) and isinstance(value, dict):
            result[key].update(value)
        else:
            result[key] = value
    return result


def load_config() -> dict[str, Any]:
    path = config_path()
    loaded: dict[str, Any] = {}
    try:
        if path.exists():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                loaded = {}
    except (OSError, ValueError):
        loaded = {}
    cfg = _merge(DEFAULTS, loaded)

    # 环境变量方便测试/无配置文件启动；优先级最高。
    for env_name, key in _ENV_MAP.items():
        value = os.environ.get(env_name)
        if value:
            cfg[key] = value

    try:
        cfg["opacity"] = max(0.7, min(1.0, float(cfg.get("opacity", 1.0))))
    except (TypeError, ValueError):
        cfg["opacity"] = 1.0
    if cfg.get("capture_scope") not in ("monitor", "all"):
        cfg["capture_scope"] = "monitor"
    if cfg.get("hotkey") not in ("F8", "F9", "F10"):
        cfg["hotkey"] = "F8"
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = copy.deepcopy(cfg)
    payload["api_key"] = str(payload.get("api_key", "")).strip()
    payload["base_url"] = str(payload.get("base_url", "")).strip().rstrip("/")
    payload["model"] = str(payload.get("model", "deepseek-chat")).strip()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
