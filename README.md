# 别刷了，去复习吧

写这个东西的时候，离期末还有十天。

高数习题册一页没翻，专业课的 PPT 还停在第一节，我却在凌晨两点对着「再看五分钟就睡」刷了第三个小时。抖音关掉是 B 站，B 站关掉是 Steam，实在没得玩了就回微信翻聊天记录。第二天醒来，书还是那样，人废得很彻底。

试过把手机放远一点，试过在备忘录里写「今天绝不碰游戏」，都没用。问题出在「等会儿自己会停」这句话上——我每次都信，每次都骗自己。所以干脆写了个不放过自己的东西：到点就弹窗，弹到烦，再不听话就直接把应用关掉。

算是我给自己写的悔过书吧。

![小狗吉祥物](dog_mascot.png)

## 它怎么管我

- 每秒看一眼前台窗口是哪个程序，按天记时间。整分钟才往硬盘写一次，跨天自动清零——第二天重新做人，但也别太不当回事。
- 规定时间一到，弹一个置顶窗口，躲不掉。上面写着我今天已经用了多久、这是第几次超时，再配一句「少壮不努力，老大徒伤悲」之类的话，还「叮」一声。每天最多弹三次，间隔可以调，不然真能把人烦到想砸电脑。
- 弹了三次还不停，第四次就直接把进程杀掉，并告诉你「该应用今日已锁定」。想解开得输确认码，故意弄得麻烦一点，逼自己先冷静两秒，想想卷子还没写。
- 复习前可以自己先动手：点「主动锁定」，或者按 `Ctrl + Alt + L`，先把抖音、Steam 关进小黑屋，眼不见心不烦。
- 懒得一个个敲进程名，就点「导入桌面应用」，把桌面上的图标扫一遍，勾上要管的，统一给个上限。
- 界面上那只小狗可以摸头，会叫两声。说白了就是给它个面子，别把窗口关得太难看。

## 装一下，跑起来

Windows 10 / 11，Python 3.9 以上：

```bash
pip install psutil pywin32
python app_time_guard.py
```

双击就开界面。第一次运行会在同目录生成 `app_guard_config.json` 和 `app_guard_data.json`，前者管规矩，后者记我今天的罪状。

常用命令：

| 命令 | 干什么 |
| --- | --- |
| `python app_time_guard.py` | 打开界面 |
| `python app_time_guard.py --no-gui` | 后台盯着，不弹界面 |
| `python app_time_guard.py --status` | 看今天各用了多久 |
| `python app_time_guard.py --lock 抖音` | 现在就把抖音锁了（中文名、进程名都行） |
| `python app_time_guard.py --unlock` | 输确认码解锁 |
| `python app_time_guard.py --import-desktop` | 把桌面应用导入白名单 |

快捷键：`Ctrl + Alt + L` 主动锁定，`Ctrl + Alt + U` 手动解锁。

## 改规矩

用记事本打开 `app_guard_config.json`，或者直接在界面里改：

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

`whitelist` 里是「进程名 : 每天最多几分钟」，`display_names` 只管界面上怎么显示，底层还是认 `.exe`。提醒间隔、每天最多弹几次、超过第几次锁定，都在下面几行里。`unlock_code` 记得改成自己的，默认是 `CHANGE-ME-2026`，不改的话跟没锁一样。改完重启生效。

## 打包给同学

```bash
pip install pyinstaller

pyinstaller --onefile --windowed --clean --name "应用时间管家" ^
  --icon app_time_guard.ico ^
  --add-data "dog_mascot.png;." ^
  --add-data "app_time_guard.ico;." ^
  app_time_guard.py
```

出来的 `dist\应用时间管家.exe` 不用装 Python，跟一份 `app_guard_config.json` 放一个文件夹就能跑，图标和那只小狗都打进去了。发给同学前记得把 `app_guard_data.json` 删掉，别让人看见我这几天的记录。

## 几句实话

同用户下管普通软件不用管理员权限；真要连高权限的进程一起管，右键「以管理员身份运行」。

这东西拦不住一个铁了心要玩的人。确认码是明文写在配置里的，数据文件能改，进程能改名，监控自己也能被结束。它不是什么防沉迷系统，也没打算管别人。

它唯一能做的，就是在我又伸手去点那个图标的时候，多给我两秒钟，让我想起考卷还空着、书还摊在第一节、离交卷没几天了。

要是哪天靠自己就能放下手机，大概就用不上它了。希望那天早点来。
