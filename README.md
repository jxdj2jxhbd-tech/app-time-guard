# 电脑应用监视 1.0

鉴于两个「数」开头的科目学习过于松弛，酿下的恶果，进行了一些自我约束，欢迎提出改进意见。

项目地址：https://github.com/jxdj2jxhbd-tech/app-time-guard

## 使用指南

### 一、适用环境

Windows 10 / 11 系统，Python 3.9 及以上；亦可直接运行打包后的免安装程序，无需配置 Python 环境。

### 二、安装与启动

源码运行需先安装依赖：

```bash
pip install psutil pywin32
python app_time_guard.py
```

首次启动将在程序同目录自动生成配置文件 `app_guard_config.json` 与数据文件 `app_guard_data.json`。程序按自然日累计使用时长，跨日自动重置。

### 三、规则配置

在配置文件 `whitelist` 中设定进程名及每日时长上限（单位：分钟），`display_names` 用于指定界面显示名称。也可点击界面「导入桌面应用」，自动扫描桌面程序并批量加入监控列表，导入过程不覆盖已有设置。

配置示例：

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

| 配置项 | 说明 |
| --- | --- |
| `whitelist` | 进程名（小写）与每日时长上限（分钟） |
| `display_names` | 进程名对应的界面显示名称，仅用于展示 |
| `reminder_interval_seconds` | 同一应用两次超时提醒的最小间隔（秒） |
| `max_reminders_per_day` | 同一应用每日最多提醒次数 |
| `lock_after_timeouts` | 当日超时次数超过该值后进入锁定状态 |
| `lock_check_interval_seconds` | 锁定状态下检测目标进程的频率（秒） |
| `unlock_code` | 手动解锁确认码，请自行修改 |
| `popup_auto_close_seconds` | 提醒与锁定弹窗自动关闭秒数，0 表示不自动关闭 |

### 四、提醒与锁定机制

程序每秒读取当前前台进程并计时。达到每日上限后弹出置顶提醒并播放提示音，同一应用每日最多提醒 3 次；超时次数超过设定阈值后，自动终止目标进程并锁定至当日结束，次日自动解除，亦可凭确认码手动解锁。

### 五、快捷操作

`Ctrl+Alt+L` 主动锁定指定应用；`Ctrl+Alt+U` 打开手动解锁窗口。命令行支持 `--status` 查看统计、`--lock` 主动锁定、`--unlock` 手动解锁、`--import-desktop` 导入桌面应用。

| 命令 | 说明 |
| --- | --- |
| `python app_time_guard.py` | 打开交互控制面板（默认） |
| `python app_time_guard.py --no-gui` | 后台监控，不显示界面 |
| `python app_time_guard.py --status` | 打印当日使用统计 |
| `python app_time_guard.py --lock 抖音` | 主动锁定指定应用（支持中文名或进程名） |
| `python app_time_guard.py --unlock` | 打开手动解锁窗口 |
| `python app_time_guard.py --import-desktop` | 导入桌面应用至白名单（默认每项 60 分钟） |

### 六、权限与说明

监控同用户普通应用无需管理员权限；如需管理更高权限进程，请以管理员身份运行。本工具仅用于本机个人时间管理，不涉及数据上传或远程监控。

程序以明文保存确认码与使用数据，不具备防绕过能力；其用途限于自我约束，不作为家长控制或企业终端管控方案。

## 打包为免安装程序

```bash
pip install pyinstaller

pyinstaller --onefile --windowed --clean --name "应用时间管家" ^
  --icon app_time_guard.ico ^
  --add-data "dog_mascot.png;." ^
  --add-data "app_time_guard.ico;." ^
  app_time_guard.py
```

产物位于 `dist\应用时间管家.exe`，与一份 `app_guard_config.json` 置于同一目录即可独立运行；图标与吉祥物资源已内置于可执行文件中。分发前请删除个人数据文件 `app_guard_data.json` 并修改默认确认码。

## 项目文件

| 文件 | 说明 |
| --- | --- |
| `app_time_guard.py` | 单文件主程序 |
| `app_guard_config.example.json` | 示例配置文件 |
| `app_time_guard.ico` | 程序图标 |
| `dog_mascot.png` | 界面吉祥物资源 |
| `requirements.txt` | Python 依赖清单 |
