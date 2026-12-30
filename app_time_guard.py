# -*- coding: utf-8 -*-
"""
Windows 应用使用时间监控 + 超时提醒 + 锁定 工具 Demo
=====================================================
运行环境：Windows 10/11，Python 3.9+
安装依赖：pip install psutil pywin32
启动界面：python app_time_guard.py            （默认打开交互控制面板，桌面图标双击同此）
后台监控：python app_time_guard.py --no-gui
主动锁定：python app_time_guard.py --lock chrome.exe
手动解锁：python app_time_guard.py --unlock
查看统计：python app_time_guard.py --status
导入桌面：python app_time_guard.py --import-desktop（或界面点「导入桌面应用」）

说明：
1. 首次运行会在脚本同目录自动生成 app_guard_config.json（可直接编辑）。
2. 数据文件 app_guard_data.json 按日期存储，跨天自动重置、锁定自动解除。
3. 本程序为 Demo 级别，仅用于自我管理，不具备防绕过能力（详见文末说明）。
"""

from __future__ import annotations

import argparse
import atexit
import ctypes
import datetime
import json
import os
import random
import re
import struct
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Callable, Dict, List, Optional

import psutil
import tkinter as tk
import win32gui
import win32process  # GetWindowThreadProcessId 属于 pywin32 的 win32process 模块
import winsound
from tkinter import messagebox, ttk


# ============================================================================
# 一、默认配置（首次运行自动写出为 JSON 配置文件，之后以 JSON 文件为准）
# ============================================================================

# 打包成 exe 后 __file__ 指向临时解压目录，此时应改用 exe 所在目录存放配置/数据
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    # 内置图片/图标随 exe 解压到 _MEIPASS；找不到时回退到 exe 同目录
    RES_DIR = Path(getattr(sys, "_MEIPASS", str(BASE_DIR)))
else:
    BASE_DIR = Path(__file__).resolve().parent
    RES_DIR = BASE_DIR
CONFIG_FILE = BASE_DIR / "app_guard_config.json"
MASCOT_FILE = RES_DIR / "dog_mascot.png"  # 界面吉祥物图片（缺失时自动降级为 emoji）
ICON_FILE = RES_DIR / "app_time_guard.ico"  # 标题栏/任务栏图标

DEFAULT_CONFIG: Dict = {
    # 监控白名单：进程名（小写，不区分大小写） -> 每日时长上限（分钟）
    "whitelist": {
        "chrome.exe": 60,
        "steam.exe": 30,
        "msedge.exe": 45,
    },
    # 进程名 -> 惯用中文显示名（仅用于界面/弹窗展示，底层仍按进程名精确匹配）
    "display_names": {
        "chrome.exe": "Chrome 浏览器",
        "steam.exe": "Steam",
        "msedge.exe": "Edge 浏览器",
    },
    # 同一应用超限后，两次超时事件之间的最小间隔（秒），避免刷屏
    "reminder_interval_seconds": 120,
    # 同一应用当天最多弹出几次提醒（超过此次数后只计数、不再弹提醒）
    "max_reminders_per_day": 3,
    # 当日超时次数「超过」该值即进入锁定状态（默认 >3，即第 4 次超时时锁定）
    # 与 max_reminders_per_day=3 配合：前 3 次弹提醒，第 4 次直接锁定
    "lock_after_timeouts": 3,
    # 锁定状态下检测并结束进程的频率（秒）
    "lock_check_interval_seconds": 2,
    # 手动解除锁定需要的确认码（明文存放在配置中，Demo 级别）
    "unlock_code": "UNLOCK-2026",
    # 提醒/锁定弹窗自动关闭秒数（0 表示不自动关闭，需手动点「我知道了」）
    "popup_auto_close_seconds": 15,
    # 数据文件位置（默认脚本同目录）
    "data_file": str(BASE_DIR / "app_guard_data.json"),
}

# 内置中文名言列表（30 条，超时弹窗随机抽取）
QUOTES: List[str] = [
    "业精于勤，荒于嬉；行成于思，毁于随。——韩愈",
    "少壮不努力，老大徒伤悲。——《长歌行》",
    "一寸光阴一寸金，寸金难买寸光阴。——《增广贤文》",
    "盛年不重来，一日难再晨。及时当勉励，岁月不待人。——陶渊明",
    "莫等闲，白了少年头，空悲切。——岳飞",
    "明日复明日，明日何其多。我生待明日，万事成蹉跎。——钱福",
    "黑发不知勤学早，白首方悔读书迟。——颜真卿",
    "书山有路勤为径，学海无涯苦作舟。——韩愈",
    "宝剑锋从磨砺出，梅花香自苦寒来。——《警世贤文》",
    "不积跬步，无以至千里；不积小流，无以成江海。——荀子",
    "锲而不舍，金石可镂。——荀子",
    "天行健，君子以自强不息。——《周易》",
    "路漫漫其修远兮，吾将上下而求索。——屈原",
    "千里之行，始于足下。——老子",
    "知人者智，自知者明；胜人者有力，自胜者强。——老子",
    "地势坤，君子以厚德载物。——《周易》",
    "三人行，必有我师焉。择其善者而从之，其不善者而改之。——《论语》",
    "学而不思则罔，思而不学则殆。——《论语》",
    "温故而知新，可以为师矣。——《论语》",
    "工欲善其事，必先利其器。——《论语》",
    "己所不欲，勿施于人。——《论语》",
    "生于忧患，死于安乐。——《孟子》",
    "穷则独善其身，达则兼济天下。——《孟子》",
    "老当益壮，宁移白首之心；穷且益坚，不坠青云之志。——王勃",
    "长风破浪会有时，直挂云帆济沧海。——李白",
    "会当凌绝顶，一览众山小。——杜甫",
    "问渠那得清如许？为有源头活水来。——朱熹",
    "纸上得来终觉浅，绝知此事要躬行。——陆游",
    "勿以恶小而为之，勿以善小而不为。——刘备",
    "静以修身，俭以养德。非淡泊无以明志，非宁静无以致远。——诸葛亮",
]

# 汪星人俏皮语录：用于吉祥物互动与底部小贴士轮播
DOG_QUOTES: List[str] = [
    "汪！点我一下可以摸摸头～",
    "汪汪！今天也要好好安排时间哦。",
    "摇尾巴中……先把手头的事做完吧！",
    "我盯着呢，别偷偷刷太久呀～",
    "休息一下，伸个懒腰，再出发！",
    "汪星人提醒：喝水、起身、远眺三连。",
    "时间就像小饼干，一口一口慢慢吃。",
    "汪！今天的你比昨天更自律一点点。",
    "别急，先完成最重要的一件小事。",
    "如果累了，就让我替你守着时钟吧。",
    "呜……上限快到了，考虑放下手机？",
    "汪汪！锁定不是惩罚，是帮你踩刹车。",
    "摸摸头 +10 点好心情，继续加油！",
    "专注的时候，连骨头都更香了。",
    "汪！把目光留给真正重要的事。",
    "今日份的自律，从关掉一个标签页开始。",
    "小猫小狗都在等你，先收个尾吧～",
    "汪星人保证：明天又是全新的一天！",
]


# ============================================================================
# 二、通用工具函数
# ============================================================================

def setup_console_utf8() -> None:
    """Windows 控制台默认编码可能不是 UTF-8，尽量切换以免中文乱码。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def is_admin() -> bool:
    """判断当前进程是否以管理员权限运行。"""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def today_str() -> str:
    """返回当天日期字符串，用于跨天重置判断。"""
    return datetime.date.today().isoformat()


def blank_app_state() -> Dict:
    """单个应用当日的数据骨架。"""
    return {
        "seconds": 0,            # 当日累计使用秒数
        "timeout_count": 0,      # 当日超时次数
        "reminder_count": 0,     # 当日已弹出提醒次数
        "last_timeout_ts": 0.0,  # 最近一次超时事件的时间戳（用于提醒间隔）
        "locked": False,         # 当日是否处于锁定状态
    }


def format_duration(seconds: int) -> str:
    """把秒数格式化为易读的中文时长。"""
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}小时{minutes:02d}分{secs:02d}秒"
    if minutes:
        return f"{minutes}分{secs:02d}秒"
    return f"{secs}秒"


def set_window_icon(window) -> None:
    """给 tkinter 窗口设置自定义图标（用于标题栏与任务栏）。"""
    try:
        window.iconbitmap(str(ICON_FILE))
    except Exception:
        pass


def display_name(config: Dict, app_name: str) -> str:
    """返回应用的惯用中文名；未配置映射时回退为进程名。"""
    key = str(app_name).strip().lower()
    return str((config.get("display_names") or {}).get(key) or app_name)


def option_label(config: Dict, app_name: str) -> str:
    """下拉框选项文字：中文名（进程名），便于识别同时保留精确进程名。"""
    cn = display_name(config, app_name)
    return f"{cn}（{app_name}）" if cn != app_name else app_name


def resolve_app_option(config: Dict, label: str) -> str:
    """把下拉框选项、中文名或进程名还原为小写进程名。"""
    raw = str(label).strip()
    names = config.get("display_names") or {}
    for proc, cn in names.items():
        if raw == cn or raw.lower() == proc:
            return proc
    match = re.search(r"（([^（）]+)）\s*$", raw)
    if match:
        return match.group(1).strip().lower()
    if "." not in raw:
        raw += ".exe"
    return raw.lower()


def load_config() -> Dict:
    """读取 JSON 配置；不存在时按默认配置生成，并补齐缺失字段。"""
    if not CONFIG_FILE.exists():
        with CONFIG_FILE.open("w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        print(f"[配置] 已生成默认配置文件：{CONFIG_FILE}")

    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        if not isinstance(user_cfg, dict):
            raise ValueError("配置文件顶层必须是 JSON 对象")
    except Exception as exc:
        print(f"[配置] 读取失败，改用默认配置：{exc}")
        user_cfg = {}

    cfg = dict(DEFAULT_CONFIG)
    cfg.update(user_cfg)

    # 进程名统一转小写，避免 Windows 大小写差异导致匹配失败
    cfg["whitelist"] = {
        str(k).strip().lower(): int(v)
        for k, v in dict(cfg.get("whitelist") or {}).items()
        if str(k).strip() and int(v) > 0
    }
    # 中文显示名映射同样按小写进程名规范化
    cfg["display_names"] = {
        str(k).strip().lower(): str(v).strip()
        for k, v in dict(cfg.get("display_names") or {}).items()
        if str(k).strip() and str(v).strip()
    }
    # 关键数值做基本校验，防止配置写错导致死循环或除零
    cfg["reminder_interval_seconds"] = max(1, float(cfg["reminder_interval_seconds"]))
    cfg["max_reminders_per_day"] = max(0, int(cfg["max_reminders_per_day"]))
    cfg["lock_after_timeouts"] = max(0, int(cfg["lock_after_timeouts"]))
    cfg["lock_check_interval_seconds"] = max(0.5, float(cfg["lock_check_interval_seconds"]))
    cfg["popup_auto_close_seconds"] = max(0, float(cfg["popup_auto_close_seconds"]))
    cfg["data_file"] = str(Path(cfg["data_file"]).resolve())
    cfg["unlock_code"] = str(cfg.get("unlock_code", DEFAULT_CONFIG["unlock_code"]))
    return cfg


# ============================================================================
# 三、按日期存储的使用数据（状态管理 + 原子写盘）
# ============================================================================

class StateStore:
    """管理当日使用数据，支持跨天自动重置、线程安全与多进程解锁同步。"""

    def __init__(self, config: Dict):
        self.config = config
        self.path = Path(config["data_file"])
        self.lock = threading.RLock()
        self.state = self._read_or_init()
        self.local_mtime = self._file_mtime()

    def _file_mtime(self) -> Optional[float]:
        try:
            return self.path.stat().st_mtime
        except OSError:
            return None

    def _read_or_init(self) -> Dict:
        """读取当日数据；文件不存在或日期不是今天则创建新数据。"""
        today = today_str()
        data: Optional[Dict] = None
        if self.path.exists():
            try:
                with self.path.open("r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and loaded.get("date") == today:
                    data = loaded
            except Exception as exc:
                print(f"[数据] 读取失败，将重建当日数据：{exc}")

        if data is None:
            # 跨天自动重置：锁定状态保存在当日数据里，因此次日自动解除
            data = {"date": today, "apps": {}}
            self._atomic_write(data)
            print(f"[数据] 当日数据已初始化（{today}），跨天自动重置 / 锁定自动解除")
        return data

    def _atomic_write(self, data: Dict) -> None:
        """先写临时文件再替换，避免程序被强杀时把 JSON 写坏。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def save(self) -> None:
        """保存当前内存状态到数据文件。"""
        with self.lock:
            self._atomic_write(self.state)
            self.local_mtime = self._file_mtime()

    def sync_external_changes(self) -> bool:
        """检测数据文件是否被外部进程修改（例如 --unlock），如有则重新加载。"""
        with self.lock:
            mtime = self._file_mtime()
            if mtime is not None and mtime != self.local_mtime:
                self.state = self._read_or_init()
                self.local_mtime = mtime
                return True
            return False

    def ensure_today(self) -> bool:
        """跨天时重置内存数据并落盘，返回是否发生了跨天。"""
        with self.lock:
            if self.state.get("date") != today_str():
                self.state = self._read_or_init()
                self.local_mtime = self._file_mtime()
                print("[数据] 检测到跨天，已重置统计并解除全部锁定")
                return True
            return False

    def get_entry(self, app_name: str) -> Dict:
        """线程安全地获取（必要时创建）某个应用的当日记录。"""
        with self.lock:
            apps = self.state.setdefault("apps", {})
            if app_name not in apps:
                apps[app_name] = blank_app_state()
            return apps[app_name]

    def locked_apps(self) -> List[str]:
        """返回当前处于锁定状态的进程名列表。"""
        with self.lock:
            return [
                app for app, entry in self.state.get("apps", {}).items()
                if isinstance(entry, dict) and entry.get("locked")
            ]

    def unlock_app(self, app_name: str, code: str) -> bool:
        """校验确认码并解除单个应用的锁定，同时重置当日超时计数避免立刻再锁。"""
        if code != self.config["unlock_code"]:
            return False
        with self.lock:
            entry = self.state.setdefault("apps", {}).setdefault(app_name, blank_app_state())
            entry["locked"] = False
            entry["timeout_count"] = 0
            entry["reminder_count"] = 0
            entry["last_timeout_ts"] = time.time()  # 给一个冷却期
            self.save()
            return True

    def lock_app(self, app_name: str) -> None:
        """主动把某个应用设为当日锁定（无需等待超时），立即落盘。"""
        app_name = app_name.strip().lower()
        with self.lock:
            entry = self.state.setdefault("apps", {}).setdefault(app_name, blank_app_state())
            entry["locked"] = True
            self.save()


# ============================================================================
# 四、前台窗口进程识别
# ============================================================================

_NAME_CACHE: Dict[int, str] = {}


def get_foreground_process_name() -> Optional[str]:
    """
    获取当前前台窗口对应进程名（小写）。
    流程：GetForegroundWindow -> GetWindowThreadProcessId -> psutil.Process(pid).name()
    """
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        # pywin32 中 GetWindowThreadProcessId 位于 win32process，返回 (线程 ID, 进程 ID)
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if not pid:
            return None
        cached = _NAME_CACHE.get(pid)
        if cached is not None:
            return cached
        name = psutil.Process(pid).name().lower()
        # 缓存 PID->进程名，减少每秒查询开销；进程退出时缓存会随着新 PID 复用而更新
        if len(_NAME_CACHE) > 512:
            _NAME_CACHE.clear()
        _NAME_CACHE[pid] = name
        return name
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return None
    except Exception:
        return None


# ============================================================================
# 五、tkinter 弹窗（置顶提醒 / 锁定提示 / 手动解锁对话框）
# ============================================================================

def _spawn_popup(title: str, lines: List[str], auto_close_seconds: float) -> None:
    """在独立线程中创建独立的 Tk 根窗口，避免阻塞 1 秒采样主循环。"""
    def worker() -> None:
        try:
            root = tk.Tk()
            root.title(title)
            set_window_icon(root)
            root.resizable(False, False)
            root.attributes("-topmost", True)  # 始终置顶
            root.configure(bg="#FFF8E7")

            tk.Label(
                root, text=title, font=("Microsoft YaHei UI", 13, "bold"),
                fg="#B34700", bg="#FFF8E7",
            ).pack(anchor="w", padx=18, pady=(14, 6))

            for idx, line in enumerate(lines):
                font = ("Microsoft YaHei UI", 10, "bold") if idx == 0 else ("Microsoft YaHei UI", 10)
                tk.Label(
                    root, text=line, font=font, bg="#FFF8E7", fg="#333333",
                    justify="left", wraplength=420,
                ).pack(anchor="w", padx=18, pady=3)

            btn = tk.Button(
                root, text="我知道了", command=root.destroy,
                font=("Microsoft YaHei UI", 10), width=12, bg="#E67E22", fg="white",
                relief="flat", cursor="hand2",
            )
            btn.pack(pady=(12, 14))

            root.update_idletasks()
            # 居中显示
            w, h = root.winfo_width(), root.winfo_height()
            x = (root.winfo_screenwidth() - w) // 2
            y = (root.winfo_screenheight() - h) // 2
            root.geometry(f"+{x}+{y}")
            root.lift()
            try:
                root.focus_force()  # 抢焦点（某些系统/窗口可能拒绝，忽略异常）
            except tk.TclError:
                pass
            if auto_close_seconds > 0:
                root.after(int(auto_close_seconds * 1000), root.destroy)
            root.mainloop()
        except Exception:
            traceback.print_exc()

    threading.Thread(target=worker, daemon=True).start()


def show_timeout_reminder(
    app_name: str,
    used_seconds: int,
    limit_minutes: int,
    timeout_no: int,
    lock_threshold: int,
    auto_close_seconds: float,
) -> None:
    """弹出超时提醒：应用名、已用时长、随机名言、当前第几次超时。"""
    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    quote = random.choice(QUOTES)
    title = "⏰ 应用使用超时提醒"
    lines = [
        f"应用：{app_name}（今日上限 {limit_minutes} 分钟）",
        f"已用时长：{format_duration(used_seconds)}",
        f"当前是第 {timeout_no} 次超时（超过 {lock_threshold} 次将锁定该应用）",
        "",
        f"「{quote}」",
    ]
    _spawn_popup(title, lines, auto_close_seconds)
    print(f"[提醒] {app_name} 已用 {format_duration(used_seconds)}，第 {timeout_no} 次超时")


def show_locked_popup(app_name: str, auto_close_seconds: float) -> None:
    """弹出「该应用今日已锁定」提示。"""
    winsound.MessageBeep(winsound.MB_ICONHAND)
    _spawn_popup(
        "🔒 应用今日已锁定",
        [
            f"应用：{app_name}",
            "该应用今日已锁定，进程将被自动结束。",
            "锁定状态次日自动解除，也可按 Ctrl+Alt+U 输入确认码手动解除。",
        ],
        auto_close_seconds,
    )


def show_unlock_dialog(config: Dict, store: Optional[StateStore] = None, in_thread: bool = False) -> None:
    """
    手动解除锁定弹窗：输入确认码解锁指定应用。
    store 为 None 时直接操作数据文件（供命令行 --unlock 使用）。
    """
    def worker() -> None:
        # 取当日记录中的应用列表，优先展示锁定中的应用
        apps: List[str] = []
        try:
            if store is not None:
                with store.lock:
                    apps = list(store.state.get("apps", {}).keys())
            elif Path(config["data_file"]).exists():
                with open(config["data_file"], "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if loaded.get("date") == today_str():
                    apps = list(loaded.get("apps", {}).keys())
        except Exception:
            apps = []

        locked = set(store.locked_apps() if store is not None else [])
        options = sorted(apps, key=lambda a: (a not in locked, a))
        for app in config["whitelist"]:
            if app not in options:
                options.append(app)
        if not options:
            options = ["chrome.exe"]
        labels = [option_label(config, a) for a in options]
        default_idx = next((i for i, a in enumerate(options) if a in locked), 0)

        root = tk.Tk()
        root.title("手动解除锁定")
        set_window_icon(root)
        root.attributes("-topmost", True)
        root.resizable(False, False)

        tk.Label(root, text="手动解除应用锁定", font=("Microsoft YaHei UI", 12, "bold")).pack(pady=(14, 8))
        tk.Label(root, text="选择应用：").pack(anchor="w", padx=18)
        app_var = tk.StringVar(value=labels[default_idx])
        combo = ttk.Combobox(root, textvariable=app_var, values=labels, state="normal", width=34)
        combo.pack(anchor="w", padx=18, pady=(2, 10))

        tk.Label(root, text="请输入确认码：").pack(anchor="w", padx=18)
        code_var = tk.StringVar()
        code_entry = tk.Entry(root, textvariable=code_var, show="*", width=30)
        code_entry.pack(anchor="w", padx=18, pady=(2, 10))
        code_entry.focus_set()

        def confirm() -> None:
            app = resolve_app_option(config, app_var.get())
            code = code_var.get().strip()
            if store is not None:
                ok = store.unlock_app(app, code)
            else:
                ok = unlock_in_data_file(config, app, code)
            if ok:
                messagebox.showinfo("解锁成功", f"已解除 {display_name(config, app)} 的今日锁定状态。", parent=root)
                root.destroy()
            else:
                messagebox.showerror("确认码错误", "确认码不正确，请核对配置中的 unlock_code。", parent=root)

        btn_frame = tk.Frame(root)
        btn_frame.pack(pady=(0, 14))
        tk.Button(btn_frame, text="解除锁定", command=confirm, width=12).pack(side="left", padx=6)
        tk.Button(btn_frame, text="取消", command=root.destroy, width=12).pack(side="right", padx=6)

        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 2}")
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        root.mainloop()

    if in_thread:
        threading.Thread(target=worker, daemon=True).start()
    else:
        worker()


def unlock_in_data_file(config: Dict, app_name: str, code: str) -> bool:
    """命令行模式：直接修改数据文件解除锁定（主监控进程会通过 mtime 感知）。"""
    if code != config["unlock_code"]:
        return False
    path = Path(config["data_file"])
    if not path.exists():
        return False
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("date") != today_str():
            return False
        entry = data.setdefault("apps", {}).setdefault(app_name, blank_app_state())
        entry["locked"] = False
        entry["timeout_count"] = 0
        entry["reminder_count"] = 0
        entry["last_timeout_ts"] = time.time()
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception as exc:
        print(f"[解锁] 写入数据文件失败：{exc}")
        return False


def lock_in_data_file(config: Dict, app_name: str) -> None:
    """命令行模式：直接把应用写入当日锁定状态（主监控进程会通过 mtime 感知）。"""
    app_name = app_name.strip().lower()
    path = Path(config["data_file"])
    if not path.exists():
        StateStore(config)  # 创建当日数据文件
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("date") != today_str():
        data = {"date": today_str(), "apps": {}}
    entry = data.setdefault("apps", {}).setdefault(app_name, blank_app_state())
    entry["locked"] = True
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def show_lock_dialog(config: Dict, store: Optional[StateStore] = None, in_thread: bool = False) -> None:
    """主动锁定弹窗：选择应用后立即锁定并结束其进程（无需确认码）。"""
    def worker() -> None:
        options = list(config["whitelist"].keys())
        try:
            if store is not None:
                with store.lock:
                    for app in store.state.get("apps", {}):
                        if app not in options:
                            options.append(app)
            elif Path(config["data_file"]).exists():
                with open(config["data_file"], "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if loaded.get("date") == today_str():
                    for app in loaded.get("apps", {}):
                        if app not in options:
                            options.append(app)
        except Exception:
            pass
        if not options:
            options = ["chrome.exe"]
        labels = [option_label(config, a) for a in options]

        root = tk.Tk()
        root.title("主动锁定应用")
        set_window_icon(root)
        root.attributes("-topmost", True)
        root.resizable(False, False)

        tk.Label(root, text="主动锁定应用（今日内禁止运行）", font=("Microsoft YaHei UI", 12, "bold")).pack(pady=(14, 8))
        tk.Label(root, text="选择要锁定的应用：").pack(anchor="w", padx=18)
        app_var = tk.StringVar(value=labels[0])
        ttk.Combobox(root, textvariable=app_var, values=labels, state="normal", width=34).pack(anchor="w", padx=18, pady=(2, 10))
        tk.Label(root, text="锁定后进程会被立即结束，次日自动解除。", fg="#666666").pack(anchor="w", padx=18)

        def confirm() -> None:
            app = resolve_app_option(config, app_var.get())
            if not app:
                return
            if store is not None:
                store.lock_app(app)
            else:
                lock_in_data_file(config, app)
            killed = kill_app_processes(app)
            messagebox.showinfo(
                "已锁定",
                f"{display_name(config, app)} 已设为今日锁定，结束进程 {killed} 个。\n按 Ctrl+Alt+U 输入确认码可解除。",
                parent=root,
            )
            root.destroy()

        btn_frame = tk.Frame(root)
        btn_frame.pack(pady=(0, 14))
        tk.Button(btn_frame, text="立即锁定", command=confirm, width=12).pack(side="left", padx=6)
        tk.Button(btn_frame, text="取消", command=root.destroy, width=12).pack(side="right", padx=6)

        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 2}")
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        root.mainloop()

    if in_thread:
        threading.Thread(target=worker, daemon=True).start()
    else:
        worker()


# ============================================================================
# 六、锁定执行器：结束进程 + 全局热键监听
# ============================================================================

def kill_app_processes(app_name: str) -> int:
    """
    结束所有同名进程：优先 terminate()，等待 1 秒未退出则 kill()。
    注意：结束其他用户或更高权限进程需要管理员权限。
    """
    killed = 0
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if (proc.info.get("name") or "").lower() != app_name:
                continue
            try:
                proc.terminate()
                proc.wait(timeout=1)
            except (psutil.TimeoutExpired, psutil.AccessDenied):
                proc.kill()
            killed += 1
            print(f"[锁定] 已结束进程：{app_name} (PID={proc.pid})")
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return killed


def lock_worker(config: Dict, store: StateStore, stop_event: threading.Event) -> None:
    """锁定检测线程：按可配置频率扫描并结束被锁定应用的进程。"""
    interval = float(config["lock_check_interval_seconds"])
    last_popup_ts: Dict[str, float] = {}
    while not stop_event.wait(interval):
        try:
            store.ensure_today()
            store.sync_external_changes()
            locked = store.locked_apps()
            for app in locked:
                killed = kill_app_processes(app)
                # 弹窗节流，避免同一应用频繁弹「今日已锁定」
                now = time.time()
                if killed and now - last_popup_ts.get(app, 0.0) >= 5:
                    last_popup_ts[app] = now
                    show_locked_popup(display_name(config, app), float(config["popup_auto_close_seconds"]))
        except Exception:
            traceback.print_exc()


# GUI 模式下的热键回调钩子：由 GuardGUI 注册，用主窗口的 Toplevel 对话框替代独立 Tk 实例
GUI_HOOKS: Dict[str, Callable] = {}


def hotkey_worker(config: Dict, store: StateStore, stop_event: threading.Event) -> None:
    """监听 Ctrl+Alt+U 手动解锁、Ctrl+Alt+L 主动锁定（无需第三方热键库）。"""
    user32 = ctypes.windll.user32
    VK_CONTROL, VK_MENU, VK_U, VK_L = 0x11, 0x12, 0x55, 0x4C
    prev_u = prev_l = False
    while not stop_event.wait(0.2):
        try:
            ctrl_alt = bool(
                (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
                and (user32.GetAsyncKeyState(VK_MENU) & 0x8000)
            )
            pressed_u = ctrl_alt and bool(user32.GetAsyncKeyState(VK_U) & 0x8000)
            pressed_l = ctrl_alt and bool(user32.GetAsyncKeyState(VK_L) & 0x8000)
            if pressed_u and not prev_u:
                print("[热键] 收到 Ctrl+Alt+U，打开手动解锁窗口")
                if "unlock" in GUI_HOOKS:
                    GUI_HOOKS["unlock"]()
                else:
                    show_unlock_dialog(config, store, in_thread=True)
            if pressed_l and not prev_l:
                print("[热键] 收到 Ctrl+Alt+L，打开主动锁定窗口")
                if "lock" in GUI_HOOKS:
                    GUI_HOOKS["lock"]()
                else:
                    show_lock_dialog(config, store, in_thread=True)
            prev_u, prev_l = pressed_u, pressed_l
        except Exception:
            pass


# ============================================================================
# 七、主监控循环
# ============================================================================

class MonitorEngine:
    """监控引擎：把 1 秒采样、锁定检测、热键监听封装为可启停的后台线程。"""

    def __init__(self, config: Dict):
        self.config = config
        self.store = StateStore(config)
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()  # set 表示暂停计时
        self.saved_minute: Dict[str, int] = {}
        self.threads: List[threading.Thread] = []

    @property
    def paused(self) -> bool:
        return self.pause_event.is_set()

    def set_paused(self, paused: bool) -> None:
        if paused:
            self.pause_event.set()
        else:
            self.pause_event.clear()

    def start(self) -> None:
        """启动三个后台线程：前台采样、锁定执行、热键监听。"""
        self.threads = [
            threading.Thread(target=lock_worker, args=(self.config, self.store, self.stop_event), daemon=True),
            threading.Thread(target=hotkey_worker, args=(self.config, self.store, self.stop_event), daemon=True),
            threading.Thread(target=self._sample_loop, daemon=True),
        ]
        for t in self.threads:
            t.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.store.save()

    def _sample_loop(self) -> None:
        try:
            while not self.stop_event.wait(1):
                if self.pause_event.is_set():
                    continue
                try:
                    self._sample_once()
                except Exception:
                    traceback.print_exc()
        finally:
            self.store.save()

    def _sample_once(self) -> None:
        """每秒采样一次前台窗口并累加时长，达到整分钟才写盘。"""
        store = self.store
        config = self.config
        store.ensure_today()
        app_name = get_foreground_process_name()
        if not app_name or app_name not in config["whitelist"]:
            return

        limit_minutes = int(config["whitelist"][app_name])
        limit_seconds = limit_minutes * 60
        entry = store.get_entry(app_name)

        with store.lock:
            entry["seconds"] = int(entry.get("seconds", 0)) + 1
            used = int(entry["seconds"])
            locked = bool(entry.get("locked"))
            changed = False

            # ---- 超时判定与提醒 ----
            if used > limit_seconds and not locked:
                now = time.time()
                last_ts = float(entry.get("last_timeout_ts") or 0.0)
                if now - last_ts >= config["reminder_interval_seconds"]:
                    entry["timeout_count"] = int(entry.get("timeout_count", 0)) + 1
                    entry["last_timeout_ts"] = now
                    timeout_no = int(entry["timeout_count"])
                    changed = True

                    # 同一应用当天提醒次数上限，防止刷屏
                    if int(entry.get("reminder_count", 0)) < config["max_reminders_per_day"]:
                        entry["reminder_count"] = int(entry["reminder_count"]) + 1
                        show_timeout_reminder(
                            app_name=display_name(config, app_name),
                            used_seconds=used,
                            limit_minutes=limit_minutes,
                            timeout_no=timeout_no,
                            lock_threshold=config["lock_after_timeouts"],
                            auto_close_seconds=config["popup_auto_close_seconds"],
                        )

                    # 超时次数「超过」阈值 -> 进入锁定状态
                    if timeout_no > config["lock_after_timeouts"]:
                        entry["locked"] = True
                        print(f"[锁定] {display_name(config, app_name)} 当日超时 {timeout_no} 次，进入锁定状态")
                        show_locked_popup(display_name(config, app_name), config["popup_auto_close_seconds"])
                        store.save()
                        self.saved_minute[app_name] = used // 60
                        changed = False  # 上面已落盘

            # ---- 只在累计使用时长达到整分钟时写入数据文件 ----
            # （超时/锁定/解锁/跨天/退出等状态变更会额外立即落盘，避免丢数据）
            whole_minute = used // 60
            if whole_minute > self.saved_minute.get(app_name, 0):
                self.saved_minute[app_name] = whole_minute
                store.save()
            elif changed:
                store.save()  # 一次超时事件，低频落盘


def run_monitor(config: Dict) -> None:
    """纯后台监控模式（命令行 --no-gui 或旧入口）。"""
    engine = MonitorEngine(config)
    engine.start()
    atexit.register(engine.stop)
    print("=" * 62)
    print(" Windows 应用使用时间监控已启动（后台模式）")
    print(f" 配置文件：{CONFIG_FILE}")
    print(f" 数据文件：{engine.store.path}")
    print(f" 管理员权限：{'是' if is_admin() else '否（结束高权限进程可能失败）'}")
    for app, minutes in config["whitelist"].items():
        print(f"   - {display_name(config, app)}（{app}） 每日上限 {minutes} 分钟")
    print(" 主动锁定：Ctrl+Alt+L  或  python app_time_guard.py --lock chrome.exe")
    print(" 手动解锁：Ctrl+Alt+U  或  python app_time_guard.py --unlock")
    print(" 按 Ctrl+C 退出")
    print("=" * 62)
    try:
        while not engine.stop_event.wait(0.5):
            pass
    except KeyboardInterrupt:
        print("\n[退出] 正在保存数据...")
    finally:
        engine.stop()
        print("[退出] 已保存，再见。")


# ============================================================================
# 八、tkinter 交互控制面板
# ============================================================================

def write_config(config: Dict) -> None:
    """把当前配置原地写回 JSON（保持 config 对象引用，运行中的引擎实时生效）。"""
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_FILE)


# ============================================================================
# 八·五、一键导入桌面应用（解析 .lnk，自动排除自身/系统/失效项）
# ============================================================================

# 这些进程一旦被锁会破坏监控程序或系统本身，导入时无条件排除
IMPORT_EXCLUDED_PROCS = {
    "python.exe", "pythonw.exe", "py.exe", "explorer.exe", "dwm.exe",
    "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "svchost.exe",
    "system", "services.exe", "lsass.exe", "msmpeng.exe", "searchindexer.exe",
    "rundll32.exe", "dllhost.exe", "spoolsv.exe", "taskmgr.exe",
}

# 常见应用的惯用中文名，导入时优先使用（比英文版 FileDescription 更友好）
COMMON_APP_NAMES = {
    "chrome.exe": "Chrome 浏览器",
    "msedge.exe": "Edge 浏览器",
    "weixin.exe": "微信",
    "qq.exe": "QQ",
    "douyin.exe": "抖音",
    "steam.exe": "Steam",
    "jianyingpro.exe": "剪映专业版",
    "qianwen.exe": "千问",
    "doubao.exe": "豆包",
    "doubao launcher.exe": "豆包",
    "githubdesktop.exe": "GitHub Desktop",
    "baidunetdisk.exe": "百度网盘",
    "quark_cloud_drive.exe": "夸克网盘",
    "cloudmusic.exe": "网易云音乐",
    "code.exe": "VS Code",
    "wemeetapp.exe": "腾讯会议",
    "哔哩哔哩.exe": "哔哩哔哩",
    "bilibili.exe": "哔哩哔哩",
    "reader.exe": "360AI办公",
    "softmgr.exe": "360软件管家",
    "androwslauncher.exe": "快对AI 启动器",
    "androws.exe": "快对AI（安卓容器）",
    "launcher.exe": "英雄联盟WeGame版",
}


def _get_desktop_dirs() -> List[Path]:
    """获取当前用户桌面与公共桌面目录（兼容 OneDrive 桌面重定向）。"""
    dirs: List[Path] = []
    # CSIDL_DESKTOPDIRECTORY=0x000B，CSIDL_COMMON_DESKTOPDIRECTORY=0x001B
    for csidl in (0x000B, 0x001B):
        try:
            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
                p = Path(buf.value)
                if p.is_dir() and p not in dirs:
                    dirs.append(p)
        except Exception:
            pass
    for env in ("USERPROFILE", "PUBLIC"):
        try:
            p = Path(os.environ[env]) / "Desktop"
            if p.is_dir() and p not in dirs:
                dirs.append(p)
        except Exception:
            pass
    return dirs


def _read_lnk_target(lnk_path: Path) -> Optional[str]:
    """纯二进制解析 .lnk 快捷方式的目标路径（不依赖 COM，兼容打包后的 exe）。"""
    try:
        raw = lnk_path.read_bytes()
        if len(raw) < 0x4C or struct.unpack_from("<I", raw, 0)[0] != 0x4C:
            return None
        flags = struct.unpack_from("<I", raw, 0x14)[0]
        pos = 0x4C
        # 1) LinkTargetIDList：交给 shell32 把 PIDL 还原成真实路径
        if flags & 0x00000001:  # HasLinkTargetIDList
            idlist_size = struct.unpack_from("<H", raw, pos)[0]
            pos += 2
            if idlist_size > 0 and pos + idlist_size <= len(raw):
                pidl_buf = ctypes.create_string_buffer(raw[pos:pos + idlist_size])
                out = ctypes.create_unicode_buffer(1024)
                try:
                    if ctypes.windll.shell32.SHGetPathFromIDListW(
                        ctypes.cast(pidl_buf, ctypes.c_void_p), out
                    ) and out.value:
                        return out.value
                except Exception:
                    pass
            pos += idlist_size
        # 2) LinkInfo：读取 LocalBasePath + CommonPathSuffix 作为兜底
        if flags & 0x00000002 and pos + 4 <= len(raw):  # HasLinkInfo
            info_size = struct.unpack_from("<I", raw, pos)[0]
            if info_size >= 0x1C and pos + info_size <= len(raw):
                block = raw[pos:pos + info_size]
                header_size = struct.unpack_from("<I", block, 4)[0]
                local_off = struct.unpack_from("<I", block, 0x0C)[0]
                suffix_off = struct.unpack_from("<I", block, 0x14)[0]
                local_u_off = struct.unpack_from("<I", block, 0x20)[0] if header_size >= 0x24 else 0
                suffix_u_off = struct.unpack_from("<I", block, 0x24)[0] if header_size >= 0x24 else 0

                def read_cstr(offset: int, unicode_: bool) -> str:
                    if not offset or offset >= len(block):
                        return ""
                    if unicode_:
                        end = block.find(b"\x00\x00", offset)
                        return block[offset:end if end >= 0 else len(block)].decode("utf-16-le", "ignore")
                    end = block.find(b"\x00", offset)
                    return block[offset:end if end >= 0 else len(block)].decode("mbcs", "ignore")

                local = read_cstr(local_u_off, True) if local_u_off else read_cstr(local_off, False)
                suffix = read_cstr(suffix_u_off, True) if suffix_u_off else read_cstr(suffix_off, False)
                if local or suffix:
                    return local + suffix
    except Exception:
        pass
    return None


def _exe_display_name(
    exe_path: Path, proc: str, preferred: Optional[Dict[str, str]] = None
) -> str:
    """优先用已有中文名/常见名，其次从 exe 版本信息取描述，最后回退为文件名。"""
    if preferred and preferred.get(proc):
        return str(preferred[proc]).strip()
    if proc in COMMON_APP_NAMES:
        return COMMON_APP_NAMES[proc]
    try:
        import win32api
        translations = win32api.GetFileVersionInfo(str(exe_path), "\\VarFileInfo\\Translation")
        if translations:
            lang, codepage = translations[0]
            for field in ("FileDescription", "ProductName"):
                val = win32api.GetFileVersionInfo(
                    str(exe_path), f"\\StringFileInfo\\{lang:04X}{codepage:04X}\\{field}"
                )
                val = str(val).strip()
                if (val and len(val) <= 30 and val.lower() not in ("none", "null", "n/a", "unknown")
                        and "\\" not in val and "/" not in val):
                    return val
    except Exception:
        pass
    return exe_path.stem


def scan_desktop_apps(preferred_names: Optional[Dict[str, str]] = None) -> List[Dict[str, str]]:
    """扫描当前用户桌面与公共桌面，返回可导入应用的 [{proc, name, path}] 列表。"""
    found: Dict[str, Dict[str, str]] = {}
    self_proc = (Path(sys.executable).name if getattr(sys, "frozen", False) else "app_time_guard.exe").lower()
    excluded = set(IMPORT_EXCLUDED_PROCS) | {self_proc}
    windir = Path(os.environ.get("WINDIR", r"C:\Windows")).resolve()

    for folder in _get_desktop_dirs():
        try:
            entries = list(folder.iterdir())
        except Exception:
            continue
        for item in entries:
            target: Optional[Path] = None
            try:
                if item.suffix.lower() == ".lnk":
                    raw_target = _read_lnk_target(item)
                    if raw_target:
                        target = Path(raw_target)
                elif item.suffix.lower() == ".exe" and item.is_file():
                    target = item
            except Exception:
                continue
            if target is None:
                continue
            try:
                if not target.is_file():
                    continue  # 目标已失效的快捷方式自动跳过
                resolved = target.resolve()
            except Exception:
                continue
            proc = resolved.name.lower()
            if proc in excluded or proc in found:
                continue
            # 安装包/卸载程序不纳入日常使用监控
            if any(k in proc for k in ("setup", "install", "uninstall", "安装", "卸载")):
                continue
            try:
                if windir in resolved.parents:
                    continue  # 系统目录里的程序不导入
            except Exception:
                pass
            name = _exe_display_name(resolved, proc, preferred_names)
            if any(k in name.lower() for k in ("setup", "安装程序", "installer")):
                continue
            found[proc] = {
                "proc": proc,
                "name": name,
                "path": str(resolved),
            }
    return sorted(found.values(), key=lambda x: x["name"].lower())


def import_desktop_apps_to_config(
    config: Dict, minutes: int = 60, selected: Optional[List[Dict[str, str]]] = None
) -> Dict[str, int]:
    """把桌面应用批量写入配置（不覆盖已存在应用的上限与中文名）。"""
    apps = selected if selected is not None else scan_desktop_apps(config.get("display_names"))
    added = 0
    existing = 0
    for app in apps:
        proc = app["proc"]
        if proc in config["whitelist"]:
            existing += 1
        else:
            config["whitelist"][proc] = minutes
            added += 1
        config.setdefault("display_names", {}).setdefault(proc, app["name"])
    write_config(config)
    return {"total": len(apps), "added": added, "existing": existing}


class GuardGUI:
    """主控制面板：实时统计、进度条、主动锁定/解锁、应用管理与设置。"""

    def __init__(self, root: tk.Tk, config: Dict, engine: MonitorEngine):
        self.root = root
        self.config = config
        self.engine = engine
        self._status_after = None
        self._tip_after = None
        self.mascot_photo = None
        self._pet_text = ""
        self._pet_until = 0.0
        # 把热键转到主线程弹窗，避免多个 Tk 根实例并存
        GUI_HOOKS["unlock"] = lambda: root.after(0, self.open_unlock_dialog)
        GUI_HOOKS["lock"] = lambda: root.after(0, self.open_lock_dialog)

        root.title("应用时间管家")
        set_window_icon(root)
        root.geometry("1000x640")
        root.minsize(880, 560)
        try:
            style = ttk.Style()
            if "vista" in style.theme_names():
                style.theme_use("vista")
        except Exception:
            pass

        # ---------- 顶部工具栏 ----------
        top = tk.Frame(root, bg="#F3F6FA", padx=14, pady=10)
        top.pack(fill="x")
        tk.Label(top, text="应用时间管家", font=("Microsoft YaHei UI", 16, "bold"),
                 fg="#1E3A8A", bg="#F3F6FA").pack(side="left")
        self.status_var = tk.StringVar(value="监控中")
        tk.Label(top, textvariable=self.status_var, font=("Microsoft YaHei UI", 10),
                 fg="#0F766E", bg="#F3F6FA").pack(side="left", padx=12)

        btn_box = tk.Frame(top, bg="#F3F6FA")
        btn_box.pack(side="right")
        self.pause_btn = tk.Button(btn_box, text="暂停监控", width=10, command=self.toggle_pause)
        self.pause_btn.pack(side="left", padx=4)
        tk.Button(btn_box, text="主动锁定", width=10, command=self.open_lock_dialog).pack(side="left", padx=4)
        tk.Button(btn_box, text="解除锁定", width=10, command=self.open_unlock_dialog).pack(side="left", padx=4)
        tk.Button(btn_box, text="导入桌面应用", width=13, command=self.import_desktop_apps).pack(side="left", padx=4)
        tk.Button(btn_box, text="刷新", width=6, command=self.refresh).pack(side="left", padx=4)

        # ---------- 小狗吉祥物 + 今日概览 ----------
        overview = tk.Frame(root, bg="#FFF9EC", padx=14, pady=8)
        overview.pack(fill="x")
        if MASCOT_FILE.exists():
            try:
                self.mascot_photo = tk.PhotoImage(file=str(MASCOT_FILE))
            except Exception:
                self.mascot_photo = None
        if self.mascot_photo is not None:
            mascot_lbl = tk.Label(overview, image=self.mascot_photo, bg="#FFF9EC", cursor="hand2")
        else:
            mascot_lbl = tk.Label(overview, text="🐶", font=("Microsoft YaHei UI", 30),
                                  bg="#FFF9EC", cursor="hand2")
        mascot_lbl.pack(side="left", padx=(0, 12))
        mascot_lbl.bind("<Button-1>", lambda e: self.pet_dog())

        talk = tk.Frame(overview, bg="#FFF9EC")
        talk.pack(side="left", fill="y", padx=(0, 16))
        self.mascot_var = tk.StringVar(value="汪！正在替你盯着时间～")
        tk.Label(talk, textvariable=self.mascot_var, font=("Microsoft YaHei UI", 11, "bold"),
                 fg="#8A5A00", bg="#FFF9EC", anchor="w").pack(anchor="w", pady=(4, 4))
        self.mood_var = tk.StringVar(value="心情：😊 很不错")
        tk.Label(talk, textvariable=self.mood_var, font=("Microsoft YaHei UI", 9),
                 fg="#A16207", bg="#FFF9EC", anchor="w").pack(anchor="w")
        tk.Label(talk, text="点小狗可以摸摸头", font=("Microsoft YaHei UI", 8),
                 fg="#C4A265", bg="#FFF9EC", anchor="w").pack(anchor="w", pady=(2, 0))

        self.summary_var = tk.StringVar(value="")
        tk.Label(overview, textvariable=self.summary_var, font=("Microsoft YaHei UI", 11),
                 fg="#1E3A8A", bg="#FFF9EC", justify="right").pack(side="right", pady=(12, 0))

        # ---------- 选项卡 ----------
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True, padx=14, pady=(0, 6))

        # === 选项卡 1：监控面板 ===
        tab_main = ttk.Frame(notebook, padding=10)
        notebook.add(tab_main, text="监控面板")

        cols = ("app", "proc", "used", "limit", "progress", "timeouts", "status")
        headings = {
            "app": "应用名称", "proc": "进程名", "used": "今日已用", "limit": "每日上限",
            "progress": "使用进度", "timeouts": "超时次数", "status": "状态",
        }
        widths = {"app": 165, "proc": 165, "used": 115, "limit": 90, "progress": 190, "timeouts": 80, "status": 100}
        table_frame = ttk.Frame(tab_main)
        table_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=12, selectmode="browse")
        for c in cols:
            self.tree.heading(c, text=headings[c])
            self.tree.column(c, width=widths[c], anchor="w" if c in ("app", "proc") else "center")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.open_lock_dialog())

        # 应用增删区
        add_frame = ttk.LabelFrame(tab_main, text="添加 / 更新监控应用", padding=8)
        add_frame.pack(fill="x", pady=(10, 0))
        tk.Label(add_frame, text="中文名称：").pack(side="left")
        self.cn_entry = tk.Entry(add_frame, width=14)
        self.cn_entry.pack(side="left", padx=(2, 8))
        tk.Label(add_frame, text="进程名：").pack(side="left")
        self.app_entry = tk.Entry(add_frame, width=18)
        self.app_entry.pack(side="left", padx=(2, 8))
        self.app_entry.insert(0, "chrome.exe")
        tk.Label(add_frame, text="每日上限（分钟）：").pack(side="left")
        self.min_entry = tk.Entry(add_frame, width=7)
        self.min_entry.pack(side="left", padx=(2, 8))
        self.min_entry.insert(0, "60")
        tk.Button(add_frame, text="添加 / 更新", command=self.add_or_update_app).pack(side="left", padx=3)
        tk.Button(add_frame, text="移除选中", command=self.remove_selected_app).pack(side="left", padx=3)

        # === 选项卡 2：设置 ===
        tab_cfg = ttk.Frame(notebook, padding=16)
        notebook.add(tab_cfg, text="设置")
        tk.Label(tab_cfg, text="运行参数（修改后点击「保存设置」即时生效）",
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", pady=(0, 12))

        grid = ttk.Frame(tab_cfg)
        grid.pack(fill="x")
        self.setting_vars = {
            "reminder_interval_seconds": tk.StringVar(value=str(config["reminder_interval_seconds"])),
            "max_reminders_per_day": tk.StringVar(value=str(config["max_reminders_per_day"])),
            "lock_after_timeouts": tk.StringVar(value=str(config["lock_after_timeouts"])),
            "lock_check_interval_seconds": tk.StringVar(value=str(config["lock_check_interval_seconds"])),
            "popup_auto_close_seconds": tk.StringVar(value=str(config["popup_auto_close_seconds"])),
            "unlock_code": tk.StringVar(value=str(config["unlock_code"])),
        }
        labels = {
            "reminder_interval_seconds": "超时提醒间隔（秒）",
            "max_reminders_per_day": "每日最多提醒次数",
            "lock_after_timeouts": "超过该超时次数即锁定",
            "lock_check_interval_seconds": "锁定检测频率（秒）",
            "popup_auto_close_seconds": "弹窗自动关闭（秒，0=不自动）",
            "unlock_code": "手动解锁确认码",
        }
        for row, (key, var) in enumerate(self.setting_vars.items()):
            tk.Label(grid, text=labels[key] + "：").grid(row=row, column=0, sticky="w", pady=6)
            show = "*" if key == "unlock_code" else None
            tk.Entry(grid, textvariable=var, width=28, show=show).grid(row=row, column=1, sticky="w", pady=6, padx=10)

        btn_row = ttk.Frame(tab_cfg)
        btn_row.pack(anchor="w", pady=16)
        tk.Button(btn_row, text="保存设置", command=self.save_settings).pack(side="left", padx=4)
        tk.Button(btn_row, text="打开配置文件", command=lambda: os.startfile(str(CONFIG_FILE))).pack(side="left", padx=4)
        tk.Label(tab_cfg, text="提示：配置文件与数据文件均保存在脚本同目录，跨天自动重置。",
                 fg="#888888").pack(anchor="w", pady=(6, 0))

        # ---------- 底部状态栏 ----------
        self.info_var = tk.StringVar(value="")
        bar = tk.Frame(root, bg="#F3F6FA", padx=14, pady=6)
        bar.pack(fill="x")
        tk.Label(bar, textvariable=self.info_var, font=("Microsoft YaHei UI", 9),
                 fg="#555555", bg="#F3F6FA", anchor="w").pack(fill="x")
        self.info_var.set(
            f"快捷键：Ctrl+Alt+L 主动锁定 · Ctrl+Alt+U 手动解锁 · 确认码见「设置」 · 数据文件：{engine.store.path}"
        )
        self.tip_var = tk.StringVar(value="汪星人小贴士：" + random.choice(DOG_QUOTES))
        tk.Label(bar, textvariable=self.tip_var, font=("Microsoft YaHei UI", 9),
                 fg="#B45309", bg="#F3F6FA", anchor="w").pack(fill="x")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh()
        self._schedule_refresh()
        self._schedule_tips()

    def _schedule_refresh(self) -> None:
        self.refresh()
        self._status_after = self.root.after(1000, self._schedule_refresh)

    def _selected_app(self) -> Optional[str]:
        sel = self.tree.selection()
        return str(sel[0]) if sel else None

    def _schedule_tips(self) -> None:
        """每 15 秒轮换一条汪星人小贴士 / 中文名言。"""
        self.tip_var.set("汪星人小贴士：" + random.choice(DOG_QUOTES + QUOTES))
        self._tip_after = self.root.after(15000, self._schedule_tips)

    def pet_dog(self) -> None:
        """点击小狗吉祥物：摸摸头彩蛋（随机俏皮话 + 轻提示音）。"""
        self._pet_text = "摸摸头～ " + random.choice(DOG_QUOTES)
        self._pet_until = time.time() + 5
        self.mascot_var.set(self._pet_text)
        try:
            winsound.MessageBeep(0)
        except Exception:
            pass

    def refresh(self) -> None:
        """每秒从 StateStore 读取快照并刷新表格、今日概览与小狗心情。"""
        with self.engine.store.lock:
            apps = dict(self.engine.store.state.get("apps", {}))
        for row in self.tree.get_children():
            self.tree.delete(row)
        total_used = active_apps = over_apps = locked_apps = 0
        for app, limit in sorted(self.config["whitelist"].items()):
            entry = apps.get(app, {})
            used = int(entry.get("seconds", 0))
            limit_sec = max(1, int(limit) * 60)
            pct = min(100, used * 100 // limit_sec)
            filled = pct // 10
            bar = "■" * filled + "□" * (10 - filled) + f" {pct}%"
            total_used += used
            if used > 0:
                active_apps += 1
            if used > limit_sec:
                over_apps += 1
            if entry.get("locked"):
                locked_apps += 1
            if entry.get("locked"):
                status = "🔒 已锁定"
            elif used > limit_sec:
                status = "⚠️ 已超时"
            elif pct >= 80:
                status = "🐾 快到了"
            else:
                status = "🐶 正常"
            self.tree.insert(
                "", "end", iid=app,
                values=(display_name(self.config, app), app, format_duration(used),
                        f"{limit} 分钟", bar, str(entry.get("timeout_count", 0)), status),
            )

        # 今日概览卡片
        self.summary_var.set(
            f"今日累计 {format_duration(total_used)}\n"
            f"活跃 {active_apps} 个 · 超时 {over_apps} 个 · 锁定 {locked_apps} 个"
        )
        score = max(0, 100 - over_apps * 25 - locked_apps * 30)
        if self.engine.paused:
            face, mood = "😴", "打盹中"
        elif score >= 80:
            face, mood = "😊", "很不错"
        elif score >= 50:
            face, mood = "😐", "有点紧张"
        elif score >= 20:
            face, mood = "😟", "需要歇歇"
        else:
            face, mood = "😤", "汪汪抗议"
        self.mood_var.set(f"心情：{face} {mood}  ·  自律值 {score}%")

        if time.time() < self._pet_until:
            speech = self._pet_text
        elif self.engine.paused:
            speech = "汪……先眯一会儿，随时叫我。"
        elif locked_apps:
            speech = f"汪！{locked_apps} 个应用今日已封印，明天再来～"
        elif over_apps:
            speech = "汪汪！有应用超时啦，快歇一歇！"
        elif total_used == 0:
            speech = "汪！新的一天，从专注开始～"
        else:
            speech = "汪！节奏很稳，继续保持～"
        self.mascot_var.set(speech)

    def toggle_pause(self) -> None:
        paused = not self.engine.paused
        self.engine.set_paused(paused)
        self.pause_btn.config(text="继续监控" if paused else "暂停监控")
        self.status_var.set("已暂停" if paused else "监控中")

    def add_or_update_app(self) -> None:
        app = self.app_entry.get().strip().lower()
        if not app:
            messagebox.showwarning("输入有误", "请输入进程名。", parent=self.root)
            return
        if "." not in app:
            app += ".exe"
        try:
            minutes = int(self.min_entry.get().strip())
            if minutes <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("输入有误", "每日上限必须是正整数（分钟）。", parent=self.root)
            return
        self.config["whitelist"][app] = minutes
        cn = self.cn_entry.get().strip()
        if cn:
            self.config.setdefault("display_names", {})[app] = cn
        else:
            (self.config.get("display_names") or {}).pop(app, None)
        write_config(self.config)
        self.refresh()
        self.info_var.set(f"已添加/更新：{display_name(self.config, app)}（{app}，每日 {minutes} 分钟）")

    def remove_selected_app(self) -> None:
        app = self._selected_app()
        if not app:
            messagebox.showinfo("提示", "请先选中要移除的应用。", parent=self.root)
            return
        self.config["whitelist"].pop(app, None)
        (self.config.get("display_names") or {}).pop(app, None)
        write_config(self.config)
        self.refresh()
        self.info_var.set(f"已移除监控：{app}")

    def import_desktop_apps(self) -> None:
        """扫描当前电脑桌面应用，勾选后批量加入白名单。"""
        apps = scan_desktop_apps(self.config.get("display_names"))
        if not apps:
            messagebox.showinfo("导入桌面应用", "没有在桌面上找到可导入的有效应用快捷方式。", parent=self.root)
            return
        win = tk.Toplevel(self.root)
        win.title("导入桌面应用")
        win.transient(self.root)
        set_window_icon(win)
        tk.Label(win, text=f"在桌面找到 {len(apps)} 个应用，勾选要加入监控的项：",
                 font=("Microsoft YaHei UI", 10)).pack(anchor="w", padx=12, pady=(12, 6))
        box = ttk.Frame(win, padding=(12, 0))
        box.pack(fill="both", expand=True)
        listbox = tk.Listbox(box, selectmode="multiple", height=14, width=52,
                             font=("Microsoft YaHei UI", 9))
        scroll = ttk.Scrollbar(box, orient="vertical", command=listbox.yview)
        listbox.configure(yscrollcommand=scroll.set)
        listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for idx, app in enumerate(apps):
            listbox.insert("end", f"{app['name']}（{app['proc']}）")
            listbox.selection_set(idx)
        row = ttk.Frame(win, padding=12)
        row.pack(fill="x")
        tk.Label(row, text="统一每日上限（分钟）：").pack(side="left")
        minutes_var = tk.StringVar(value="60")
        tk.Entry(row, textvariable=minutes_var, width=8).pack(side="left", padx=6)

        def confirm() -> None:
            try:
                minutes = int(minutes_var.get().strip())
                if minutes <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("输入有误", "每日上限必须是正整数（分钟）。", parent=win)
                return
            chosen = [apps[i] for i in listbox.curselection()]
            if not chosen:
                messagebox.showinfo("提示", "请至少勾选一个应用。", parent=win)
                return
            result = import_desktop_apps_to_config(self.config, minutes=minutes, selected=chosen)
            self.refresh()
            self.info_var.set(
                f"桌面应用导入完成：新增 {result['added']} 项，已有 {result['existing']} 项保留原上限"
            )
            messagebox.showinfo(
                "导入完成",
                f"共勾选 {result['total']} 个应用：\n"
                f"新增 {result['added']} 个（每日 {minutes} 分钟），"
                f"已有 {result['existing']} 个保留原设置。\n\n"
                "提示：可在「监控面板」逐个调整上限或移除。",
                parent=win,
            )
            win.destroy()

        tk.Button(row, text="导入选中", command=confirm, width=12).pack(side="right", padx=4)
        tk.Button(row, text="取消", command=win.destroy, width=8).pack(side="right", padx=4)

    def open_lock_dialog(self) -> None:
        """主动锁定对话框（Ctrl+Alt+L 或点击按钮触发）。"""
        options = list(self.config["whitelist"].keys())
        labels = [option_label(self.config, a) for a in options]
        sel = self._selected_app()
        default = option_label(self.config, sel) if sel and sel in options else (labels[0] if labels else "")
        win = tk.Toplevel(self.root)
        win.title("主动锁定应用")
        set_window_icon(win)
        win.attributes("-topmost", True)
        win.resizable(False, False)
        tk.Label(win, text="选择要立即锁定的应用", font=("Microsoft YaHei UI", 11, "bold")).pack(pady=(14, 8))
        var = tk.StringVar(value=default)
        ttk.Combobox(win, textvariable=var, values=labels, state="normal", width=34).pack(padx=18, pady=(0, 12))

        def confirm() -> None:
            app = resolve_app_option(self.config, var.get())
            if not app:
                return
            self.engine.store.lock_app(app)
            killed = kill_app_processes(app)
            messagebox.showinfo("已锁定", f"{display_name(self.config, app)} 已设为今日锁定，结束进程 {killed} 个。\n次日自动解除。", parent=win)
            self.refresh()
            win.destroy()

        row = tk.Frame(win)
        row.pack(pady=(0, 14))
        tk.Button(row, text="立即锁定", command=confirm, width=11).pack(side="left", padx=6)
        tk.Button(row, text="取消", command=win.destroy, width=11).pack(side="right", padx=6)
        win.transient(self.root)
        win.grab_set()
        win.wait_window()

    def open_unlock_dialog(self) -> None:
        """手动解锁对话框（Ctrl+Alt+U 或点击按钮触发），需要确认码。"""
        options = self.engine.store.locked_apps() or list(self.config["whitelist"].keys())
        labels = [option_label(self.config, a) for a in options]
        sel = self._selected_app()
        default = option_label(self.config, sel) if sel and sel in options else (labels[0] if labels else "")
        win = tk.Toplevel(self.root)
        win.title("手动解除锁定")
        set_window_icon(win)
        win.attributes("-topmost", True)
        win.resizable(False, False)
        tk.Label(win, text="手动解除应用锁定", font=("Microsoft YaHei UI", 11, "bold")).pack(pady=(14, 8))
        tk.Label(win, text="选择应用：").pack(anchor="w", padx=18)
        var = tk.StringVar(value=default)
        ttk.Combobox(win, textvariable=var, values=labels, state="normal", width=34).pack(anchor="w", padx=18, pady=(2, 10))
        tk.Label(win, text="请输入确认码：").pack(anchor="w", padx=18)
        code_var = tk.StringVar()
        entry = tk.Entry(win, textvariable=code_var, show="*", width=30)
        entry.pack(anchor="w", padx=18, pady=(2, 10))
        entry.focus_set()

        def confirm() -> None:
            app = resolve_app_option(self.config, var.get())
            if self.engine.store.unlock_app(app, code_var.get().strip()):
                messagebox.showinfo("解锁成功", f"已解除 {display_name(self.config, app)} 的今日锁定状态。", parent=win)
                self.refresh()
                win.destroy()
            else:
                messagebox.showerror("确认码错误", "确认码不正确，请核对「设置」中的 unlock_code。", parent=win)

        row = tk.Frame(win)
        row.pack(pady=(0, 14))
        tk.Button(row, text="解除锁定", command=confirm, width=11).pack(side="left", padx=6)
        tk.Button(row, text="取消", command=win.destroy, width=11).pack(side="right", padx=6)
        win.transient(self.root)
        win.grab_set()
        win.wait_window()

    def save_settings(self) -> None:
        """校验并保存设置到 config（原地更新，引擎实时读取）。"""
        try:
            new_vals = {
                "reminder_interval_seconds": max(1, float(self.setting_vars["reminder_interval_seconds"].get())),
                "max_reminders_per_day": max(0, int(self.setting_vars["max_reminders_per_day"].get())),
                "lock_after_timeouts": max(0, int(self.setting_vars["lock_after_timeouts"].get())),
                "lock_check_interval_seconds": max(0.5, float(self.setting_vars["lock_check_interval_seconds"].get())),
                "popup_auto_close_seconds": max(0, float(self.setting_vars["popup_auto_close_seconds"].get())),
                "unlock_code": self.setting_vars["unlock_code"].get().strip() or DEFAULT_CONFIG["unlock_code"],
            }
        except ValueError:
            messagebox.showwarning("输入有误", "数值设置项必须是数字。", parent=self.root)
            return
        self.config.update(new_vals)
        write_config(self.config)
        self.info_var.set("设置已保存并即时生效")

    def on_close(self) -> None:
        GUI_HOOKS.clear()
        for after_id in (self._status_after, self._tip_after):
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except Exception:
                    pass
        self.engine.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


# ============================================================================
# 九、命令行入口
# ============================================================================

def print_status(config: Dict) -> None:
    """打印当日各应用使用统计。"""
    path = Path(config["data_file"])
    if not path.exists():
        print(f"[统计] 暂无数据文件：{path}")
        return
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print(f"[统计] 读取失败：{exc}")
        return
    print(f"日期：{data.get('date')}  （今日为 {today_str()}）")
    apps = data.get("apps", {})
    if not apps:
        print("暂无应用使用记录。")
        return
    for app, entry in sorted(apps.items()):
        limit = config["whitelist"].get(app)
        limit_text = f"{limit} 分钟" if limit else "未设置"
        print(
            f"  {display_name(config, app)}（{app}） 已用 {format_duration(entry.get('seconds', 0)):<14}"
            f" 上限 {limit_text:<10} 超时 {entry.get('timeout_count', 0)} 次"
            f"  {'[已锁定]' if entry.get('locked') else ''}"
        )


def main() -> None:
    setup_console_utf8()
    parser = argparse.ArgumentParser(description="Windows 应用使用时间监控 + 超时提醒 + 锁定 Demo")
    parser.add_argument("--unlock", action="store_true", help="打开手动解除锁定窗口")
    parser.add_argument("--lock", metavar="APP", help="主动锁定指定应用（支持中文名或进程名，例如 --lock 抖音）")
    parser.add_argument("--status", action="store_true", help="打印当日使用统计")
    parser.add_argument("--import-desktop", action="store_true", help="扫描桌面应用并批量加入白名单（默认 60 分钟）")
    parser.add_argument("--no-gui", action="store_true", help="仅后台监控，不显示交互面板")
    args = parser.parse_args()

    config = load_config()
    if args.status:
        print_status(config)
        return
    if args.import_desktop:
        apps = scan_desktop_apps()
        if not apps:
            print("[导入桌面应用] 没有找到可导入的有效应用。")
            return
        result = import_desktop_apps_to_config(config, minutes=60, selected=apps)
        for app in apps:
            print(f"  - {app['name']}（{app['proc']}）")
        print(f"[导入桌面应用] 共 {result['total']} 项：新增 {result['added']} 项，"
              f"已有 {result['existing']} 项保留原上限（默认 60 分钟）。")
        return
    if args.lock:
        app = resolve_app_option(config, args.lock)
        lock_in_data_file(config, app)
        killed = kill_app_processes(app)
        print(
            f"[主动锁定] {display_name(config, app)}（{app}）已设为今日锁定，结束进程 {killed} 个；"
            "按 Ctrl+Alt+U 可输入确认码解除。"
        )
        return
    if args.unlock:
        show_unlock_dialog(config, store=None, in_thread=False)
        return

    if not is_admin():
        print("[提示] 当前非管理员权限：监控普通应用没问题，但结束系统/其他用户的高权限进程会失败。")
        print("       如需管理员权限，见说明：右键「以管理员身份运行」或 PowerShell -Verb RunAs。")

    if args.no_gui:
        run_monitor(config)
        return

    # 默认启动交互控制面板（桌面图标双击进入这里）
    engine = MonitorEngine(config)
    engine.start()
    root = tk.Tk()
    GuardGUI(root, config, engine)
    root.mainloop()


if __name__ == "__main__":
    main()
