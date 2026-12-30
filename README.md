# 应用时间管家 · App Time Guard

一个面向 Windows 10/11 的「应用使用时间监控 + 超时提醒 + 自动锁定」工具 Demo。单文件 Python 源码、带可视化界面与一只可以摸头的小狗吉祥物 🐶，适合自我管理，也方便打包成免安装 exe 分享给朋友。

![小狗吉祥物](dog_mascot.png)

## 功能特性

- **实时计时**：每秒读取前台窗口进程（`win32gui` + `win32process` + `psutil`），按日历日累计使用时长，仅整分钟写盘，跨天自动重置。
- **超时提醒**：达到每日上限后弹出置顶窗口，显示应用中文名、今日已用时长、随机中文名言（30 条）与第几次超时，并播放 `winsound.MessageBeep`；每天最多提醒 3 次、间隔可配。
- **超时锁定**：超时次数超过阈值后进入锁定状态，后台线程检测到该进程即 `terminate()`，失败则 `kill()`，并弹出「该应用今日已锁定」；次日自动解锁，也可用确认码手动解除。
- **一键导入桌面应用**：点击「导入桌面应用」自动扫描桌面快捷方式与桌面 `.exe`，勾选后批量加入白名单；自动排除自身、Python、系统关键进程、安装包与失效快捷方式，不覆盖已有设置。
- **惯用中文名**：`display_names` 映射 + 常见应用中文名 + exe 版本信息，界面与弹窗显示中文名，底层仍按 `.exe` 进程名精确匹配。
- **趣味元素**：可点击摸头的小狗（随机汪星人语录 + 提示音）、今日概览、心情表情与自律值、状态 emoji、底部小贴士轮播。

## 环境要求

- Windows 10 / 11
- Python 3.9+

```bash
pip install psutil pywin32
```

`tkinter`、`winsound` 为 Python 标准库自带，无需额外安装。

## 快速开始

```bash
# 启动交互控制面板（默认）
python app_time_guard.py

# 仅后台监控，不显示界面
python app_time_guard.py --no-gui

# 查看当日统计
python app_time_guard.py --status

# 主动锁定某个应用（中文名或进程名均可）
python app_time_guard.py --lock 抖音
python app_time_guard.py --lock chrome.exe

# 打开手动解锁窗口
python app_time_guard.py --unlock

# 命令行一键导入桌面应用（默认每项 60 分钟）
python app_time_guard.py --import-desktop
```

首次运行会在脚本同目录生成 `app_guard_config.json` 与 `app_guard_data.json`。也可以先把 `app_guard_config.example.json` 复制为 `app_guard_config.json` 再修改。

### 快捷键

| 快捷键 | 作用 |
| --- | --- |
| `Ctrl + Alt + L` | 主动锁定应用 |
| `Ctrl + Alt + U` | 输入确认码手动解除锁定 |

## 配置说明

```json
{
  "whitelist": {
    "chrome.exe": 60,
    "msedge.exe": 45,
    "steam.exe": 30,
    "douyin.exe": 30
  },
  "display_names": {
    "chrome.exe": "Chrome 浏览器",
    "douyin.exe": "抖音"
  },
  "reminder_interval_seconds": 120,
  "max_reminders_per_day": 3,
  "lock_after_timeouts": 3,
  "lock_check_interval_seconds": 2,
  "unlock_code": "CHANGE-ME-2026",
  "popup_auto_close_seconds": 15
}
```

| 字段 | 含义 |
| --- | --- |
| `whitelist` | 进程名（小写）→ 每日时长上限（分钟） |
| `display_names` | 进程名 → 界面/弹窗显示的惯用中文名 |
| `reminder_interval_seconds` | 同一应用两次超时提醒的最小间隔（秒） |
| `max_reminders_per_day` | 同一应用每天最多弹出几次提醒 |
| `lock_after_timeouts` | 当日超时次数「超过」该值即锁定（默认 3，即第 4 次锁定） |
| `lock_check_interval_seconds` | 锁定状态下检测目标进程的频率（秒） |
| `unlock_code` | 手动解锁确认码，请改成自己的（明文存储，Demo 级别） |
| `popup_auto_close_seconds` | 提醒/锁定弹窗自动关闭秒数，`0` 表示不自动关闭 |
| `data_file` | 可选；数据文件路径，省略时默认与程序同目录 |

改完配置保存后重启程序生效；也可以直接在界面中增删应用、修改上限与运行参数。

## 打包成免安装 exe

```bash
pip install pyinstaller

pyinstaller --onefile --windowed --clean --name "应用时间管家" ^
  --icon app_time_guard.ico ^
  --add-data "dog_mascot.png;." ^
  --add-data "app_time_guard.ico;." ^
  app_time_guard.py
```

产物在 `dist\应用时间管家.exe`。把 exe 与一份干净的 `app_guard_config.json` 放在同一文件夹即可独立运行；程序会自动在该文件夹生成当日数据文件。图标与吉祥物已打包进 exe，无需额外附带。

## 权限说明

- 监控同用户下普通应用通常**不需要管理员权限**。
- 若要结束其他用户、系统或更高权限进程，请右键 exe →「以管理员身份运行」，或使用 PowerShell `Start-Process ... -Verb RunAs`。

## Demo 局限

这是自我管理用的 Demo，**不具备防绕过能力**：确认码明文保存在配置中、数据文件可手动编辑、进程可改名、监控进程本身可被结束，也没有驱动层保护。请勿把它当作家长控制或企业终端管控方案。

## 目录结构

```text
.
├── app_time_guard.py             # 单文件主程序（含 GUI、监控、锁定、桌面导入）
├── app_guard_config.example.json # 示例配置（不含私人数据）
├── app_time_guard.ico            # 窗口/任务栏/打包图标
├── dog_mascot.png                # 界面小狗吉祥物
└── README.md
```

## 免责声明

仅供学习与个人自律使用，按「原样」提供，不附带任何担保。未签名的 exe 首次运行可能触发 Windows Defender / SmartScreen 提示，请确认来源可靠后再运行。
