"""Input Method (IME) manager to switch to English (US) during typing and restore afterwards."""

import ast
import shutil
import subprocess
import time
from typing import Optional, Tuple


class InputMethodManager:
    """管理在打字期间自动切换为英语（美国），并在完成后恢复原输入法。"""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._switched = False

        # Fcitx5 状态记录
        self.fcitx5_used = False
        self.original_fcitx5_im: Optional[str] = None
        self.original_fcitx5_state: Optional[str] = None

        # IBus 状态记录
        self.ibus_used = False
        self.original_ibus_engine: Optional[str] = None

        # GNOME GSettings 状态记录
        self.gnome_used = False
        self.original_gnome_index: Optional[int] = None

        # 当前恢复名称描述
        self.original_desc: str = "原输入法"

    def switch_to_english(self) -> Tuple[bool, str]:
        """
        切换当前输入法为英语（美国）。
        返回: (是否发生了实际切换, 原输入法描述文本)
        """
        if not self.enabled or self._switched:
            return False, ""

        switched = False
        desc_parts = []

        # 1. 优先检测 Fcitx5 (当前环境若运行 fcitx5)
        if shutil.which("fcitx5-remote"):
            try:
                # 检查 fcitx5 是否正在运行
                check_res = subprocess.run(["fcitx5-remote", "--check"], capture_output=True, timeout=0.2)
                if check_res.returncode == 0:
                    self.fcitx5_used = True
                    # 获取当前输入法名和状态
                    res_name = subprocess.run(["fcitx5-remote", "-n"], capture_output=True, text=True, timeout=0.2)
                    res_state = subprocess.run(["fcitx5-remote"], capture_output=True, text=True, timeout=0.2)

                    curr_name = res_name.stdout.strip() if res_name.returncode == 0 else ""
                    curr_state = res_state.stdout.strip() if res_state.returncode == 0 else "1"

                    self.original_fcitx5_im = curr_name
                    self.original_fcitx5_state = curr_state

                    if curr_name:
                        desc_parts.append(f"Fcitx5: {curr_name}")

                    # 若当前不是 keyboard-us 或处于激活输入法状态，切换为 keyboard-us 并关闭激活状态
                    if curr_name != "keyboard-us" or curr_state == "2":
                        subprocess.run(["fcitx5-remote", "-s", "keyboard-us"], capture_output=True, timeout=0.2)
                        subprocess.run(["fcitx5-remote", "-c"], capture_output=True, timeout=0.2)
                        switched = True
            except Exception:
                pass

        # 2. 检测原生 IBus
        if not self.fcitx5_used and shutil.which("ibus"):
            try:
                res_engine = subprocess.run(["ibus", "engine"], capture_output=True, text=True, timeout=0.2)
                if res_engine.returncode == 0:
                    curr_engine = res_engine.stdout.strip()
                    if curr_engine and not curr_engine.startswith("Error"):
                        self.ibus_used = True
                        self.original_ibus_engine = curr_engine
                        desc_parts.append(f"IBus: {curr_engine}")
                        if curr_engine != "xkb:us::eng":
                            subprocess.run(["ibus", "engine", "xkb:us::eng"], capture_output=True, timeout=0.2)
                            switched = True
            except Exception:
                pass

        # 3. 检测 GNOME GSettings input-sources
        if shutil.which("gsettings"):
            try:
                res_src = subprocess.run(
                    ["gsettings", "get", "org.gnome.desktop.input-sources", "sources"],
                    capture_output=True,
                    text=True,
                    timeout=0.2,
                )
                res_cur = subprocess.run(
                    ["gsettings", "get", "org.gnome.desktop.input-sources", "current"],
                    capture_output=True,
                    text=True,
                    timeout=0.2,
                )
                if res_src.returncode == 0 and res_cur.returncode == 0:
                    sources_str = res_src.stdout.strip()
                    cur_str = res_cur.stdout.strip()
                    cur_idx = int(cur_str.replace("uint32", "").strip())
                    self.original_gnome_index = cur_idx
                    self.gnome_used = True

                    sources_list = ast.literal_eval(sources_str)
                    us_idx = None
                    for idx, (kind, lang) in enumerate(sources_list):
                        if lang in ("us", "xkb:us::eng", "en"):
                            us_idx = idx
                            break

                    if us_idx is not None and us_idx != cur_idx:
                        subprocess.run(
                            ["gsettings", "set", "org.gnome.desktop.input-sources", "current", str(us_idx)],
                            capture_output=True,
                            timeout=0.2,
                        )
                        switched = True
            except Exception:
                pass

        self._switched = True
        self.original_desc = " / ".join(desc_parts) if desc_parts else "中文输入法"
        if switched:
            time.sleep(0.01)

        return switched, self.original_desc

    def restore_original(self) -> bool:
        """恢复为原本的输入法。"""
        if not self.enabled or not self._switched:
            return False

        restored = False

        # 1. 恢复 Fcitx5
        if self.fcitx5_used and self.original_fcitx5_im:
            try:
                subprocess.run(
                    ["fcitx5-remote", "-s", self.original_fcitx5_im],
                    capture_output=True,
                    timeout=0.2,
                )
                if self.original_fcitx5_state == "2":
                    subprocess.run(["fcitx5-remote", "-o"], capture_output=True, timeout=0.2)
                restored = True
            except Exception:
                pass

        # 2. 恢复 IBus
        if self.ibus_used and self.original_ibus_engine:
            try:
                subprocess.run(
                    ["ibus", "engine", self.original_ibus_engine],
                    capture_output=True,
                    timeout=0.2,
                )
                restored = True
            except Exception:
                pass

        # 3. 恢复 GNOME GSettings
        if self.gnome_used and self.original_gnome_index is not None:
            try:
                subprocess.run(
                    ["gsettings", "set", "org.gnome.desktop.input-sources", "current", str(self.original_gnome_index)],
                    capture_output=True,
                    timeout=0.2,
                )
                restored = True
            except Exception:
                pass

        self._switched = False
        return restored

    def __enter__(self):
        self.switch_to_english()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.restore_original()
