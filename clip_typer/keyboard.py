"""Virtual external hardware keyboard injector using Linux /dev/uinput."""

import os
import time
from typing import Dict, List, Optional, Tuple

try:
    import evdev
    from evdev import UInput, ecodes as e
    _EVDEV_AVAILABLE = True
except ImportError:
    _EVDEV_AVAILABLE = False
    e = None


class UInputPermissionError(Exception):
    """Raised when /dev/uinput is inaccessible."""
    pass


# ASCII 字符到 (evdev_keycode, needs_shift) 的映射表
ASCII_KEY_MAP: Dict[str, Tuple[int, bool]] = {}
HEX_KEY_MAP: Dict[str, int] = {}

if _EVDEV_AVAILABLE:
    # 基础字母 (a-z, A-Z)
    for c in "abcdefghijklmnopqrstuvwxyz":
        code = getattr(e, f"KEY_{c.upper()}")
        ASCII_KEY_MAP[c] = (code, False)
        ASCII_KEY_MAP[c.upper()] = (code, True)

    # 数字 (0-9)
    for c in "0123456789":
        code = getattr(e, f"KEY_{c}")
        ASCII_KEY_MAP[c] = (code, False)

    # 常见英文标点与 Shift 上档符号 (标准美式键盘映射)
    _PUNCT_MAP = [
        ('`', e.KEY_GRAVE, False), ('~', e.KEY_GRAVE, True),
        ('!', e.KEY_1, True),      ('@', e.KEY_2, True),
        ('#', e.KEY_3, True),      ('$', e.KEY_4, True),
        ('%', e.KEY_5, True),      ('^', e.KEY_6, True),
        ('&', e.KEY_7, True),      ('*', e.KEY_8, True),
        ('(', e.KEY_9, True),      (')', e.KEY_0, True),
        ('-', e.KEY_MINUS, False), ('_', e.KEY_MINUS, True),
        ('=', e.KEY_EQUAL, False), ('+', e.KEY_EQUAL, True),
        ('[', e.KEY_LEFTBRACE, False), ('{', e.KEY_LEFTBRACE, True),
        (']', e.KEY_RIGHTBRACE, False), ('}', e.KEY_RIGHTBRACE, True),
        ('\\', e.KEY_BACKSLASH, False), ('|', e.KEY_BACKSLASH, True),
        (';', e.KEY_SEMICOLON, False), (':', e.KEY_SEMICOLON, True),
        ("'", e.KEY_APOSTROPHE, False), ('"', e.KEY_APOSTROPHE, True),
        (',', e.KEY_COMMA, False), ('<', e.KEY_COMMA, True),
        ('.', e.KEY_DOT, False), ('>', e.KEY_DOT, True),
        ('/', e.KEY_SLASH, False), ('?', e.KEY_SLASH, True),
        (' ', e.KEY_SPACE, False), ('\t', e.KEY_TAB, False),
        ('\n', e.KEY_ENTER, False),
    ]

    for ch, code, shift in _PUNCT_MAP:
        ASCII_KEY_MAP[ch] = (code, shift)

    # 十六进制按键映射 (用于 Ctrl+Shift+U 输入汉字与 Unicode)
    for c in "0123456789":
        HEX_KEY_MAP[c] = getattr(e, f"KEY_{c}")
    for c in "abcdef":
        HEX_KEY_MAP[c] = getattr(e, f"KEY_{c.upper()}")


class VirtualKeyboard:
    """Linux uinput 硬件级外置 USB 虚拟键盘控制器。"""

    def __init__(self, name: str = "USB Optical Keyboard"):
        if not _EVDEV_AVAILABLE:
            raise RuntimeError("Python evdev 库未安装。")

        if not os.path.exists("/dev/uinput"):
            raise RuntimeError("/dev/uinput 设备节点不存在。请检查内核 uinput 模块是否已加载。")

        if not os.access("/dev/uinput", os.W_OK):
            raise UInputPermissionError(
                "没有访问 /dev/uinput 的权限。\n"
                "请将当前用户加入 input 组并配置 udev 规则：\n"
                "  sudo usermod -aG input $USER\n"
                "  echo 'KERNEL==\"uinput\", SUBSYSTEM==\"misc\", MODE=\"0660\", GROUP=\"input\", OPTIONS+=\"static_node=uinput\", TAG+=\"uaccess\"' | sudo tee /etc/udev/rules.d/99-uinput.rules\n"
                "  sudo udevadm trigger --name-match=uinput"
            )

        # 收集需要支持的所有按键事件
        keys = {
            e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL,
            e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT,
            e.KEY_LEFTALT, e.KEY_RIGHTALT,
            e.KEY_U, e.KEY_V, e.KEY_C, e.KEY_INSERT,
            e.KEY_ENTER, e.KEY_TAB, e.KEY_SPACE, e.KEY_BACKSPACE,
            e.KEY_ESC,
        }
        for code, _ in ASCII_KEY_MAP.values():
            keys.add(code)
        for code in HEX_KEY_MAP.values():
            keys.add(code)

        cap = {e.EV_KEY: list(keys)}
        try:
            # 伪装为标准的 USB 物理外置键盘硬件
            self._ui = UInput(
                cap,
                name=name,
                bustype=e.BUS_USB,
                vendor=0x046d,   # Logitech 常见厂商 ID
                product=0xc31c,  # 常见标准 USB 键盘型号 ID
                version=0x0111,
            )
        except PermissionError:
            raise UInputPermissionError("打开 /dev/uinput 权限不足。")
        except Exception as exc:
            raise RuntimeError(f"创建外置物理键盘设备失败: {exc}")

        # 给内核与 libinput 短暂时间注册外置硬件设备
        time.sleep(0.1)

    def press_key(self, keycode: int, hold_sec: float = 0.006) -> None:
        """按下并释放单个按键。"""
        self._ui.write(e.EV_KEY, keycode, 1)
        self._ui.syn()
        if hold_sec > 0:
            time.sleep(hold_sec)
        self._ui.write(e.EV_KEY, keycode, 0)
        self._ui.syn()

    def press_combo(self, keycodes: List[int], hold_sec: float = 0.006) -> None:
        """顺序按下组合键并逆序释放。"""
        for k in keycodes:
            self._ui.write(e.EV_KEY, k, 1)
        self._ui.syn()

        if hold_sec > 0:
            time.sleep(hold_sec)

        for k in reversed(keycodes):
            self._ui.write(e.EV_KEY, k, 0)
        self._ui.syn()

    def type_ascii_direct(self, char: str, hold_sec: float = 0.006) -> bool:
        """直接通过硬件按键码敲击 ASCII 字符。"""
        if char not in ASCII_KEY_MAP:
            return False
        keycode, needs_shift = ASCII_KEY_MAP[char]
        if needs_shift:
            self.press_combo([e.KEY_LEFTSHIFT, keycode], hold_sec)
        else:
            self.press_key(keycode, hold_sec)
        return True

    def type_unicode_hex(
        self,
        char: str,
        commit_key: str = "enter",
        hold_sec: float = 0.006,
        hex_delay: float = 0.003,
    ) -> None:
        """
        通过 Linux/GNOME 标准 Unicode Hex 输入法（Ctrl+Shift+U）直接敲击输入汉字或全角标点。
        全程由物理外置键盘逐个按键完成，绝对不触发任何剪贴板 paste 事件！
        """
        code_point = ord(char)
        hex_str = f"{code_point:x}"

        # 1. 发送 Ctrl + Shift + U 激活系统的 Unicode 码点输入模式
        self.press_combo([e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_U], hold_sec=hold_sec)
        time.sleep(0.012)

        # 2. 像外置键盘一样逐个键入十六进制数字/字母 (0-9, a-f)
        for h in hex_str:
            code = HEX_KEY_MAP.get(h)
            if code is not None:
                self.press_key(code, hold_sec=hold_sec)
                if hex_delay > 0:
                    time.sleep(hex_delay)

        # 3. 敲击提交键 (Enter 或 Space) 完成汉字转换
        if commit_key.lower() == "space":
            self.press_key(e.KEY_SPACE, hold_sec=hold_sec)
        else:
            self.press_key(e.KEY_ENTER, hold_sec=hold_sec)

        time.sleep(0.01)

    def type_char_hardware(
        self,
        char: str,
        commit_key: str = "enter",
        hold_sec: float = 0.006,
    ) -> None:
        """
        模拟真正的外置物理键盘硬件敲击单个字符。
        - 英文、数字、常见英文标点、空格、换行、Tab：直接通过物理硬件按键输入；
        - 汉字、中文全角标点、特殊符号：通过 Ctrl+Shift+U 硬件击键序列输入。
        """
        if char in ASCII_KEY_MAP:
            self.type_ascii_direct(char, hold_sec=hold_sec)
        else:
            self.type_unicode_hex(char, commit_key=commit_key, hold_sec=hold_sec)

    def paste(self, paste_key: str = "ctrl-v", hold_sec: float = 0.006) -> None:
        """仅在 paste 模式下作为 fallback 使用的系统粘贴快捷键。"""
        mode = paste_key.lower().strip()
        if mode in ("shift-insert", "insert"):
            self.press_combo([e.KEY_LEFTSHIFT, e.KEY_INSERT], hold_sec)
        elif mode in ("ctrl-shift-v", "terminal"):
            self.press_combo([e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_V], hold_sec)
        else:
            self.press_combo([e.KEY_LEFTCTRL, e.KEY_V], hold_sec)

    def press_enter(self) -> None:
        """按 Enter 换行。"""
        self.press_key(e.KEY_ENTER)

    def press_tab(self) -> None:
        """按 Tab。"""
        self.press_key(e.KEY_TAB)

    def press_space(self) -> None:
        """按 Space 空格。"""
        self.press_key(e.KEY_SPACE)

    def close(self) -> None:
        """关闭虚拟键盘设备。"""
        try:
            if self._ui:
                self._ui.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
