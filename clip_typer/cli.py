"""Command line interface for GNOME Clipboard Typer."""

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time

from .clipboard import read_clipboard
from .keyboard import UInputPermissionError, VirtualKeyboard
from .listener import EscInterruptException, EscListener
from .typer import TypingEngine

# 终端 ANSI 彩色样式
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RED = "\033[91m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


def send_notification(title: str, message: str) -> None:
    """发送 GNOME 桌面通知。"""
    if shutil.which("notify-send"):
        try:
            subprocess.run(
                ["notify-send", "-a", "GNOME-Clip-Typer", "-i", "input-keyboard", title, message],
                check=False,
                timeout=1.0,
            )
        except Exception:
            pass


def print_doctor() -> None:
    """输出系统环境诊断信息。"""
    print(f"\n{BOLD}{CYAN}=== GNOME Clipboard Typer 环境诊断 ==={RESET}\n")

    # 1. 桌面环境
    session_type = os.environ.get("XDG_SESSION_TYPE", "unknown")
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "unknown")
    print(f"• 桌面环境: {BOLD}{desktop}{RESET} (会话类型: {BOLD}{session_type}{RESET})")

    # 2. GNOME Shell 版本
    try:
        res = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=2)
        gs_ver = res.stdout.strip() if res.returncode == 0 else "未知"
    except Exception:
        gs_ver = "无法获取"
    print(f"• GNOME Shell: {gs_ver}")

    # 3. /dev/uinput 状态
    uinput_exists = os.path.exists("/dev/uinput")
    uinput_writable = os.access("/dev/uinput", os.W_OK) if uinput_exists else False

    if uinput_writable:
        print(f"• /dev/uinput: {GREEN}✓ 可用 (拥有读写权限){RESET}")
    elif uinput_exists:
        print(f"• /dev/uinput: {YELLOW}⚠ 存在但无读写权限{RESET} (需要将用户加入 input 组或配置 udev 规则)")
    else:
        print(f"• /dev/uinput: {RED}✗ 不存在{RESET} (请检查内核 uinput 模块)")

    # 4. 键盘监听状态
    listener = EscListener(lambda: None)
    can_listen_esc = listener.start()
    listener.stop()
    if can_listen_esc:
        print(f"• ESC 紧急打断监听: {GREEN}✓ 可用 (支持任意时刻按 ESC 瞬间中止打字){RESET}")
    else:
        print(f"• ESC 紧急打断监听: {YELLOW}⚠ 无法打开物理键盘设备{RESET}")

    # 5. 剪贴板后端诊断
    print("• 剪贴板后端支持:")
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        print(f"  - GTK 3 (原生 Gdk.Clipboard): {GREEN}✓ 可用{RESET}")
    except Exception as e:
        print(f"  - GTK 3: {YELLOW}✗ 不可用 ({e}){RESET}")

    xclip_ok = shutil.which("xclip") is not None
    print(f"  - xclip (Xwayland/X11): {GREEN}✓ 已安装{RESET}" if xclip_ok else f"  - xclip: {DIM}未安装{RESET}")

    wl_paste_ok = shutil.which("wl-paste") is not None
    print(f"  - wl-clipboard (Wayland): {GREEN}✓ 已安装{RESET}" if wl_paste_ok else f"  - wl-clipboard: {DIM}未安装{RESET}")

    # 6. 当前剪贴板读取探测
    current_clip = read_clipboard()
    preview = current_clip[:30].replace("\n", "\\n") + ("..." if len(current_clip) > 30 else "")
    print(f"• 当前剪贴板内容预览: {BOLD}{repr(preview)}{RESET} (共 {len(current_clip)} 个字符)")

    print(f"\n{GREEN}诊断完成。{RESET}\n")


def print_shortcut_help() -> None:
    """输出在 GNOME 设置中绑定全局快捷键的步骤。"""
    print(f"""
{BOLD}{CYAN}=== 如何在 GNOME 桌面绑定全局快捷键 ==={RESET}

在 GNOME Wayland 下，推荐配置全局快捷键，复制内容后只需按一下快捷键即可自动开始打字：

1. 打开系统【设置】(Settings)
2. 导航到【键盘】(Keyboard) ->【查看及自定义快捷键】(View and Customize Shortcuts)
3. 点击底部的【自定义快捷键】(Custom Shortcuts) -> 点击【添加快捷键】(+)
4. 填写如下信息：
   • {BOLD}名称 (Name){RESET}: 模拟打字 (Clipboard Typer)
   • {BOLD}命令 (Command){RESET}: {GREEN}gnome-clip-typer --notify{RESET}
   • {BOLD}快捷键 (Shortcut){RESET}: 例如按下 {BOLD}Super + Alt + V{RESET} 或 {BOLD}Ctrl + Alt + V{RESET}
5. 点击【添加】(Add) 保存。

{CYAN}使用与打断说明：{RESET}
• 在任意地方选中文字并复制 (Ctrl+C)；
• 切换到目标输入框（或直接按下绑定的快捷键）；
• 屏幕会弹出系统通知并倒计时 3 秒，随后自动模拟打字输入；
• {BOLD}{RED}若需紧急中止，随时按下键盘左上角的 ESC 键即可瞬间打断！{RESET}
""")


def analyze_text(text: str) -> None:
    """分析文本字符构成并打印统计。"""
    hanzi = 0
    english = 0
    digits = 0
    punct = 0
    whitespace = 0
    others = 0

    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            hanzi += 1
        elif ch.isascii():
            if ch.isalpha():
                english += 1
            elif ch.isdigit():
                digits += 1
            elif ch.isspace():
                whitespace += 1
            else:
                punct += 1
        elif ch in "，。！？；：“”‘’《》【】（）……——、·~`·「」『』":
            punct += 1
        else:
            others += 1

    print(f"\n{BOLD}文本字符统计 (总字数: {len(text)}):{RESET}")
    print(f"  • 汉字: {BOLD}{hanzi}{RESET} 字")
    print(f"  • 英文字母: {BOLD}{english}{RESET} 个")
    print(f"  • 数字: {BOLD}{digits}{RESET} 个")
    print(f"  • 标点符号: {BOLD}{punct}{RESET} 个")
    print(f"  • 空白与换行: {BOLD}{whitespace}{RESET} 个")
    if others > 0:
        print(f"  • 其他特殊字符: {BOLD}{others}{RESET} 个")


def countdown(seconds: float, notify: bool = False, stop_event: Optional[threading.Event] = None) -> bool:
    """终端动态倒计时展示。若被中途打断返回 False，正常完成返回 True。"""
    if seconds <= 0:
        return True

    msg = f"准备打字，请在 {seconds:g} 秒内将焦点切换至目标窗口 (随时按 ESC 中止)..."
    if notify:
        send_notification("准备模拟打字", msg)

    print(f"\n{YELLOW}{BOLD}⏳ {msg}{RESET}")
    start = time.time()
    while True:
        if stop_event and stop_event.is_set():
            sys.stdout.write(f"\r  [{RED}{'█'*20}{RESET}] {RED}{BOLD}倒计时已由 ESC 键中止！          {RESET}\n\n")
            sys.stdout.flush()
            return False

        elapsed = time.time() - start
        remaining = max(0.0, seconds - elapsed)
        if remaining <= 0:
            break
        bar_len = 20
        progress = (seconds - remaining) / seconds
        filled = int(bar_len * progress)
        bar = "█" * filled + "░" * (bar_len - filled)
        sys.stdout.write(f"\r  [{CYAN}{bar}{RESET}] 倒计时: {BOLD}{remaining:4.1f}s{RESET} (按 ESC 退出) ...   ")
        sys.stdout.flush()
        time.sleep(0.04)

    sys.stdout.write(f"\r  [{GREEN}{'█'*20}{RESET}] {GREEN}{BOLD}开始打字！(按 ESC 可随时中止)   {RESET}\n\n")
    sys.stdout.flush()
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="gnome-clip-typer",
        description="读取剪切板并模拟键盘打字的 GNOME 桌面实用工具，支持汉字、英文、数字与中英标点，支持 ESC 键紧急打断。",
    )

    parser.add_argument("-t", "--text", type=str, default=None, help="指定要输入的文本（若不指定则自动读取剪切板）")
    parser.add_argument("-f", "--file", type=str, default=None, help="从指定文件读取要输入的文本")
    parser.add_argument("-w", "--delay-start", type=float, default=3.0, help="开始打字前的准备倒计时秒数（默认 3.0 秒）")
    parser.add_argument("-d", "--interval", type=float, default=35.0, help="字符间基准延迟毫秒（默认 35ms）")
    parser.add_argument("-j", "--jitter", type=float, default=10.0, help="延迟随机抖动毫秒（默认 10ms，模拟自然打字）")
    parser.add_argument("-n", "--natural", action="store_true", default=True, help="在标点和换行处增加拟真人停顿（默认启用）")
    parser.add_argument("--no-natural", action="store_false", dest="natural", help="关闭标点符号自然停顿")
    parser.add_argument(
        "-k", "--paste-key",
        choices=["ctrl-v", "shift-insert", "ctrl-shift-v"],
        default="ctrl-v",
        help="粘贴按键组合：ctrl-v (GUI应用常用), shift-insert (通用终端与编辑器), ctrl-shift-v (终端)",
    )
    parser.add_argument(
        "-m", "--mode",
        choices=["smart", "direct"],
        default="smart",
        help="打字模式：smart (默认，防输入法弹窗混淆，支持任意汉字与标点); direct (ASCII按键优先)",
    )
    parser.add_argument("--no-restore", action="store_false", dest="restore_clipboard", default=True, help="打字结束后不还原原剪切板内容")
    parser.add_argument("--notify", action="store_true", help="发送 GNOME 桌面系统通知")
    parser.add_argument("--dry-run", action="store_true", help="仅分析统计文本内容，不模拟按键输入")
    parser.add_argument("--doctor", action="store_true", help="检查系统环境与权限支持")
    parser.add_argument("--setup-shortcut", action="store_true", help="查看在 GNOME 中绑定全局快捷键的指引")

    args = parser.parse_args()

    if args.doctor:
        print_doctor()
        return 0

    if args.setup_shortcut:
        print_shortcut_help()
        return 0

    # 1. 确定要输入的文本
    text_to_type = ""
    if args.text is not None:
        text_to_type = args.text
    elif args.file is not None:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                text_to_type = f.read()
        except Exception as exc:
            print(f"{RED}读取文件失败: {exc}{RESET}", file=sys.stderr)
            return 1
    elif not sys.stdin.isatty():
        import select
        pipe_data = ""
        try:
            if select.select([sys.stdin], [], [], 0.0)[0]:
                pipe_data = sys.stdin.read()
        except Exception:
            pass

        if pipe_data:
            text_to_type = pipe_data
        else:
            text_to_type = read_clipboard()
    else:
        text_to_type = read_clipboard()

    if not text_to_type:
        print(f"{YELLOW}剪切板为空且未提供输入文本。请先复制一段内容或使用 -t / -f 参数。{RESET}")
        return 0

    # 2. 文本分析与预览
    analyze_text(text_to_type)

    if args.dry_run:
        print(f"\n{CYAN}[Dry Run 模式] 预览前 100 字符:{RESET}\n{text_to_type[:100]}")
        est_time = len(text_to_type) * (args.interval / 1000.0)
        print(f"\n预估打字时间: ~{est_time:.2f} 秒 (模式: {args.mode}, 间隔: {args.interval}ms)")
        return 0

    # 3. 初始化虚拟键盘
    try:
        vk = VirtualKeyboard(name="GNOME-Clip-Typer")
    except UInputPermissionError as uerr:
        print(f"\n{RED}[权限错误] {uerr}{RESET}\n", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"\n{RED}[初始化失败] {exc}{RESET}\n", file=sys.stderr)
        return 1

    # 4. 初始化 ESC 打断监听器
    stop_event = threading.Event()

    def handle_esc_pressed():
        stop_event.set()

    esc_listener = EscListener(on_esc_pressed=handle_esc_pressed)
    listener_active = esc_listener.start()
    if listener_active:
        print(f"{DIM}• ESC 紧急打断监听已就绪：输入过程中可随时按 ESC 键瞬间停止。{RESET}")

    # 5. 倒计时准备
    try:
        countdown_ok = countdown(args.delay_start, notify=args.notify, stop_event=stop_event)
        if not countdown_ok or stop_event.is_set():
            print(f"{YELLOW}已取消打字操作。{RESET}")
            esc_listener.stop()
            vk.close()
            return 0
    except KeyboardInterrupt:
        print(f"\n{YELLOW}操作已被终端取消。{RESET}")
        esc_listener.stop()
        vk.close()
        return 0

    # 6. 进度显示回调
    start_time = time.time()
    term_width = shutil.get_terminal_size((80, 24)).columns

    def on_progress(curr: int, total: int, ch: str) -> None:
        pct = (curr / total) * 100
        bar_len = min(25, max(10, term_width - 45))
        filled = int(bar_len * (curr / total))
        bar = "█" * filled + "░" * (bar_len - filled)
        display_ch = repr(ch)[1:-1]
        if len(display_ch) > 4:
            display_ch = display_ch[:4]
        sys.stdout.write(
            f"\r  [{CYAN}{bar}{RESET}] {pct:5.1f}% ({curr}/{total}) 键入: {BOLD}{display_ch:>4}{RESET} "
        )
        sys.stdout.flush()

    # 7. 开始打字
    engine = TypingEngine(
        interval_ms=args.interval,
        jitter_ms=args.jitter,
        natural_pause=args.natural,
        paste_key=args.paste_key,
        mode=args.mode,
        restore_clipboard=args.restore_clipboard,
    )

    try:
        engine.type_text(text_to_type, vk, on_progress=on_progress, stop_event=stop_event)
        elapsed = time.time() - start_time
        cps = len(text_to_type) / max(0.001, elapsed)
        print(f"\n\n{GREEN}{BOLD}✅ 打字完成！{RESET}")
        print(f"  • 共键入: {BOLD}{len(text_to_type)}{RESET} 字符")
        print(f"  • 耗时: {BOLD}{elapsed:.2f}{RESET} 秒 (平均速度: {cps:.1f} 字/秒)")
        if args.restore_clipboard:
            print(f"  • 剪贴板状态: {CYAN}已恢复原始剪贴板内容{RESET}")
        if args.notify:
            send_notification("打字完成", f"已成功输入 {len(text_to_type)} 字符，耗时 {elapsed:.2f} 秒")
    except EscInterruptException:
        print(f"\n\n{RED}{BOLD}🛑 检测到按下 ESC 键，模拟打字已立即强制中止！{RESET}")
        if args.restore_clipboard:
            print(f"  • 剪贴板状态: {CYAN}原剪贴板内容已安全恢复{RESET}")
        if args.notify:
            send_notification("模拟打字已中止", "检测到按下 ESC 键，输入已强制停止。")
    except KeyboardInterrupt:
        print(f"\n\n{YELLOW}打字被终端中断 (Ctrl+C)。原剪贴板内容已恢复。{RESET}")
    finally:
        esc_listener.stop()
        vk.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
