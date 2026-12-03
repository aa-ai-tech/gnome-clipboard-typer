"""Typing simulation engine using pure hardware keyboard emulation."""

import random
import threading
import time
from typing import Callable, Optional

from .clipboard import pump_gtk_events, read_clipboard, set_clipboard
from .keyboard import VirtualKeyboard
from .listener import EscInterruptException


class TypingEngine:
    """打字模拟引擎。"""

    def __init__(
        self,
        interval_ms: float = 35.0,
        jitter_ms: float = 10.0,
        natural_pause: bool = True,
        mode: str = "hardware",
        hex_commit: str = "enter",
        paste_key: str = "ctrl-v",
        restore_clipboard: bool = True,
    ):
        """
        :param interval_ms: 字符间基准延迟(毫秒)
        :param jitter_ms: 延迟随机抖动幅度(毫秒)
        :param natural_pause: 是否在标点和段落换行处增加拟真人停顿
        :param mode: "hardware" (默认，纯外置物理键盘硬件模拟，零粘贴事件，防作弊防检测); "paste" (微剪贴板粘贴兼容模式)
        :param hex_commit: 汉字 Unicode Hex 输入提交键 ("enter" 或 "space")
        :param paste_key: 仅在 paste 模式下使用的粘贴快捷键
        :param restore_clipboard: paste 模式下打字完成后是否恢复原剪贴板
        """
        self.interval_ms = interval_ms
        self.jitter_ms = jitter_ms
        self.natural_pause = natural_pause
        self.mode = mode.lower().strip()
        self.hex_commit = hex_commit.lower().strip()
        self.paste_key = paste_key
        self.restore_clipboard = restore_clipboard

    def _calculate_delay(self, char: str) -> float:
        """计算当前字符打完后的停顿时间。"""
        base = self.interval_ms
        if self.jitter_ms > 0:
            delta = random.uniform(-self.jitter_ms, self.jitter_ms)
            base += delta

        delay_sec = max(0.005, base / 1000.0)

        # 拟真停顿增强
        if self.natural_pause:
            if char in ("\n", "。", "！", "？", ".", "!", "?"):
                delay_sec += random.uniform(0.12, 0.25)
            elif char in ("，", "、", "；", "：", ",", ";", ":", "…"):
                delay_sec += random.uniform(0.06, 0.12)
            elif char in (" ", "\t"):
                delay_sec += random.uniform(0.02, 0.05)

        return delay_sec

    def _sleep_with_interrupt(self, duration: float, stop_event: Optional[threading.Event]) -> None:
        """支持 ESC 键毫秒级打断的等待循环。"""
        end = time.time() + duration
        while time.time() < end:
            if stop_event and stop_event.is_set():
                raise EscInterruptException("打字被 ESC 键强制打断")
            pump_gtk_events(0.005)

    def type_text(
        self,
        text: str,
        vk: VirtualKeyboard,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        """
        执行模拟打字输入。
        :param text: 要输入的文本字符串
        :param vk: 虚拟键盘实例
        :param on_progress: 进度回调 (current_index, total_chars, current_char)
        :param stop_event: 用于外部中断打字的事件标志
        """
        if not text:
            return

        original_clip = ""
        # 仅在 paste 模式下需要备份剪贴板；hardware 模式完全不触碰剪贴板
        if self.mode == "paste" and self.restore_clipboard:
            original_clip = read_clipboard()

        total = len(text)
        try:
            for idx, char in enumerate(text, 1):
                if stop_event and stop_event.is_set():
                    raise EscInterruptException("打字被 ESC 键强制打断")

                if on_progress:
                    on_progress(idx, total, char)

                if self.mode == "hardware":
                    # 纯外置硬件键盘击键模式：
                    # 彻底移除剪贴板粘贴操作，避免任何网页触发 paste 检测！
                    vk.type_char_hardware(char, commit_key=self.hex_commit)
                else:
                    # paste 兼容模式
                    if char == "\t":
                        vk.press_tab()
                    else:
                        self._type_char_via_paste(char, vk, stop_event)

                delay = self._calculate_delay(char)
                self._sleep_with_interrupt(delay, stop_event)

        finally:
            if self.mode == "paste" and self.restore_clipboard and original_clip:
                time.sleep(0.02)
                set_clipboard(original_clip)
                pump_gtk_events(0.01)

    def _type_char_via_paste(
        self, char: str, vk: VirtualKeyboard, stop_event: Optional[threading.Event] = None
    ) -> None:
        """通过微剪贴板设置单字并触发粘贴（仅 paste 模式 fallback）。"""
        if stop_event and stop_event.is_set():
            raise EscInterruptException("打字被 ESC 键强制打断")

        set_clipboard(char)
        pump_gtk_events(0.003)
        vk.paste(self.paste_key, hold_sec=0.006)
        pump_gtk_events(0.005)
