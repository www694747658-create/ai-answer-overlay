"""答题助手悬浮窗。

流程：F8 / 点击按钮 -> 隐藏悬浮窗 -> 截屏 -> 本地 OCR -> DeepSeek -> 题号与答案。
"""
from __future__ import annotations

import ctypes
import os
import queue
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from typing import Any

import customtkinter as ctk
from PIL import Image

import config
import screen
from ai import AiError, AnswerItem, DeepSeekClient
from hotkey import GlobalHotkey
from logging_utils import get_logger, setup_logging
from ocr import OcrEngine, OcrError, OcrResult

APP_DIR = Path(__file__).resolve().parent
RUNTIME_DIR = APP_DIR / "runtime"
RUNTIME_DIR.mkdir(exist_ok=True)

log = get_logger("app")

FONT_FAMILY = "Microsoft YaHei UI"
TRANSPARENT_KEY = "#010203"

COLORS = {
    "panel": "#12151D",
    "card": "#191E29",
    "card_border": "#272D3C",
    "border": "#242A38",
    "text": "#EEF2FF",
    "muted": "#8B93A7",
    "faint": "#646C80",
    "accent": "#4D6BFE",
    "accent_hover": "#3D5AFE",
    "accent_soft": "#202C55",
    "accent_text": "#A9B8FF",
    "green": "#38D39F",
    "amber": "#F5B84C",
    "red": "#FF6B7A",
    "red_soft": "#3A1D25",
    "button": "#252B39",
    "button_hover": "#303748",
}


def ui_font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)


class SettingsDialog:
    def __init__(self, app: "AnswerOverlay", hint: str = ""):
        self.app = app
        self.win = ctk.CTkToplevel(app)
        self.win.title("设置 · 答题助手")
        self.win.configure(fg_color=COLORS["panel"])
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)
        self.win.transient(app)
        self._original_opacity = float(app.cfg.get("opacity", 1.0))
        self._closed = False

        width, height = 480, 690
        app.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - width) // 2
        y = max(10, app.winfo_rooty() - 20)
        x = max(10, min(x, app.winfo_screenwidth() - width - 10))
        if y + height > app.winfo_screenheight() - 10:
            y = max(10, app.winfo_screenheight() - height - 40)
        self.win.geometry(f"{width}x{height}+{x}+{y}")

        body = ctk.CTkFrame(self.win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=22, pady=(18, 16))

        ctk.CTkLabel(
            body, text="设置", font=ui_font(20, "bold"), text_color=COLORS["text"], anchor="w"
        ).pack(fill="x")
        ctk.CTkLabel(
            body,
            text="配置 DeepSeek API。Key 只保存在本机 config.json，不会上传到别处。",
            font=ui_font(11),
            text_color=COLORS["muted"],
            anchor="w",
            justify="left",
            wraplength=430,
        ).pack(fill="x", pady=(4, 10))

        if hint:
            banner = ctk.CTkFrame(body, fg_color=COLORS["accent_soft"], corner_radius=8)
            banner.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(
                banner,
                text=hint,
                font=ui_font(11),
                text_color=COLORS["accent_text"],
                anchor="w",
                justify="left",
                wraplength=400,
            ).pack(fill="x", padx=10, pady=7)

        # 先占住底部按钮区域，避免被可扩展的表单挤出窗口。
        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x", side="bottom", pady=(10, 0))
        self.test_btn = ctk.CTkButton(
            buttons,
            text="测试连接",
            height=40,
            fg_color=COLORS["button"],
            hover_color=COLORS["button_hover"],
            text_color=COLORS["text"],
            font=ui_font(12),
            command=self._test,
        )
        self.test_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            buttons,
            text="保存",
            height=40,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ui_font(12, "bold"),
            command=self._save,
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

        form = ctk.CTkFrame(body, fg_color="transparent")
        form.pack(fill="both", expand=True)

        # API Key
        self._label(form, "DeepSeek API Key")
        key_row = ctk.CTkFrame(form, fg_color="transparent")
        key_row.pack(fill="x", pady=(4, 2))
        self.key_entry = ctk.CTkEntry(
            key_row,
            height=38,
            show="●",
            placeholder_text="粘贴你的 API Key",
            fg_color="#0D1017",
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ui_font(12),
        )
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.key_entry.insert(0, str(app.cfg.get("api_key", "")))
        self._eye_btn = ctk.CTkButton(
            key_row,
            text="显示",
            width=52,
            height=38,
            fg_color=COLORS["button"],
            hover_color=COLORS["button_hover"],
            text_color=COLORS["muted"],
            font=ui_font(11),
            command=self._toggle_key,
        )
        self._eye_btn.pack(side="left", padx=(8, 0))

        link = ctk.CTkLabel(
            form,
            text="还没有 Key？点此打开 platform.deepseek.com 创建 →",
            font=ui_font(10),
            text_color=COLORS["accent_text"],
            cursor="hand2",
            anchor="w",
        )
        link.pack(fill="x", pady=(2, 10))
        link.bind("<Button-1>", lambda _e: webbrowser.open("https://platform.deepseek.com/api_keys"))

        # API 地址
        self._label(form, "API 地址")
        self.base_entry = ctk.CTkEntry(
            form,
            height=36,
            fg_color="#0D1017",
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ui_font(12),
        )
        self.base_entry.pack(fill="x", pady=(4, 10))
        self.base_entry.insert(0, str(app.cfg.get("base_url", "https://api.deepseek.com")))

        # 模型
        self._label(form, "模型")
        self.model_menu = ctk.CTkOptionMenu(
            form,
            values=["deepseek-chat", "deepseek-reasoner"],
            height=36,
            fg_color="#0D1017",
            button_color=COLORS["button"],
            button_hover_color=COLORS["button_hover"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["card"],
            dropdown_text_color=COLORS["text"],
            font=ui_font(12),
        )
        self.model_menu.pack(fill="x", pady=(4, 2))
        model = str(app.cfg.get("model", "deepseek-chat"))
        if model not in ("deepseek-chat", "deepseek-reasoner"):
            self.model_menu.configure(values=["deepseek-chat", "deepseek-reasoner", model])
        self.model_menu.set(model)
        ctk.CTkLabel(
            form,
            text="deepseek-chat 更快；deepseek-reasoner 更适合复杂计算，但会慢一些。",
            font=ui_font(10),
            text_color=COLORS["faint"],
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        # 快捷键 & 截图范围
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.pack(fill="x", pady=(0, 10))
        row.grid_columnconfigure(0, weight=1)
        row.grid_columnconfigure(1, weight=1)

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.grid(row=0, column=0, sticky="ew", padx=(0, 7))
        self._label(left, "全局快捷键")
        self.hotkey_menu = ctk.CTkOptionMenu(
            left,
            values=["F8", "F9", "F10"],
            height=34,
            fg_color="#0D1017",
            button_color=COLORS["button"],
            button_hover_color=COLORS["button_hover"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["card"],
            dropdown_text_color=COLORS["text"],
            font=ui_font(12),
        )
        self.hotkey_menu.pack(fill="x", pady=(4, 0))
        self.hotkey_menu.set(str(app.cfg.get("hotkey", "F8")))

        right = ctk.CTkFrame(row, fg_color="transparent")
        right.grid(row=0, column=1, sticky="ew", padx=(7, 0))
        self._label(right, "截图范围")
        self.scope_seg = ctk.CTkSegmentedButton(
            right,
            values=["当前屏幕", "全部屏幕"],
            height=34,
            fg_color="#0D1017",
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
            unselected_color="#0D1017",
            unselected_hover_color=COLORS["button"],
            text_color=COLORS["text"],
            font=ui_font(11),
        )
        self.scope_seg.pack(fill="x", pady=(4, 0))
        self.scope_seg.set("全部屏幕" if app.cfg.get("capture_scope") == "all" else "当前屏幕")

        # 透明度
        opacity_row = ctk.CTkFrame(form, fg_color="transparent")
        opacity_row.pack(fill="x", pady=(2, 8))
        self._label(opacity_row, "悬浮窗透明度")
        self.opacity_value = ctk.CTkLabel(
            opacity_row,
            text=f"{int(self._original_opacity * 100)}%",
            font=ui_font(10),
            text_color=COLORS["muted"],
        )
        self.opacity_value.pack(side="right")
        self.opacity_slider = ctk.CTkSlider(
            form,
            from_=0.75,
            to=1.0,
            number_of_steps=10,
            progress_color=COLORS["accent"],
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            fg_color=COLORS["button"],
            command=self._opacity_changed,
        )
        self.opacity_slider.pack(fill="x", pady=(2, 0))
        self.opacity_slider.set(self._original_opacity)

        self.status_label = ctk.CTkLabel(
            form,
            text="",
            font=ui_font(10),
            text_color=COLORS["muted"],
            anchor="w",
            justify="left",
            wraplength=430,
        )
        self.status_label.pack(fill="x", pady=(2, 6))

        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Control-Return>", lambda _e: self._save())
        self.win.after(120, self._focus)

    def _focus(self) -> None:
        if self._closed:
            return
        try:
            self.win.lift()
            self.win.focus_force()
            self.key_entry.focus_set()
        except Exception:
            pass

    def _label(self, master: Any, text: str) -> None:
        ctk.CTkLabel(
            master,
            text=text,
            font=ui_font(11, "bold"),
            text_color=COLORS["muted"],
            anchor="w",
        ).pack(fill="x")

    def _toggle_key(self) -> None:
        if self.key_entry.cget("show"):
            self.key_entry.configure(show="")
            self._eye_btn.configure(text="隐藏")
        else:
            self.key_entry.configure(show="●")
            self._eye_btn.configure(text="显示")

    def _opacity_changed(self, value: float) -> None:
        self.opacity_value.configure(text=f"{int(float(value) * 100)}%")

    def _values(self) -> tuple[str, str, str]:
        return (
            self.key_entry.get().strip(),
            self.base_entry.get().strip().rstrip("/"),
            self.model_menu.get().strip(),
        )

    def _test(self) -> None:
        key, base, model = self._values()
        if not key:
            self._set_status("请先填写 API Key", error=True)
            return
        if not base.startswith(("http://", "https://")):
            self._set_status("API 地址需要以 http:// 或 https:// 开头", error=True)
            return
        self.test_btn.configure(state="disabled", text="连接中…")
        self._set_status("正在连接 DeepSeek…")

        def run() -> None:
            ok, message = DeepSeekClient(key, base, model).test_connection()
            self.app.q.put(("settings_test", (self, ok, message)))

        threading.Thread(target=run, name="test-api", daemon=True).start()

    def test_finished(self, ok: bool, message: str) -> None:
        if self._closed:
            return
        self.test_btn.configure(state="normal", text="测试连接")
        self._set_status(message, error=not ok)

    def _set_status(self, message: str, error: bool = False) -> None:
        if self._closed:
            return
        self.status_label.configure(
            text=message, text_color=COLORS["red"] if error else COLORS["green"]
        )

    def _save(self) -> None:
        key, base, model = self._values()
        if not base.startswith(("http://", "https://")):
            self._set_status("API 地址需要以 http:// 或 https:// 开头", error=True)
            return
        if not model:
            self._set_status("请选择模型", error=True)
            return
        new_cfg = dict(self.app.cfg)
        new_cfg.update(
            {
                "api_key": key,
                "base_url": base,
                "model": model,
                "hotkey": self.hotkey_menu.get(),
                "capture_scope": "all" if self.scope_seg.get() == "全部屏幕" else "monitor",
                "opacity": round(float(self.opacity_slider.get()), 2),
            }
        )
        try:
            config.save_config(new_cfg)
        except OSError as exc:
            self._set_status(f"保存失败：{exc}", error=True)
            return
        self.app.apply_settings(new_cfg)
        if not key:
            self.app.set_status("已保存设置，但还需要填写 API Key", "warn")
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.win.grab_release()
        except Exception:
            pass
        self.win.destroy()
        if getattr(self.app, "settings_dialog", None) is self:
            self.app.settings_dialog = None


class AnswerOverlay(ctk.CTk):
    def __init__(self, cfg: dict[str, Any]):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=TRANSPARENT_KEY)
        self.cfg = cfg
        self.q: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.ocr = OcrEngine()
        self.hotkey: GlobalHotkey | None = None
        self.settings_dialog: SettingsDialog | None = None
        self._busy = False
        self._closing = False
        self._collapsed = False
        self._expanded_height = int(cfg.get("window", {}).get("height", 620))
        self._drag_offset: tuple[int, int] | None = None
        self._drag_save_job: str | None = None
        self.last_ocr_text = ""
        self.last_ocr_result: OcrResult | None = None
        self.last_capture_path = RUNTIME_DIR / "last_capture.png"
        self._busy_progress: ctk.CTkProgressBar | None = None
        self._hotkey_ok = False
        self._aux_windows: list[ctk.CTkToplevel] = []

        self.title("答题助手")
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", float(cfg.get("opacity", 1.0)))
        try:
            self.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
        except Exception:
            log.debug("当前系统不支持透明色键，使用不透明窗口")

        self._init_geometry()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._start_hotkey()
        self._show_idle()
        self._refresh_ready_status()
        self.after(80, self._poll_queue)
        self.after(150, self._start_preload)

        icon_path = APP_DIR / "assets" / "icon.ico"
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

    # ---------- 窗口与布局 ----------
    def _physical_screen(self) -> tuple[int, int]:
        """Tk 在部分高 DPI 环境下报告的是逻辑尺寸，这里取物理像素。"""
        try:
            user32 = ctypes.windll.user32
            width, height = int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
            if width > 0 and height > 0:
                return width, height
        except Exception:
            pass
        return self.winfo_screenwidth(), self.winfo_screenheight()

    def _window_scale(self) -> float:
        try:
            dpi = int(ctypes.windll.user32.GetDpiForWindow(self.winfo_id()))
            if dpi > 0:
                return dpi / 96.0
        except Exception:
            pass
        try:
            return float(ctk.ScalingTracker.get_window_scaling(self))
        except Exception:
            return 1.0

    def _init_geometry(self) -> None:
        win = self.cfg.get("window", {})
        width = max(390, min(560, int(win.get("width") or 430)))
        height = max(480, min(820, int(win.get("height") or 620)))
        self._expanded_height = height
        scale = self._window_scale()
        physical_w = int(round(width * scale))
        physical_h = int(round(height * scale))
        sw, sh = self._physical_screen()
        x = win.get("x")
        y = win.get("y")
        if x is None:
            x = sw - physical_w - 24
        if y is None:
            y = 70
        x = max(-physical_w + 90, min(int(x), sw - 90))
        y = max(0, min(int(y), sh - 100))
        self.geometry(f"{width}x{height}+{x}+{y}")
        self._width = width

    def _build_ui(self) -> None:
        self.shell = ctk.CTkFrame(
            self,
            fg_color=COLORS["panel"],
            corner_radius=18,
            border_width=1,
            border_color=COLORS["card_border"],
        )
        self.shell.pack(fill="both", expand=True)

        # 顶栏
        self.header = ctk.CTkFrame(self.shell, fg_color="transparent", height=52)
        self.header.pack(fill="x", padx=14, pady=(9, 0))
        self.header.pack_propagate(False)

        brand = ctk.CTkFrame(self.header, fg_color="transparent")
        brand.pack(side="left")
        self.logo = ctk.CTkFrame(
            brand,
            width=30,
            height=30,
            corner_radius=9,
            fg_color=COLORS["accent_soft"],
        )
        self.logo.pack(side="left", padx=(0, 9))
        self.logo.pack_propagate(False)
        ctk.CTkLabel(
            self.logo,
            text="答",
            font=ui_font(13, "bold"),
            text_color=COLORS["accent_text"],
        ).place(relx=0.5, rely=0.5, anchor="center")

        text_box = ctk.CTkFrame(brand, fg_color="transparent")
        text_box.pack(side="left")
        self.title_label = ctk.CTkLabel(
            text_box,
            text="答题助手",
            font=ui_font(14, "bold"),
            text_color=COLORS["text"],
            anchor="w",
        )
        self.title_label.pack(anchor="w")
        self.subtitle_label = ctk.CTkLabel(
            text_box,
            text="F8 一键读题",
            font=ui_font(9),
            text_color=COLORS["faint"],
            anchor="w",
        )
        self.subtitle_label.pack(anchor="w")

        self.close_btn = self._header_button(self.header, "×", self.close, hover=COLORS["red_soft"])
        self.close_btn.pack(side="right", padx=(4, 0))
        self.settings_btn = self._header_button(self.header, "⚙", self.open_settings)
        self.settings_btn.pack(side="right", padx=(0, 2))
        self.collapse_btn = self._header_button(self.header, "–", self.toggle_collapse)
        self.collapse_btn.pack(side="right")

        # 底栏
        self.footer = ctk.CTkFrame(self.shell, fg_color="transparent", height=32)
        self.footer.pack(side="bottom", fill="x", padx=14, pady=(0, 9))
        self.footer.pack_propagate(False)
        self.text_btn = ctk.CTkButton(
            self.footer,
            text="查看识别文本",
            height=24,
            width=92,
            fg_color="transparent",
            hover_color=COLORS["button"],
            text_color=COLORS["muted"],
            font=ui_font(10),
            command=self.open_text_viewer,
            state="disabled",
        )
        self.text_btn.pack(side="left")
        self.clear_btn = ctk.CTkButton(
            self.footer,
            text="清空",
            height=24,
            width=48,
            fg_color="transparent",
            hover_color=COLORS["button"],
            text_color=COLORS["faint"],
            font=ui_font(10),
            command=self.clear,
        )
        self.clear_btn.pack(side="right")
        self.footer_hint = ctk.CTkLabel(
            self.footer,
            text="OCR 在本机运行",
            font=ui_font(9),
            text_color=COLORS["faint"],
        )
        self.footer_hint.pack(side="right", padx=(0, 8))

        self.divider = ctk.CTkFrame(self.shell, height=1, fg_color=COLORS["border"], corner_radius=0)
        self.divider.pack(side="bottom", fill="x", padx=14, pady=(0, 0))

        # 主体
        self.body = ctk.CTkFrame(self.shell, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=14, pady=(4, 8))

        self.capture_btn = ctk.CTkButton(
            self.body,
            text="读取题目    F8",
            height=46,
            corner_radius=12,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ui_font(15, "bold"),
            command=self.on_capture,
        )
        self.capture_btn.pack(fill="x", pady=(2, 0))

        status_row = ctk.CTkFrame(self.body, fg_color="transparent", height=22)
        status_row.pack(fill="x", pady=(5, 0))
        self.status_dot = ctk.CTkLabel(
            status_row,
            text="●",
            font=ui_font(8),
            text_color=COLORS["green"],
            width=12,
        )
        self.status_dot.pack(side="left")
        self.status_label = ctk.CTkLabel(
            status_row,
            text="就绪",
            font=ui_font(10),
            text_color=COLORS["muted"],
            anchor="w",
        )
        self.status_label.pack(side="left", padx=(2, 0))
        self.meta_label = ctk.CTkLabel(
            status_row,
            text="",
            font=ui_font(9),
            text_color=COLORS["faint"],
            anchor="e",
        )
        self.meta_label.pack(side="right")

        self.results_wrap = ctk.CTkFrame(self.body, fg_color="transparent")
        self.results_wrap.pack(fill="both", expand=True, pady=(5, 0))
        self.results = ctk.CTkScrollableFrame(
            self.results_wrap,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color="#2A3040",
            scrollbar_button_hover_color="#3A4256",
            label_text="",
        )
        self.results.pack(fill="both", expand=True)

        # 拖动
        for widget in (self.header, brand, self.logo, text_box, self.title_label, self.subtitle_label):
            self._bind_drag(widget)

    def _header_button(self, master: Any, text: str, command: Any, hover: str = COLORS["button"]) -> ctk.CTkButton:
        return ctk.CTkButton(
            master,
            text=text,
            width=27,
            height=27,
            corner_radius=8,
            fg_color="transparent",
            hover_color=hover,
            text_color=COLORS["muted"],
            font=ui_font(15),
            command=command,
        )

    def _bind_drag(self, widget: Any) -> None:
        widget.bind("<Button-1>", self._drag_start)
        widget.bind("<B1-Motion>", self._drag_move)
        widget.bind("<ButtonRelease-1>", self._drag_end)

    def _drag_start(self, event: Any) -> None:
        self._drag_offset = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _drag_move(self, event: Any) -> None:
        if self._drag_offset is None:
            return
        x = event.x_root - self._drag_offset[0]
        y = event.y_root - self._drag_offset[1]
        self.geometry(f"+{x}+{y}")

    def _drag_end(self, _event: Any) -> None:
        self._drag_offset = None
        if self._drag_save_job:
            try:
                self.after_cancel(self._drag_save_job)
            except Exception:
                pass
        self._drag_save_job = self.after(500, self._save_geometry)

    def _save_geometry(self) -> None:
        self._drag_save_job = None
        if self._closing:
            return
        try:
            self.cfg.setdefault("window", {})
            self.cfg["window"].update(
                {
                    "width": self._width,
                    "height": self._expanded_height,
                    "x": self.winfo_x(),
                    "y": self.winfo_y(),
                }
            )
            config.save_config(self.cfg)
        except Exception:
            log.debug("保存窗口位置失败", exc_info=True)

    def toggle_collapse(self) -> None:
        if self._collapsed:
            self._collapsed = False
            self.header.pack_configure(pady=(9, 0))
            self.footer.pack(side="bottom", fill="x", padx=14, pady=(0, 9))
            self.divider.pack(side="bottom", fill="x", padx=14)
            self.body.pack(fill="both", expand=True, padx=14, pady=(4, 8))
            self.geometry(f"{self._width}x{self._expanded_height}+{self.winfo_x()}+{self.winfo_y()}")
            self.collapse_btn.configure(text="–")
            self.subtitle_label.configure(text="F8 一键读题")
        else:
            self._collapsed = True
            self.body.pack_forget()
            self.divider.pack_forget()
            self.footer.pack_forget()
            self.geometry(f"{self._width}x61+{self.winfo_x()}+{self.winfo_y()}")
            self.collapse_btn.configure(text="+")
            self.subtitle_label.configure(text="已收起 · 点击 + 展开")
        self._save_geometry()

    # ---------- 状态 ----------
    def set_status(self, text: str, kind: str = "ok") -> None:
        color = {
            "ok": COLORS["green"],
            "busy": COLORS["amber"],
            "warn": COLORS["amber"],
            "error": COLORS["red"],
            "idle": COLORS["faint"],
        }.get(kind, COLORS["green"])
        try:
            self.status_dot.configure(text_color=color)
            self.status_label.configure(text=text, text_color=COLORS["muted"] if kind == "ok" else color)
        except Exception:
            pass

    def _refresh_ready_status(self) -> None:
        if self._busy:
            return
        if not str(self.cfg.get("api_key", "")).strip():
            self.set_status("需要配置 API Key", "warn")
        elif not self._hotkey_ok:
            self.set_status(f"{self.cfg.get('hotkey', 'F8')} 被占用，请点按钮读题", "warn")
        else:
            self.set_status(f"就绪 · {self.cfg.get('hotkey', 'F8')} 读题", "ok")

    def _clear_results(self) -> None:
        if self._busy_progress is not None:
            try:
                self._busy_progress.stop()
            except Exception:
                pass
            self._busy_progress = None
        for child in self.results.winfo_children():
            child.destroy()
        try:
            self.results._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def _show_idle(self) -> None:
        self._clear_results()
        has_key = bool(str(self.cfg.get("api_key", "")).strip())
        frame = ctk.CTkFrame(self.results, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(34, 10))

        icon = ctk.CTkFrame(
            frame,
            width=58,
            height=58,
            corner_radius=18,
            fg_color=COLORS["accent_soft"],
        )
        icon.pack(pady=(4, 14))
        icon.pack_propagate(False)
        ctk.CTkLabel(
            icon,
            text="AI" if has_key else "KEY",
            font=ui_font(17 if has_key else 13, "bold"),
            text_color=COLORS["accent_text"],
        ).place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            frame,
            text="等待读题" if has_key else "先配置 API Key",
            font=ui_font(15, "bold"),
            text_color=COLORS["text"],
        ).pack()
        ctk.CTkLabel(
            frame,
            text=(
                "按 F8 或点击上方按钮\n自动识别当前屏幕里的题目"
                if has_key
                else "答案由 DeepSeek 生成\nKey 只保存在本机"
            ),
            font=ui_font(11),
            text_color=COLORS["muted"],
            justify="center",
        ).pack(pady=(7, 14))

        if not has_key:
            ctk.CTkButton(
                frame,
                text="去填写 API Key",
                height=34,
                width=140,
                corner_radius=9,
                fg_color=COLORS["accent"],
                hover_color=COLORS["accent_hover"],
                font=ui_font(11, "bold"),
                command=self.open_settings,
            ).pack()
        else:
            ctk.CTkLabel(
                frame,
                text="支持单选 / 多选 / 判断 / 填空 / 简答",
                font=ui_font(9),
                text_color=COLORS["faint"],
            ).pack()

    def _show_busy(self, stage: str) -> None:
        self._clear_results()
        frame = ctk.CTkFrame(self.results, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(42, 10))
        icon = ctk.CTkFrame(
            frame,
            width=54,
            height=54,
            corner_radius=16,
            fg_color=COLORS["accent_soft"],
        )
        icon.pack(pady=(0, 12))
        icon.pack_propagate(False)
        ctk.CTkLabel(
            icon,
            text="AI",
            font=ui_font(16, "bold"),
            text_color=COLORS["accent_text"],
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            frame,
            text="正在读题",
            font=ui_font(14, "bold"),
            text_color=COLORS["text"],
        ).pack()
        self.busy_stage_label = ctk.CTkLabel(
            frame,
            text=stage,
            font=ui_font(10),
            text_color=COLORS["muted"],
            wraplength=320,
            justify="center",
        )
        self.busy_stage_label.pack(pady=(5, 12))
        self._busy_progress = ctk.CTkProgressBar(
            frame,
            width=210,
            height=4,
            mode="indeterminate",
            progress_color=COLORS["accent"],
            fg_color=COLORS["button"],
        )
        self._busy_progress.pack()
        self._busy_progress.start()

    def _update_busy_stage(self, stage: str) -> None:
        try:
            self.busy_stage_label.configure(text=stage)
        except Exception:
            pass
        self.set_status(stage, "busy")

    def _finish_busy(self) -> None:
        self._busy = False
        if self._busy_progress is not None:
            try:
                self._busy_progress.stop()
            except Exception:
                pass
            self._busy_progress = None
        try:
            self.capture_btn.configure(state="normal", text="读取题目    F8")
            self.collapse_btn.configure(state="normal")
        except Exception:
            pass

    def _show_error(self, message: str) -> None:
        self._clear_results()
        frame = ctk.CTkFrame(self.results, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(30, 10))
        icon = ctk.CTkFrame(
            frame,
            width=50,
            height=50,
            corner_radius=15,
            fg_color=COLORS["red_soft"],
        )
        icon.pack(pady=(0, 12))
        icon.pack_propagate(False)
        ctk.CTkLabel(
            icon,
            text="!",
            font=ui_font(20, "bold"),
            text_color=COLORS["red"],
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            frame,
            text="这次没读成功",
            font=ui_font(14, "bold"),
            text_color=COLORS["text"],
        ).pack()
        ctk.CTkLabel(
            frame,
            text=message,
            font=ui_font(10),
            text_color=COLORS["muted"],
            wraplength=330,
            justify="center",
        ).pack(pady=(7, 15))
        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack()
        ctk.CTkButton(
            row,
            text="重试",
            width=88,
            height=32,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ui_font(11, "bold"),
            command=self.on_capture,
        ).pack(side="left", padx=(0, 6))
        if any(word in message for word in ("Key", "API", "余额", "模型", "地址")):
            ctk.CTkButton(
                row,
                text="打开设置",
                width=88,
                height=32,
                fg_color=COLORS["button"],
                hover_color=COLORS["button_hover"],
                text_color=COLORS["text"],
                font=ui_font(11),
                command=self.open_settings,
            ).pack(side="left", padx=(6, 0))

    # ---------- 读题流程 ----------
    def on_capture(self) -> None:
        if self._busy or self._closing:
            return
        if self.settings_dialog is not None:
            try:
                if self.settings_dialog.win.winfo_exists():
                    self.settings_dialog.win.lift()
                    self.set_status("请先关闭设置窗口，再读题", "warn")
                    return
            except Exception:
                self.settings_dialog = None
        for window in list(self._aux_windows):
            try:
                if window.winfo_exists() and window.winfo_ismapped():
                    window.lift()
                    self.set_status("请先关闭「识别文本」窗口，再读题", "warn")
                    return
            except Exception:
                if window in self._aux_windows:
                    self._aux_windows.remove(window)
        if not str(self.cfg.get("api_key", "")).strip():
            self.set_status("请先配置 API Key", "warn")
            self.open_settings("先填写 DeepSeek API Key，就可以开始读题了。")
            return
        if self._collapsed:
            self.toggle_collapse()

        self._busy = True
        self.capture_btn.configure(state="disabled", text="正在读题…")
        self.meta_label.configure(text="")
        self._show_busy("正在截取屏幕…")
        self.set_status("正在截取屏幕…", "busy")
        self.update_idletasks()

        image: Image.Image | None = None
        monitor: dict[str, Any] | None = None
        anchor = (
            self.winfo_rootx() + self.winfo_width() // 2,
            self.winfo_rooty() + self.winfo_height() // 2,
        )
        try:
            # 截图时让悬浮窗完全透明，避免把自己的内容识别进去。
            self.attributes("-alpha", 0.0)
            self.update_idletasks()
            time.sleep(0.16)
            image, monitor = screen.capture(str(self.cfg.get("capture_scope", "monitor")), anchor)
        except Exception as exc:
            log.exception("截屏失败")
            self._finish_busy()
            self._show_error(f"截屏失败：{exc}")
            self.set_status("截屏失败", "error")
            return
        finally:
            try:
                self.attributes("-alpha", float(self.cfg.get("opacity", 1.0)))
                self.lift()
            except Exception:
                pass

        if image is None:
            self._finish_busy()
            self._show_error("没有获取到屏幕画面")
            self.set_status("截屏失败", "error")
            return

        shot_path = self.last_capture_path
        try:
            image.save(shot_path)
        except Exception:
            log.debug("保存截图失败", exc_info=True)

        self._update_busy_stage("正在识别文字…")
        self.set_status("正在识别文字…", "busy")
        client = DeepSeekClient(
            str(self.cfg.get("api_key", "")),
            str(self.cfg.get("base_url", "")),
            str(self.cfg.get("model", "deepseek-chat")),
        )
        threading.Thread(
            target=self._worker,
            args=(image, client),
            name="capture-worker",
            daemon=True,
        ).start()

    def _worker(self, image: Image.Image, client: DeepSeekClient) -> None:
        try:
            if not self.ocr.is_loaded():
                self.q.put(("stage", "首次使用，正在加载文字识别引擎…"))
            ocr_result = self.ocr.recognize(image)
            self.q.put(("ocr_done", ocr_result))
            text = ocr_result.text.strip()
            if not text:
                self.q.put(
                    (
                        "error",
                        "没有识别到文字。请确认题目已显示在屏幕上，或到设置里把截图范围改成「全部屏幕」。",
                    )
                )
                return

            self.q.put(("stage", "正在请 DeepSeek 作答…"))
            started = time.perf_counter()
            items = client.answer(text)
            ai_elapsed = time.perf_counter() - started
            self.q.put(("result", (items, ocr_result, ai_elapsed)))
        except OcrError as exc:
            log.error("OCR 失败：%s", exc)
            self.q.put(("error", str(exc)))
        except AiError as exc:
            log.error("答题失败：%s", exc)
            self.q.put(("error", str(exc)))
        except Exception as exc:  # noqa: BLE001
            log.error("读题线程异常：%s\n%s", exc, traceback.format_exc())
            self.q.put(("error", f"出现未预期的错误：{exc}"))

    def _poll_queue(self) -> None:
        if self._closing:
            return
        try:
            while True:
                event, payload = self.q.get_nowait()
                try:
                    self._handle_event(event, payload)
                except Exception:
                    log.exception("处理事件失败：%s", event)
        except queue.Empty:
            pass
        if not self._closing:
            self.after(70, self._poll_queue)

    def _handle_event(self, event: str, payload: Any) -> None:
        if event == "hotkey":
            self.on_capture()
        elif event == "preload":
            ok, message = payload
            if ok:
                if not self._busy:
                    self._refresh_ready_status()
            else:
                log.error("OCR 预加载失败：%s", message)
                if not self._busy:
                    self.set_status("文字识别组件加载失败，请查看日志", "error")
        elif event == "stage":
            if self._busy:
                self._update_busy_stage(str(payload))
        elif event == "ocr_done":
            ocr_result: OcrResult = payload
            self.last_ocr_result = ocr_result
            self.last_ocr_text = ocr_result.text
            if ocr_result.text.strip():
                self.text_btn.configure(state="normal")
            else:
                self.text_btn.configure(state="disabled")
            self.set_status(f"识别到 {ocr_result.line_count} 行文字，正在作答…", "busy")
        elif event == "result":
            items, ocr_result, ai_elapsed = payload
            self.last_ocr_result = ocr_result
            self.last_ocr_text = ocr_result.text
            if ocr_result.text.strip():
                self.text_btn.configure(state="normal")
            self._finish_busy()
            self._show_results(items)
            self.set_status(f"识别到 {len(items)} 道题", "ok")
            self.meta_label.configure(
                text=f"OCR {ocr_result.elapsed:.1f}s · AI {ai_elapsed:.1f}s"
            )
        elif event == "error":
            self._finish_busy()
            self._show_error(str(payload))
            self.set_status("这次没读成功", "error")
        elif event == "settings_test":
            dialog, ok, message = payload
            try:
                if self.settings_dialog is dialog and dialog.win.winfo_exists():
                    dialog.test_finished(ok, message)
            except Exception:
                pass

    def _push_preload(self, ok: bool, message: str = "") -> None:
        self.q.put(("preload", (ok, message)))

    def _start_preload(self) -> None:
        threading.Thread(target=self._preload_ocr, name="ocr-preload", daemon=True).start()

    def _preload_ocr(self) -> None:
        started = time.perf_counter()
        try:
            self.ocr.load()
            elapsed = time.perf_counter() - started
            log.info("OCR 预加载完成，用时 %.2fs", elapsed)
            self._push_preload(True)
        except Exception as exc:  # noqa: BLE001
            self._push_preload(False, str(exc))

    # ---------- 结果展示 ----------
    def _show_results(self, items: list[AnswerItem]) -> None:
        self._clear_results()
        if not items:
            self._show_error("没有解析出答案")
            return
        for item in items:
            self._make_card(item)
        self.after(50, lambda: self._safe_scroll_top())

    def _safe_scroll_top(self) -> None:
        try:
            self.results._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def _make_card(self, item: AnswerItem) -> None:
        card = ctk.CTkFrame(
            self.results,
            fg_color=COLORS["card"],
            corner_radius=11,
            border_width=1,
            border_color=COLORS["card_border"],
        )
        card.pack(fill="x", pady=(0, 8), padx=(0, 2))

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=11, pady=(9, 0))
        badge_text = f"第 {item.number} 题"
        badge = ctk.CTkLabel(
            top,
            text=badge_text,
            width=max(58, min(120, 30 + len(badge_text) * 11)),
            height=22,
            corner_radius=6,
            fg_color=COLORS["accent_soft"],
            text_color=COLORS["accent_text"],
            font=ui_font(10, "bold"),
        )
        badge.pack(side="left")
        type_label = ctk.CTkLabel(
            top,
            text=item.type,
            font=ui_font(9),
            text_color=COLORS["faint"],
        )
        type_label.pack(side="left", padx=(7, 0))
        copy_btn = ctk.CTkButton(
            top,
            text="复制",
            width=46,
            height=22,
            corner_radius=6,
            fg_color=COLORS["button"],
            hover_color=COLORS["button_hover"],
            text_color=COLORS["muted"],
            font=ui_font(9),
        )
        copy_btn.pack(side="right")
        copy_btn.configure(command=lambda b=copy_btn, i=item: self._copy_answer(b, i))

        answer_font_size = 17 if len(item.answer) <= 60 else 14
        ctk.CTkLabel(
            card,
            text=item.answer,
            font=ui_font(answer_font_size, "bold"),
            text_color=COLORS["text"],
            anchor="w",
            justify="left",
            wraplength=350,
        ).pack(fill="x", padx=12, pady=(8, 2))

        if item.explanation:
            ctk.CTkLabel(
                card,
                text=f"解析：{item.explanation}",
                font=ui_font(10),
                text_color=COLORS["muted"],
                anchor="w",
                justify="left",
                wraplength=345,
            ).pack(fill="x", padx=12, pady=(2, 2))

        if item.question:
            preview = item.question if len(item.question) <= 70 else item.question[:68] + "…"
            ctk.CTkLabel(
                card,
                text=f"题目：{preview}",
                font=ui_font(9),
                text_color=COLORS["faint"],
                anchor="w",
                justify="left",
                wraplength=345,
            ).pack(fill="x", padx=12, pady=(1, 9))
        else:
            ctk.CTkFrame(card, height=6, fg_color="transparent").pack()

    def _copy_answer(self, button: ctk.CTkButton, item: AnswerItem) -> None:
        text = f"第{item.number}题：{item.answer}"
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
        except Exception:
            log.debug("写入剪贴板失败", exc_info=True)
        button.configure(text="已复制", text_color=COLORS["green"])
        self.set_status("答案已复制", "ok")

        def reset_button() -> None:
            try:
                if button.winfo_exists():
                    button.configure(text="复制", text_color=COLORS["muted"])
            except Exception:
                pass

        self.after(1200, reset_button)

    def clear(self) -> None:
        if self._busy:
            return
        self.last_ocr_text = ""
        self.last_ocr_result = None
        self.text_btn.configure(state="disabled")
        self.meta_label.configure(text="")
        self._show_idle()
        self._refresh_ready_status()

    # ---------- 设置 / 文本窗口 ----------
    def open_settings(self, hint: str = "") -> None:
        if self.settings_dialog is not None and self.settings_dialog.win.winfo_exists():
            self.settings_dialog.win.lift()
            self.settings_dialog.win.focus_force()
            return
        self.settings_dialog = SettingsDialog(self, hint)

    def apply_settings(self, new_cfg: dict[str, Any]) -> None:
        old_hotkey = str(self.cfg.get("hotkey", "F8"))
        self.cfg = new_cfg
        try:
            self.attributes("-alpha", float(new_cfg.get("opacity", 1.0)))
        except Exception:
            pass
        if old_hotkey != str(new_cfg.get("hotkey", "F8")):
            self._start_hotkey()
        if not self._busy and not self.last_ocr_text.strip():
            self._show_idle()
        if not self._busy:
            self._refresh_ready_status()
        self.footer_hint.configure(text="OCR 在本机运行")

    def _start_hotkey(self) -> None:
        if self.hotkey is not None:
            self.hotkey.stop()
        self.hotkey = GlobalHotkey(
            str(self.cfg.get("hotkey", "F8")),
            lambda: self.q.put(("hotkey", None)),
        )
        self._hotkey_ok = self.hotkey.start()
        if not self._hotkey_ok:
            self.set_status(f"{self.cfg.get('hotkey', 'F8')} 被占用，请点按钮读题", "warn")

    def open_text_viewer(self) -> None:
        if not self.last_ocr_text.strip():
            self.set_status("还没有识别文本", "warn")
            return
        win = ctk.CTkToplevel(self)
        win.title("识别文本 · 答题助手")
        win.configure(fg_color=COLORS["panel"])
        win.attributes("-topmost", True)
        self._aux_windows.append(win)

        def on_destroy(event: Any) -> None:
            if event.widget is win and win in self._aux_windows:
                self._aux_windows.remove(win)

        win.bind("<Destroy>", on_destroy)
        width, height = 560, 620
        x = self.winfo_rootx() + 30
        y = self.winfo_rooty() + 20
        x = max(10, min(x, self.winfo_screenwidth() - width - 10))
        y = max(10, min(y, self.winfo_screenheight() - height - 40))
        win.geometry(f"{width}x{height}+{x}+{y}")

        header = ctk.CTkFrame(win, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(14, 8))
        ctk.CTkLabel(
            header,
            text="识别文本",
            font=ui_font(16, "bold"),
            text_color=COLORS["text"],
        ).pack(side="left")
        meta = (
            f"{self.last_ocr_result.line_count} 行 · {self.last_ocr_result.elapsed:.1f}s"
            if self.last_ocr_result
            else ""
        )
        ctk.CTkLabel(
            header,
            text=meta,
            font=ui_font(10),
            text_color=COLORS["faint"],
        ).pack(side="left", padx=(10, 0))

        box = ctk.CTkTextbox(
            win,
            fg_color="#0D1017",
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ui_font(12),
            wrap="char",
            corner_radius=8,
        )
        box.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        box.insert("1.0", self.last_ocr_text)
        box.configure(state="disabled")

        buttons = ctk.CTkFrame(win, fg_color="transparent")
        buttons.pack(fill="x", padx=18, pady=(0, 14))

        def copy_all() -> None:
            try:
                self.clipboard_clear()
                self.clipboard_append(self.last_ocr_text)
                self.update_idletasks()
                btn.configure(text="已复制")

                def reset_copy() -> None:
                    try:
                        if win.winfo_exists():
                            btn.configure(text="复制全部")
                    except Exception:
                        pass

                win.after(1200, reset_copy)
            except Exception:
                pass

        btn = ctk.CTkButton(
            buttons,
            text="复制全部",
            width=90,
            height=34,
            fg_color=COLORS["button"],
            hover_color=COLORS["button_hover"],
            text_color=COLORS["text"],
            font=ui_font(11),
            command=copy_all,
        )
        btn.pack(side="left")
        if self.last_capture_path.exists():
            ctk.CTkButton(
                buttons,
                text="打开截图",
                width=90,
                height=34,
                fg_color=COLORS["button"],
                hover_color=COLORS["button_hover"],
                text_color=COLORS["text"],
                font=ui_font(11),
                command=lambda: os.startfile(str(self.last_capture_path)),
            ).pack(side="left", padx=(8, 0))
        ctk.CTkButton(
            buttons,
            text="关闭",
            width=80,
            height=34,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ui_font(11, "bold"),
            command=win.destroy,
        ).pack(side="right")

    # ---------- 生命周期 ----------
    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        if self.hotkey is not None:
            self.hotkey.stop()
        if self.settings_dialog is not None:
            try:
                self.settings_dialog.close()
            except Exception:
                pass
        try:
            self.cfg.setdefault("window", {})
            self.cfg["window"].update(
                {
                    "width": self._width,
                    "height": self._expanded_height,
                    "x": self.winfo_x(),
                    "y": self.winfo_y(),
                }
            )
            config.save_config(self.cfg)
        except Exception:
            log.debug("退出时保存配置失败", exc_info=True)
        self.destroy()


def _acquire_single_instance() -> int | None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    handle = kernel32.CreateMutexW(None, False, "AnswerOverlay_DSH_SingleInstance")
    if not handle:
        return 0
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    return handle


def main() -> int:
    logger = setup_logging()
    if _acquire_single_instance() is None:
        ctypes.windll.user32.MessageBoxW(
            None,
            "答题助手已经在运行。\n\n按 F8 读题，或点击右下角的悬浮窗按钮。",
            "答题助手",
            0x40 | 0x40000,
        )
        return 0

    cfg = config.load_config()
    logger.info("答题助手启动，模型=%s，快捷键=%s", cfg.get("model"), cfg.get("hotkey"))
    try:
        app = AnswerOverlay(cfg)
    except Exception:
        logger.exception("启动失败")
        ctypes.windll.user32.MessageBoxW(
            None,
            "答题助手启动失败，请查看 logs\\app.log。\n\n"
            f"错误信息：{traceback.format_exc(limit=1).strip()}",
            "答题助手",
            0x10 | 0x40000,
        )
        return 1
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
