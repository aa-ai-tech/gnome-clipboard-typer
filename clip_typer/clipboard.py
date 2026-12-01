"""Clipboard helper for GNOME (Wayland & X11)."""

import os
import shutil
import subprocess
import time
from typing import Optional

# 尝试导入 GTK
_GTK_AVAILABLE = False
try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gdk, GLib
    Gtk.init_check(None)
    _GTK_AVAILABLE = True
except Exception:
    _GTK_AVAILABLE = False


def _get_gtk_clipboard_text(timeout: float = 0.5) -> Optional[str]:
    """通过 GTK 接口读取剪贴板。"""
    if not _GTK_AVAILABLE:
        return None
    try:
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        # 先泵送一下当前事件
        ctx = GLib.main_context_default()
        while ctx.pending():
            ctx.iteration(False)
        text = clip.wait_for_text()
        if text:
            return text
    except Exception:
        pass
    return None


def _get_xclip_text(timeout: float = 0.5) -> Optional[str]:
    """通过 xclip 读取剪贴板。"""
    if not shutil.which("xclip"):
        return None
    try:
        res = subprocess.run(
            ["xclip", "-selection", "clipboard", "-o"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if res.returncode == 0:
            return res.stdout
    except Exception:
        pass
    return None


def _get_wl_paste_text(timeout: float = 0.5) -> Optional[str]:
    """通过 wl-paste 读取剪贴板（设置超时防止 Wayland 挂起）。"""
    if not shutil.which("wl-paste"):
        return None
    try:
        res = subprocess.run(
            ["wl-paste", "--no-newline"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if res.returncode == 0:
            return res.stdout
    except Exception:
        pass
    return None


def read_clipboard() -> str:
    """读取当前系统剪贴板文本。"""
    # 策略 1: xclip (在带有 Xwayland 的 GNOME 环境下几乎 100% 瞬发且不锁焦点)
    text = _get_xclip_text(0.3)
    if text:
        return text

    # 策略 2: GTK Clipboard
    text = _get_gtk_clipboard_text(0.3)
    if text:
        return text

    # 策略 3: wl-paste (短超时)
    text = _get_wl_paste_text(0.3)
    if text:
        return text

    return ""


def set_clipboard(text: str) -> bool:
    """设置系统剪贴板文本。"""
    success = False

    # 方式 1: xclip (在后台提供)
    if shutil.which("xclip"):
        try:
            p = subprocess.Popen(
                ["xclip", "-selection", "clipboard"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            p.communicate(input=text.encode("utf-8"), timeout=0.3)
            success = True
        except Exception:
            pass

    # 方式 2: GTK
    if _GTK_AVAILABLE:
        try:
            clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clip.set_text(text, -1)
            ctx = GLib.main_context_default()
            while ctx.pending():
                ctx.iteration(False)
            success = True
        except Exception:
            pass

    # 方式 3: wl-copy (单次或快速执行)
    if not success and shutil.which("wl-copy"):
        try:
            subprocess.run(
                ["wl-copy", "--", text],
                timeout=0.3,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            success = True
        except Exception:
            pass

    return success


def pump_gtk_events(duration: float = 0.005) -> None:
    """处理待处理的 GTK 事件，以便响应外部程序的剪贴板读取请求。"""
    if not _GTK_AVAILABLE:
        time.sleep(duration)
        return
    end = time.time() + duration
    ctx = GLib.main_context_default()
    while time.time() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.001)
