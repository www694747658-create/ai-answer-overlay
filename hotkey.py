"""全局快捷键：RegisterHotKey + 独立消息循环，不依赖第三方键盘钩子。"""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable

from logging_utils import get_logger

log = get_logger("hotkey")

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_NOREPEAT = 0x4000
HOTKEY_ID = 0xB001
VK = {"F8": 0x77, "F9": 0x78, "F10": 0x79}

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.GetMessageW.restype = ctypes.c_int
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostThreadMessageW.restype = wintypes.BOOL


class GlobalHotkey:
    def __init__(self, name: str, callback: Callable[[], None]):
        self.name = name if name in VK else "F8"
        self.callback = callback
        self.error: str | None = None
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._running = False

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self.error = None
        self._ready.clear()
        self._running = True
        self._thread = threading.Thread(target=self._run, name="hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.5)
        if self.error:
            log.warning("注册快捷键 %s 失败：%s", self.name, self.error)
            return False
        return True

    def _run(self) -> None:
        self._thread_id = _kernel32.GetCurrentThreadId()
        vk = VK.get(self.name, VK["F8"])
        if not _user32.RegisterHotKey(None, HOTKEY_ID, MOD_NOREPEAT, vk):
            code = ctypes.get_last_error()
            self.error = f"快捷键 {self.name} 被其他程序占用（错误码 {code}）"
            self._ready.set()
            return

        self._ready.set()
        log.info("全局快捷键 %s 已注册", self.name)
        msg = wintypes.MSG()
        try:
            while self._running:
                ret = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1:
                    break
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    try:
                        self.callback()
                    except Exception:
                        log.exception("快捷键回调异常")
        finally:
            _user32.UnregisterHotKey(None, HOTKEY_ID)
            log.info("全局快捷键 %s 已注销", self.name)

    def stop(self) -> None:
        self._running = False
        if self._thread_id:
            _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = None
