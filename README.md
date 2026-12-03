# GNOME Clipboard Typer (剪贴板模拟打字工具)

这是一个专为 **GNOME 桌面环境（全面支持 Wayland 与 X11）** 打造的剪切板读取与模拟键盘打字工具。

它能够自动读取剪切板（或管道、命令行文本），在倒计时准备后，逐字符模拟键盘敲击输入到当前活动窗口，完美支持**汉字**、**英文**、**数字**、**中英文全半角标点**及**换行符**。

---

## 🌟 核心特性

1. **全面字符支持**：
   - **汉字**：支持简体中文、繁体中文、生僻字、日语、韩语、Emoji 等任意 Unicode 字符。
   - **英文与数字**：支持大小写英文字母（A-Z, a-z）与数字（0-9）。
   - **标点符号**：
     - 中文全角标点：`，。！？；：“”‘’《》【】（）……——、·「」『』` 等；
     - 英文半角标点：`, . ! ? ; : ' " < > [ ] ( ) ` ~ @ # $ % ^ & * - _ = + / \ |` 等。
   - **格式控制**：换行符（Enter）、制表符（Tab）、空格（Space）。

2. **专为 GNOME Wayland & X11 深度优化**：
   - 基于 Linux 内核硬件级虚拟输入（`/dev/uinput`），**完全免除 GNOME RemoteDesktop 烦人的弹窗授权**。
   - 采用 GTK + xclip 双通道剪贴板技术，突破 Wayland 下普通后台程序无法读取剪贴板的限制。
   - 兼容所有目标应用：无论是 GNOME 终端、VS Code、Chrome/Firefox 浏览器、办公套件还是受限的远程桌面/虚拟机。

3. **安全急停与打断机制（ESC 键一键中止）**：
   - 全局监听物理键盘的 <kbd>Esc</kbd> 键；
   - 无论处于启动倒计时阶段，还是打字进行阶段，只要按下 <kbd>Esc</kbd>，程序会在**毫秒级瞬间强行中止打字**，并立即还原原剪贴板内容，杜绝误打、打字失控或在聊天软件中狂发消息的问题！

4. **输入法智能切换与恢复（免拼音候选框干扰）**：
   - 打字开始时自动检测并记录当前输入法（支持 **Fcitx5** 与 **IBus**），瞬间将输入环境切换为**英语（美国）**；
   - 打字完成（或按 <kbd>Esc</kbd> 紧急打断）后，在 `finally` 安全保障下**自动切回原中文输入法**，全程无感、彻底杜绝拼音候选框拦截英文字母按键。

5. **纯外置硬件键盘模拟（零粘贴事件，防作弊防检测）**：
   - 虚拟输入设备在内核中注册为真实的 USB 物理外置键盘（`BUS_USB`）；
   - **完全杜绝 `Ctrl+V` 或剪贴板粘贴**，不触发网页的 `paste`、`beforepaste` 事件，从根源上解决在线考试、面试与受保护网页将输入判定为粘贴作弊的问题；
   - 英文、数字与英文标点直接发送物理硬件扫描码；汉字与中文标点通过外置键盘敲击 Linux/GNOME 标准 Unicode 码点序列（`Ctrl+Shift+U`）敲入。

6. **拟真打字效果与速度微调**：
   - **拟真节奏（Natural Pause）**：在句号、感叹号、问号及段落换行处自动产生逼真的呼吸式停顿，模拟真人打字习惯。
   - **速度调节（Interval & Jitter）**：支持毫秒级打字速度调整与随机时间抖动。

7. **剪贴板保护与自动还原**：
   - 开始打字前自动备份用户剪贴板，打字完成后（或按 Esc 中止时）自动恢复原剪贴板内容。

8. **GNOME 桌面深度集成**：
   - 支持倒计时动态进度条展示；
   - 支持 GNOME 桌面系统气泡通知（`--notify`）；
   - 支持绑定到系统全局快捷键（如 `Super+Alt+V`）。

---

## 📦 安装与环境配置 (Installation)

### 1. 系统依赖安装

工具基于 Linux 内核输入子系统与 GNOME 原生剪贴板通道，推荐通过包管理器安装底层依赖：

```bash
# Ubuntu / Debian (推荐使用 nala，亦可使用 apt)
sudo nala install -y xclip python3-gi gir1.2-gtk-3.0
```

### 2. 配置虚拟键盘与按键监听权限 (免 root 运行)

为了让普通用户权限能够直接访问 `/dev/uinput` 注入按键以及监听物理键盘的 <kbd>Esc</kbd> 紧急打断键，需配置一条 udev 规则：

```bash
# 1. 将当前用户加入 input 用户组
sudo usermod -aG input $USER

# 2. 创建 udev 权限规则
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/99-uinput.rules
echo 'SUBSYSTEM=="input", KERNEL=="event*", MODE="0664"' | sudo tee -a /etc/udev/rules.d/99-uinput.rules

# 3. 重新加载 udev 规则并立即生效
sudo udevadm control --reload-rules && sudo udevadm trigger
```

> **提示**：若当前终端会话组权限尚未刷新，可临时执行 `sudo chmod 0666 /dev/uinput` 或重新登录桌面会话。

### 3. 项目安装

可以通过 `uv`（推荐）或标准 Python 虚拟环境安装：

```bash
# 克隆仓库
git clone https://github.com/aa-ai-tech/gnome-clipboard-typer.git
cd gnome-clipboard-typer

# 使用 uv 创建虚拟环境并安装依赖
uv venv --python /usr/bin/python3 --system-site-packages .venv
uv pip install --python .venv/bin/python evdev

# 赋予入口脚本可执行权限并创建全局软链接
chmod +x gnome-clip-typer
mkdir -p ~/.local/bin
ln -sf $(pwd)/gnome-clip-typer ~/.local/bin/gnome-clip-typer
```

安装完成后，在终端运行以下命令验证环境是否全部就绪：
```bash
gnome-clip-typer --doctor
```

---

## 🚀 快速使用

### 1. 基础用法（直接从剪贴板读取并打字）
复制好文本后，在终端运行：
```bash
gnome-clip-typer
```
默认会在终端开始 3 秒倒计时：
`⏳ 准备打字，请在 3 秒内将焦点切换至目标输入窗口...`
切换到你的目标应用（输入框），倒计时结束后即可看到逐字输入的打字机效果。

### 2. 模拟打字指定文本
```bash
gnome-clip-typer -t "你好，GNOME 2026！这是一段测试文本：ABC 123。"
```

### 3. 从文件或管道读取
```bash
cat article.txt | gnome-clip-typer
# 或者
gnome-clip-typer -f article.txt
```

### 4. 仅分析文本，不执行打字（Dry Run）
```bash
gnome-clip-typer --dry-run
```

### 5. 环境检查与诊断
```bash
gnome-clip-typer --doctor
```

---

## ⌨️ 常用参数说明

| 参数 | 缩写 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `--delay-start` | `-w` | `3.0` | 启动倒计时等待秒数，给用户切换窗口预留时间 |
| `--interval` | `-d` | `35.0` | 字符间基准延迟（毫秒），数值越小打字越快 |
| `--jitter` | `-j` | `10.0` | 延迟随机抖动幅度（毫秒），模拟真实打字波动 |
| `--natural` / `--no-natural` | `-n` | `启用` | 是否在标点和段落处增加拟真人呼吸停顿 |
| `--paste-key` | `-k` | `ctrl-v` | 粘贴快捷键：`ctrl-v`（通用GUI）、`shift-insert`（通用终端）、`ctrl-shift-v`（终端） |
| `--mode` | `-m` | `hardware` | 输入模式：`hardware`（默认，纯外置硬件击键，零粘贴事件防检测）、`paste`（微剪贴板粘贴兼容模式） |
| `--hex-commit` | | `enter` | Unicode Hex 汉字转换提交键：`enter`（默认）或 `space` |
| `--no-switch-im` | | 关闭 | 不自动切换输入法为英语（美国） |
| `--no-restore` | | 还原 | paste 模式下打字结束后不恢复原剪切板内容 |
| `--notify` | | `关闭` | 启用 GNOME 桌面弹窗气泡通知 |
| `--text` | `-t` | 无 | 直接指定要输入的文本，跳过剪贴板 |
| `--doctor` | | | 检查系统环境与权限支持状态 |
| `--setup-shortcut` | | | 显示在 GNOME 中绑定全局快捷键的图文指引 |

---

## 🎯 GNOME 桌面一键全局快捷键设置

配置全局快捷键后，只需选中文字复制（Ctrl+C），切换到目标窗口按下快捷键即可自动模拟打字：

1. 打开系统【**设置**】(Settings)；
2. 导航到【**键盘**】(Keyboard) ➔【**查看及自定义快捷键**】(View and Customize Shortcuts)；
3. 点击最底部的【**自定义快捷键**】(Custom Shortcuts) ➔ 点击【**添加快捷键**】(+)；
4. 填写配置：
   - **名称**：`模拟打字 (Clipboard Typer)`
   - **命令**：`gnome-clip-typer --notify`
   - **快捷键**：按下你喜欢的组合，例如 `Super + Alt + V` 或 `Ctrl + Alt + V`
5. 点击【**添加**】(Add) 保存。
