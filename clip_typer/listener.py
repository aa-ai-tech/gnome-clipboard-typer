"""Esc key listener to immediately interrupt typing."""

import select
import threading
import time
from typing import Callable, List, Optional

try:
    import evdev
    from evdev import ecodes
    _EVDEV_AVAILABLE = True
except ImportError:
    _EVDEV_AVAILABLE = False


class EscInterruptException(Exception):
    """Raised when the user presses ESC to abort typing."""
    pass


class EscListener:
    """监听物理键盘上的 ESC 按键。"""

    def __init__(self, on_esc_pressed: Callable[[], None]):
        self.on_esc_pressed = on_esc_pressed
        self._stop_listener = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._devices: List[evdev.InputDevice] = []

    def start(self) -> bool:
        """启动后台监听线程。如果成功启动返回 True。"""
        if not _EVDEV_AVAILABLE:
            return False

        try:
            all_paths = evdev.list_devices()
            devices = []
            for path in all_paths:
                try:
                    dev = evdev.InputDevice(path)
                    # 排除自己创建的虚拟键盘
                    if "GNOME-Clip-Typer" in dev.name or "Virtual" in dev.name:
                        continue
                    caps = dev.capabilities()
                    if ecodes.EV_KEY in caps:
                        keys = caps[ecodes.EV_KEY]
                        if ecodes.KEY_ESC in keys:
                            devices.append(dev)
                except Exception:
                    pass

            if not devices:
                return False

            self._devices = devices
            self._stop_listener.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="EscListenerThread")
            self._thread.start()
            return True
        except Exception:
            return False

    def _run_loop(self) -> None:
        """多路复用监听物理键盘事件。"""
        fds = {dev.fd: dev for dev in self._devices}
        while not self._stop_listener.is_set():
            try:
                r, _, _ = select.select(list(fds.keys()), [], [], 0.05)
                for fd in r:
                    dev = fds.get(fd)
                    if not dev:
                        continue
                    for event in dev.read():
                        if event.type == ecodes.EV_KEY and event.code == ecodes.KEY_ESC:
                            # event.value == 1 表示按键按下 (0 为抬起, 2 为长按重复)
                            if event.value in (1, 2):
                                if self.on_esc_pressed:
                                    self.on_esc_pressed()
                                return
            except Exception:
                break

    def stop(self) -> None:
        """停止监听。"""
        self._stop_listener.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.2)
        for dev in self._devices:
            try:
                dev.close()
            except Exception:
                pass
        self._devices.clear()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
