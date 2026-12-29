# -*- coding: utf-8 -*-
"""桌面课代表 DeskPrefect V1.6

功能：
- 监控桌面新增文件/文件夹，复制完成后弹出学科选择窗口
- 全屏背景遮罩置顶并抢焦点
- 按启用科目数量自动排布网格（1x1、2x1、3x1、2x2、2+3、3x2、3+4、4x2、4+5、5x2）
- 分标签页设置中心（基本 / 文件夹位置 / 图标设置 / 科目 / 其他设置 / 关于软件）
- 科目可添加、改名、删除、启用或禁用，所有设置改动即时保存
- 系统托盘图标
- --test <临时目录> 模式：监控临时目录，便于测试

V1.6 新增：
- “基本”里新增“桌面目录”区域：要扫描的桌面目录从 config.json 读取，
  没有就自动识别当前用户桌面并写回配置；可以逐行添加 / 更改 / 删除，
  支持同时整理多个文件夹、多个用户的桌面。
- 忽略文件（ignore.txt）按桌面目录分组：[通用] 对所有目录生效，
  [D:\\Desktop] 这样的分组只对那个桌面目录生效，
  因此可以“在这个桌面忽略它，在另一个桌面照常整理”。
- 识别模式：实时模式（默认，可调检测间隔）/ 定时模式（多个时间点 + 系统或网络
  时间）/ 手动模式；后两种不做时刻检测，只在时间点或启动时按桌面目录顺序
  逐个整理（一个目录整理干净了再整理下一个）。
- 定时/手动模式下托盘菜单多一个“立即整理”，手动点一次就整理一轮；
  和定时到点撞在一起时不会重复整理、也不会报错。
  托盘菜单做了美化（圆角、留白、悬停高亮、图标），“立即整理”放最上面，
  左键单击托盘图标也会弹这个菜单（双击仍是打开设置）。
- 密码作用范围新增“切换识别模式”。
- 科目数量不再限制（名称仍不允许重复）；主界面改成“每行 5 个、排满一行再排
  下一行”，10 个以内不出现滚动条，超过 10 个才用滚动条/手指上下滑动。
- 触屏防误触：科目格子只有“点一下”才算选中，滑动页面不会误选。
- 目标文件夹里已有同名文件（夹）时不再直接失败或直接覆盖，而是弹“带箭头 → 的大选项”
  让你选：文件夹可以合并 / 重命名后移入 / 删除并替换，文件可以重命名 / 替换。
- 移动/撤销的进度条改成整体进度（已搬字节 / 总字节），多文件时不再各走一遍。
- 设置里的“科目”页（表格）也能用手指上下滑动，并且是按像素跟手滚动。
- 移动完成窗口默认高亮“打开”，按钮文字按文件/文件夹自动写成“打开文件/打开文件夹”。
- “其他”最上面新增“背景图”：可改“文件移动提示”后面那张全屏背景图，
  支持 png/jpg/jpeg 等常见格式，存进 config.json，默认是软件目录里的 background.png；
  另有“填充模式”下拉框（填充/适应/拉伸/平铺/居中）和“亮度”滑块（0~200%）：
  亮度调的就是那层蒙层，100% 等于原图（跟直接打开图片一样），往左变暗、往右变亮；
  缩略图就是全屏渲染（含填充模式和亮度）的缩小版。
- 附带资源（icon.ico / password.ico / complete.ico / settings.ico / exit.ico /
  background.png / foldericons）统一走 resource_path：打包后优先从 exe 内部
  （sys._MEIPASS）取，运行时不需要旁边放外部图标文件；
  另有 “--check-resources” 自查参数，用来确认打包时资源有没有带进去。
- 复制识别更稳：只是“被别的程序占用、内容没变”不再当成正在复制（2 秒宽限），
  残留的复制窗口不再一直当真；真在复制（大小/文件数一直在涨）时没有时间上限，
  只有连续 5 分钟毫无增长才兜底弹窗。移动前的确认也只看“有没有变化”，
  不会再把被占用的文件一直拦着。大文件夹的统计也加了上限，不会把界面拖卡。
"""

import ctypes
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

from PyQt5.QtCore import (QT_VERSION_STR, QEasingCurve, QEvent, QObject, QPoint,
                          QPropertyAnimation, QRect, QSize, Qt, QThread, QTime,
                          QTimer, QUrl, pyqtSignal)
from PyQt5.QtGui import (QColor, QCursor, QFont, QIcon, QImage, QMovie, QPainter,
                         QPen, QPixmap, QPolygon, QTextBlockFormat, QTextCharFormat,
                         QTextCursor, QTextDocument, QTextImageFormat)
from PyQt5.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsEffect,
    QGraphicsOpacityEffect,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "桌面课代表"
APP_NAME_EN = "DeskPrefect"
# 需要中英文名一起出现的地方（关于页、使用说明、代码头部）用这个
APP_FULL_NAME = f"{APP_NAME} {APP_NAME_EN}"
# 改名前用过的旧名字：旧版留下的开机自启动快捷方式叫这个，检查/清理时要一起认
LEGACY_APP_NAMES = ("桌面文件整理助手",)
# 旧版密码用的盐（就是旧软件名）：留着只为让改名前设过的密码还能用，
# 用旧密码验证成功时会自动按新盐重算一遍
LEGACY_PASSWORD_SALT = LEGACY_APP_NAMES[0]
APP_VERSION = "V1.6"
APP_RELEASE_DATE = "2026-12-11"
# 教程视频（B 站）与代码仓库；仓库建好后把地址填进 GITHUB_URL 即可
GITHUB_URL = ""
# 新手向导里的操作动图：放在软件目录的 tutorial 文件夹里（打包时一起带上）
TUTORIAL_DIR_NAME = "tutorial"
WELCOME_GIFS = (
    ("01-选择学科.gif", "整理文件：桌面提示 → 选学科 → 文件归位"),
    ("02-撤销移动.gif", "移动完成窗口点“撤销”，文件回到桌面"),
    ("03-撞名处理.gif", "目标里已有同名文件（夹）时，用带箭头的大选项决定怎么处理"),
    ("04-文件夹修复工具.gif", "用“文件夹修复工具”建文件夹、放桌面快捷方式、固定到快速访问/开始菜单"),
    ("05-桌面目录.gif", "在“基本 → 桌面目录”里添加或更改要扫描的桌面"),
    ("06-换图标.gif", "在“图标”页给科目换图标（用“快速设置”整个目录一起换）"),
)
TUTORIAL_VIDEO_TEXT = "打开教程视频（B 站）"
# 向导里动图的最大显示尺寸：整屏录的动图很宽，等比缩到能放下，免得撑出横向滚动条
WELCOME_GIF_MAX_WIDTH = 760
WELCOME_GIF_MAX_HEIGHT = 420
# 托盘菜单：左键单击后等这么久再弹（这段时间内来了双击就改成打开设置）
TRAY_MENU_DELAY_MS = 180
# 托盘右键菜单的样式（圆角、留白、悬停高亮）
TRAY_MENU_STYLE = """
QMenu {
    background: #ffffff;
    border: 1px solid #d0d5dd;
    border-radius: 8px;
    padding: 6px 6px;
}
QMenu::item {
    padding: 8px 28px 8px 36px;
    margin: 1px 2px;
    border-radius: 6px;
    font-family: "微软雅黑";
    font-size: 10pt;
    color: #333333;
}
QMenu::item:selected {
    background: #eef4ff;
    color: #0a58ca;
}
QMenu::item:disabled {
    color: #9aa1ab;
    background: transparent;
}
QMenu::icon {
    padding-left: 12px;
}
QMenu::separator {
    height: 1px;
    background: #e5e8ef;
    margin: 5px 12px;
}
"""
SUBJECTS = ["语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理", "其他"]
DEFAULT_PASSWORD = "2580"
# 早期版本固定扫描这两个目录；现在桌面目录可在设置里改，
# 这里只作为“自动识别桌面失败”时的兜底候选。
DESKTOP_PATHS = [r"C:\Users\Administrator\Desktop", r"D:\Desktop"]
SUBJECT_ICON_SIZE = 180
SUBJECT_CELL_WIDTH = 196
SUBJECT_CELL_HEIGHT = 228
# 主界面科目区：每行 5 个，排满一行再排下一行；最多 2 行（10 个）不滚动
SUBJECTS_PER_ROW = 5
SUBJECT_VISIBLE_ROWS = 2
SOFTWARE_ICON_DIR_NAME = "foldericons"
FOLDER_ICON_DIR_DEFAULT = r"D:\foldericons"
TUTORIAL_URL = "https://space.bilibili.com/650793568"
# 附带图标的文件名（放在软件目录；打包后从 exe 内部取，见 resource_path）
APP_ICON_NAME = "icon.ico"
PASSWORD_ICON_NAME = "password.ico"
COMPLETE_ICON_NAME = "complete.ico"
SETTINGS_ICON_NAME = "settings.ico"
EXIT_ICON_NAME = "exit.ico"
# 托盘“立即整理”的图标：优先用专门的图标，没有就用软件图标
ORGANIZE_ICON_NAMES = ("organize.ico", "refresh.ico", "整理.ico", "立即整理.ico", APP_ICON_NAME)
# 文件夹修复工具（窗口图标 + 托盘/设置里的入口图标）：
# 优先用 fixfolder.ico，没有就悄悄退回软件图标，不提示（等图标找到放进来即可）
FIX_FOLDER_ICON_NAME = "fixfolder.ico"
FIX_FOLDER_ICON_NAMES = (FIX_FOLDER_ICON_NAME, APP_ICON_NAME)
# 新手向导“下一步”按钮上的蓝色右箭头（没有这两个文件时程序会自己画一个）
WIZARD_ARROW_ICON_NAME = "arrow_enter.ico"
WIZARD_ARROW_ICON_NAMES = (WIZARD_ARROW_ICON_NAME, "arrow_enter.png")
# 图标输入框留空时的灰色提示文字（表示这个科目没有单独指定图标）
ICON_UNSET_TEXT = "未设置"

# ---------------- 内置图标（教材封面） ----------------
# 图标来源：内置图标（软件自带、打包进 exe）/ 自定义图标（就是原来那套目录设置）
ICON_SOURCE_BUILTIN = "builtin"
ICON_SOURCE_CUSTOM = "custom"
ICON_SOURCES = [
    (ICON_SOURCE_BUILTIN, "内置图标"),
    (ICON_SOURCE_CUSTOM, "自定义图标"),
]
DEFAULT_ICON_SOURCE = ICON_SOURCE_CUSTOM
# 内置图标的目录约定（相对软件目录；打包后在 exe 内部）：
#   文件夹图标/ICO图标/文件夹图标/<册次>ICO图标/<科目>.ico
#   文件夹图标/PNG图标/<册次>PNG图标/<科目>.png
BUILTIN_ICON_DIR_NAME = "文件夹图标"
BUILTIN_ICON_KINDS = (("ico", "ICO图标", ".ico"), ("png", "PNG图标", ".png"))
# 打包后从 exe 内部解出来的图标是临时目录，退出就没了；
# 写进 desktop.ini 的路径必须是长期存在的，所以取出来时复制一份到这里
BUILTIN_ICON_CACHE_DIR_NAME = "内置图标"
BUILTIN_ICON_STAGES = ("初中", "高中")
BUILTIN_ICON_DEFAULT_STAGE = "高中"
BUILTIN_ICON_VERSIONS = ("人教版", "粤教版")
BUILTIN_ICON_DEFAULT_VERSION = "人教版"
# 现有素材只有高中：除物理（粤教版）外都是人教版
BUILTIN_ICON_SUBJECT_VERSIONS = {"物理": "粤教版"}
BUILTIN_ICON_SUBJECTS = ("语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理")
# 册次的下拉顺序（实际有哪些以图标目录为准）
BUILTIN_ICON_BOOK_ORDER = (
    "必修一", "必修二", "必修三", "必修四",
    "选择性必修一", "选择性必修二", "选择性必修三", "选择性必修四",
)
BUILTIN_ICON_EMPTY_TEXT = "暂无图标"
# 额外的素材目录（打包后素材在 exe 内部，这里一般用不到；留给测试和自定义摆放）
BUILTIN_ICON_EXTRA_DIRS = []
PASSWORD_SCOPES = [
    ("keep", "保留在桌面"),
    ("ignore", "设置忽略文件"),
    ("mode", "切换识别模式"),
    ("exit", "退出程序"),
]

# ---------------- 识别模式 ----------------

# (配置值, 界面文字)
SCAN_MODES = [
    ("realtime", "实时模式"),
    ("schedule", "定时模式"),
    ("manual", "手动模式"),
]
DEFAULT_SCAN_MODE = "realtime"
SCAN_MODE_HINTS = {
    "realtime": "桌面上只要多出文件（夹）就立刻识别并弹出提示窗口。",
    "schedule": "平时不做时刻检测，到设定的时间点才按“桌面目录”的顺序逐个整理。",
    "manual": "平时不做时刻检测，只在勾选“启动软件时整理桌面”时，启动后整理一次。",
}
# 检测间隔：只能是整数，范围 [10, +∞)
DEFAULT_SCAN_INTERVAL_MS = 250
MIN_SCAN_INTERVAL_MS = 10
MIN_TIMER_INTERVAL_MS = MIN_SCAN_INTERVAL_MS
# QTimer 的间隔是 32 位整数，这里给个安全上限（约 24.8 天），输入本身不设上限
MAX_TIMER_INTERVAL_MS = 2 ** 31 - 1
INTERVAL_STEP_MS = 1
INTERVAL_INVALID_TEXT = "输入不合法，请检查！只能输入整数，最小为10。"
# 每个桌面目录整理时的轮询间隔 / 启动整理前的等待时间
ORGANIZE_TICK_MS = 500
ORGANIZE_WATCH_MS = 600
ORGANIZE_ON_START_DELAY_MS = 1200

# ---------------- 时钟设置 ----------------

CLOCK_SOURCES = [
    ("system", "系统时间"),
    ("network", "网络时间"),
]
DEFAULT_CLOCK_SOURCE = "system"
DEFAULT_NTP_SERVER = "ntp.aliyun.com"
NTP_PORT = 123
NTP_TIMEOUT_SECONDS = 3.0
# 自动重新校时的间隔（分钟）：设置里可以改，默认 10 分钟
DEFAULT_NTP_INTERVAL_MINUTES = 10
MIN_NTP_INTERVAL_MINUTES = 1
MAX_NTP_INTERVAL_MINUTES = 24 * 60
NTP_EPOCH_OFFSET = 2208988800

# ---------------- 背景图 ----------------

BACKGROUND_IMAGE_NAME = "background.png"
# 支持的主流图片类型（按扩展名判断）
IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".bmp", ".dib",
    ".gif", ".webp", ".ico", ".tif", ".tiff", ".svg",
}
IMAGE_FILE_FILTER = (
    "图片文件 (*.png *.jpg *.jpeg *.jpe *.jfif *.bmp *.dib *.gif *.webp *.ico *.tif *.tiff *.svg);;"
    "所有文件 (*.*)"
)
BACKGROUND_PREVIEW_WIDTH = 200
BACKGROUND_PREVIEW_HEIGHT = 112
# 背景图亮度（%）：就是盖在图片上的那层蒙层，100 = 不盖（和直接打开图片一样）
# BRIGHTNESS_NEUTRAL 是“原图”那个点，不管默认值怎么改，这个点都不能动，
# 否则 100% 就不是原图了。
BRIGHTNESS_NEUTRAL = 100
# 默认 60%：比原图稍微暗一点，前面的提示窗口看得更清楚
DEFAULT_BACKGROUND_BRIGHTNESS = 60
MIN_BACKGROUND_BRIGHTNESS = 0
MAX_BACKGROUND_BRIGHTNESS = 200
BACKGROUND_BRIGHTNESS_STEP = 1
# 没有背景图时，背景窗口自己那层半透明黑（让桌面稍微暗一点）
BACKGROUND_WINDOW_MASK_ALPHA = 120
# 背景图填充模式（缩略图和全屏背景用同一套算法，所以预览和实际一致）
BACKGROUND_FILL_MODES = [
    ("cover", "填充（铺满，裁掉多余部分）"),
    ("fit", "适应（完整显示整张图，四周留黑）"),
    ("stretch", "拉伸（铺满，不保持比例）"),
    ("tile", "平铺（原图大小重复铺满）"),
    ("center", "居中（原图大小居中，不缩放）"),
]
DEFAULT_BACKGROUND_FILL = "cover"

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent

CONFIG_PATH = APP_DIR / "config.json"
IGNORE_PATH = APP_DIR / "ignore.txt"
LEGACY_IGNORE_PATH = APP_DIR / "忽略.txt"


def resource_dir():
    """附带资源（图标、默认背景图等）所在目录。

    打包成 exe 之后 PyInstaller 会把这些文件放进 sys._MEIPASS，
    这里优先用它，于是 exe 运行时直接从自己内部取图标，旁边不用放外部文件；
    直接跑源码时就是脚本所在目录。
    """
    base = getattr(sys, "_MEIPASS", None)
    if base:
        try:
            path = Path(base)
            if path.is_dir():
                return path
        except Exception:
            pass
    return APP_DIR


def resource_path(name):
    """取附带资源的完整路径（打包后从 exe 内部取）。"""
    text = str(name or "").strip()
    if not text:
        return APP_DIR
    candidate = Path(text)
    if candidate.is_absolute():
        return candidate
    for base in (resource_dir(), APP_DIR):
        path = base / candidate
        if path.exists():
            return path
    return resource_dir() / candidate


def resource_icon(name):
    """取附带图标；找不到就返回空图标（不会报错）。"""
    try:
        path = resource_path(name)
        if path.is_file():
            return QIcon(str(path))
    except Exception:
        pass
    return QIcon()


def load_icon_or_standard(names, fallback=None):
    """按顺序找第一个存在的图标文件；都没有就退回系统自带图标。"""
    if not isinstance(names, (list, tuple)):
        names = [names]
    for name in names:
        icon = resource_icon(name)
        if not icon.isNull():
            return icon
    if fallback is not None:
        try:
            return QApplication.style().standardIcon(fallback)
        except Exception:
            pass
    return QIcon()


def apply_window_icon(widget, name=APP_ICON_NAME):
    """给窗口/对话框设置图标（打包后从 exe 内部取）。"""
    try:
        icon = resource_icon(name)
        if not icon.isNull():
            widget.setWindowIcon(icon)
    except Exception:
        pass


def apply_window_icon_from(widget, names):
    """按顺序找图标文件，用第一个能找到的当窗口图标。"""
    try:
        icon = load_icon_or_standard(names)
        if not icon.isNull():
            widget.setWindowIcon(icon)
            return icon
    except Exception:
        pass
    return QIcon()


def fix_folder_tool_icon():
    """文件夹修复工具的图标：有 fixfolder.ico 就用它，没有就用软件图标。"""
    return load_icon_or_standard(FIX_FOLDER_ICON_NAMES, QStyle.SP_FileDialogContentsView)


def draw_arrow_pixmap(size=64):
    """画一个“蓝色圆底 + 白色右箭头”的图标（找不到图标文件时用）。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#1a73e8"))
        painter.drawEllipse(int(size * 0.03), int(size * 0.03),
                            int(size * 0.94), int(size * 0.94))
        pen = QPen(QColor("#ffffff"))
        pen.setWidthF(size * 0.115)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        middle = int(size / 2)
        painter.drawLine(int(size * 0.28), middle, int(size * 0.70), middle)
        painter.drawPolyline(QPolygon([
            QPoint(int(size * 0.52), int(size * 0.30)),
            QPoint(int(size * 0.74), middle),
            QPoint(int(size * 0.52), int(size * 0.70)),
        ]))
    finally:
        painter.end()
    return pixmap


def wizard_next_icon():
    """向导里“下一步 / 开始使用”按钮上的蓝色右箭头图标。

    优先用软件目录里的 arrow_enter.ico / arrow_enter.png（想换图标就替换它），
    找不到就自己画一个。
    """
    icon = load_icon_or_standard(WIZARD_ARROW_ICON_NAMES)
    if not icon.isNull():
        return icon
    return QIcon(draw_arrow_pixmap(64))


def tutorial_gif_path(name):
    """教程动图的位置：先看软件目录的 tutorial，再看打包进 exe 的内部目录。

    都没有返回 None（说明这张还没录）。动图只用来显示，不写进配置，
    所以从 exe 内部的临时目录读也没关系。
    """
    try:
        for base in (APP_DIR, resource_dir()):
            path = Path(base) / TUTORIAL_DIR_NAME / name
            if path.is_file():
                return path
    except Exception:
        pass
    return None


def welcome_wizard_needed():
    """是不是第一次运行（还没有配置文件）：是的话先走一遍新手向导。"""
    try:
        return not CONFIG_PATH.exists()
    except Exception:
        return False


def recommended_settings():
    """新手向导里的“推荐设置”（也就是各项默认值）。

    欢迎页的“使用推荐设置”和每一步的“跳过这一步”写的都是这一套。
    """
    return {
        "desktop_paths": default_desktop_paths(),
        "subjects": default_subject_records(),
        "subject_paths": default_subject_paths(),
        "icon_settings": default_icon_settings(detect=True),
        "scan_mode": DEFAULT_SCAN_MODE,
        "scan_interval_ms": DEFAULT_SCAN_INTERVAL_MS,
        "organize_on_start": False,
        "autostart_enabled": False,
        "check_autostart_on_start": False,
        "password_enabled": False,
        "logging_enabled": True,
    }


# 向导里哪一步对应哪些推荐项
# （页码从 0 开始：1=桌面目录 2=科目 3=文件夹位置 4=图标 5=识别模式
#   6=开机自启动 7=管理员密码；最后一页是教程，不用推荐值）
RECOMMENDED_STEP_KEYS = {
    1: ("desktop_paths",),
    2: ("subjects",),
    3: ("subject_paths",),
    4: ("icon_settings",),
    5: ("scan_mode", "scan_interval_ms", "organize_on_start"),
    6: ("autostart_enabled", "check_autostart_on_start"),
    7: ("password_enabled",),
}


def ensure_default_subject_paths(config):
    """保证每个科目都有目标文件夹（已经设过的不动，只补缺的）。"""
    paths = config.setdefault("subject_paths", {})
    for name in all_subject_names(config):
        if not normalize_path(paths.get(name, "")):
            paths[name] = f"D:\\{name}"
    return config


def fit_gif_size(width, height, max_width=WELCOME_GIF_MAX_WIDTH,
                 max_height=WELCOME_GIF_MAX_HEIGHT):
    """把动图缩到能放进向导的尺寸（保持比例，只缩小、不放大）。"""
    try:
        width = int(width)
        height = int(height)
    except Exception:
        return (0, 0)
    if width <= 0 or height <= 0:
        return (0, 0)
    ratio = min(max_width / float(width), max_height / float(height), 1.0)
    return (max(1, int(round(width * ratio))), max(1, int(round(height * ratio))))


def finish_welcome(config):
    """向导走完之后的收尾：关掉“启动时提示开机自启动”。

    开机自启动向导里已经问过一次了（第一次运行本来也不弹那个窗口），
    所以这里记下来，以后启动不再反复问。
    """
    try:
        if config.get("check_autostart_on_start", True):
            config["check_autostart_on_start"] = False
            save_config(config)
    except Exception:
        pass
    return config


# 忽略规则的作用范围：IGNORE_SCOPE_ALL 表示“通用”，对所有桌面目录生效；
# 其它取值是某个桌面目录的完整路径，只对那个目录生效。
IGNORE_SCOPE_ALL = "*"
IGNORE_ALL_TITLE = "通用"
IGNORE_ALL_ALIASES = (IGNORE_SCOPE_ALL, IGNORE_ALL_TITLE, "全部", "所有")
IGNORE_FILE_HEADER = (
    "# 一行一个文件（夹），逐一排除（软件不会要求移动它们到学科文件夹）。\n"
    "# 需要忽略的文件夹，名称末尾要加反斜杠，例如：视频\\\n"
    "# 不带反斜杠的条目只会匹配文件。\n"
    "# 所有快捷方式和系统文件、系统文件夹、系统图标默认忽略。\n"
    "#\n"
    "# 规则按桌面目录分开写：\n"
    "#   [通用]         这里的规则对所有桌面目录都生效；\n"
    "#   [D:\\Desktop]   这里的规则只对 D:\\Desktop 这个桌面目录生效。\n"
    "# 建议用“其他 → 设置忽略文件”里的分页界面来改，不必手工编辑本文件。\n"
)


# ---------------- 桌面目录 ----------------

def _shell_desktop_dir():
    """用系统接口取当前用户的桌面目录（能正确处理 OneDrive 重定向等情况）。"""
    try:
        buffer = ctypes.create_unicode_buffer(520)
        # CSIDL_DESKTOPDIRECTORY = 0x0010，SHGFP_TYPE_CURRENT = 0
        result = ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buffer)
        if result == 0 and buffer.value.strip():
            return normalize_path(buffer.value)
    except Exception:
        pass
    return ""


def default_desktop_paths():
    """自动识别要扫描的桌面目录。

    优先用系统接口取当前用户桌面，其次用 %USERPROFILE%\\Desktop，
    最后才用早期的固定目录；只保留真实存在的目录并去重。
    """
    candidates = []
    detected = _shell_desktop_dir()
    if detected:
        candidates.append(detected)
    try:
        home = os.path.expanduser("~")
    except Exception:
        home = ""
    if home and home != "~":
        candidates.append(os.path.join(home, "Desktop"))
    candidates.extend(DESKTOP_PATHS)

    result = []
    seen = set()
    for path in candidates:
        norm = normalize_path(path)
        if not norm or not os.path.isdir(norm):
            continue
        key = os.path.normcase(norm)
        if key in seen:
            continue
        seen.add(key)
        result.append(norm)

    if result:
        return result
    # 一个都不存在时，至少留下识别到的那个，让用户能在设置里改成正确的
    fallback = detected or (normalize_path(candidates[0]) if candidates else "")
    return [fallback] if fallback else []


def _coerce_desktop_paths(raw_paths):
    """把配置里的桌面目录整理成干净、去重的路径列表。"""
    result = []
    seen = set()
    source = raw_paths if isinstance(raw_paths, list) else []
    for item in source:
        if not isinstance(item, str):
            continue
        path = normalize_path(item)
        if not path:
            continue
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def desktop_paths_of(config):
    """取配置里要扫描的桌面目录；没有配置就返回自动识别的默认值。"""
    paths = _coerce_desktop_paths((config or {}).get("desktop_paths"))
    return paths or default_desktop_paths()


def set_desktop_paths(config, paths):
    """写入桌面目录列表（去重、规范化），返回整理后的列表。"""
    config["desktop_paths"] = _coerce_desktop_paths(paths)
    return config["desktop_paths"]


# ---------------- 识别模式 / 时钟设置 ----------------

def scan_mode_of(config):
    """识别模式：realtime（实时）/ schedule（定时）/ manual（手动）。"""
    value = (config or {}).get("scan_mode")
    for key, _text in SCAN_MODES:
        if value == key:
            return key
    return DEFAULT_SCAN_MODE


def scan_mode_title(mode):
    return dict(SCAN_MODES).get(mode, dict(SCAN_MODES)[DEFAULT_SCAN_MODE])


def format_interval_ms(value):
    """把检测间隔写成文字：整数毫秒，最小 10。"""
    if isinstance(value, bool):
        value = DEFAULT_SCAN_INTERVAL_MS
    if isinstance(value, int):
        number = value
    else:
        try:
            number = int(round(float(value)))
        except (TypeError, ValueError, OverflowError):
            number = int(DEFAULT_SCAN_INTERVAL_MS)
    return str(max(MIN_SCAN_INTERVAL_MS, number))


def parse_interval_text(text):
    """校验检测间隔输入。

    返回 (状态, 数值)：
        "ok"           合法（整数且不小于 10），数值可用；
        "incomplete"   还没输完（空），先不要报错；
        "invalid"      不合法，要提示红字且不写配置。
    只接受整数，范围 [10, +∞)。
    """
    text = (text or "").strip()
    if not text:
        return "incomplete", None
    if not re.match(r"^\d+$", text):
        return "invalid", None
    value = int(text)
    if value < MIN_SCAN_INTERVAL_MS:
        return "invalid", None
    return "ok", value


def scan_interval_ms_of(config):
    """配置里的检测间隔（整数毫秒，最小 10）。

    旧配置里的小数 / 小于 10 的值会折算过来（例如 250.55 → 251、0 → 10），
    不会因为历史数据让程序出问题。
    """
    raw = (config or {}).get("scan_interval_ms", DEFAULT_SCAN_INTERVAL_MS)
    if isinstance(raw, bool):
        return int(DEFAULT_SCAN_INTERVAL_MS)
    if isinstance(raw, int):
        return max(MIN_SCAN_INTERVAL_MS, raw)
    try:
        return max(MIN_SCAN_INTERVAL_MS, int(round(float(raw))))
    except (TypeError, ValueError, OverflowError):
        return int(DEFAULT_SCAN_INTERVAL_MS)


def timer_interval_ms(value):
    """给 QTimer 用的间隔：整数，最小 10，最大不超过 32 位定时器上限。"""
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        number = int(DEFAULT_SCAN_INTERVAL_MS)
    return max(MIN_TIMER_INTERVAL_MS, min(MAX_TIMER_INTERVAL_MS, number))


def normalize_schedule_time(value):
    """把时间点统一成 HH:MM；不合法返回空串。"""
    text = (value or "").strip()
    match = re.match(r"^(\d{1,2})\s*[:：]\s*(\d{1,2})$", text)
    if not match:
        return ""
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return ""
    return f"{hour:02d}:{minute:02d}"


def _coerce_schedule_times(raw_times):
    """时间点列表：规范化、去重，保持用户添加的顺序。"""
    result = []
    seen = set()
    source = raw_times if isinstance(raw_times, list) else []
    for item in source:
        value = normalize_schedule_time(item if isinstance(item, str) else "")
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def schedule_times_of(config):
    return _coerce_schedule_times((config or {}).get("schedule_times"))


def organize_on_start_of(config):
    return bool((config or {}).get("organize_on_start", False))


def clock_source_of(config):
    value = (config or {}).get("clock_source")
    for key, _text in CLOCK_SOURCES:
        if value == key:
            return key
    return DEFAULT_CLOCK_SOURCE


def ntp_server_of(config):
    value = (config or {}).get("network_time_server")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return DEFAULT_NTP_SERVER


def ntp_interval_minutes_of(config):
    """配置里的自动校时间隔（整数分钟，1 ~ 1440）。

    旧配置没有这一项、或者是脏数据，都按默认 10 分钟处理。
    """
    raw = (config or {}).get("ntp_interval_minutes", DEFAULT_NTP_INTERVAL_MINUTES)
    if isinstance(raw, bool):
        return int(DEFAULT_NTP_INTERVAL_MINUTES)
    try:
        number = int(round(float(raw)))
    except (TypeError, ValueError, OverflowError):
        return int(DEFAULT_NTP_INTERVAL_MINUTES)
    return max(MIN_NTP_INTERVAL_MINUTES, min(MAX_NTP_INTERVAL_MINUTES, number))


# ---------------- 背景图 ----------------

def default_background_image():
    """默认背景图：**优先软件目录（exe / 脚本旁边）那张**。

    软件目录没有才看打包进 exe 内部（解压到 sys._MEIPASS）的那张；
    两处都没有就返回空串 —— 这表示“未设置”，提示窗口后面是全黑的。
    """
    local = APP_DIR / BACKGROUND_IMAGE_NAME
    try:
        if local.is_file():
            return str(local)
    except Exception:
        pass
    packed = resource_path(BACKGROUND_IMAGE_NAME)
    try:
        if packed.is_file():
            return str(packed)
    except Exception:
        pass
    return ""


def default_background_setting():
    """配置里表示“用默认背景图”的值：只记文件名。

    这样换了安装目录、或者打包成 exe 之后（内部临时目录每次都不一样）都不会失效。
    """
    return BACKGROUND_IMAGE_NAME


def _coerce_background_setting(value):
    """把配置里的背景图统一成“文件名”或绝对路径。"""
    text = (value or "").strip()
    if not text:
        return default_background_setting()
    name = os.path.basename(text)
    if name == BACKGROUND_IMAGE_NAME:
        # 指向的就是自带的那张：记成文件名，换目录 / 打包后也不会失效
        stored = os.path.normcase(normalize_path(text))
        bundled = {os.path.normcase(str(APP_DIR / name)),
                   os.path.normcase(str(resource_path(name)))}
        if stored in bundled or not os.path.exists(text):
            return name
    return normalize_path(text)


def background_image_of(config):
    """配置里的背景图路径；只写了文件名或没写时，用软件自带的那张。

    自带的那张按“软件目录 → exe 内部临时目录”的顺序找，都没有就是空串（未设置）。
    """
    value = (config or {}).get("background_image")
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        return default_background_image()
    if os.path.basename(text) == text:      # 只有文件名 = 用软件自带的那张
        return default_background_image()
    return normalize_path(text)


def resolve_background_image(config):
    """实际要显示的背景图：配置的优先，找不到就退回默认的；都没有返回空串。"""
    path = background_image_of(config)
    if path and os.path.isfile(path):
        return path
    fallback = default_background_image()
    if os.path.isfile(fallback) and os.path.normcase(fallback) != os.path.normcase(path):
        return fallback
    return ""


def is_supported_image(path):
    """是不是支持的图片类型（按扩展名判断）。"""
    extension = os.path.splitext(path or "")[1].lower()
    return extension in IMAGE_EXTENSIONS


def background_fill_of(config):
    """背景图填充模式，不认识的取值一律当默认的“填充”。"""
    value = (config or {}).get("background_fill")
    for key, _text in BACKGROUND_FILL_MODES:
        if value == key:
            return key
    return DEFAULT_BACKGROUND_FILL


def background_fill_title(key):
    titles = dict(BACKGROUND_FILL_MODES)
    return titles.get(key, titles[DEFAULT_BACKGROUND_FILL])


def background_brightness_of(config):
    """背景图亮度（%），范围 0~200，默认 100（就是原来的效果）。"""
    raw = (config or {}).get("background_brightness", DEFAULT_BACKGROUND_BRIGHTNESS)
    try:
        value = int(round(float(raw)))
    except (TypeError, ValueError):
        return DEFAULT_BACKGROUND_BRIGHTNESS
    return max(MIN_BACKGROUND_BRIGHTNESS, min(MAX_BACKGROUND_BRIGHTNESS, value))


def load_background_pixmap(path, size=None):
    """读出背景图；读不出来返回 None。"""
    if not path or not os.path.isfile(path):
        return None
    try:
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return None
        if size is not None and size.width() > 0 and size.height() > 0:
            pixmap = pixmap.scaled(
                size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
        return pixmap
    except Exception:
        return None


def _paint_background(painter, source, size, fill):
    """把 source 按填充模式画到 size 大小的画布上。"""
    width, height = max(1, size.width()), max(1, size.height())
    if fill == "fit":
        scaled = source.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    elif fill == "stretch":
        painter.drawPixmap(0, 0, source.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    elif fill == "tile":
        tile = source
        if tile.width() > width or tile.height() > height:
            tile = tile.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        step_x, step_y = max(1, tile.width()), max(1, tile.height())
        y = 0
        while y < height:
            x = 0
            while x < width:
                painter.drawPixmap(x, y, tile)
                x += step_x
            y += step_y
    elif fill == "center":
        tile = source
        if tile.width() > width or tile.height() > height:
            tile = tile.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap((width - tile.width()) // 2, (height - tile.height()) // 2, tile)
    else:
        # cover：等比放大到铺满，超出部分裁掉（居中裁）
        scaled = source.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)


def background_canvas_size():
    """全屏背景画布的大小（和 BackgroundWindow 用的那块屏幕一样大）。"""
    try:
        screen = QApplication.primaryScreen()
        if screen is not None:
            geometry = screen.geometry()
            if geometry.width() > 0 and geometry.height() > 0:
                return QSize(geometry.width(), geometry.height())
    except Exception:
        pass
    try:
        geometry = QApplication.desktop().geometry()
        return QSize(geometry.width(), geometry.height())
    except Exception:
        return None


def _paint_brightness(painter, size, brightness):
    """亮度蒙层：100%（BRIGHTNESS_NEUTRAL）什么都不盖（和直接打开图片一样）。

    低于 100% 盖一层黑（0% 全黑），高于 100% 盖一层白（200% 全白）。
    注意这里的参照点是 BRIGHTNESS_NEUTRAL，不是默认亮度 —— 默认亮度只是
    “新装软件时填多少”，不能拿它当“原图”。
    """
    try:
        value = int(round(float(brightness)))
    except (TypeError, ValueError):
        value = BRIGHTNESS_NEUTRAL
    value = max(MIN_BACKGROUND_BRIGHTNESS, min(MAX_BACKGROUND_BRIGHTNESS, value))
    if value == BRIGHTNESS_NEUTRAL:
        return
    rect = QRect(0, 0, max(1, size.width()), max(1, size.height()))
    if value < BRIGHTNESS_NEUTRAL:
        alpha = int(round((BRIGHTNESS_NEUTRAL - value) * 255 / 100))
        painter.fillRect(rect, QColor(0, 0, 0, min(255, alpha)))
    else:
        alpha = int(round((value - BRIGHTNESS_NEUTRAL) * 255 / 100))
        painter.fillRect(rect, QColor(255, 255, 255, min(255, alpha)))


def render_background_canvas(source, size, fill=DEFAULT_BACKGROUND_FILL,
                             brightness=DEFAULT_BACKGROUND_BRIGHTNESS):
    """按填充模式和亮度把背景图画到 size 大小的画布上。

    亮度就是盖在图片上的那层蒙层：100% 时完全不盖（跟直接打开图片一样），
    往左调暗、往右调亮。没有图片时画布是透明的，靠背景窗口自己那层半透明黑遮罩。
    设置里的缩略图和全屏背景调用的是同一个函数，所以预览和实际一致。
    """
    if size is None or size.width() <= 0 or size.height() <= 0:
        return None
    canvas = QPixmap(size)
    canvas.fill(QColor(0, 0, 0, 0))
    painter = QPainter(canvas)
    try:
        if source is not None and not source.isNull():
            _paint_background(painter, source, size, fill)
            _paint_brightness(painter, size, brightness)
    finally:
        painter.end()
    return canvas


# ---------------- 配置 ----------------

def default_subject_paths():
    return {subject: f"D:\\{subject}" for subject in SUBJECTS}


def default_subject_records():
    return [{"name": subject, "enabled": True} for subject in SUBJECTS]


def _find_icon_in_dirs(subject, plans):
    """按 plans 给的顺序找图标：plans 是 ((目录, (后缀, ...)), ...)。"""
    for directory, suffixes in plans:
        for suffix in suffixes:
            found = find_icon_in_dir(directory, subject, suffix)
            if found is not None:
                return found
    return None


def detect_subject_icon_overrides(subjects=None, icon_dir=None, fallback_dir=None):
    """给每个科目按顺序找一个能用的“软件内图标”。

    顺序（命中一个就停），和“新建/重写配置时怎么填”的规则一致：
        ① 软件目录里的图标文件夹（foldericons）：png 优先，其次 ico；
        ② 资源管理器的“各科文件夹图标”目录（默认 D:\\foldericons）：ico 优先，其次 png；
        ③ 两边都没有 → 这个科目不进字典，界面上就是“未设置”，
           界面上显示默认的灰色单字图标。
    返回 {科目名: 图标路径}，只包含真的找到了文件的科目。
    """
    if icon_dir is None or fallback_dir is None:
        bundled = find_bundled_icon_dir()
        if icon_dir is None:
            icon_dir = bundled["png"]
        if fallback_dir is None:
            fallback_dir = FOLDER_ICON_DIR_DEFAULT
    if subjects is None:
        subjects = [item["name"] for item in default_subject_records()]
    plans = ((icon_dir, (".png", ".ico")), (fallback_dir, (".ico", ".png")))
    overrides = {}
    for name in subjects:
        clean = sanitize_subject_name(name)
        if not clean:
            continue
        found = _find_icon_in_dirs(clean, plans)
        if found is not None:
            overrides[clean] = str(found)
    return overrides


def default_icon_settings(detect=True):
    """默认图标目录。

    png_dir：软件界面（软件内学科文件夹图标）用的图标，默认是安装目录下的 foldericons；
    ico_dir：资源管理器里学科文件夹显示的图标，默认是 D:\\foldericons。
    overrides / ico_overrides：单科单独指定的图标路径；
    icon_disabled / ico_disabled：该科目被“清空”过，明确表示不用图标
    （软件内用默认图标，文件夹则删掉 desktop.ini）。
    icon_source：图标来源，custom = 自定义图标目录（原来那套），builtin = 内置图标；
    builtin：每个科目选的内置图标（学段 / 版本 / 图标科目 / 册次）。

    detect=True（默认）用于“新装软件创建配置 / 恢复默认设置重写配置”：逐个科目按
    ① 软件目录里的 foldericons → ② 资源管理器的“各科文件夹图标”目录（ico_dir）
    的顺序找同名图标，找到就用那个文件当这个科目的**软件内图标**；
    两边都没有就留空（界面上是“未设置”，显示默认的灰色单字图标）。
    读已有配置时传 detect=False：单科指定一律以配置里写的为准。
    """
    bundled = find_bundled_icon_dir()
    ico_dir = normalize_path(FOLDER_ICON_DIR_DEFAULT)
    return {
        "png_dir": str(bundled["png"]),
        "ico_dir": ico_dir,
        "tutorial_url": TUTORIAL_URL,
        "overrides": (detect_subject_icon_overrides(icon_dir=bundled["png"],
                                                    fallback_dir=ico_dir)
                      if detect else {}),
        "ico_overrides": {},
        "icon_disabled": {},
        "ico_disabled": {},
        "icon_source": DEFAULT_ICON_SOURCE,
        "builtin": {},
    }


def subject_override_path(config, subject):
    """取该科目单独指定的图标路径（没有则返回空串）。"""
    overrides = (config.get("icon_settings") or {}).get("overrides") or {}
    return normalize_path(overrides.get(subject, ""))


def subject_icon_disabled(config, subject):
    """该科目的软件内图标是否被“清空”过（用默认图标）。"""
    flags = (config.get("icon_settings") or {}).get("icon_disabled") or {}
    return bool(flags.get(subject))


def set_subject_icon_disabled(config, subject, disabled=True):
    icons = config.setdefault("icon_settings", {})
    flags = icons.setdefault("icon_disabled", {})
    if disabled:
        flags[subject] = True
    else:
        flags.pop(subject, None)
    return config


def set_subject_override(config, subject, path):
    """设置某科目在软件界面里单独指定的图标路径；path 为空表示清空该科目。"""
    icons = config.setdefault("icon_settings", {})
    overrides = icons.setdefault("overrides", {})
    path = normalize_path(path)
    if path:
        overrides[subject] = path
        set_subject_icon_disabled(config, subject, False)
    else:
        overrides.pop(subject, None)
    return config


def subject_folder_icon_override(config, subject):
    """取该科目单独指定的“资源管理器文件夹图标”（没有则返回空串）。"""
    overrides = (config.get("icon_settings") or {}).get("ico_overrides") or {}
    return normalize_path(overrides.get(subject, ""))


def subject_folder_icon_disabled(config, subject):
    """该科目的文件夹图标是否被“清空”过（不设置 desktop.ini）。"""
    flags = (config.get("icon_settings") or {}).get("ico_disabled") or {}
    return bool(flags.get(subject))


def set_subject_folder_icon_disabled(config, subject, disabled=True):
    icons = config.setdefault("icon_settings", {})
    flags = icons.setdefault("ico_disabled", {})
    if disabled:
        flags[subject] = True
    else:
        flags.pop(subject, None)
    return config


def set_subject_folder_icon_override(config, subject, path):
    """设置某科目的资源管理器文件夹图标路径；path 为空表示清空该科目。"""
    icons = config.setdefault("icon_settings", {})
    overrides = icons.setdefault("ico_overrides", {})
    path = normalize_path(path)
    if path:
        overrides[subject] = path
        set_subject_folder_icon_disabled(config, subject, False)
    else:
        overrides.pop(subject, None)
    return config


def find_bundled_icon_dir():
    """返回“软件目录里的图标文件夹”（exe / 脚本旁边的 foldericons）。

    只看软件目录，**不去 exe 内部的临时目录（sys._MEIPASS）找**：
    学科图标不随程序打包，要带图标就把 foldericons 文件夹放在 exe 旁边；
    找不到就返回这个路径本身（is_dir() 为假），由调用方决定退到哪一步。
    """
    software = APP_DIR / SOFTWARE_ICON_DIR_NAME
    if software.is_dir():
        return {"png": software, "ico": software}
    # 兼容早期的 fileicons / 文件夹图标目录
    for legacy in (APP_DIR / "fileicons",
                   APP_DIR / "文件夹图标" / "PNG图标" / "必修一PNG图标"):
        if legacy.is_dir():
            return {"png": legacy, "ico": legacy}
    return {"png": software, "ico": software}


# ---------------- 内置图标：目录扫描与取用 ----------------

def builtin_icon_roots():
    """内置图标可能在哪几个目录（打包后在 exe 内部，源码运行时在软件目录）。

    内置图标是随程序走的只读素材，所以这里可以、也应该从 exe 内部取；
    “学科图标不从 _MEIPASS 找”那条规矩只针对用户自己的图标目录。
    返回多个是因为 exe 里只打进了 ico 那一套，png 可能放在 exe 旁边补齐。
    """
    roots = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        roots.append(Path(meipass) / BUILTIN_ICON_DIR_NAME)
    roots.append(APP_DIR / BUILTIN_ICON_DIR_NAME)
    roots.extend(Path(item) for item in BUILTIN_ICON_EXTRA_DIRS)
    found = []
    for root in roots:
        if root.is_dir() and root not in found:
            found.append(root)
    return found


def builtin_icon_root():
    """内置图标的主目录（报告用；没有素材时给出期望的位置）。"""
    roots = builtin_icon_roots()
    if roots:
        return roots[0]
    meipass = getattr(sys, "_MEIPASS", "")
    return (Path(meipass) if meipass else APP_DIR) / BUILTIN_ICON_DIR_NAME


def builtin_icon_cache_dir():
    """内置图标取出来之后放这里（desktop.ini 要指向一个程序退出后还在的路径）。"""
    return APP_DIR / BUILTIN_ICON_CACHE_DIR_NAME


def builtin_icon_version_of(subject):
    """内置图标里这个科目用的是哪个版本（现有素材只有一套，其中物理是粤教版）。"""
    return BUILTIN_ICON_SUBJECT_VERSIONS.get(subject, BUILTIN_ICON_DEFAULT_VERSION)


def _builtin_icon_files(root, tag, suffix):
    """列出某一类内置图标文件：[(册次, 路径), ...]（册次取目录名去掉 ICO图标/PNG图标）。

    现有素材有两种层级：PNG图标/<册次>PNG图标/<科目>.png、
    ICO图标/文件夹图标/<册次>ICO图标/<科目>.ico，所以按目录名后缀递归找，
    不写死中间那层目录名，以后换了排版也能扫到。
    """
    entries = []
    base = Path(root) / tag
    try:
        if not base.is_dir():
            return entries
        for folder in [base] + [item for item in base.rglob("*") if item.is_dir()]:
            book = "" if folder is base else folder.name[: -len(tag)]
            if folder is not base and not folder.name.lower().endswith(tag.lower()):
                continue
            for item in folder.iterdir():
                if item.is_file() and item.suffix.lower() == suffix:
                    entries.append((book, item))
    except Exception:
        return entries
    return entries


_BUILTIN_ICON_INDEX_CACHE = {}


def clear_builtin_icon_cache():
    """忘了之前的扫描结果（换了素材目录、或者刚放进新图标时用）。"""
    _BUILTIN_ICON_INDEX_CACHE.clear()


def builtin_icon_index(root=None):
    """扫描内置图标目录，返回 {科目: {册次: {"ico": 路径, "png": 路径}}}。"""
    if root:
        roots = [Path(root)]
        key = str(roots[0])
    else:
        roots = builtin_icon_roots()
        key = "|".join(str(item) for item in roots)
    cached = _BUILTIN_ICON_INDEX_CACHE.get(key)
    if cached is not None:
        return cached
    index = {}
    for root in roots:
        for kind, tag, suffix in BUILTIN_ICON_KINDS:
            for book, path in _builtin_icon_files(root, tag, suffix):
                subject = path.stem.strip()
                if not book or not subject:
                    continue
                slot = index.setdefault(subject, {}).setdefault(book, {})
                # 先扫到的（exe 内部那套）优先，后面的只补它没有的
                slot.setdefault(kind, path)
    _BUILTIN_ICON_INDEX_CACHE[key] = index
    return index


def builtin_icon_books(icon_subject, root=None):
    """某个科目内置图标有哪几册（按 BUILTIN_ICON_BOOK_ORDER 排）。"""
    books = list((builtin_icon_index(root).get(icon_subject) or {}).keys())
    order = {name: position for position, name in enumerate(BUILTIN_ICON_BOOK_ORDER)}
    return sorted(books, key=lambda name: (order.get(name, len(order)), name))


def builtin_icon_subjects(root=None):
    """内置图标里到底有哪些科目（按 BUILTIN_ICON_SUBJECTS 的顺序排）。"""
    names = list(builtin_icon_index(root).keys())
    order = {name: position for position, name in enumerate(BUILTIN_ICON_SUBJECTS)}
    return sorted(names, key=lambda name: (order.get(name, len(order)), name))


def builtin_book_choices(icon_subject, version=None):
    """册次下拉框里能选什么：版本对不上（那是还没收录的版本）就一个都没有。"""
    if version and version != builtin_icon_version_of(icon_subject):
        return []
    return builtin_icon_books(icon_subject)


def icon_source_of(config):
    """图标来源：builtin（内置图标）或 custom（自定义图标，默认）。"""
    value = ((config.get("icon_settings") or {}).get("icon_source")
             if isinstance(config.get("icon_settings"), dict) else None)
    return value if value in (ICON_SOURCE_BUILTIN, ICON_SOURCE_CUSTOM) else DEFAULT_ICON_SOURCE


def icon_source_title(value):
    for key, title in ICON_SOURCES:
        if key == value:
            return title
    return ICON_SOURCES[-1][1]


def builtin_icon_choice(config, subject):
    """某科目的内置图标选择：学段 / 版本 / 图标科目 / 册次（缺省用默认值）。"""
    icons = config.get("icon_settings") if isinstance(config.get("icon_settings"), dict) else {}
    choices = icons.get("builtin") if isinstance(icons.get("builtin"), dict) else {}
    raw = choices.get(subject)
    raw = raw if isinstance(raw, dict) else {}
    stage = raw.get("stage")
    version = raw.get("version")
    icon_subject = raw.get("subject")
    book = raw.get("book")
    return {
        "stage": stage if stage in BUILTIN_ICON_STAGES else BUILTIN_ICON_DEFAULT_STAGE,
        # 版本默认用这个科目实有的那套（物理是粤教版），省得新加科目一上来就“暂无图标”
        "version": (version if version in BUILTIN_ICON_VERSIONS
                    else builtin_icon_version_of(sanitize_subject_name(subject) or subject)),
        "subject": sanitize_subject_name(icon_subject) or subject,
        "book": book if isinstance(book, str) else "",
    }


def set_builtin_icon_choice(config, subject, stage=None, version=None,
                            icon_subject=None, book=None):
    """写某个科目的内置图标选择（只改传进来的那几项）。"""
    icons = config.setdefault("icon_settings", {})
    choices = icons.setdefault("builtin", {})
    current = builtin_icon_choice(config, subject)
    if stage in BUILTIN_ICON_STAGES:
        current["stage"] = stage
    if version in BUILTIN_ICON_VERSIONS:
        current["version"] = version
    clean_subject = sanitize_subject_name(icon_subject) if icon_subject else ""
    if clean_subject:
        current["subject"] = clean_subject
    if isinstance(book, str):
        current["book"] = book
    choices[subject] = current
    return current


def builtin_icon_path(config, subject, kind="ico"):
    """按科目的内置选择找图标文件；没有对应素材时返回 None。"""
    choice = builtin_icon_choice(config, subject)
    if choice["stage"] != BUILTIN_ICON_DEFAULT_STAGE:
        return None
    if choice["version"] != builtin_icon_version_of(choice["subject"]):
        return None
    books = builtin_icon_index().get(choice["subject"]) or {}
    if not books:
        return None
    if choice["book"]:
        # 用户明确选了某一册：那一册没有这个科目的图标就是“暂无”，不拿别的册顶
        found = (books.get(choice["book"]) or {}).get(kind)
    else:
        # 还没选过册次：这一科的第一册（按教材顺序）
        book = builtin_icon_books(choice["subject"])[0]
        found = (books.get(book) or {}).get(kind)
    return Path(found) if found else None


def builtin_icon_file(config, subject, kind="ico"):
    """内置图标“可以长期使用”的路径。

    打包后图标在 exe 内部的临时目录里，程序一退出就没了，写进 desktop.ini 就成了死路径；
    所以这种情况下先复制一份到软件目录的“内置图标”里再返回（源码运行时直接用原文件）。
    """
    path = builtin_icon_path(config, subject, kind)
    if path is None:
        return None
    meipass = getattr(sys, "_MEIPASS", "")
    if not meipass:
        return path
    try:
        inside = Path(meipass).resolve() in Path(path).resolve().parents
    except Exception:
        inside = False
    if not inside:
        return path
    parts = list(Path(path).parts[-2:])
    target = builtin_icon_cache_dir() / "-".join(parts)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or target.stat().st_size != Path(path).stat().st_size:
            shutil.copyfile(str(path), str(target))
    except Exception:
        return path
    return target


def normalize_path(path):
    """统一路径分隔符：Qt 文件对话框会返回正斜杠，这里统一成 Windows 反斜杠。"""
    path = (path or "").strip()
    if not path:
        return path
    return os.path.normpath(path)


def sanitize_subject_name(name):
    """科目名去掉首尾空白与 Windows 文件名非法字符。"""
    name = re.sub(r'[\\/:*?"<>|]', "", (name or "").strip())
    return name.strip()


def subject_path_for(config, subject):
    """取科目目标目录，未配置时退回到 D:\\<科目名>。"""
    paths = config.get("subject_paths") or {}
    path = normalize_path(paths.get(subject, ""))
    return path or f"D:\\{subject}"


def active_subject_paths(config):
    """只返回启用科目的 {科目名: 目标目录}。"""
    paths = config.get("subject_paths") or {}
    result = {}
    for name in active_subjects(config):
        path = normalize_path(paths.get(name, ""))
        result[name] = path or f"D:\\{name}"
    return result


def active_subjects(config):
    """返回启用的科目名列表，顺序即界面顺序。"""
    return [item["name"] for item in config.get("subjects", []) if item.get("enabled", True)]


def all_subject_names(config):
    return [item["name"] for item in config.get("subjects", [])]


def hash_password(password):
    # 盐跟着软件名走（现在是“桌面课代表”）
    return hashlib.sha256((APP_NAME + ":" + password).encode("utf-8")).hexdigest()


def hash_password_legacy(password):
    """改名前那套（盐用的是旧软件名）：只用来兼容已经设过的密码。"""
    return hashlib.sha256((LEGACY_PASSWORD_SALT + ":" + password).encode("utf-8")).hexdigest()


def _coerce_subject_records(raw_subjects, raw_paths):
    """把配置里的科目数据整理成 [{'name','enabled'}]，非法内容直接丢弃。"""
    records = []
    seen = set()
    raw_list = raw_subjects if isinstance(raw_subjects, list) else []
    for item in raw_list:
        if isinstance(item, dict):
            name = sanitize_subject_name(item.get("name", ""))
            enabled = bool(item.get("enabled", True))
        elif isinstance(item, str):
            name = sanitize_subject_name(item)
            enabled = True
        else:
            continue
        if not name or name in seen:
            continue
        seen.add(name)
        records.append({"name": name, "enabled": enabled})

    # 兼容旧配置：没有 subjects 字段时，用 subject_paths 的键或默认科目补齐
    if not records:
        source = list(raw_paths.keys()) if isinstance(raw_paths, dict) and raw_paths else list(SUBJECTS)
        for name in source:
            name = sanitize_subject_name(name)
            if not name or name in seen:
                continue
            seen.add(name)
            records.append({"name": name, "enabled": True})
    return records


def rename_subject_in_config(config, old_name, new_name):
    """科目改名：路径、单科图标、清空标记一起搬到新名下（不丢设置）。

    改名后图标文件仍叫旧名字，按名字找就对不上了，所以把当前实际用着的
    图标路径写成“单科指定”，改名之后照样显示同一张图。
    返回 True 表示改成功；名字为空、重名、没有这个科目都返回 False。
    """
    old_name = sanitize_subject_name(old_name)
    new_name = sanitize_subject_name(new_name)
    if not old_name or not new_name or old_name == new_name:
        return False
    records = config.get("subjects") or []
    if not any(item.get("name") == old_name for item in records):
        return False
    if any(item.get("name") == new_name for item in records):
        return False

    # 先把改名前的图标状态记下来
    app_icon = subject_icon_display_path(old_name, config)
    folder_icon = folder_icon_display_path(old_name, config)
    app_disabled = subject_icon_disabled(config, old_name)
    folder_disabled = subject_folder_icon_disabled(config, old_name)

    paths = config.setdefault("subject_paths", {})
    old_path = normalize_path(paths.get(old_name, "")) or subject_path_for(config, old_name)
    paths.pop(old_name, None)
    paths[new_name] = old_path

    for item in records:
        if item.get("name") == old_name:
            item["name"] = new_name

    icons = config.setdefault("icon_settings", {})
    for key in ("overrides", "ico_overrides", "icon_disabled", "ico_disabled"):
        (icons.get(key) or {}).pop(old_name, None)
    choices = icons.get("builtin") if isinstance(icons.get("builtin"), dict) else {}
    if old_name in choices:
        choices[new_name] = choices.pop(old_name)
    set_subject_override(config, new_name, "")
    set_subject_folder_icon_override(config, new_name, "")
    if icon_source_of(config) == ICON_SOURCE_BUILTIN:
        # 内置图标模式：图标跟着“选择”走，别把它固化成单科指定的路径
        if app_disabled:
            set_subject_icon_disabled(config, new_name, True)
        if folder_disabled:
            set_subject_folder_icon_disabled(config, new_name, True)
        return True
    if app_icon and Path(app_icon).is_file():
        set_subject_override(config, new_name, app_icon)
    if folder_icon and Path(folder_icon).is_file():
        set_subject_folder_icon_override(config, new_name, folder_icon)
    if app_disabled:
        set_subject_icon_disabled(config, new_name, True)
    if folder_disabled:
        set_subject_folder_icon_disabled(config, new_name, True)
    return True


def _looks_like_bundled_icon_dir(path):
    """判断这个路径是不是程序自带的图标目录（源码目录或打包后的内部目录）。"""
    try:
        value = Path(normalize_path(path))
        if value.name.lower() not in (SOFTWARE_ICON_DIR_NAME, "fileicons"):
            return False
        parents = {str(APP_DIR).lower(), str(resource_dir()).lower()}
        return str(value.parent).lower() in parents
    except Exception:
        return False


def _coerce_icon_settings(raw_icons, legacy_tutorial):
    # detect=False：默认配置里那份“foldericons 里自动认到的单科图标”只用于
    # 新建 / 重写配置，不能悄悄塞进用户已有的配置里（否则用户清空过的科目会自己长回来）
    icons = default_icon_settings(detect=False)
    if isinstance(raw_icons, dict):
        for key in ("png_dir", "ico_dir"):
            value = raw_icons.get(key)
            if isinstance(value, str) and value.strip():
                icons[key] = normalize_path(value)
        if raw_icons.get("icon_source") in (ICON_SOURCE_BUILTIN, ICON_SOURCE_CUSTOM):
            icons["icon_source"] = raw_icons["icon_source"]
        raw_builtin = raw_icons.get("builtin")
        if isinstance(raw_builtin, dict):
            for name, choice in raw_builtin.items():
                clean = sanitize_subject_name(name)
                if not clean or not isinstance(choice, dict):
                    continue
                stage = choice.get("stage")
                version = choice.get("version")
                subject = sanitize_subject_name(choice.get("subject", ""))
                book = choice.get("book")
                subject = subject or clean
                version = version if version in BUILTIN_ICON_VERSIONS else BUILTIN_ICON_DEFAULT_VERSION
                book = book if isinstance(book, str) else ""
                if book and book not in builtin_icon_books(subject):
                    # 素材里没有这一册（换了版本或没收录）：当成“用这一科的第一册”
                    book = ""
                icons["builtin"][clean] = {
                    "stage": stage if stage in BUILTIN_ICON_STAGES else BUILTIN_ICON_DEFAULT_STAGE,
                    "version": version,
                    "subject": subject,
                    "book": book,
                }
        # 旧版本把“学科文件夹图标”默认成了程序自带目录，
        # 现在它表示资源管理器里显示的图标目录，默认 D:\foldericons
        if _looks_like_bundled_icon_dir(icons.get("ico_dir", "")):
            icons["ico_dir"] = normalize_path(FOLDER_ICON_DIR_DEFAULT)
        if isinstance(raw_icons.get("tutorial_url"), str):
            icons["tutorial_url"] = raw_icons["tutorial_url"].strip()
        raw_overrides = raw_icons.get("overrides")
        if isinstance(raw_overrides, dict):
            for name, path in raw_overrides.items():
                clean = sanitize_subject_name(name)
                if clean and isinstance(path, str) and path.strip():
                    icons["overrides"][clean] = normalize_path(path)
        # 资源管理器文件夹图标也可以单科指定（icon_settings.ico_overrides）
        raw_ico_overrides = raw_icons.get("ico_overrides")
        if isinstance(raw_ico_overrides, dict):
            for name, path in raw_ico_overrides.items():
                clean = sanitize_subject_name(name)
                if clean and isinstance(path, str) and path.strip():
                    icons["ico_overrides"][clean] = normalize_path(path)
        # 被“清空”过的科目（不用图标）
        for key, target in (("icon_disabled", "icon_disabled"), ("ico_disabled", "ico_disabled")):
            raw_flags = raw_icons.get(key)
            if isinstance(raw_flags, dict):
                for name, flag in raw_flags.items():
                    clean = sanitize_subject_name(name)
                    if clean and flag:
                        icons[target][clean] = True
    elif isinstance(legacy_tutorial, str) and legacy_tutorial.strip():
        icons["tutorial_url"] = legacy_tutorial.strip()
    return icons


def _coerce_password_settings(raw_password):
    settings = {
        "enabled": False,
        "hash": hash_password(DEFAULT_PASSWORD),
        "scopes": {key: True for key, _ in PASSWORD_SCOPES},
    }
    if not isinstance(raw_password, dict):
        return settings
    settings["enabled"] = bool(raw_password.get("enabled", False))
    if isinstance(raw_password.get("hash"), str) and len(raw_password["hash"]) == 64:
        settings["hash"] = raw_password["hash"]
    raw_scopes = raw_password.get("scopes")
    if isinstance(raw_scopes, dict):
        for key, _ in PASSWORD_SCOPES:
            if key in raw_scopes:
                settings["scopes"][key] = bool(raw_scopes[key])
    return settings


def load_config():
    config = {
        "subjects": default_subject_records(),
        "subject_paths": default_subject_paths(),
        "icon_settings": default_icon_settings(),
        "desktop_paths": default_desktop_paths(),
        "password": {
            "enabled": False,
            "hash": hash_password(DEFAULT_PASSWORD),
            "scopes": {key: True for key, _ in PASSWORD_SCOPES},
        },
        "scan_mode": DEFAULT_SCAN_MODE,
        "scan_interval_ms": DEFAULT_SCAN_INTERVAL_MS,
        "schedule_times": [],
        "organize_on_start": False,
        "clock_source": DEFAULT_CLOCK_SOURCE,
        "network_time_server": DEFAULT_NTP_SERVER,
        "ntp_interval_minutes": DEFAULT_NTP_INTERVAL_MINUTES,
        "background_image": default_background_setting(),
        "background_fill": DEFAULT_BACKGROUND_FILL,
        "background_brightness": DEFAULT_BACKGROUND_BRIGHTNESS,
        "autostart_enabled": False,
        "check_autostart_on_start": True,
        "logging_enabled": True,
        "tutorial_url": "",
    }
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                raw_paths = data.get("subject_paths") if isinstance(data.get("subject_paths"), dict) else {}
                config["subjects"] = _coerce_subject_records(data.get("subjects"), raw_paths)

                # 路径只保留表格里仍然存在的科目，历史配置里的废弃键会被丢弃
                merged_paths = {}
                for item in config["subjects"]:
                    name = item["name"]
                    saved = raw_paths.get(name)
                    if not isinstance(saved, str) or not saved.strip():
                        saved = default_subject_paths().get(name, f"D:\\{name}")
                    merged_paths[name] = normalize_path(saved)
                config["subject_paths"] = merged_paths

                legacy_tutorial = data.get("tutorial_url")
                config["icon_settings"] = _coerce_icon_settings(data.get("icon_settings"), legacy_tutorial)
                if not config["icon_settings"]["tutorial_url"] and isinstance(legacy_tutorial, str):
                    config["icon_settings"]["tutorial_url"] = legacy_tutorial.strip()

                if isinstance(data.get("password"), dict):
                    config["password"] = _coerce_password_settings(data["password"])
                elif isinstance(data.get("password_hash"), str) and len(data["password_hash"]) == 64:
                    # 旧版本：password_hash 字段，默认密码 2580 视作未启用
                    config["password"] = _coerce_password_settings({
                        "enabled": data["password_hash"] != hash_password(DEFAULT_PASSWORD),
                        "hash": data["password_hash"],
                    })

                if isinstance(data.get("autostart_enabled"), bool):
                    config["autostart_enabled"] = data["autostart_enabled"]
                if isinstance(data.get("check_autostart_on_start"), bool):
                    config["check_autostart_on_start"] = data["check_autostart_on_start"]
                # 软件日志开关：老配置里没有这一项时按“开”处理
                if isinstance(data.get("logging_enabled"), bool):
                    config["logging_enabled"] = data["logging_enabled"]
                if isinstance(legacy_tutorial, str):
                    config["tutorial_url"] = legacy_tutorial

                # 桌面目录：配置里没写（旧版本）就用自动识别的结果，
                # 由 migrate_config_paths / save_config 写回配置文件。
                saved_desktops = _coerce_desktop_paths(data.get("desktop_paths"))
                if saved_desktops:
                    config["desktop_paths"] = saved_desktops

                # 识别模式与时钟设置
                config["scan_mode"] = scan_mode_of(data)
                config["scan_interval_ms"] = scan_interval_ms_of(data)
                config["schedule_times"] = _coerce_schedule_times(data.get("schedule_times"))
                if isinstance(data.get("organize_on_start"), bool):
                    config["organize_on_start"] = data["organize_on_start"]
                config["clock_source"] = clock_source_of(data)
                config["network_time_server"] = ntp_server_of(data)
                config["ntp_interval_minutes"] = ntp_interval_minutes_of(data)

                # 背景图：配置里没写（旧版本）就用软件目录里的 background.png
                saved_background = data.get("background_image")
                if isinstance(saved_background, str) and saved_background.strip():
                    config["background_image"] = _coerce_background_setting(saved_background)
                config["background_fill"] = background_fill_of(data)
                config["background_brightness"] = background_brightness_of(data)
    except Exception:
        pass

    # 保险：保证每个科目都有路径条目
    for item in config["subjects"]:
        config["subject_paths"].setdefault(item["name"], f"D:\\{item['name']}")
    return config


def save_config(config):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def commit_config(config):
    """改动即时落盘；失败时返回错误信息，成功返回 None。"""
    try:
        save_config(config)
        return None
    except Exception as exc:
        return str(exc)


# ---------------- 软件日志 ----------------
# 一行一条，按天一个文件：<软件目录>/log/2026-10-03.txt
# 只记在本机，用来给用户上报问题；写日志失败绝不影响软件运行。

LOG_DIR_NAME = "log"
# 只保留最近这些天的日志文件（更早的自动删掉）
LOG_KEEP_DAYS = 30
# 界面上的类型名（顺序就是筛选框里的顺序）
LOG_LEVELS = (("info", "信息"), ("warn", "警告"), ("error", "错误"))
LOG_LEVEL_LABELS = dict(LOG_LEVELS)
# 日志首行的样式：08:12:33 [信息] 内容
LOG_LINE_RE = re.compile(r"^(\d{2}:\d{2}:\d{2})\s*\[([^\]]+)\]\s?(.*)$")
LOG_LABEL_TO_LEVEL = {label: key for key, label in LOG_LEVELS}
_LOG_LOCK = threading.Lock()


def parent_guard_pending(widget, skip=None):
    """顺着父窗口往上找带 guard_pending 的窗口，用它的判断拦“打开”类操作。

    说明窗口、日志窗口这类**独立弹窗**，`widget.window()` 是它自己，
    拿不到设置窗口那套判断，所以要顺着 parentWidget() 的链往上找。
    返回 True 表示“还有待处理的文件，已经拦下并提示过了”。
    """
    origin = widget.parentWidget() if widget is not None else None
    while origin is not None:
        if origin is not skip and hasattr(origin, "guard_pending"):
            try:
                return bool(origin.guard_pending())
            except Exception:
                return False
        origin = origin.parentWidget()
    return False


def log_dir():
    """日志目录：软件目录（exe / 脚本旁边）下的 log，**不用**打包临时目录。"""
    return APP_DIR / LOG_DIR_NAME


def log_enabled(config=None):
    """日志开关（配置里没有这一项时按“开”处理）。"""
    if isinstance(config, dict):
        return bool(config.get("logging_enabled", True))
    try:
        return bool(load_config().get("logging_enabled", True))
    except Exception:
        return True


def log_line(level, message, config=None):
    """写一条日志；返回是否真的写进去了。"""
    try:
        if not log_enabled(config):
            return False
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        moment = datetime.datetime.now()
        label = LOG_LEVEL_LABELS.get(level, str(level))
        text = str(message).replace("\r\n", "\n").rstrip()
        if not text:
            return False
        with _LOG_LOCK:
            with open(folder / f"{moment:%Y-%m-%d}.txt", "a", encoding="utf-8") as handle:
                for index, line in enumerate(text.split("\n")):
                    if index == 0:
                        handle.write(f"{moment:%H:%M:%S} [{label}] {line}\n")
                    else:
                        # 多行内容缩进对齐，读起来还是一整条
                        handle.write(f"{' ' * 9}{line}\n")
        return True
    except Exception:
        return False


def log_info(message, config=None):
    return log_line("info", message, config)


def log_warn(message, config=None):
    return log_line("warn", message, config)


def log_error(message, config=None):
    return log_line("error", message, config)


def log_startup(config=None):
    """启动时的第一条日志：版本、运行方式、程序目录、日志开关。"""
    try:
        frozen = getattr(sys, "frozen", False)
        mode = "打包 exe" if frozen else f"源码（{Path(__file__).name}）"
        log_info(
            f"软件启动：{APP_FULL_NAME} {APP_VERSION}\n"
            f"运行方式：{mode}\n"
            f"程序目录：{APP_DIR}\n"
            f"系统 / Python：{platform.platform()} / {platform.python_version()}\n"
            f"日志：{'已开启' if log_enabled(config) else '已关闭'}（目录 {log_dir()}）",
            config,
        )
    except Exception:
        pass


def log_shutdown():
    """退出时记一条，方便看出软件是正常退出还是被强杀的。"""
    try:
        log_info("软件退出")
    except Exception:
        pass


def install_exception_logger():
    """没被捕获的异常也写进日志（用户上报时能看到完整堆栈）。"""
    def _hook(exc_type, exc_value, exc_traceback):
        try:
            detail = "".join(
                traceback.format_exception(exc_type, exc_value, exc_traceback)).strip()
            log_error(f"程序出错：{exc_type.__name__}\n{detail}")
        except Exception:
            pass
        try:
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
        except Exception:
            pass
    try:
        sys.excepthook = _hook
    except Exception:
        pass


def list_log_files():
    """按日期从新到旧列出日志文件。"""
    try:
        files = [path for path in log_dir().glob("*.txt") if path.is_file()]
    except Exception:
        return []
    return sorted(files, key=lambda path: path.name, reverse=True)


def parse_log_entries(text):
    """把日志文本拆成一条条 ((时间, 类型), 内容)。

    多行的那一条（续行缩进）会跟在它自己的首行后面。
    """
    entries = []
    current = None
    for line in str(text or "").splitlines():
        matched = LOG_LINE_RE.match(line)
        if matched:
            if current is not None:
                entries.append(current)
            current = {
                "time": matched.group(1),
                "level": LOG_LABEL_TO_LEVEL.get(matched.group(2), "info"),
                "label": matched.group(2),
                "lines": [matched.group(3)],
            }
        elif current is not None:
            current["lines"].append(line.strip())
    if current is not None:
        entries.append(current)
    return entries


def filter_log_entries(entries, level="all", keyword=""):
    """按类型 / 关键词筛选日志条目。"""
    keyword = (keyword or "").strip().lower()
    result = []
    for entry in entries:
        if level and level != "all" and entry.get("level") != level:
            continue
        if keyword:
            body = "\n".join(entry.get("lines") or []).lower()
            if keyword not in body:
                continue
        result.append(entry)
    return result


def format_log_entries(entries):
    """把日志条目拼成给人看的文本。"""
    blocks = []
    for entry in entries:
        lines = entry.get("lines") or [""]
        blocks.append(f"{entry.get('time', '')} [{entry.get('label', '')}] {lines[0]}")
        blocks.extend(f"         {line}" for line in lines[1:])
    return "\n".join(blocks)


def prune_logs(keep_days=LOG_KEEP_DAYS):
    """只保留最近几天的日志文件，返回删掉了几个。"""
    removed = 0
    try:
        limit = datetime.date.today() - datetime.timedelta(days=max(1, int(keep_days)))
        for path in list_log_files():
            try:
                day = datetime.datetime.strptime(path.stem, "%Y-%m-%d").date()
            except Exception:
                continue
            if day < limit:
                path.unlink()
                removed += 1
    except Exception:
        pass
    return removed


def password_enabled(config):
    return bool(config.get("password", {}).get("enabled", False))


def verify_password(password):
    """校验管理员密码：先按新盐，失败了再看是不是改名前设的老密码。

    老密码验证通过时顺手把哈希升级成新盐，之后就都用新的了。
    """
    config = load_config()
    stored = (config.get("password") or {}).get("hash")
    if not stored:
        return False
    if hash_password(password) == stored:
        return True
    if hash_password_legacy(password) != stored:
        return False
    try:
        config["password"]["hash"] = hash_password(password)
        commit_config(config)
    except Exception:
        pass
    return True


def password_scope_enabled(config, scope):
    if not password_enabled(config):
        return False
    return bool(config.get("password", {}).get("scopes", {}).get(scope, True))


def migrate_config_paths():
    """历史配置修正：正斜杠路径改为反斜杠；旧图标目录改名为 foldericons。

    V1.6：配置里还没有 desktop_paths 时，自动识别桌面路径并写回配置文件。
    """
    if not CONFIG_PATH.exists():
        return
    try:
        raw_data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        raw_paths = raw_data.get("subject_paths") if isinstance(raw_data, dict) else None
        need_fix = False
        if isinstance(raw_paths, dict):
            need_fix = any(
                isinstance(value, str) and value != normalize_path(value)
                for value in raw_paths.values()
            )
        if (
            not isinstance(raw_data, dict)
            or "subjects" not in raw_data
            or "icon_settings" not in raw_data
            or "desktop_paths" not in raw_data
            or "scan_mode" not in raw_data
            or "background_image" not in raw_data
            or "background_fill" not in raw_data
            or "background_brightness" not in raw_data
        ):
            need_fix = True
        # 桌面目录：正斜杠 / 重复 / 空值都要修正一次
        if isinstance(raw_data, dict):
            raw_desktops = raw_data.get("desktop_paths")
            if isinstance(raw_desktops, list) and _coerce_desktop_paths(raw_desktops) != raw_desktops:
                need_fix = True
            raw_times = raw_data.get("schedule_times")
            if isinstance(raw_times, list) and _coerce_schedule_times(raw_times) != raw_times:
                need_fix = True
            # 检测间隔必须是整数且不小于 10（旧版本存过小数/0）
            raw_interval = raw_data.get("scan_interval_ms")
            if (
                isinstance(raw_interval, bool)
                or not isinstance(raw_interval, int)
                or raw_interval < MIN_SCAN_INTERVAL_MS
            ):
                need_fix = True
            # 背景图：脚本目录 / 打包目录里的默认图统一记成文件名
            raw_background = raw_data.get("background_image")
            if isinstance(raw_background, str) and raw_background.strip() != _coerce_background_setting(raw_background):
                need_fix = True
        # 旧版本默认目录是 fileicons，已改名为 foldericons
        raw_icons = raw_data.get("icon_settings") if isinstance(raw_data, dict) else None
        if isinstance(raw_icons, dict):
            for key in ("png_dir", "ico_dir"):
                value = raw_icons.get(key)
                if isinstance(value, str) and Path(normalize_path(value)).name.lower() == "fileicons":
                    need_fix = True
        if need_fix:
            save_config(load_config())
    except Exception:
        pass


def _as_count(value):
    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    return count if count > 0 else 0


def subject_grid_rows(count):
    """按“每行 5 个”算需要几行。"""
    count = _as_count(count)
    if not count:
        return 0
    return (count + SUBJECTS_PER_ROW - 1) // SUBJECTS_PER_ROW


def grid_layout_for(count):
    """主界面科目区排布：每行 5 个，排满一行再排下一行。

    返回 [(每行个数, 行数), ...]，例如 7 个科目 → [(5, 1), (2, 1)]。
    """
    count = _as_count(count)
    if not count:
        return []
    rows = []
    remaining = count
    while remaining > 0:
        take = min(SUBJECTS_PER_ROW, remaining)
        rows.append((take, 1))
        remaining -= take
    return rows


def desktop_folder_exists(name, desktop_paths=None):
    """某个名字是不是桌面上的文件夹（用于旧忽略文件迁移时补反斜杠）。"""
    paths = desktop_paths or default_desktop_paths()
    for desktop in paths:
        try:
            if os.path.isdir(os.path.join(desktop, name)):
                return True
        except Exception:
            continue
    return False


def ignore_scope_key(path):
    """把桌面目录路径换算成忽略规则的索引键（大小写不敏感）。"""
    path = normalize_path(path)
    if not path:
        return ""
    try:
        return os.path.normcase(os.path.abspath(path))
    except Exception:
        return path.lower()


def normalize_ignore_scope(scope):
    """把忽略规则的作用范围统一成 IGNORE_SCOPE_ALL 或规范化后的目录路径。"""
    text = (scope or "").strip()
    if not text or text in IGNORE_ALL_ALIASES:
        return IGNORE_SCOPE_ALL
    return normalize_path(text)


def _parse_ignore_header(line):
    """识别 [通用] / [D:\\Desktop] 这样的分组标题行；不是标题就返回 None。"""
    if len(line) < 3 or not line.startswith("[") or not line.endswith("]"):
        return None
    inner = line[1:-1].strip()
    if not inner:
        return None
    if inner in IGNORE_ALL_ALIASES:
        return IGNORE_SCOPE_ALL
    # 真正的分组标题里写的是完整路径（含盘符或 UNC），文件名里不可能长这样
    if re.match(r"^[a-zA-Z]:", inner) or inner.startswith("\\\\"):
        return normalize_path(inner)
    return None


def ensure_ignore_file():
    """返回 ignore.txt 路径；不存在时创建，并自动迁移旧的 忽略.txt。"""
    if not IGNORE_PATH.exists():
        migrate_legacy_ignore_file()
    if not IGNORE_PATH.exists():
        try:
            IGNORE_PATH.write_text(IGNORE_FILE_HEADER, encoding="utf-8")
        except Exception:
            pass
    return IGNORE_PATH


def migrate_legacy_ignore_file():
    """把旧的“忽略.txt”迁移为 ignore.txt，并给文件夹条目补上反斜杠。"""
    if IGNORE_PATH.exists() or not LEGACY_IGNORE_PATH.exists():
        return
    try:
        raw_lines = LEGACY_IGNORE_PATH.read_text(encoding="utf-8").splitlines()
    except Exception:
        raw_lines = []

    entries = []
    for line in raw_lines:
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if not name.endswith("\\") and desktop_folder_exists(name):
            name += "\\"
        entries.append(name)

    try:
        save_ignore_data({IGNORE_SCOPE_ALL: entries})
        LEGACY_IGNORE_PATH.unlink()
    except Exception:
        pass


def read_ignore_data():
    """读取 ignore.txt，返回 {作用范围: [条目, ...]}。

    IGNORE_SCOPE_ALL 是“通用”分组，对所有桌面目录生效；
    其它键是桌面目录的完整路径，只对那个目录生效。
    旧版本那种不带分组标题的平铺写法，会全部当作“通用”规则，
    所以升级后行为和老版本完全一致。
    """
    ensure_ignore_file()
    data = {}
    scope = IGNORE_SCOPE_ALL
    try:
        text = IGNORE_PATH.read_text(encoding="utf-8") if IGNORE_PATH.exists() else ""
    except Exception:
        text = ""
    for line in text.splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        header = _parse_ignore_header(entry)
        if header is not None:
            scope = header
            data.setdefault(scope, [])
            continue
        data.setdefault(scope, []).append(entry)
    return _canonicalize_ignore_scopes(data)


def _canonicalize_ignore_scopes(data):
    """把分组标题换算成配置里那个目录的写法。

    这样 [d:\\desktop] 和配置里的 D:\\Desktop 会被认成同一个目录，
    界面上不会出现两页、保存时也不会写成两段。
    不在扫描列表里的目录原样保留（规则不丢）。
    """
    if not data:
        return data or {}
    try:
        mapping = {
            ignore_scope_key(path): normalize_path(path)
            for path in desktop_paths_of(load_config())
        }
    except Exception:
        return data
    if not mapping:
        return data

    result = {}
    for scope, entries in data.items():
        scope = normalize_ignore_scope(scope)
        if scope != IGNORE_SCOPE_ALL:
            scope = mapping.get(ignore_scope_key(scope), scope)
        result.setdefault(scope, []).extend(entries or [])
    return result


def ignore_entries_for(data, scope):
    """取某个作用范围里的条目（副本，保持原有顺序）。"""
    return list((data or {}).get(normalize_ignore_scope(scope)) or [])


def save_ignore_data(data):
    """把 {作用范围: [条目]} 写回 ignore.txt：通用在前，各桌面目录在后。"""
    order = [IGNORE_SCOPE_ALL]
    for path in desktop_paths_of(load_config()):
        scope = normalize_ignore_scope(path)
        if scope not in order:
            order.append(scope)
    for scope in (data or {}):
        scope = normalize_ignore_scope(scope)
        if scope not in order:
            order.append(scope)

    blocks = []
    for scope in order:
        entries = []
        seen = set()
        for line in (data or {}).get(scope, []) or []:
            entry = (line or "").strip()
            if not entry or entry.startswith("#") or entry in seen:
                continue
            seen.add(entry)
            entries.append(entry)
        if not entries:
            continue
        title = IGNORE_ALL_TITLE if scope == IGNORE_SCOPE_ALL else scope
        blocks.append(f"[{title}]\n" + "\n".join(entries))

    content = IGNORE_FILE_HEADER.rstrip("\n") + "\n"
    if blocks:
        content += "\n" + "\n\n".join(blocks) + "\n"
    IGNORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    IGNORE_PATH.write_text(content, encoding="utf-8")


def add_ignore_entry(entry, scope=None):
    """往某个桌面目录（scope 为空表示“通用”）的分组里追加一条忽略规则。"""
    entry = (entry or "").strip()
    if not entry:
        return
    scope = normalize_ignore_scope(scope)
    data = read_ignore_data()
    entries = data.setdefault(scope, [])
    if entry not in entries:
        entries.append(entry)
    save_ignore_data(data)


def _split_ignore_rules(data):
    """把分组数据拆成“通用规则 + 分目录规则”的集合形式。"""
    files = set()
    folders = set()
    scoped = {}
    for scope, entries in (data or {}).items():
        bucket_files = set()
        bucket_folders = set()
        for entry in entries or []:
            entry = (entry or "").strip()
            if not entry or entry.startswith("#"):
                continue
            if entry.endswith("\\"):
                name = entry[:-1].strip()
                if name:
                    bucket_folders.add(name)
            else:
                bucket_files.add(entry)
        if scope == IGNORE_SCOPE_ALL:
            files |= bucket_files
            folders |= bucket_folders
            continue
        if not bucket_files and not bucket_folders:
            continue
        key = ignore_scope_key(scope)
        if not key:
            continue
        if key not in scoped:
            scoped[key] = (set(), set())
        scoped[key][0].update(bucket_files)
        scoped[key][1].update(bucket_folders)
    return files, folders, scoped


def parse_ignore_entries():
    """读取 ignore.txt，返回（通用规则, 分目录规则）。

    通用规则：(文件名集合, 文件夹名集合)，对所有桌面目录生效；
    分目录规则：{目录索引键: (文件名集合, 文件夹名集合)}，只对那个目录生效。
    条目末尾带反斜杠表示文件夹，不带反斜杠只匹配文件。
    """
    try:
        return _split_ignore_rules(read_ignore_data())
    except Exception:
        return set(), set(), {}


# ---------------- 时钟（系统时间 / 网络时间） ----------------

def query_ntp_time(server, timeout=NTP_TIMEOUT_SECONDS):
    """向 NTP 服务器查一次时间；失败时抛异常。"""
    import socket
    import struct

    host = (server or DEFAULT_NTP_SERVER).strip()
    if not host:
        raise ValueError("没有填写 NTP 服务器地址")
    address = socket.gethostbyname(host)
    packet = b"\x1b" + 47 * b"\x00"
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (address, NTP_PORT))
        data, _address = sock.recvfrom(1024)
    finally:
        try:
            sock.close()
        except Exception:
            pass
    if len(data) < 48:
        raise ValueError("NTP 服务器返回的数据不完整")
    unpacked = struct.unpack("!12I", data[:48])
    seconds, fraction = unpacked[10], unpacked[11]
    if not seconds:
        raise ValueError("NTP 服务器没有返回有效时间")
    return datetime.datetime.fromtimestamp(
        seconds - NTP_EPOCH_OFFSET + fraction / float(2 ** 32)
    )


class NtpSyncThread(QThread):
    """后台去 NTP 服务器取时间，避免卡住界面。"""

    done = pyqtSignal(object, str)

    def __init__(self, server, parent=None):
        super().__init__(parent)
        self.server = server

    def run(self):
        try:
            value = query_ntp_time(self.server)
        except Exception as exc:
            self.done.emit(None, str(exc) or exc.__class__.__name__)
            return
        self.done.emit(value, "")


class ClockService(QObject):
    """当前时间的来源：系统时间，或者网络时间（NTP）。

    网络时间取的是“网络时间 - 本机时间”的偏差，取不到就自动回退系统时间，
    并且每隔“同步间隔”（默认 10 分钟，设置里可改）自动重新校时一次。
    """

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = DEFAULT_CLOCK_SOURCE
        self.server = DEFAULT_NTP_SERVER
        self.interval_minutes = DEFAULT_NTP_INTERVAL_MINUTES
        self.error = ""
        self.syncing = False
        self.last_sync = None
        self._offset = datetime.timedelta(0)
        self._thread = None

    def configure(self, source, server, interval_minutes=None):
        """设置时间来源；切换成网络时间时自动校一次时。"""
        source = source if source in dict(CLOCK_SOURCES) else DEFAULT_CLOCK_SOURCE
        server = (server or "").strip() or DEFAULT_NTP_SERVER
        if interval_minutes is not None:
            try:
                interval_minutes = int(interval_minutes)
            except (TypeError, ValueError):
                interval_minutes = DEFAULT_NTP_INTERVAL_MINUTES
            self.interval_minutes = max(
                MIN_NTP_INTERVAL_MINUTES, min(MAX_NTP_INTERVAL_MINUTES, interval_minutes)
            )
        changed = (source != self.source) or (server != self.server)
        self.source = source
        self.server = server
        if changed and source == "network":
            self.sync()
        return changed

    def now(self):
        """当前时间：网络时间模式下用校时得到的偏差，否则就是系统时间。"""
        if self.source == "network":
            self._maybe_resync()
        return datetime.datetime.now() + self._offset

    def resync_seconds(self):
        """自动校时间隔（秒）。"""
        try:
            minutes = int(self.interval_minutes)
        except (TypeError, ValueError):
            minutes = DEFAULT_NTP_INTERVAL_MINUTES
        minutes = max(MIN_NTP_INTERVAL_MINUTES, min(MAX_NTP_INTERVAL_MINUTES, minutes))
        return minutes * 60

    def _maybe_resync(self):
        if self.syncing:
            return
        if self.last_sync is None:
            self.sync()
            return
        if (datetime.datetime.now() - self.last_sync).total_seconds() > self.resync_seconds():
            self.sync()

    def sync(self):
        if self.syncing:
            return
        self.syncing = True
        self.error = ""
        self.changed.emit()
        self._thread = NtpSyncThread(self.server, self)
        self._thread.done.connect(self._on_synced)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def _on_synced(self, value, error):
        self.syncing = False
        self.last_sync = datetime.datetime.now()
        if value is None:
            self.error = error or "获取网络时间失败"
        else:
            self.error = ""
            self._offset = value - datetime.datetime.now()
        self.changed.emit()

    def status_text(self):
        """给设置界面看的说明文字（不是网络时间就返回空串）。"""
        if self.source != "network":
            return ""
        if self.syncing:
            return f"正在从 {self.server} 获取网络时间……"
        if self.error:
            return f"获取网络时间失败（{self.error}），已回退使用系统时间。"
        return f"网络时间已同步（{self.server}，每 {self.interval_minutes} 分钟自动同步）"


_CLOCK_SERVICE = None


def clock_service():
    """全局共用一个时钟：设置界面显示的和定时触发的用的是同一个时间。"""
    global _CLOCK_SERVICE
    if _CLOCK_SERVICE is None:
        _CLOCK_SERVICE = ClockService()
    return _CLOCK_SERVICE


# ---------------- 通用界面辅助 ----------------

def run_dialog(dialog):
    """弹一个模态对话框。

    单独抽成一个函数，是为了方便测试里替换掉（测试环境里没人点按钮，
    直接 exec_() 会一直卡在事件循环里）。
    """
    return dialog.exec_()


def confirm_box(parent, title, text, default_cancel=True):
    """询问框：按钮固定为“确定 / 取消”。返回 True 表示点了确定。"""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setIcon(QMessageBox.Question)
    box.setText(text)
    ok_button = box.addButton("确定", QMessageBox.AcceptRole)
    cancel_button = box.addButton("取消", QMessageBox.RejectRole)
    box.setDefaultButton(cancel_button if default_cancel else ok_button)
    box.exec_()
    return box.clickedButton() is ok_button


def keep_text_left(edit):
    """让输入框默认显示文字最左边，不用先滑动才能看到开头。"""
    try:
        if not edit.hasFocus():
            edit.setCursorPosition(0)
    except Exception:
        pass


def primary_screen_geometry():
    """主屏可用区域；取不到时返回 None。"""
    try:
        screen = QApplication.primaryScreen()
        if screen is not None:
            return screen.availableGeometry()
    except Exception:
        pass
    return None


def unique_destination_path(dest_dir, name, is_dir=False):
    """目标目录里已经有同名项时，生成“名字 (2) / 名字 (3) …”。"""
    if is_dir:
        base, ext = name, ""
    else:
        base, ext = os.path.splitext(name)
    index = 2
    while index < 10000:
        candidate = os.path.join(dest_dir, f"{base} ({index}){ext}")
        if not os.path.exists(candidate):
            return candidate
        index += 1
    return os.path.join(dest_dir, f"{base} ({index}){ext}")


# Windows 任务对话框那种“带箭头 → 的大选项”的样式
COMMAND_LINK_STYLE = """
QWidget#commandLink {
    border: 1px solid #c9d2e0;
    border-radius: 6px;
    background: #f8fafd;
}
QWidget#commandLink:hover {
    border: 1px solid #0a58ca;
    background: #eef4ff;
}
"""


class CommandLinkButton(QWidget):
    """一个“→ 标题 + 说明”的大选项（Windows 任务对话框里的 command link）。"""

    clicked = pyqtSignal(str)

    def __init__(self, key, title, description, parent=None):
        super().__init__(parent)
        self.key = key
        self.setObjectName("commandLink")
        # QWidget 子类必须显式打开这个属性，样式表里的边框/底色才会画出来
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(COMMAND_LINK_STYLE)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 14, 9)
        layout.setSpacing(10)

        arrow = QLabel("→")
        arrow.setFont(QFont("微软雅黑", 18, QFont.Bold))
        arrow.setStyleSheet("color: #0a58ca; border: none; background: transparent;")
        arrow.setFixedWidth(28)
        arrow.setAlignment(Qt.AlignCenter | Qt.AlignTop)
        layout.addWidget(arrow, 0, Qt.AlignTop)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        title_label = QLabel(title)
        title_label.setFont(QFont("微软雅黑", 11, QFont.Bold))
        title_label.setStyleSheet("border: none; background: transparent;")
        title_label.setWordWrap(True)
        text_layout.addWidget(title_label)

        desc_label = QLabel(description)
        desc_label.setFont(QFont("微软雅黑", 9))
        desc_label.setStyleSheet("color: #4b5563; border: none; background: transparent;")
        desc_label.setWordWrap(True)
        desc_label.setTextInteractionFlags(Qt.NoTextInteraction)
        text_layout.addWidget(desc_label)
        layout.addLayout(text_layout, 1)

        # 点在哪里都算点了这个选项
        for child in (arrow, title_label, desc_label):
            child.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            event.accept()
            self.clicked.emit(self.key)
            return
        super().mouseReleaseEvent(event)


class CommandLinkDialog(QDialog):
    """带箭头 → 大选项的选择框：每个选项可以写一行标题 + 一行说明。

    用法：CommandLinkDialog.ask(parent, 标题, 说明文字, [(key, 标题, 说明), ...])
    返回选中的 key；点“取消”或直接关窗口返回 None。
    """

    def __init__(self, parent=None, title="", text="", options=None,
                 icon=QMessageBox.Question, cancel_text="取消"):
        super().__init__(parent)
        self.choice = None
        self.setWindowTitle(title or APP_NAME)
        self.setFont(QFont("微软雅黑", 10))
        self.setWindowFlags(
            Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
        )
        apply_window_icon(self)

        screen = primary_screen_geometry()
        width = 620
        if screen is not None:
            width = max(420, min(width, screen.width() - 40))
        self.setMinimumWidth(width)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 14)
        layout.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(12)
        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        style = self.style()
        standard = {
            QMessageBox.Warning: QStyle.SP_MessageBoxWarning,
            QMessageBox.Critical: QStyle.SP_MessageBoxCritical,
            QMessageBox.Information: QStyle.SP_MessageBoxInformation,
        }.get(icon, QStyle.SP_MessageBoxQuestion)
        try:
            icon_label.setPixmap(style.standardIcon(standard).pixmap(32, 32))
        except Exception:
            pass
        icon_label.setAlignment(Qt.AlignTop)
        head.addWidget(icon_label, 0, Qt.AlignTop)

        text_label = QLabel(text)
        text_label.setWordWrap(True)
        text_label.setFont(QFont("微软雅黑", 10))
        text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        head.addWidget(text_label, 1)
        layout.addLayout(head)

        self.link_buttons = []
        for key, option_title, description in (options or []):
            button = CommandLinkButton(key, option_title, description)
            button.clicked.connect(self.choose)
            layout.addWidget(button)
            self.link_buttons.append(button)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        if cancel_text:
            cancel_btn = QPushButton(cancel_text)
            cancel_btn.setFont(QFont("微软雅黑", 10))
            cancel_btn.setAutoDefault(False)
            cancel_btn.clicked.connect(self.reject)
            bottom.addWidget(cancel_btn)
        layout.addLayout(bottom)

    def choose(self, key):
        self.choice = key
        self.accept()

    @staticmethod
    def ask(parent, title, text, options, icon=QMessageBox.Question, cancel_text="取消"):
        dialog = CommandLinkDialog(parent, title, text, options,
                                   icon=icon, cancel_text=cancel_text)
        dialog.exec_()
        if parent is not None:
            restore_window_soon(parent)
        return dialog.choice


# 向导走完、而且是实时模式时，先问一句“现在就开始检测吗”
FIRST_RUN_SCAN_OPTIONS = (
    ("continue", "继续",
     "保持实时模式，桌面上出现新文件（夹）时询问你归哪个科目。"),
    ("defer", "下次启动软件时再进行检测和整理",
     "这次先不检测；下次启动软件时整理一次桌面。"),
    ("manual", "我还没准备好，先换成手动模式",
     "不再自动检测，想整理时从托盘菜单手动开始。"),
)


def ask_first_run_scan_mode(parent, config):
    """向导选了实时模式：先问清楚要不要马上开始检测，免得一完成就弹窗。

    返回（可能更新过的）配置。直接关掉窗口按“继续”处理，不改动设置。
    """
    choice = CommandLinkDialog.ask(
        parent,
        "开始检测桌面",
        "实时模式下，桌面上出现新文件就会弹出选择窗口。现在就开始吗？",
        FIRST_RUN_SCAN_OPTIONS,
        cancel_text="",
    )
    if choice == "defer":
        config["scan_mode"] = "manual"
        config["organize_on_start"] = True
    elif choice == "manual":
        config["scan_mode"] = "manual"
        config["organize_on_start"] = False
    else:
        return config
    commit_config(config)
    log_info(f"实时模式暂缓：改为手动模式（organize_on_start="
             f"{config.get('organize_on_start')}）", config)
    return config


def text_input_box(parent, title, label, initial=""):
    """文字输入框：按钮固定为“确定 / 取消”。

    返回输入的字符串；点了取消或直接关窗口则返回 None。
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setFont(QFont("微软雅黑", 10))
    dialog.setFixedWidth(360)
    dialog.setWindowFlags(
        Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
    )
    apply_window_icon(dialog)

    layout = QVBoxLayout()
    layout.setContentsMargins(18, 16, 18, 14)
    layout.setSpacing(10)
    hint = QLabel(label)
    hint.setFont(QFont("微软雅黑", 10))
    layout.addWidget(hint)

    edit = QLineEdit("" if initial is None else str(initial))
    edit.setFont(QFont("微软雅黑", 11))
    edit.selectAll()
    layout.addWidget(edit)

    button_layout = QHBoxLayout()
    ok_button = QPushButton("确定")
    ok_button.setFont(QFont("微软雅黑", 10))
    ok_button.setMinimumWidth(80)
    ok_button.setDefault(True)
    cancel_button = QPushButton("取消")
    cancel_button.setFont(QFont("微软雅黑", 10))
    cancel_button.setMinimumWidth(80)
    ok_button.clicked.connect(dialog.accept)
    cancel_button.clicked.connect(dialog.reject)
    button_layout.addStretch(1)
    button_layout.addWidget(ok_button)
    button_layout.addWidget(cancel_button)
    layout.addLayout(button_layout)
    dialog.setLayout(layout)

    edit.setFocus()
    keep_text_left(edit)
    if run_dialog(dialog) != QDialog.Accepted:
        return None
    return edit.text()


# ---------------- Win32 辅助 ----------------

def _force_topmost(hwnd):
    try:
        ctypes.windll.user32.SetWindowPos(
            int(hwnd), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010
        )
    except Exception:
        pass


def _force_foreground(hwnd):
    """尽量把指定窗口切到前台（含跨线程 AttachThreadInput 方案）。"""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = int(hwnd)
        if user32.GetForegroundWindow() == hwnd:
            return

        current_thread = kernel32.GetCurrentThreadId()
        target_thread = user32.GetWindowThreadProcessId(hwnd, None)
        foreground = user32.GetForegroundWindow()
        foreground_thread = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0

        attached = []
        try:
            for thread_id in (foreground_thread, target_thread):
                if thread_id and thread_id != current_thread:
                    if user32.AttachThreadInput(current_thread, thread_id, True):
                        attached.append(thread_id)
            # 模拟按下/松开 Alt，进一步绕过 Windows 前台窗口锁定
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 0x0002, 0)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetActiveWindow(hwnd)
            user32.SetFocus(hwnd)
        finally:
            for thread_id in attached:
                user32.AttachThreadInput(current_thread, thread_id, False)
    except Exception:
        pass


def _bring_to_front(hwnd):
    try:
        user32 = ctypes.windll.user32
        hwnd = int(hwnd)
        user32.ShowWindow(hwnd, 5)  # SW_SHOW
        user32.BringWindowToTop(hwnd)
        # HWND_TOP + SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
    except Exception:
        pass


def restore_window(window, ensure_visible=False):
    """模态子窗口关闭后，把置顶与焦点还给父窗口，避免界面卡死。

    窗口已经是活动窗口时不再抢焦点（抢焦点会触发 Windows 的提示音和闪烁）。
    """
    try:
        if window is None:
            return
        if ensure_visible and not window.isVisible():
            window.show()
        if not window.isVisible():
            return

        already_active = window.isActiveWindow()
        window.raise_()
        hwnd = window.winId()
        _force_topmost(hwnd)
        _bring_to_front(hwnd)
        if not already_active:
            window.activateWindow()
            _force_foreground(hwnd)
    except Exception:
        pass


def restore_window_soon(window, ensure_visible=False):
    """立即恢复焦点，并在随后几个时间点重复确认，避免 Windows 延迟切换焦点。

    只在窗口没被激活时才动焦点：窗口本来就是活动窗口时抢焦点会让 Windows
    发出提示音并闪烁任务栏。
    """
    restore_window(window, ensure_visible=ensure_visible)
    for delay in (120, 350, 800):
        QTimer.singleShot(delay, lambda w=window: restore_window(w))


COPY_TITLE_KEYWORDS = ("正在复制", "正在移动", "正在发送", "正在解压", "正在压缩", "copying", "moving")
PROGRESS_TITLE_CONTEXT = ("复制", "移动", "发送", "解压", "压缩", "传输", "已完成", "剩余时间", "剩余约")
COPY_WINDOW_CLASSES = ("OperationStatusWindow", "CopyDialog", "ProgressDialog")

# ---------------- 复制识别（稳定性检测）的安全阀 ----------------
# 稳定性检测每 250 毫秒看一眼目标；下面这些用来兜住“看着像在复制、其实没在复制”的情况，
# 正常的小文件（夹）走的是原来的快路径，不会因为这些变慢。
STABILITY_TICK_MS = 250
LOCK_GRACE_TICKS = 8        # 连续 2 秒“被独占占用但内容一点没变” → 只是被占用，不是在复制
STALE_WINDOW_TICKS = 120    # 连续 30 秒有复制窗口但内容毫无变化 → 不是这个文件（夹）的复制
UNREADABLE_GRACE_TICKS = 8  # 连续 2 秒连状态都读不到 → 别再当成“在复制”
# 兜底：连续 5 分钟“大小/文件数都没有变化”才认为是卡住了。真在复制时大小会一直涨，
# 所以大文件（几分钟甚至更久）也照样能安心等下去，不会被强行弹窗打断。
MAX_NO_PROGRESS_TICKS = 1200
IN_USE_CHECK_LIMIT = 40     # 每次最多检查多少个文件是不是被独占占用
INSPECT_MAX_FILES = 20000   # 单次统计最多数这么多文件
INSPECT_MAX_SECONDS = 3.0   # 单次统计最多花这么久，免得大文件夹把界面拖卡


def _window_info():
    """返回当前可见窗口的 (标题, 窗口类名) 列表。"""
    windows = []
    try:
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def _callback(hwnd, lparam):
            if not ctypes.windll.user32.IsWindowVisible(hwnd):
                return True
            title = ""
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
            class_buf = ctypes.create_unicode_buffer(256)
            ctypes.windll.user32.GetClassNameW(hwnd, class_buf, 256)
            windows.append((title, class_buf.value))
            return True

        ctypes.windll.user32.EnumWindows(WNDENUMPROC(_callback), 0)
    except Exception:
        pass
    return windows


def copy_window_status():
    """返回 (是否检测到复制窗口, 进度百分比或 None)。"""
    for title, class_name in _window_info():
        lower = title.lower()
        class_lower = class_name.lower()
        match = re.search(r"(\d+)\s*%", title)
        if any(keyword in lower for keyword in COPY_TITLE_KEYWORDS):
            return True, (int(match.group(1)) if match else None)
        if match and any(keyword in lower for keyword in PROGRESS_TITLE_CONTEXT):
            return True, int(match.group(1))
        if any(keyword.lower() in class_lower for keyword in COPY_WINDOW_CLASSES):
            return True, (int(match.group(1)) if match else None)
    return False, None


def inspect_item(path):
    """返回 ((总大小, 文件数, 最新修改时间), 最新文件列表)。读取失败时 snapshot 为 None。

    文件夹特别大时最多只数 INSPECT_MAX_FILES 个文件 / INSPECT_MAX_SECONDS 秒，
    免得每 250 毫秒走一遍把界面拖卡（这个快照只用来判断“有没有变化”，够用了）。
    """
    started = time.monotonic()
    try:
        if os.path.isfile(path):
            stat = os.stat(path)
            return (stat.st_size, 1, stat.st_mtime), [path]

        total = 0
        count = 0
        latest = 0.0
        newest = []
        for dirpath, dirnames, filenames in os.walk(path):
            for name in filenames:
                file_path = os.path.join(dirpath, name)
                try:
                    stat = os.stat(file_path)
                except OSError:
                    continue
                total += stat.st_size
                count += 1
                if stat.st_mtime > latest:
                    latest = stat.st_mtime
                newest.append((stat.st_mtime, file_path))
                if count >= INSPECT_MAX_FILES:
                    break
            if count >= INSPECT_MAX_FILES or time.monotonic() - started > INSPECT_MAX_SECONDS:
                break
        newest.sort(reverse=True)
        return (total, count, latest), [file_path for _, file_path in newest[:100]]
    except OSError:
        return None, []


def files_in_use(paths):
    """文件是不是正被别人“独占”占用（多半是在写入，比如正在复制）。

    这里用“允许别人同时读写”的方式去打开：
      · 别的程序只是读它（杀毒、缩略图、网盘同步）→ 能打开，不算占用
        （以前用独占方式打开，这些情况会被误判成“还在复制”）；
      · 有程序独占写它（复制目标文件就是这样）→ 打不开，才算占用。
    """
    try:
        import pywintypes
        import win32con
        import win32file
    except ImportError:
        return False

    share = win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE
    for file_path in paths:
        try:
            handle = win32file.CreateFile(
                file_path,
                win32con.GENERIC_READ,
                share,
                None,
                win32con.OPEN_EXISTING,
                win32con.FILE_ATTRIBUTE_NORMAL,
                None,
            )
            win32file.CloseHandle(handle)
        except pywintypes.error as exc:
            if exc.winerror in (32, 33):  # ERROR_SHARING_VIOLATION / ERROR_LOCK_VIOLATION
                return True
        except Exception:
            continue
    return False


# ---------------- 开机自启动 ----------------

def startup_shortcut_path(name=None):
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / f"{name or APP_NAME}.lnk"


def startup_shortcut_paths():
    """当前名字的启动快捷方式 + 改名前留下那份：两边都认，才不会开出两个。"""
    return [startup_shortcut_path(name) for name in (APP_NAME, *LEGACY_APP_NAMES)]


def is_autostart_enabled():
    return any(path.exists() for path in startup_shortcut_paths())


def set_autostart(enabled):
    shortcut = startup_shortcut_path()
    if not enabled:
        for path in startup_shortcut_paths():
            if path.exists():
                path.unlink()
        return
    # 打开自启动时顺手清掉旧名字那份，免得开机启动两次
    for path in startup_shortcut_paths():
        if path != shortcut and path.exists():
            path.unlink()
    try:
        import win32com.client
    except ImportError:
        raise RuntimeError("缺少 pywin32，无法设置开机自启动")

    shell = win32com.client.Dispatch("WScript.Shell")
    lnk = shell.CreateShortCut(str(shortcut))
    if getattr(sys, "frozen", False):
        lnk.TargetPath = sys.executable
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        lnk.TargetPath = str(pythonw) if pythonw.exists() else sys.executable
        lnk.Arguments = f'"{Path(__file__).resolve()}"'
    lnk.WorkingDirectory = str(APP_DIR)
    icon_path = resource_path(APP_ICON_NAME)
    if icon_path.exists():
        lnk.IconLocation = str(icon_path)
    lnk.Save()


# ---------------- 密码窗口 ----------------

PURPOSE_TEXTS = {
    "keep": "请输入管理员密码以保留文件在桌面：",
    "ignore": "请输入管理员密码以设置忽略文件：",
    "exit": "请输入管理员密码以退出程序：",
    "change": "请输入当前密码：",
    "open": "请输入管理员密码以继续操作：",
}


class PasswordDialog(QDialog):
    def __init__(self, purpose="keep", parent=None, reason=""):
        super().__init__(parent)
        self.setWindowTitle("输入管理员密码")
        self.setFixedSize(360, 220)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        apply_window_icon(self, PASSWORD_ICON_NAME)

        layout = QVBoxLayout()

        title_label = QLabel("输入管理员密码")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 14, QFont.Bold))
        layout.addWidget(title_label)

        text = reason.strip() or PURPOSE_TEXTS.get(purpose, PURPOSE_TEXTS["keep"])
        info_label = QLabel(text)
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setWordWrap(True)
        info_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(info_label)

        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("请输入密码")
        self.password_input.setFont(QFont("微软雅黑", 12))
        # 不自动聚焦输入框，避免弹窗出现时系统自动打开触摸键盘
        self.password_input.setFocusPolicy(Qt.ClickFocus)
        layout.addWidget(self.password_input)

        button_layout = QHBoxLayout()
        ok_btn = QPushButton("确定")
        ok_btn.setFont(QFont("微软雅黑", 10))
        ok_btn.clicked.connect(self.verify_password)

        cancel_btn = QPushButton("取消")
        cancel_btn.setFont(QFont("微软雅黑", 10))
        cancel_btn.clicked.connect(self.reject)

        button_layout.addWidget(ok_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)
        self.setLayout(layout)

        cancel_btn.setFocus()

    def verify_password(self):
        if verify_password(self.password_input.text()):
            self.accept()
        else:
            QMessageBox.warning(self, "密码错误", "密码错误，请重新输入。")
            self.password_input.clear()


def ask_admin_password(parent=None, scope="open", reason=""):
    """需要管理员密码时弹窗；返回 True 表示允许继续。"""
    config = load_config()
    if not password_scope_enabled(config, scope):
        return True
    dialog = PasswordDialog(purpose=scope, parent=parent, reason=reason)
    accepted = dialog.exec_() == QDialog.Accepted
    if parent is not None:
        restore_window_soon(parent)
    return accepted


# ---------------- 全屏背景 / 等待提示 ----------------

class BackgroundWindow(QWidget):
    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setStyleSheet(
            f"background-color: rgba(0, 0, 0, {BACKGROUND_WINDOW_MASK_ALPHA});"
        )
        self.setGeometry(QApplication.desktop().geometry())

        self.background_label = QLabel(self)
        self.background_label.setGeometry(self.rect())
        self._background_key = None       # (图片, 填充模式, 亮度)，换了才重新渲染
        self.apply_background(
            resolve_background_image(load_config()),
            background_fill_of(load_config()),
            background_brightness_of(load_config()),
        )

    def apply_background(self, path, fill=None, brightness=None):
        """换背景图 / 填充模式 / 亮度；path 为空表示“没有背景图”。

        有图时：图片按屏幕大小铺好、按亮度调好，再盖一层半透明黑，保证前面的提示窗口
        看得清；没有背景图（未设置）时：整个窗口就是全黑。
        """
        path = path or ""
        fill = fill or DEFAULT_BACKGROUND_FILL
        if brightness is None:
            brightness = DEFAULT_BACKGROUND_BRIGHTNESS
        brightness = background_brightness_of({"background_brightness": brightness})
        key = (path, fill, brightness)
        if key == self._background_key:
            return
        self._background_key = key
        if path and os.path.isfile(path):
            self.setStyleSheet(
                f"background-color: rgba(0, 0, 0, {BACKGROUND_WINDOW_MASK_ALPHA});"
            )
        else:
            # 没有背景图 = 未设置：直接全黑
            self.setStyleSheet("background-color: rgb(0, 0, 0);")
        canvas = render_background_canvas(
            load_background_pixmap(path), self.size(), fill, brightness=brightness
        )
        if canvas is None:
            self.background_label.setPixmap(QPixmap())
        else:
            self.background_label.setPixmap(canvas)
            self.background_label.setAlignment(Qt.AlignCenter)
        self.background_label.setStyleSheet("")

    def show_full(self):
        self.show()
        self.raise_()
        _force_topmost(self.winId())


class CopyWaitHint(QWidget):
    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(560, 96)

        self.label = QLabel("正在检测文件状态，请稍等...", self)
        self.label.setGeometry(8, 8, 544, 80)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setFont(QFont("微软雅黑", 14, QFont.Bold))
        self.label.setStyleSheet(
            "background-color: rgba(20, 20, 20, 220); color: white; border-radius: 14px;"
        )

    def show_hint(self, text):
        if text and self.label.text() != text:
            self.label.setText(text)
        if not self.isVisible():
            geo = QApplication.desktop().screenGeometry()
            self.move(geo.center().x() - self.width() // 2, geo.center().y() + self.height() // 2 + 140)
            self.show()
        self.raise_()
        _force_topmost(self.winId())


# ---------------- 文件移动 ----------------

class FileMoverThread(QThread):
    """把桌面上的文件（夹）搬到目标路径。

    mode：
        move    直接搬到 dest_path（调用方已经确认 dest_path 不存在）；
        replace 先复制到临时名字，成功后再删掉目标里已有的同名项并改名过去，
                中途失败不会动到原有的内容；
        merge   把源文件夹里的内容合并进已存在的目标文件夹（同名冲突自动改名，绝不覆盖）。
    """

    progress_update = pyqtSignal(int)
    finished = pyqtSignal(bool, str, str, str)

    def __init__(self, src_path, dest_path, mode="move"):
        super().__init__()
        self.src_path = src_path
        self.dest_path = dest_path
        self.mode = mode if mode in ("move", "replace", "merge") else "move"
        self.merged_paths = []      # merge 模式下新写进去的路径（失败时用来回滚）
        self._total_bytes = 0       # 这次要搬的总字节数
        self._copied_bytes = 0      # 已经搬完的字节数（用来算总进度）

    def run(self):
        dest_path = self.dest_path
        temp_path = dest_path + ".整理助手临时"
        try:
            os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
            before_snapshot, _ = inspect_item(self.src_path)
            # 先统计总大小，进度条按“已搬字节 / 总字节”算，多个文件时也是总体进度
            self._total_bytes = self._total_size(self.src_path)
            self._copied_bytes = 0
            self.progress_update.emit(0)

            if self.mode == "merge":
                self._merge_into(self.src_path, dest_path)
            else:
                copy_target = temp_path if self.mode == "replace" else dest_path
                self._copy_item(self.src_path, copy_target)

            # 复制过程中源文件还在变化 -> 说明桌面上的复制尚未结束，撤销这次移动
            after_snapshot, newest_files = inspect_item(self.src_path)
            if after_snapshot != before_snapshot or files_in_use(newest_files):
                self._rollback(temp_path)
                self.finished.emit(
                    False,
                    self.src_path,
                    "",
                    "检测到文件仍在复制到桌面，已取消本次移动。\n请等复制完成后再选择学科。",
                )
                return

            if self.mode == "replace":
                # 到这一步才动目标里原有的文件：先删掉它，再把临时副本改名过去
                self._remove_existing(dest_path)
                shutil.move(temp_path, dest_path)

            # 三种处理方式最后都要把桌面上的原件删掉
            if os.path.isfile(self.src_path):
                os.remove(self.src_path)
            else:
                shutil.rmtree(self.src_path)

            self.progress_update.emit(100)
            self.finished.emit(True, self.src_path, dest_path, "")
        except Exception:
            self._rollback(temp_path)
            self.finished.emit(
                False, self.src_path, "", f"移动文件失败: {os.path.basename(self.src_path)}"
            )

    @staticmethod
    def _total_size(path):
        try:
            if os.path.isfile(path):
                return os.path.getsize(path)
            if os.path.isdir(path):
                total = 0
                for dirpath, _dirnames, filenames in os.walk(path):
                    for name in filenames:
                        try:
                            total += os.path.getsize(os.path.join(dirpath, name))
                        except OSError:
                            continue
                return total
        except Exception:
            pass
        return 0

    def _copy_item(self, src, dst):
        if os.path.isfile(src):
            self.copy_with_progress(src, dst)
        else:
            shutil.copytree(src, dst, copy_function=self.copy_with_progress)

    def _merge_into(self, src_dir, dest_dir):
        """把 src_dir 里的内容合并进 dest_dir：同名文件夹继续合并，同名文件自动改名。"""
        os.makedirs(dest_dir, exist_ok=True)
        for item in os.listdir(src_dir):
            src_item = os.path.join(src_dir, item)
            dest_item = os.path.join(dest_dir, item)
            src_is_dir = os.path.isdir(src_item)
            if os.path.isdir(dest_item) and src_is_dir:
                self._merge_into(src_item, dest_item)
                continue
            if os.path.exists(dest_item):
                # 同名的文件（或文件/文件夹类型不一样）：改名保存，绝不覆盖
                target = unique_destination_path(dest_dir, item, src_is_dir)
            else:
                target = dest_item
            self._copy_item(src_item, target)
            self.merged_paths.append(target)

    @staticmethod
    def _remove_existing(path):
        if os.path.isfile(path):
            os.remove(path)
        elif os.path.isdir(path):
            shutil.rmtree(path)

    def _rollback(self, temp_path):
        """失败时清理掉自己写出去的内容，不动目标里原有的文件。"""
        if self.mode == "move":
            # 直接搬的模式：目标路径是这次新建的，失败了就删掉半个成品
            try:
                if os.path.exists(self.dest_path):
                    self._remove_existing(self.dest_path)
            except Exception:
                pass
        try:
            if os.path.exists(temp_path):
                self._remove_existing(temp_path)
        except Exception:
            pass
        for path in getattr(self, "merged_paths", []):
            try:
                if os.path.isfile(path):
                    os.remove(path)
                elif os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
            except Exception:
                pass

    def emit_progress(self):
        """按“已搬字节 / 总字节”发进度：多个文件时也是整体进度，不是单个文件的。"""
        if self._total_bytes > 0:
            percent = int(self._copied_bytes * 100 / self._total_bytes)
        else:
            percent = 0
        self.progress_update.emit(max(0, min(99, percent)))

    def copy_with_progress(self, src, dst):
        with open(src, "rb") as src_file:
            with open(dst, "wb") as dest_file:
                while True:
                    chunk = src_file.read(8192)
                    if not chunk:
                        break
                    dest_file.write(chunk)
                    self._copied_bytes += len(chunk)
                    self.emit_progress()
        shutil.copystat(src, dst)


def elide_middle(text, metrics, max_width, keep_tail=""):
    """文字过长时保留头尾、中间用 … 省略。

    keep_tail 里的内容（比如文件名后缀）尽量完整保留在末尾。
    """
    text = "" if text is None else str(text)
    if not text or max_width <= 0:
        return text
    if metrics.horizontalAdvance(text) <= max_width:
        return text

    ellipsis = "…"
    if metrics.horizontalAdvance(ellipsis) > max_width:
        return ellipsis
    if keep_tail and text.endswith(keep_tail):
        head = text[: len(text) - len(keep_tail)]
        tail = keep_tail
    else:
        head, tail = text, ""

    # 短后缀（.zip 这种）几乎总能保住；确实放不下时才会被截短
    while tail and metrics.horizontalAdvance(ellipsis + tail) > max_width:
        tail = tail[1:]
    tail_width = metrics.horizontalAdvance(ellipsis + tail)

    # 尾巴太宽时只给它一小块地方，其余留给开头
    reserve = min(max(int(max_width * 0.15), 1), tail_width) if tail else 0
    room = max_width - max(tail_width, reserve)
    if room <= 0:
        return ellipsis + tail

    low, high = 0, len(head)
    while low < high:
        mid = (low + high + 1) // 2
        if metrics.horizontalAdvance(head[:mid]) <= room:
            low = mid
        else:
            high = mid - 1
    return head[:low] + ellipsis + tail


class CompletionDialog(QDialog):
    def __init__(self, file_name, dest_path, parent=None, origin_path="", allow_undo=True):
        super().__init__(parent)
        self.file_name = file_name
        self.dest_path = dest_path
        self.origin_path = origin_path          # 原桌面路径，撤销时移回这里
        self.allow_undo = bool(allow_undo)
        self.undoing = False
        self.undo_thread = None
        screen = QApplication.primaryScreen().availableGeometry()
        self.setWindowTitle("移动完成")
        self.setFixedSize(min(640, screen.width() - 20), min(300, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        apply_window_icon(self, COMPLETE_ICON_NAME)

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(6)

        title_label = QLabel("移动完成")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("楷体", 14, QFont.Bold))
        layout.addWidget(title_label)

        # 文件名单独占一行、居中显示；过长时中间省略，保留后缀
        self.name_label = QLabel(self.file_name)
        self.name_label.setFont(QFont("楷体", 13, QFont.Bold))
        self.name_label.setStyleSheet("color: #0a58ca; padding: 0 4px;")
        self.name_label.setAlignment(Qt.AlignCenter)
        self.name_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.name_label)

        dest_text = f"已移动到：{os.path.dirname(self.dest_path)}"
        self.dest_label = QLabel(dest_text)
        self.dest_label.setAlignment(Qt.AlignCenter)
        self.dest_label.setFont(QFont("楷体", 10))
        self.dest_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.dest_label)

        info_label = QLabel("是否要打开文件或文件夹？")
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setFont(QFont("楷体", 12))
        layout.addWidget(info_label)

        # 按钮文字按实际移动的是文件还是文件夹来定
        if os.path.isdir(self.dest_path):
            open_text = "打开文件夹"
        elif os.path.exists(self.dest_path):
            open_text = "打开文件"
        elif os.path.splitext(self.file_name)[1]:
            # 东西已经不在了（比如刚被删掉），按名字带不带后缀猜一下
            open_text = "打开文件"
        else:
            open_text = "打开文件(夹)"

        # 撤销单独靠左，另外三个按钮一起靠右，四个在同一行
        self.undo_btn = QPushButton("撤销")
        self.undo_btn.setFont(QFont("微软雅黑", 10))
        self.undo_btn.setMinimumWidth(88)
        self.undo_btn.setEnabled(bool(self.origin_path) and self.allow_undo)
        self.undo_btn.setAutoDefault(False)
        if not self.allow_undo:
            self.undo_btn.setToolTip("合并移动是把内容并进目标文件夹，不支持一键撤销")
        self.undo_btn.clicked.connect(self.undo_move)

        # 默认高亮“打开”，回车也是打开；撤销不做默认按钮
        self.open_file_btn = QPushButton(open_text)
        self.open_file_btn.setFont(QFont("微软雅黑", 10))
        self.open_file_btn.setDefault(True)
        self.open_file_btn.clicked.connect(self.open_file)

        self.open_dir_btn = QPushButton("打开目录")
        self.open_dir_btn.setFont(QFont("微软雅黑", 10))
        self.open_dir_btn.setAutoDefault(False)
        self.open_dir_btn.clicked.connect(self.open_directory)

        self.close_btn = QPushButton("关闭")
        self.close_btn.setFont(QFont("微软雅黑", 10))
        self.close_btn.setAutoDefault(False)
        self.close_btn.clicked.connect(self.accept)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(8)
        button_layout.addWidget(self.undo_btn)
        button_layout.addStretch(1)
        button_layout.addWidget(self.open_file_btn)
        button_layout.addWidget(self.open_dir_btn)
        button_layout.addWidget(self.close_btn)
        layout.addLayout(button_layout)

        # 撤销进度（默认隐藏）
        self.undo_hint = QLabel("正在撤销移动……")
        self.undo_hint.setAlignment(Qt.AlignCenter)
        self.undo_hint.setFont(QFont("楷体", 11, QFont.Bold))
        self.undo_hint.setVisible(False)
        layout.addWidget(self.undo_hint)

        self.undo_progress = QProgressBar()
        self.undo_progress.setFormat("%p%")
        self.undo_progress.setValue(0)
        self.undo_progress.setVisible(False)
        layout.addWidget(self.undo_progress)

        self.setLayout(layout)
        self._fit_texts()

    # ---------- 撤销 ----------

    def undo_move(self):
        """把文件移回桌面，完成后关闭本窗口，让主程序重新发现这个文件。"""
        if self.undoing or not self.origin_path:
            return
        target = Path(self.origin_path)
        if not os.path.exists(self.dest_path):
            QMessageBox.warning(self, "无法撤销", f"找不到已移动的文件：\n{self.dest_path}")
            return
        if os.path.exists(target):
            QMessageBox.warning(self, "无法撤销", f"桌面上已存在同名文件：\n{target}")
            return

        self.undoing = True
        self.set_buttons_enabled(False)
        self.undo_hint.setVisible(True)
        self.undo_progress.setVisible(True)
        self.undo_progress.setValue(0)

        # 移回桌面时用“精确目标路径”，重命名过的文件也回到原来那个名字
        self.undo_thread = FileMoverThread(self.dest_path, str(target))
        self.undo_thread.progress_update.connect(self.undo_progress.setValue)
        self.undo_thread.finished.connect(self.on_undo_finished)
        self.undo_thread.start()

    def set_buttons_enabled(self, enabled):
        for button in (self.undo_btn, self.open_file_btn, self.open_dir_btn, self.close_btn):
            button.setEnabled(enabled)

    def on_undo_finished(self, success, src_path, dest_path, message):
        self.undoing = False
        self.undo_hint.setVisible(False)
        self.undo_progress.setVisible(False)
        if success:
            log_info(f"撤销移动：{os.path.basename(dest_path)} 已移回桌面\n"
                     f"桌面位置：{dest_path}")
            self.accept()
            return
        log_error(f"撤销失败：{os.path.basename(dest_path)}\n原因：{message}")
        self.set_buttons_enabled(True)
        QMessageBox.critical(self, "撤销失败", message or "撤销移动失败。")

    def resizeEvent(self, event):
        """窗口宽度变化时重新按宽度省略文字。"""
        super().resizeEvent(event)
        self._fit_texts()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_texts()
        QTimer.singleShot(0, self._fit_texts)
        # 默认落在“打开”上（不是撤销），回车也是打开
        try:
            self.open_file_btn.setFocus(Qt.OtherFocusReason)
        except Exception:
            pass

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._fit_texts()

    def _fit_texts(self):
        """文件名与目标文件夹过长时中间省略，末尾后缀尽量保留。"""
        try:
            if not self.file_name:
                self.name_label.setText("（未命名文件）")
            else:
                suffix = Path(self.file_name).suffix
                self.name_label.setText(
                    elide_middle(self.file_name, self.name_label.fontMetrics(),
                                 self._label_space(self.name_label), suffix)
                )
            self.name_label.setToolTip(self.file_name)
        except Exception:
            pass
        try:
            full = f"已移动到：{os.path.dirname(self.dest_path)}"
            self.dest_label.setText(
                elide_middle(full, self.dest_label.fontMetrics(),
                             self._label_space(self.dest_label))
            )
            self.dest_label.setToolTip(full)
        except Exception:
            pass

    def _label_space(self, label):
        """这个标签现在真正能用的显示宽度。"""
        width = label.width()
        if width <= 1:
            width = max(self.width() - 36, 80)
        return max(80, width - 10)

    def open_file(self):
        os.startfile(self.dest_path)
        self.accept()

    def open_directory(self):
        try:
            import subprocess
            subprocess.Popen(f'explorer /select,"{self.dest_path}"')
        except Exception:
            os.startfile(os.path.dirname(self.dest_path))
        self.accept()


# ---------------- 学科图标 ----------------

def resolve_icon_search_dirs(config=None, prefer="png"):
    """要查找图标的目录（按优先级）。

    prefer="png" 时主目录是“软件内学科文件夹图标”目录，prefer="ico" 时是
    “各科文件夹图标”目录。

    只要主目录配置过且确实存在，就**只在这个目录里找** —— 这样“快速设置”
    选完目录后的结果就和目录里实际有的图标完全一致，不会偷偷拿程序自带目录
    里的同名图标顶上（那样看起来就像“设置没生效”）。
    主目录没设置或不存在时，才依次退回另一个设置目录和程序自带目录。
    """
    config = config or load_config()
    icons = config.get("icon_settings") or {}
    keys = ("png_dir", "ico_dir") if prefer == "png" else ("ico_dir", "png_dir")
    dirs = []
    for key in keys:
        value = normalize_path(icons.get(key, ""))
        if value:
            dirs.append(Path(value))
    if dirs and dirs[0].is_dir():
        # 主目录可用：不再混入其他目录，避免“看着设了其实没设”
        return [dirs[0]]
    bundled = find_bundled_icon_dir()
    for key in (("png", "ico") if prefer == "png" else ("ico", "png")):
        if bundled[key] not in dirs:
            dirs.append(bundled[key])
    # 去重（两个设置项常常指向同一个目录）
    unique = []
    for path in dirs:
        if path not in unique:
            unique.append(path)
    return unique


def find_icon_in_dir(folder, name, suffix):
    """在指定目录里直接找 <科目名><后缀>（不扫描子文件夹）。"""
    try:
        folder = Path(folder)
        if not folder.is_dir():
            return None
        direct = folder / f"{name}{suffix}"
        if direct.is_file():
            return direct
        # 兼容文件名大小写不同的情况
        target = direct.name.lower()
        for entry in folder.iterdir():
            if entry.is_file() and entry.name.lower() == target:
                return entry
    except Exception:
        return None
    return None


def find_subject_icon_file(subject, config=None):
    """查找某科目在界面上显示的图标：单独指定的路径优先，其次按目录查找。

    科目改名不会影响单独指定的路径，所以改名后图标位置保持不变。
    被“清空”过的科目直接返回 None，界面就用默认图标。
    图标来源选了“内置图标”时只认内置的那套，没有就返回 None。
    """
    config = config or load_config()
    name = sanitize_subject_name(subject)
    if not name:
        return None
    if subject_icon_disabled(config, name):
        return None
    if icon_source_of(config) == ICON_SOURCE_BUILTIN:
        # 选了“内置图标”就只用内置图标：这套里没有就显示“未设置”，
        # 不偷偷去用自定义目录里的同名图标（用户看到的选择要对得上结果）
        builtin = builtin_icon_file(config, name, "png") or builtin_icon_file(config, name, "ico")
        return Path(builtin) if builtin is not None else None
    override = subject_override_path(config, name)
    if override and os.path.isfile(override):
        return Path(override)
    for suffix in (".png", ".ico"):
        for folder in resolve_icon_search_dirs(config, prefer="png"):
            found = find_icon_in_dir(folder, name, suffix)
            if found is not None:
                return found
    return None


def find_subject_ico_file(subject, config=None):
    """查找学科文件夹（资源管理器）用的图标：单科指定优先，其次 ico 目录里的 <科目名>.ico。

    **只认 .ico，而且只在“各科文件夹图标”目录里找**（默认 D:\\foldericons）：
    资源管理器的文件夹图标必须是 ico，拿界面用的 png 顶上去文件夹会显示不正常；
    也不会退到软件目录的 foldericons 或 exe 内部的临时目录去。
    找不到就返回 None —— 这时不写 desktop.ini，界面上显示“未设置”。
    被“清空”过的科目同样返回 None，资源管理器就用默认文件夹图标。
    图标来源选了“内置图标”时只认内置的那套（教材封面 ico），没有就返回 None。
    """
    config = config or load_config()
    name = sanitize_subject_name(subject)
    if not name:
        return None
    if subject_folder_icon_disabled(config, name):
        return None
    if icon_source_of(config) == ICON_SOURCE_BUILTIN:
        # 同上：内置模式只用内置图标，没有就“未设置”
        builtin = builtin_icon_file(config, name, "ico")
        return Path(builtin) if builtin is not None else None
    override = subject_folder_icon_override(config, name)
    if override and os.path.isfile(override):
        return Path(override)
    ico_dir = normalize_path((config.get("icon_settings") or {}).get("ico_dir", ""))
    if not ico_dir:
        return None
    return find_icon_in_dir(Path(ico_dir), name, ".ico")


def folder_icon_display_path(subject, config=None):
    """界面上展示该科目资源管理器文件夹图标当前用的路径。"""
    config = config or load_config()
    name = sanitize_subject_name(subject)
    found = find_subject_ico_file(name, config)
    if found is not None:
        return str(found)
    override = subject_folder_icon_override(config, name)
    if override:
        return override
    ico_dir = normalize_path((config.get("icon_settings") or {}).get("ico_dir", ""))
    if ico_dir:
        return str(Path(ico_dir) / f"{name}.ico")
    return str(find_bundled_icon_dir()["ico"] / f"{name}.ico")


def subject_icon_display_path(subject, config=None):
    """界面上展示该科目当前的图标路径（单独指定优先，找不到就显示默认目录下的期望文件名）。"""
    config = config or load_config()
    name = sanitize_subject_name(subject)
    found = find_subject_icon_file(name, config)
    if found is not None:
        return str(found)
    override = subject_override_path(config, name)
    if override:
        return override
    bundled = find_bundled_icon_dir()
    return str(bundled["png"] / f"{name}.png")


# ---------------- 文件夹图标（desktop.ini） ----------------

DESKTOP_INI_NAME = "desktop.ini"
FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4


def write_desktop_ini(folder, icon_path):
    """把文件夹的 desktop.ini 指向指定图标，并保持隐藏 + 系统属性。

    返回 True 表示写成功；文件夹不存在或写入失败返回 False。
    """
    folder = Path(folder)
    if not folder.is_dir():
        return False
    ini_path = folder / DESKTOP_INI_NAME
    try:
        content = (
            "[.ShellClassInfo]\r\n"
            f"IconResource={icon_path},0\r\n"
            f"IconFile={icon_path}\r\n"
            "IconIndex=0\r\n"
            "[ViewState]\r\n"
            "Mode=\r\n"
            "Vid=\r\n"
            "FolderType=Generic\r\n"
        )
        # 已存在的 desktop.ini 带系统属性，直接覆盖会被拒绝，先清掉属性
        if ini_path.exists():
            ctypes.windll.kernel32.SetFileAttributesW(str(ini_path), 0x80)  # NORMAL
        # desktop.ini 必须是 UTF-16 LE（带 BOM），资源管理器才会识别
        ini_path.write_text(content, encoding="utf-16")
        ctypes.windll.kernel32.SetFileAttributesW(
            str(ini_path), FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM
        )
        # 文件夹本身标记为系统文件夹，资源管理器才会读取 desktop.ini
        ctypes.windll.kernel32.SetFileAttributesW(str(folder), FILE_ATTRIBUTE_SYSTEM)
        return True
    except Exception:
        return False


def read_desktop_ini_icon(folder):
    """读取文件夹里 desktop.ini 实际指向的图标路径（没有则返回空串）。

    资源管理器就是按这个文件显示文件夹图标的，所以设置里也要以它为准。
    """
    folder = Path(folder)
    if not folder.is_dir():
        return ""
    ini_path = folder / DESKTOP_INI_NAME
    if not ini_path.is_file():
        return ""
    try:
        text = ini_path.read_text(encoding="utf-16", errors="ignore")
    except Exception:
        try:
            text = ini_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if section != ".shellclassinfo" or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().lower()
        if key not in ("iconresource", "iconfile"):
            continue
        # IconResource=C:\x\语文.ico,0 —— 逗号后面的索引要去掉
        value = value.split(",")[0].strip().strip('"')
        if value:
            return normalize_path(value)
    return ""


def remove_desktop_ini(folder):
    """删除文件夹里的 desktop.ini，让资源管理器恢复默认文件夹图标。

    返回 True 表示已经没有 desktop.ini（删掉了或本来就没有）。
    """
    folder = Path(folder)
    if not folder.is_dir():
        return False
    ini_path = folder / DESKTOP_INI_NAME
    try:
        if ini_path.exists():
            # 带隐藏/系统属性的文件要先清属性才删得掉
            ctypes.windll.kernel32.SetFileAttributesW(str(ini_path), 0x80)  # NORMAL
            ini_path.unlink()
        # 文件夹本身不再需要“系统”属性（隐藏属性保留，不动用户的设置）
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(folder))
            if attrs != -1 and attrs & FILE_ATTRIBUTE_SYSTEM:
                ctypes.windll.kernel32.SetFileAttributesW(
                    str(folder), attrs & ~FILE_ATTRIBUTE_SYSTEM
                )
        except Exception:
            pass
        return True
    except Exception:
        return False


def apply_subject_folder_icons(config, only_subjects=None):
    """把各科文件夹的 desktop.ini 图标更新为当前图标目录中的同名图标。

    只处理已经存在的文件夹（不会新建目录）；找不到对应图标时保持原样。
    返回 (成功数, 跳过数)；需要知道原因时用 folder_icon_report()。
    """
    report = folder_icon_report(config, only_subjects)
    return len(report["done"]), len(report["no_folder"]) + len(report["no_icon"]) + len(report["failed"])


def folder_icon_report(config, only_subjects=None):
    """逐科目执行图标更新，返回每步结果，便于界面给出准确提示。"""
    report = {"done": [], "no_folder": [], "no_icon": [], "failed": []}
    names = only_subjects if only_subjects is not None else all_subject_names(config)
    for name in names:
        folder = subject_path_for(config, name)
        if not os.path.isdir(folder):
            report["no_folder"].append(name)
            continue
        icon = find_subject_ico_file(name, config)
        if icon is None:
            report["no_icon"].append(name)
            continue
        if write_desktop_ini(folder, icon):
            report["done"].append(name)
        else:
            report["failed"].append(name)
    return report


# ---------------- 文件夹修复工具：真正干活的部分 ----------------

SHORTCUT_SUFFIX = ".lnk"
FILE_ATTRIBUTE_NORMAL = 0x80
# 开始菜单里专门放各科快捷方式的文件夹名（各科收在一起，不在“所有应用”里摊成一片）
START_MENU_GROUP_NAME = "学科"
# 资源管理器的“固定”用规范动词名（不管系统是中文还是英文都认这个）
PIN_QUICK_ACCESS_VERBS = ("pintohome",)
PIN_START_VERBS = ("pintostartscreen",)
# 动词表里的名字只用来判断“这台系统有没有这个功能”，以及在结果里说清楚用的是哪个。
# 每一项都得同时包含这一组里的所有词才算命中（系统语言不同时名字也不一样，
# 而且中文动词名里“开始”“屏幕”之间还有引号，所以不能拿一整串去比）。
PIN_QUICK_ACCESS_HINTS = (("快速", "访问"), ("quick", "access"))
PIN_START_HINTS = (("开始", "屏幕"), ("开始", "菜单"), ("pin", "start"), ("start", "screen"))

# 每一步的名字，界面和日志都用这一套
FIX_TASK_TITLES = {
    "folder": "文件夹",
    "icon": "文件夹图标",
    "shortcut": "桌面快捷方式",
    "quick_access": "快速访问",
    "start_menu": "开始菜单",
}


def fix_task_options(create=True, recreate=False, icon=True, shortcut=True,
                     quick_access=True, start_menu=True):
    """把界面上的勾选整理成一份选项；重新创建本身就包含创建。"""
    return {
        "create": bool(create) or bool(recreate),
        "recreate": bool(recreate),
        "icon": bool(icon),
        "shortcut": bool(shortcut),
        "quick_access": bool(quick_access),
        "start_menu": bool(start_menu),
    }


def fix_result(task, status, message):
    """一步的结果：task 见 FIX_TASK_TITLES，status 是 ok / skip / fail。"""
    return {"task": task, "title": FIX_TASK_TITLES.get(task, task),
            "status": status, "message": message}


def _is_junction(path):
    try:
        return bool(Path(path).is_junction())
    except Exception:
        return False


def set_path_attributes_normal(path):
    """清掉只读/隐藏/系统属性（desktop.ini 带隐藏+系统，直接删会被拒绝）。"""
    try:
        return bool(ctypes.windll.kernel32.SetFileAttributesW(str(path), FILE_ATTRIBUTE_NORMAL))
    except Exception:
        return False


def force_delete_path(path):
    """删掉一个文件或一整个文件夹，先清属性。返回 True 表示已经删掉了。

    符号链接 / junction 只删链接本身，绝不跟着往里删（免得删到别的盘上的东西）。
    """
    target = Path(path)
    try:
        if not os.path.lexists(str(target)):
            return True
        set_path_attributes_normal(target)
        if target.is_dir() and not (target.is_symlink() or _is_junction(target)):
            for child in list(target.iterdir()):
                if not force_delete_path(child):
                    return False
            os.rmdir(str(target))
            return True
        try:
            target.unlink()
        except IsADirectoryError:
            os.rmdir(str(target))
        return True
    except Exception:
        return False


def clear_folder_contents(folder):
    """把文件夹里的东西全删掉，文件夹本身留着。

    返回 (成功, 删掉几项, 删不掉的路径列表)；文件夹不存在时算成功（没什么可删的）。
    """
    root = Path(folder)
    if not root.is_dir():
        return True, 0, []
    removed = 0
    failed = []
    try:
        children = list(root.iterdir())
    except Exception:
        return False, 0, [str(root)]
    for child in children:
        if force_delete_path(child):
            removed += 1
        else:
            failed.append(str(child))
    return (not failed), removed, failed


def ensure_folder(folder):
    """确保文件夹存在（已经存在也算成功）。返回 (成功, 说明)。"""
    try:
        os.makedirs(str(folder), exist_ok=True)
    except Exception as exc:
        return False, f"创建失败：{exc}"
    if not os.path.isdir(str(folder)):
        return False, "创建之后还是找不到这个文件夹"
    return True, ""


def recreate_folder(folder):
    """重新创建：先清空里面的全部内容，再确保文件夹在。返回 (成功, 说明)。"""
    folder = Path(folder)
    existed = folder.is_dir()
    ok, removed, failed = clear_folder_contents(folder)
    if not ok:
        first = os.path.basename(failed[0]) if failed else ""
        return False, f"有 {len(failed)} 项删不掉（可能正被占用）：{first}"
    created, message = ensure_folder(folder)
    if not created:
        return False, message
    if existed and removed:
        return True, f"已重新创建（清掉了里面 {removed} 项）"
    if existed:
        return True, "已重新创建（里面本来就是空的）"
    return True, "原本不存在，已新建"


def create_shortcut(lnk_path, target, description="", icon_path=None):
    """建一个指向 target 的 .lnk；不传 icon_path 就不设图标（文件夹图标已经设过了）。"""
    lnk_path = Path(lnk_path)
    try:
        import win32com.client
    except ImportError:
        return False, "缺少 pywin32，无法创建快捷方式"
    try:
        lnk_path.parent.mkdir(parents=True, exist_ok=True)
        shell = win32com.client.Dispatch("WScript.Shell")
        lnk = shell.CreateShortCut(str(lnk_path))
        lnk.TargetPath = str(Path(target))
        lnk.WorkingDirectory = str(Path(target))
        if description:
            lnk.Description = description
        if icon_path:
            lnk.IconLocation = str(icon_path)
        lnk.Save()
        return True, ""
    except Exception as exc:
        return False, f"创建快捷方式失败：{exc}"


def read_shortcut_target(lnk_path):
    """读一个 .lnk 指向哪里；读不出来返回空串。"""
    lnk_path = Path(lnk_path)
    if not lnk_path.is_file():
        return ""
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        return normalize_path(shell.CreateShortCut(str(lnk_path)).TargetPath)
    except Exception:
        return ""


def same_path(first, second):
    """两个路径是不是指同一个地方。

    大小写、正反斜杠、末尾斜杠、以及 8.3 短名（ADMINI~1）都不算差别 ——
    快捷方式里存的是长名，临时目录/配置里可能是短名，不比对就会一直重复写。
    """
    try:
        first = os.path.normcase(os.path.normpath(str(first)))
        second = os.path.normcase(os.path.normpath(str(second)))
    except Exception:
        return False
    if not first or not second:
        return False
    if first == second:
        return True
    try:
        if os.path.exists(first) and os.path.exists(second):
            return os.path.samefile(first, second)
    except Exception:
        pass
    return False


def desktop_shortcut_path(desktop, subject):
    return Path(desktop) / f"{subject}{SHORTCUT_SUFFIX}"


SHCNE_CREATE = 0x00000002
SHCNE_UPDATEDIR = 0x00001000
SHCNF_PATHW = 0x0005
# 每个快捷方式建好后先告诉资源管理器一声，再停一下，然后才建下一个：
# 一个一个来，不要一股脑丢过去（桌面上怎么排列由 Windows 决定，程序不去摆）
DESKTOP_NOTIFY_PAUSE_S = 0.09


def notify_shell_path(event, path):
    """告诉资源管理器这个路径有变化（建好一个快捷方式就立刻通知它）。"""
    try:
        ctypes.windll.shell32.SHChangeNotify(
            event, SHCNF_PATHW, ctypes.c_wchar_p(str(path)), None
        )
        return True
    except Exception:
        return False


def place_folder_shortcut(subject, folder, desktop, pause=True):
    """在桌面上放一个指向学科文件夹的快捷方式（名字就是科目名，不设图标）。

    建完通知资源管理器一声、停一下再建下一个（一个一个来）。
    桌面图标最终怎么排列由 Windows 决定，程序不去动桌面的排列设置。
    """
    if not desktop:
        return "skip", "没有可用的桌面目录"
    if not os.path.isdir(str(desktop)):
        return "fail", f"桌面目录不存在：{desktop}"
    lnk = desktop_shortcut_path(desktop, subject)
    target = read_shortcut_target(lnk)
    if target and same_path(target, str(folder)):
        return "ok", f"桌面上已经有指向它的“{lnk.name}”"
    ok, message = create_shortcut(lnk, folder, description=f"{subject} 文件夹")
    if not ok:
        return "fail", message
    # 通知资源管理器有新文件，再去建下一个
    notify_shell_path(SHCNE_CREATE, lnk)
    notify_shell_path(SHCNE_UPDATEDIR, desktop)
    if pause:
        try:
            time.sleep(DESKTOP_NOTIFY_PAUSE_S)
        except Exception:
            pass
    return "ok", f"已放到桌面：{lnk.name}"


def _shell_namespace_item(path):
    """取文件夹 / 快捷方式在资源管理器里的 FolderItem（固定操作要用它）。"""
    import win32com.client
    path = Path(path)
    shell = win32com.client.Dispatch("Shell.Application")
    if path.is_dir():
        namespace = shell.NameSpace(str(path))
        if namespace is not None:
            item = namespace.Self
            if item is not None:
                return item
    parent = shell.NameSpace(str(path.parent))
    if parent is not None:
        return parent.ParseName(path.name)
    return None


def folder_shell_verbs(path):
    """这台系统给这个文件夹 / 快捷方式提供了哪些右键操作（读不到就返回空表）。"""
    try:
        item = _shell_namespace_item(path)
        if item is None:
            return []
        return [str(verb.Name) for verb in item.Verbs() if verb is not None]
    except Exception:
        return []


def _match_verb(verb_names, hints):
    """在一串动词名里找“这组词全都出现”的那个（返回原始名字，找不到返回空串）。"""
    for name in verb_names:
        plain = name.replace("&", "").strip()
        if not plain:
            continue
        lowered = plain.lower()
        for group in hints:
            if all(word.lower() in lowered for word in group):
                return plain
    return ""


def pin_folder_to_shell(path, verbs, hints, title):
    """用资源管理器自己的“固定”功能，返回一份结果字典。

    path 可以是文件夹，也可以是快捷方式（.lnk）—— Windows 10 上“固定到开始屏幕”
    对快捷方式也给，对文件夹有时不给，所以两种都要能试。
    status  ok / skip / fail；verb 是这台系统列出来的对应操作名（没有就是空串）；
    invoked 表示有没有真的把命令发出去。
    """
    path = Path(path)
    if not os.path.exists(str(path)):
        return {"status": "skip", "message": "文件夹不存在，先创建文件夹再固定",
                "verb": "", "invoked": False}
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        return {"status": "fail", "message": "缺少 pywin32，无法调用资源管理器的固定命令",
                "verb": "", "invoked": False}
    try:
        item = _shell_namespace_item(path)
        if item is None:
            return {"status": "fail", "message": "资源管理器里找不到这个文件夹",
                    "verb": "", "invoked": False}
        names = []
        try:
            names = [str(verb.Name) for verb in item.Verbs() if verb is not None]
        except Exception:
            names = []
        found = _match_verb(names, hints)
        invoked = False
        for verb in verbs:
            try:
                item.InvokeVerb(verb)
                invoked = True
                break
            except Exception:
                continue
        if not invoked:
            return {"status": "fail", "message": f"系统没有接受{title}的命令",
                    "verb": found, "invoked": False}
        if found:
            return {"status": "ok", "message": f"已用“{found}”{title}",
                    "verb": found, "invoked": True}
        return {"status": "ok", "message": f"已发送{title}的命令",
                "verb": "", "invoked": True}
    except Exception as exc:
        return {"status": "fail", "message": f"{title}失败：{exc}",
                "verb": "", "invoked": False}


def pin_to_quick_access(folder):
    """固定到资源管理器的“快速访问”（Windows 10 才有这个东西）。"""
    outcome = pin_folder_to_shell(
        folder, PIN_QUICK_ACCESS_VERBS, PIN_QUICK_ACCESS_HINTS, "固定到快速访问"
    )
    if outcome["status"] != "ok" or outcome["verb"]:
        return outcome["status"], outcome["message"]
    return "ok", ("已发送固定到快速访问的命令；这台系统没有列出这个操作"
                  "（“快速访问”是 Windows 10 及以后才有的），请到资源管理器里确认")


def start_menu_programs_dir():
    """当前用户的开始菜单“程序”目录（Windows 7 的“所有程序”、10/11 的“所有应用”）。"""
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def start_menu_group_dir():
    """开始菜单里放各科快捷方式的那个文件夹（所有科目收在一起，不零散）。"""
    programs = start_menu_programs_dir()
    if programs is None:
        return None
    return programs / START_MENU_GROUP_NAME


def start_menu_shortcut_path(subject):
    """学科在开始菜单里的快捷方式路径（没有开始菜单目录时返回 None）。"""
    group = start_menu_group_dir()
    if group is None:
        return None
    return group / f"{subject}{SHORTCUT_SUFFIX}"


def add_to_start_menu_programs(subject, folder):
    """把快捷方式放进开始菜单里的“学科”文件夹（各代 Windows 都有效）。

    这是开始菜单里唯一“一定能出现”的做法：Windows 11 从 22H2 起不再允许程序自己
    固定到“开始”屏幕，Windows 7 更是从来没有这个功能，放进这个目录后开始菜单的
    “所有应用 / 所有程序”里就会出现它（也是微软对未打包程序推荐的做法）。
    各科快捷方式统一收在“学科”这个文件夹里，不在“所有应用”里摊成一片。
    """
    lnk = start_menu_shortcut_path(subject)
    if lnk is None:
        return False, "找不到开始菜单目录"
    try:
        lnk.parent.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return False, f"建“{START_MENU_GROUP_NAME}”文件夹失败：{exc}"
    ok, message = create_shortcut(lnk, folder, description=f"{subject} 文件夹")
    if ok:
        return True, f"已在开始菜单的“{START_MENU_GROUP_NAME}”文件夹里放好“{subject}”"
    return False, message


def start_menu_pin_probe_files():
    """开始菜单保存“固定项”的数据库文件（各代 Windows 位置不同，能找到几个算几个）。"""
    local = os.environ.get("LOCALAPPDATA", "")
    if not local:
        return []
    candidates = [
        Path(local) / "Packages" / "Microsoft.Windows.StartMenuExperienceHost_cw5n1h2txyewy"
        / "LocalState" / "start2.bin",
        Path(local) / "Packages" / "Microsoft.Windows.StartMenuExperienceHost_cw5n1h2txyewy"
        / "LocalState" / "start.bin",
        Path(local) / "TileDataLayer" / "Database" / "vedatamodel.edb",
    ]
    files = []
    for path in candidates:
        try:
            if path.is_file():
                files.append(path)
        except Exception:
            continue
    return files


def start_menu_pin_confirmed(target, files=None):
    """在开始菜单数据库里找这个文件夹 / 快捷方式的固定记录。

    找到 → 确实固定上了；找不到 → 只能说明“没能确认”，不代表一定没固定。
    """
    if files is None:
        files = start_menu_pin_probe_files()
    try:
        needle = str(target).encode("utf-16-le")
    except Exception:
        return False
    if not needle:
        return False
    for path in files:
        try:
            if path.stat().st_size > 64 * 1024 * 1024:
                continue
            if needle in path.read_bytes():
                return True
        except Exception:
            continue
    return False


def pin_to_start_menu(folder, subject=None):
    """把学科文件夹加到开始菜单。

    各代 Windows 的差别（实测 + 官方说明）：
        Windows 10：资源管理器给“固定到'开始'屏幕”这个操作，能钉进开始屏幕的磁贴区；
        Windows 11：从 22H2 起系统不再让程序自己固定到“开始”屏幕 —— 文件夹和快捷方式
                    都不再列出这个操作（CommandStore 里的 Windows.PinToStart 也没有了），
                    第三方模块（比如 PinnedItem）用的是同一套 Verbs()+DoIt()，
                    在这种系统上同样拿不到，所以没法靠程序固定；
        Windows 7：本来就没有这个功能。
    所以统一这样做，保证开始菜单里一定找得到、能固定就顺手固定：
        ① 先把快捷方式放进开始菜单里的“学科”文件夹（所有版本都有效）；
        ② 再尽量固定到“开始”屏幕：**先拿文件夹本身试**（钉的是文件夹，
           以后快捷方式删了也不影响），不行再拿刚放好的那个快捷方式试；
        ③ 结果如实写在日志里；没能固定的系统会告诉用户怎么手动钉一下。
    """
    folder = Path(folder)
    if not folder.is_dir():
        return "skip", "文件夹不存在，先创建文件夹"
    subject = subject or folder.name
    placed, place_message = add_to_start_menu_programs(subject, folder)
    lnk = start_menu_shortcut_path(subject)

    pinned_verb = ""
    confirmed = False
    # 先试文件夹本身：固定的是路径，不依赖开始菜单里那份快捷方式
    for target in (folder, lnk):
        if target is None or not os.path.exists(str(target)):
            continue
        outcome = pin_folder_to_shell(target, PIN_START_VERBS, PIN_START_HINTS,
                                     "固定到开始屏幕")
        if outcome["status"] != "ok":
            continue
        if outcome["verb"]:
            # 系统确实给出并接受了这个操作，就是真的钉上了（Win10）
            pinned_verb = outcome["verb"]
            confirmed = True
            break
        if start_menu_pin_confirmed(target):
            confirmed = True
            break

    if confirmed:
        message = (f"已用“{pinned_verb}”固定到开始屏幕" if pinned_verb
                   else "已固定到开始屏幕")
        if placed:
            message += "；" + place_message
        return "ok", message

    if placed:
        return "ok", (
            place_message
            + "；这台系统没有“固定到开始屏幕”的文件夹操作"
              "（Windows 11 从 22H2 起不再提供、Windows 7 本来就没有），"
              "想钉在磁贴区就在开始菜单里找到它 → 右键 → 固定到“开始”屏幕"
        )
    return "fail", place_message or "没能加入开始菜单"


def fix_one_subject(subject, config, options, desktop_path=None):
    """按固定顺序修一个科目，返回每一步的结果列表。

    顺序：文件夹（创建/重新创建）→ 文件夹图标 → 桌面快捷方式 → 快速访问 → 开始菜单。
    文件夹没能建起来的时候，后面的步骤一律跳过（不能给不存在的文件夹设图标、放快捷方式）。
    """
    results = []
    folder = Path(subject_path_for(config, subject))

    if options.get("recreate"):
        ok, message = recreate_folder(folder)
        results.append(fix_result("folder", "ok" if ok else "fail",
                                  message or "已重新创建"))
    elif options.get("create"):
        if folder.is_dir():
            results.append(fix_result("folder", "skip", "文件夹已经有了，不用创建"))
        else:
            ok, message = ensure_folder(folder)
            results.append(fix_result("folder", "ok" if ok else "fail",
                                      message or "已创建"))

    exists = folder.is_dir()

    if options.get("icon"):
        if not exists:
            results.append(fix_result("icon", "skip", "文件夹不存在，先创建文件夹"))
        else:
            icon = find_subject_ico_file(subject, config)
            if icon is None:
                results.append(fix_result("icon", "skip", "这个科目没有可用的图标文件"))
            elif write_desktop_ini(folder, icon):
                results.append(fix_result("icon", "ok", f"已指向 {Path(icon).name}"))
            else:
                results.append(fix_result("icon", "fail", "写 desktop.ini 失败"))

    if options.get("shortcut"):
        if not exists:
            results.append(fix_result("shortcut", "skip", "文件夹不存在，先创建文件夹"))
        else:
            status, message = place_folder_shortcut(subject, folder, desktop_path)
            results.append(fix_result("shortcut", status, message))

    if options.get("quick_access"):
        status, message = pin_to_quick_access(folder)
        results.append(fix_result("quick_access", status, message))

    if options.get("start_menu"):
        status, message = pin_to_start_menu(folder, subject)
        results.append(fix_result("start_menu", status, message))

    return results


def load_subject_pixmap(subject, size, config=None):
    icon_path = find_subject_icon_file(subject, config)
    if icon_path is not None:
        try:
            pixmap = QPixmap(str(icon_path))
            if not pixmap.isNull():
                return pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except Exception:
            pass

    pixmap = QPixmap(size, size)
    pixmap.fill(QColor("#e8e8e8"))
    painter = QPainter(pixmap)
    painter.setPen(QColor("#555555"))
    painter.setFont(QFont("微软雅黑", max(10, size // 10), QFont.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, subject[:1] if subject else "?")
    painter.end()
    return pixmap


# ---------------- 触摸滑动：惯性 + 到端回弹 ----------------
# 手指抬起后按这个节拍继续滑一小段（约 60 帧）
TOUCH_FLING_TICK_MS = 16
# 每一拍速度乘这个数：0.93 大约滑半秒，滑得远又不至于飞出去
TOUCH_FLING_FRICTION = 0.93
# 速度低于这个值（像素/毫秒）就停下，免得慢慢磨
TOUCH_FLING_MIN_SPEED = 0.08
# 速度上限（像素/毫秒）：再猛的一划也不至于一下飞到底
TOUCH_FLING_MAX_SPEED = 5.0
# 只用最近这么多毫秒内的位移算速度（手指停下不动时速度会自然降到 0）
TOUCH_FLING_SAMPLE_MS = 100
# 到端后最多“顶”出去多少像素、松手多久弹回来
TOUCH_BOUNCE_MAX = 56
TOUCH_BOUNCE_DURATION_MS = 220
# 手指继续往端外滑时，位移的打折系数（越大越硬）
TOUCH_BOUNCE_RESIST = 0.55


class _ScrollOffsetEffect(QGraphicsEffect):
    """把控件画面整体上下平移几个像素（回弹时用：内容被顶出去、再弹回来）。

    只在真的到端头时才挂到 viewport 上，平时没有这层开销。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.offset = 0

    def draw(self, painter):
        try:
            result = self.sourcePixmap()
        except Exception:
            return
        pixmap = result[0] if isinstance(result, tuple) else result
        if pixmap is None or pixmap.isNull():
            return
        painter.save()
        painter.translate(0, int(self.offset))
        painter.drawPixmap(0, 0, pixmap)
        painter.restore()


class ScrollBounce:
    """滑到顶/底端后，让内容再被“顶”出去一点，松手弹回原位（提示已经到头了）。

    做法是给 viewport 临时挂一个平移画面的效果：内容整体挪几像素，
    露出来的那条缝隙就是“到底了”的反馈；弹回结束后摘掉效果，画面复原。
    """

    def __init__(self, widget):
        self.widget = widget
        self.offset = 0.0
        self._effect = None
        self._target = None
        self._timer = None
        self._start = 0.0
        self._elapsed = 0

    def _viewport(self):
        try:
            return self.widget.viewport()
        except Exception:
            return None

    def set_offset(self, value):
        """把内容顶出去 value 像素（正数=往下顶，负数=往上顶）。"""
        value = max(-TOUCH_BOUNCE_MAX, min(TOUCH_BOUNCE_MAX, float(value)))
        if not value:
            self.clear()
            return
        viewport = self._viewport()
        if viewport is None:
            return
        effect = self._effect
        if effect is None or self._target is not viewport:
            effect = _ScrollOffsetEffect(viewport)
            self._effect = effect
            self._target = viewport
            try:
                viewport.setGraphicsEffect(effect)
            except Exception:
                self._effect = None
                self._target = None
                return
        self.offset = value
        effect.offset = int(round(value))
        try:
            effect.update()
        except Exception:
            pass

    def animate_back(self):
        """松手后弹回原位。"""
        if not self.offset:
            self.clear()
            return
        if self._timer is None:
            self._timer = QTimer(self.widget)
            self._timer.setInterval(TOUCH_FLING_TICK_MS)
        self._start = self.offset
        self._elapsed = 0
        try:
            self._timer.stop()
        except Exception:
            pass
        try:
            self._timer.timeout.disconnect()
        except Exception:
            pass
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def _on_tick(self):
        self._elapsed += TOUCH_FLING_TICK_MS
        ratio = min(1.0, self._elapsed / float(max(1, TOUCH_BOUNCE_DURATION_MS)))
        eased = 1.0 - (1.0 - ratio) ** 3       # 先快后慢，像弹簧收回去
        if ratio >= 1.0:
            self.clear()
            return
        self.set_offset(self._start * (1.0 - eased))

    def stop(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass

    def clear(self):
        """撤掉效果，画面回到原位。"""
        self.stop()
        self.offset = 0.0
        viewport = self._target
        self._effect = None
        self._target = None
        if viewport is None:
            return
        try:
            viewport.setGraphicsEffect(None)
        except Exception:
            pass


class TouchScrollGesture:
    """把“单指上下滑动”接到某个控件的竖直滚动条上（触摸屏上用）。

    触摸屏上 Qt 默认把拖动当成“平移”，滚轮能滚、手指不行；
    这里自己接管触摸事件，按手指纵向移动量滚垂直滚动条。
    滚动区、表格、多行文本框都用它，手感保持一致（手指滑多少就滚多少）。

    手指按在“本身要跟着拖动”的控件上（比如亮度滑块）时，这一次不滚页面，
    否则一边拖滑块一边页面跟着上下跑。

    手指基本没动就抬起（点一下）时，算“点击”，交给 on_tap 处理 ——
    触屏上点一下文本框要把光标放过去，不能因为接管了触摸就点不动了。

    手指抬起时还带着速度的话，页面会顺着方向再滑一小段（惯性），
    滑到顶/底端还没停就往端外“顶”出去一点再弹回来（回弹）。
    """

    # 这些控件自己要用手指拖动，按在上面时不接管滚动
    SCROLL_BLOCKING_TYPES = (QSlider,)
    # 按下到抬起之间动得不超过这么多像素，就算“点一下”
    TAP_TOLERANCE = 10

    def __init__(self, widget, pixels_per_unit=None, on_tap=None):
        self.widget = widget
        # 滚动条一格等于多少像素：滚动区/表格是 1 像素一格，文本框是 1 行一格
        self.pixels_per_unit = pixels_per_unit
        self.scrolling = False
        self.last_y = None
        self._pending = 0.0
        self.on_tap = on_tap
        self.press_pos = None
        self._moved = 0.0
        # 惯性：抬起后按固定节拍继续滚，速度每一拍衰减一点
        self._samples = []
        self._fling_speed = 0.0
        self._fling_timer = QTimer(widget)
        self._fling_timer.setInterval(TOUCH_FLING_TICK_MS)
        self._fling_timer.timeout.connect(self._on_fling_tick)
        # 回弹：到端后内容被顶出去一点，松手弹回
        self._bounce = ScrollBounce(widget)
        try:
            widget.viewport().setAttribute(Qt.WA_AcceptTouchEvents, True)
            widget.setAttribute(Qt.WA_AcceptTouchEvents, True)
        except Exception:
            pass

    # ---------- 惯性 ----------
    def stop_fling(self):
        """停下惯性滑动（手指又按住、或者已经到端头了）。"""
        self._fling_speed = 0.0
        try:
            self._fling_timer.stop()
        except Exception:
            pass

    def stop_animations(self):
        """惯性和回弹都收起来（控件被隐藏、用户滚了滚轮等）。"""
        self.stop_fling()
        self._bounce.clear()
        self._samples = []

    def _sample_speed(self):
        """用最近一小段位移估算手指抬起时的速度（像素/毫秒）。"""
        samples = self._samples
        if len(samples) < 2:
            return 0.0
        now = time.monotonic() * 1000.0
        # 抬起前最后一段就没怎么动了：不算惯性（不然手指停住页面还在飘）
        if now - samples[-1][0] > TOUCH_FLING_SAMPLE_MS:
            return 0.0
        last_t = samples[-1][0]
        # 只留最近 TOUCH_FLING_SAMPLE_MS 内的采样点
        while len(samples) > 2 and last_t - samples[0][0] > TOUCH_FLING_SAMPLE_MS:
            samples.pop(0)
        t0, y0 = samples[0]
        t1, y1 = samples[-1]
        span = t1 - t0
        if span <= 0:
            return 0.0
        return (y1 - y0) / float(span)

    def start_fling(self, speed):
        """按估算出的速度继续滑一段；速度太小就只把回弹收回去。"""
        speed = max(-TOUCH_FLING_MAX_SPEED, min(TOUCH_FLING_MAX_SPEED, speed))
        if abs(speed) < TOUCH_FLING_MIN_SPEED:
            if self._bounce.offset:
                self._bounce.animate_back()
            return
        self._fling_speed = speed
        self._fling_timer.start()

    def _on_fling_tick(self):
        if not self._fling_speed:
            self.stop_fling()
            return
        moved, hit_end = self.scroll_by(self._fling_speed * TOUCH_FLING_TICK_MS)
        if not moved or hit_end:
            # 已经滚到头或者卡住了：停，把回弹收回去
            self.stop_fling()
            if self._bounce.offset:
                self._bounce.animate_back()
            return
        self._fling_speed *= TOUCH_FLING_FRICTION
        if abs(self._fling_speed) < TOUCH_FLING_MIN_SPEED:
            self.stop_fling()
            if self._bounce.offset:
                self._bounce.animate_back()

    @staticmethod
    def points(event):
        try:
            return list(event.touchPoints())
        except Exception:
            return []

    def unit_size(self):
        """当前滚动条一格对应多少像素。"""
        if callable(self.pixels_per_unit):
            try:
                value = float(self.pixels_per_unit())
                if value > 0:
                    return value
            except Exception:
                pass
        elif self.pixels_per_unit:
            return float(self.pixels_per_unit)
        return 1.0

    def point_blocks_scroll(self, pos):
        """手指按住的这个位置，是不是落在需要自己拖动的控件上。"""
        try:
            viewport = self.widget.viewport()
            widget = viewport.childAt(pos) if viewport is not None else None
        except Exception:
            widget = None
        while widget is not None:
            if isinstance(widget, self.SCROLL_BLOCKING_TYPES):
                return True
            widget = widget.parentWidget()
        return False

    def scroll_by(self, delta):
        """delta 是手指纵向位移（像素）：手指往上滑（delta<0）就往下滚。

        滚到头之后继续往端外滑时，不再动滚动条，而是把内容“顶”出去一点
        （回弹的铺垫）。返回 (有没有真的动, 是不是撞到头了)。
        """
        if not delta:
            return False, False
        bar = self.widget.verticalScrollBar()
        if bar is None:
            return False, False
        # 换算成这个滚动条的单位（文本框是按行的，所以要除以行高），
        # 不足一格的先攒着，手指慢慢滑也能一点点动
        self._pending += delta / self.unit_size()
        step = int(self._pending)
        if not step:
            return False, False
        self._pending -= step
        before = int(bar.value())
        # 手指往上滑 = 内容往上走 = 滚动条数值变小
        after = max(int(bar.minimum()), min(int(bar.maximum()), before - step))
        if after != before:
            bar.setValue(after)
        moved = after - before
        wanted = -step
        if moved == wanted:
            # 正常滚动：顺手把之前残留的回弹收掉一点
            if self._bounce.offset:
                self._bounce.set_offset(self._bounce.offset + wanted * 0.6)
            return True, False
        # 到端头了：没滚动的这部分变成“顶出去”的位移
        extra = wanted - moved
        push = -extra * TOUCH_BOUNCE_RESIST
        self._bounce.set_offset(self._bounce.offset + push)
        return True, True

    def handle(self, event):
        """返回 True 表示这是触摸滚动事件、已经被处理掉了。"""
        try:
            if event.type() == QEvent.Wheel:
                # 用户自己滚滚轮了：把惯性和回弹收起来，别抢
                self.stop_animations()
                return False
            if event.type() == QEvent.TouchBegin:
                points = self.points(event)
                if len(points) == 1:
                    if self.point_blocks_scroll(points[0].pos().toPoint()):
                        # 按在滑块这种要自己拖的控件上：这次不滚页面，交给控件
                        self.scrolling = False
                        self.last_y = None
                        self.press_pos = None
                        return False
                    self.stop_fling()
                    if self._bounce.offset:
                        self._bounce.animate_back()
                    self.scrolling = True
                    self.last_y = points[0].pos().y()
                    self.press_pos = points[0].pos()
                    self._moved = 0.0
                    self._samples = [(time.monotonic() * 1000.0, self.last_y)]
                    event.accept()
                    return True
            elif event.type() == QEvent.TouchUpdate and self.scrolling:
                points = self.points(event)
                if len(points) != 1:
                    self.scrolling = False
                    self.last_y = None
                    self.press_pos = None
                    self._samples = []
                    self.stop_fling()
                    event.accept()
                    return True
                point = points[0].pos()
                current = point.y()
                if self.last_y is not None:
                    self.stop_fling()
                    self.scroll_by(current - self.last_y)
                self.last_y = current
                self._samples.append((time.monotonic() * 1000.0, current))
                if len(self._samples) > 60:
                    del self._samples[:-60]
                if self.press_pos is not None:
                    self._moved = max(
                        self._moved,
                        abs(point.x() - self.press_pos.x()),
                        abs(current - self.press_pos.y()),
                    )
                event.accept()
                return True
            elif event.type() in (QEvent.TouchEnd, QEvent.TouchCancel):
                was_tap = (
                    event.type() == QEvent.TouchEnd
                    and self.scrolling
                    and self.on_tap is not None
                    and self.press_pos is not None
                    and self._moved <= self.TAP_TOLERANCE
                )
                tap_pos = self.press_pos
                speed = 0.0 if was_tap else self._sample_speed()
                self.scrolling = False
                self.last_y = None
                self.press_pos = None
                self._moved = 0.0
                self._samples = []
                event.accept()
                if was_tap:
                    self.tap(tap_pos)
                else:
                    # 带着速度抬起就顺着再滑一段；停住了就只把回弹收回去
                    self.start_fling(speed)
                return True
        except Exception:
            self.scrolling = False
            self.last_y = None
            self.press_pos = None
        return False

    def tap(self, pos):
        """手指点一下（没怎么移动就抬起）：交给控件自己处理。"""
        if self.on_tap is None or pos is None:
            return
        try:
            self.on_tap(pos)
        except Exception:
            pass


class TouchScrollArea(QScrollArea):
    """支持单指上下滑动的滚动区（像资源管理器那样），鼠标滚轮行为不变。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._touch = TouchScrollGesture(self)

    def viewportEvent(self, event):
        if self._touch.handle(event):
            return True
        return super().viewportEvent(event)


class TouchTableWidget(QTableWidget):
    """支持单指上下滑动的表格（设置里的“科目”页）。

    表格默认是“按行滚动”，滚动条一个刻度就是一行，手指动 60 像素会直接跳 60 行；
    这里改成“按像素滚动”，滚动条和手指 1:1，手感和滚动区一致。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        except Exception:
            pass
        self._touch = TouchScrollGesture(self)

    def viewportEvent(self, event):
        if self._touch.handle(event):
            return True
        return super().viewportEvent(event)


class TouchPlainTextEdit(QPlainTextEdit):
    """支持单指上下滑动的多行文本框（设置忽略文件里的编辑框）。

    文本框的滚动条是“按行”的（一格一行），直接把像素位移丢给滚动条会一滑到底；
    这里按行高换算，手指滑多少像素就滚多少像素，来回都跟手。
    点一下（没滑动）就把光标放到手指点的位置，和用鼠标点一样。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._touch = TouchScrollGesture(
            self, pixels_per_unit=self._pixels_per_line, on_tap=self._place_cursor
        )

    def _pixels_per_line(self):
        """一行多少像素（= 当前字体的行高）。"""
        try:
            return max(1.0, float(self.fontMetrics().lineSpacing()))
        except Exception:
            return 20.0

    def _place_cursor(self, pos):
        """点一下：把光标放过去，并让编辑框拿到焦点（触屏上没有鼠标移入）。"""
        try:
            self.setFocus(Qt.MouseFocusReason)
        except Exception:
            pass
        try:
            self.setTextCursor(self.cursorForPosition(pos.toPoint()))
        except Exception:
            pass

    def viewportEvent(self, event):
        if self._touch.handle(event):
            return True
        return super().viewportEvent(event)


DOCS_FILE_NAMES = ("说明.md", "说明.txt")
# 说明文档里“目录”那一节的标题：它本身不算一节，不参与 sec-N 锚点编号
DOCS_TOC_TITLE = "目录"
# 说明窗口的正文行距（百分比，130 = 1.3 倍行高），长文档读起来松快一点
DOCS_LINE_HEIGHT = 130
# 说明文档里插图的文件夹（和 说明.md 放在一起）
DOCS_IMAGE_DIR_NAME = "说明图"


def docs_missing_image_pixmap(name, width=680, height=260):
    """截图还没放时的占位图：浅灰虚线框 + 文件名，比一个破图标好看。"""
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#f6f7f9"))
    painter = QPainter(pixmap)
    try:
        painter.setPen(QPen(QColor("#c6ccd4"), 2, Qt.DashLine))
        painter.drawRect(1, 1, width - 2, height - 2)
        painter.setPen(QColor("#6b7280"))
        painter.setFont(QFont("微软雅黑", 11))
        painter.drawText(pixmap.rect(), Qt.AlignCenter,
                         f"（截图待补充：{name}）")
    except Exception:
        pass
    finally:
        painter.end()
    return pixmap
# 说明窗口里 Markdown 的排版样式（正文用微软雅黑，代码/表格给点留白）
DOCS_STYLE = """
h1 { font-size: 20px; margin-top: 4px; margin-bottom: 8px; }
h2 { font-size: 16px; margin-top: 14px; margin-bottom: 6px; }
h3 { font-size: 14px; margin-top: 10px; margin-bottom: 4px; }
p { margin-top: 4px; margin-bottom: 6px; }
code, pre { font-family: Consolas, "Courier New", monospace; background: #f5f6f8; }
pre { padding: 6px; }
table { border-collapse: collapse; }
td, th { padding: 2px 8px; }
th { background: #f2f4f7; }
blockquote { color: #57606a; }
"""
# 没找到说明文件时的兜底内容（至少让窗口里有话说）
FALLBACK_DOCS_TEXT = (
    "# 使用说明\n\n"
    "没找到 `说明.md`。它应该和软件放在同一个目录里"
    "（打包时用 `--add-data \"说明.md;.\"` 一起带上）。\n\n"
    "## 怎么用\n\n"
    "- 把文件放到桌面，软件弹出提示窗口；\n"
    "- 点一下学科，文件移动到对应文件夹；\n"
    "- 托盘图标右键：打开设置 / 文件夹修复工具 / 立即整理。\n"
)


def read_docs_text():
    """读使用说明：先看软件目录（方便用户自己改），再看打包进 exe 的内部目录。

    返回 (文本, 来源路径)，都没有时返回 ("", None)。
    """
    for base in (APP_DIR, resource_dir()):
        for name in DOCS_FILE_NAMES:
            try:
                path = Path(base) / name
                if path.is_file():
                    return path.read_text(encoding="utf-8"), path
            except Exception:
                continue
    return "", None


class MarkdownBrowser(QTextBrowser):
    """只读的说明正文：支持鼠标按住拖动、触屏单指上下滑，滚轮行为不变。

    说明文字比较长，鼠标按住就能上下拖（不用去够滚动条）；手指在触屏上滑也一样。
    按在链接上时不接管拖动，点链接照常能打开。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setOpenExternalLinks(True)
        self.setLineWrapMode(QTextEdit.WidgetWidth)
        self._touch = TouchScrollGesture(self)
        self._drag = None
        try:
            self.viewport().setCursor(Qt.OpenHandCursor)
        except Exception:
            pass

    def viewportEvent(self, event):
        if self._touch.handle(event):
            return True
        return super().viewportEvent(event)

    def set_base_dir(self, path):
        """让文档里的相对图片路径能对上（插图就放在说明文件旁边）。"""
        try:
            base = Path(path).parent if path is not None else APP_DIR
            self.document().setBaseUrl(QUrl.fromLocalFile(str(base) + os.sep))
        except Exception:
            pass

    def loadResource(self, resource_type, url):
        """图片资源：文件不在时给一张“截图待补充”的占位图，不显示破图标。"""
        try:
            if resource_type == QTextDocument.ImageResource:
                local = url.toLocalFile() or url.toString()
                if local and Path(local).is_file():
                    image = QImage(local)
                    if not image.isNull():
                        return image
                return docs_missing_image_pixmap(Path(local).name or url.toString())
        except Exception:
            pass
        return super().loadResource(resource_type, url)

    def image_formats(self):
        """正文里所有插图（图片格式 + 在文档里的位置）。"""
        found = []
        try:
            block = self.document().begin()
            while block.isValid():
                it = block.begin()
                while not it.atEnd():
                    fragment = it.fragment()
                    if fragment.isValid() and fragment.charFormat().isImageFormat():
                        found.append((fragment.charFormat().toImageFormat(),
                                      fragment.position()))
                    it += 1
                block = block.next()
        except Exception:
            return found
        return found

    def fit_images(self, max_width):
        """把插图按窗口宽度缩小（截图一般都很宽，不缩会撑出横向滚动条）。"""
        max_width = int(max_width)
        if max_width <= 0:
            return 0
        cursor = QTextCursor(self.document())
        changed = 0
        for image_format, position in self.image_formats():
            url = image_format.name()
            intrinsic = 0
            try:
                resource = self.document().resource(QTextDocument.ImageResource,
                                                    QUrl(url))
                intrinsic = int(resource.width())
            except Exception:
                intrinsic = 0
            target = min(intrinsic, max_width) if intrinsic else max_width
            if target <= 0:
                continue
            if intrinsic and intrinsic <= max_width and image_format.width() == intrinsic:
                continue
            new_format = QTextImageFormat(image_format)
            new_format.setWidth(float(target))
            cursor.setPosition(position)
            cursor.setPosition(position + 1, QTextCursor.KeepAnchor)
            cursor.mergeCharFormat(new_format)
            changed += 1
        return changed

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.anchorAt(event.pos()):
            bar = self.verticalScrollBar()
            self._drag = (event.pos(), bar.value() if bar is not None else 0)
            try:
                self.viewport().setCursor(Qt.ClosedHandCursor)
            except Exception:
                pass
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            origin, start = self._drag
            bar = self.verticalScrollBar()
            if bar is not None:
                bar.setValue(int(start - (event.pos().y() - origin.y())))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag is not None:
            origin, _start = self._drag
            self._drag = None
            try:
                self.viewport().setCursor(Qt.OpenHandCursor)
            except Exception:
                pass
            # 按下到抬起基本没动 = 点了一下：这时看看点到的是不是链接
            moved = max(abs(event.pos().x() - origin.x()),
                        abs(event.pos().y() - origin.y()))
            href = self.anchorAt(origin)
            if moved <= 4 and href:
                self.activate_link(href)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def activate_link(self, href):
        """点链接：#开头的跳到文档里的锚点（目录），其它交给系统打开。"""
        href = (href or "").strip()
        if not href:
            return False
        if href.startswith("#"):
            try:
                self.scrollToAnchor(href[1:])
                return True
            except Exception:
                return False
        # 打开外部链接 / 文件，和设置里其它“打开”类操作一样先检查待处理文件
        if parent_guard_pending(self):
            return False
        try:
            os.startfile(href)
        except Exception:
            QMessageBox.warning(self, "打不开", f"没能打开：\n{href}")
            restore_window_soon(self)
        return True


class DocsWindow(QDialog):
    """软件内的“使用说明”窗口：把 说明.md 渲染出来，鼠标/触屏上下滑着看。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"使用说明 · {APP_NAME} {APP_VERSION}")
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint
                            | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        apply_window_icon(self)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(860, max(560, screen.width() - 240)),
                    min(700, max(460, screen.height() - 200)))
        self.setMinimumSize(520, 380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        self.title_label = QLabel(f"{APP_NAME} 使用说明")
        self.title_label.setFont(QFont("微软雅黑", 13, QFont.Bold))
        layout.addWidget(self.title_label)

        # 两页：说明正文 / 操作动图。看动图时整页切过去，不把正文挤成一条
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.browser = MarkdownBrowser(self)
        self.source_path = None
        self._fitted_width = None
        text, path = read_docs_text()
        self.source_path = path
        if not text:
            text = FALLBACK_DOCS_TEXT
        self.browser.set_base_dir(path)
        self.browser.document().setDefaultStyleSheet(DOCS_STYLE)
        self.browser.document().setDefaultFont(QFont("微软雅黑", 10))
        if not self.set_markdown(text):
            self.browser.setPlainText(text)
        self.apply_line_spacing(DOCS_LINE_HEIGHT)
        self.anchor_count = self.add_section_anchors()
        self.image_count = len(self.browser.image_formats())
        self.scroll_to_top()
        self.stack.addWidget(self.browser)

        self.gif_count = GifCarousel.available_count()
        gif_page = QWidget()
        gif_layout = QVBoxLayout(gif_page)
        gif_layout.setContentsMargins(0, 4, 0, 4)
        gif_layout.setSpacing(8)
        gif_title = QLabel(f"操作动图（共 {self.gif_count} 张）")
        gif_title.setFont(QFont("微软雅黑", 12, QFont.Bold))
        gif_layout.addWidget(gif_title)
        gif_hint = QLabel("和第一次启动时的教程动图是同一套：一次看一张，切到哪张才播哪张。")
        gif_hint.setWordWrap(True)
        gif_hint.setFont(QFont("微软雅黑", 10))
        gif_hint.setStyleSheet("color: #4b5563;")
        gif_layout.addWidget(gif_hint)
        self.gif_panel = GifCarousel(gif_page)
        gif_layout.addWidget(self.gif_panel)
        gif_layout.addStretch(1)
        self.gif_page = gif_page
        self.stack.addWidget(gif_page)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.gif_btn = QPushButton("")
        self.gif_btn.setFont(QFont("微软雅黑", 10))
        self.gif_btn.setMinimumHeight(32)
        self.gif_btn.setCheckable(True)
        self.gif_btn.toggled.connect(self.toggle_gifs)
        self.update_gif_button()
        self.gif_btn.setVisible(self.gif_count > 0)
        bottom.addWidget(self.gif_btn)
        bottom.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.setFont(QFont("微软雅黑", 10))
        close_btn.setMinimumSize(96, 32)
        close_btn.clicked.connect(self.close)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

    def showing_gifs(self):
        return self.stack.currentWidget() is self.gif_page

    def update_gif_button(self):
        """动图按钮的文字跟着状态走。"""
        if not hasattr(self, "gif_btn"):
            return
        if self.gif_btn.isChecked():
            self.gif_btn.setText("返回使用说明")
            self.gif_btn.setToolTip("回到说明正文")
        else:
            self.gif_btn.setText(f"查看操作动图（{self.gif_count} 张）")
            self.gif_btn.setToolTip("和第一次启动时的教程动图是同一套，一次看一张")

    def toggle_gifs(self, checked):
        """整页切到操作动图 / 切回说明正文；切回时把正在播的动图停掉（别白占 CPU）。"""
        self.stack.setCurrentWidget(self.gif_page if checked else self.browser)
        if checked:
            self.title_label.setText("操作动图")
            self.gif_panel.show_gif(self.gif_panel.index)
        else:
            self.title_label.setText(f"{APP_NAME} 使用说明")
            self.gif_panel.stop()
            self.fit_images(force=True)
        self.update_gif_button()
        force_layout_refresh(self)

    def closeEvent(self, event):
        # 关窗口时别让动图还在后台播
        try:
            self.gif_panel.stop()
        except Exception:
            pass
        super().closeEvent(event)

    def apply_line_spacing(self, percent=DOCS_LINE_HEIGHT):
        """给整篇正文加大行距（用块格式的行高，标题、列表一起生效）。"""
        try:
            cursor = QTextCursor(self.browser.document())
            cursor.select(QTextCursor.Document)
            fmt = QTextBlockFormat()
            fmt.setLineHeight(float(percent), QTextBlockFormat.ProportionalHeight)
            cursor.mergeBlockFormat(fmt)
            return True
        except Exception:
            return False

    def set_markdown(self, text):
        """用 Qt 自带的 Markdown 渲染（老版本 Qt 不支持就返回 False，改用纯文本）。"""
        try:
            self.browser.document().setMarkdown(text)
            return True
        except Exception:
            return False

    def add_section_anchors(self):
        """给各个二级标题按顺序加上 sec-N 锚点，目录里的链接就能跳过去。

        Qt 自带的 Markdown 渲染不会给标题生成锚点，所以这里自己插一个零宽字符
        当锚点（看不见，也不影响排版）。锚点编号按标题出现的先后排，
        “目录”那个标题本身不算一节，跳过。
        """
        document = self.browser.document()
        positions = []
        try:
            block = document.begin()
            while block.isValid():
                if (block.blockFormat().headingLevel() == 2
                        and block.text().strip() != DOCS_TOC_TITLE):
                    positions.append(block.position())
                block = block.next()
            # 从后往前插，前面的位置才不会被打乱
            for index, position in reversed(list(enumerate(positions, start=1))):
                cursor = QTextCursor(document)
                cursor.setPosition(position)
                fmt = QTextCharFormat()
                fmt.setAnchor(True)
                fmt.setAnchorNames([f"sec-{index}"])
                cursor.insertText("\u200b", fmt)
        except Exception:
            return 0
        return len(positions)

    def scroll_to_top(self):
        """把正文滚到最上面（刚渲染完时光标在末尾，不改的话窗口会停在底部）。"""
        try:
            self.browser.moveCursor(QTextCursor.Start)
        except Exception:
            pass
        bar = self.browser.verticalScrollBar()
        if bar is not None:
            bar.setValue(0)
        try:
            self.browser.ensureCursorVisible()
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        # 第一次排版完滚动条的最大值才定下来，这里再回一次顶部，保证打开就在最上面
        self.scroll_to_top()
        self.fit_images(force=True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_images()

    def fit_images(self, force=False):
        """按窗口宽度缩放插图（截图很宽，缩到放得下为好）。

        宽度变化不大就不重复缩放，免得滚动条出现/消失来回触发。
        """
        width = max(240, self.browser.viewport().width() - 20)
        if not force and self._fitted_width is not None \
                and abs(width - self._fitted_width) < 24:
            return 0
        self._fitted_width = width
        try:
            return self.browser.fit_images(width)
        except Exception:
            return 0

    def scroll_by_pixels(self, delta):
        """给触屏/测试用：让正文上下滚动 delta 像素。"""
        bar = self.browser.verticalScrollBar()
        if bar is None:
            return False
        bar.setValue(int(bar.value() + delta))
        return True


# ---------------- 弹窗刚出来时“凭空亮着”的悬停高亮 ----------------

# 弹窗显示后盯这么久：这段时间里一直压着那个“凭空亮着”的悬停
# （光标一动或一按键就立刻收手，所以长一点没关系）
HIGHLIGHT_WATCH_MS = 2500
# 光标一直没动的话，每隔这么久清一次
HIGHLIGHT_CLEAR_INTERVAL_MS = 150
# 光标动了这么多像素就算“真的在用鼠标/手指”，立刻停止压制
HIGHLIGHT_MOVE_TOLERANCE = 6


def clear_hover_highlight(widget):
    """把控件树上残留的“悬停 / 按下”高亮清掉（只影响外观，不动任何功能）。

    弹窗（文件移动提示）正好出现在光标下面时 —— 用触屏拖文件的话，光标就在
    手指抬起的位置 —— Windows/Qt 会认为“鼠标停在那儿”，于是那个按钮或科目格子
    一直亮着。这里统一清一次；之后鼠标或手指真的移动时，Qt 会重新给出悬停效果，
    所以正常操作一点不受影响。
    """
    if widget is None:
        return 0
    removed = 0
    targets = [widget]
    try:
        targets.extend(widget.findChildren(QWidget))
    except Exception:
        pass
    for target in targets:
        try:
            changed = False
            if target.testAttribute(Qt.WA_UnderMouse):
                target.setAttribute(Qt.WA_UnderMouse, False)
                removed += 1
                changed = True
            if isinstance(target, QAbstractButton) and target.isDown():
                target.setDown(False)
                changed = True
            QApplication.sendEvent(target, QEvent(QEvent.Leave))
            if changed:
                target.update()
        except Exception:
            continue
    return removed


class LogBrowser(MarkdownBrowser):
    """日志窗口的正文：只读，鼠标按住能拖、触屏能上下滑（沿用说明窗口那套滚动）。"""


class LogWindow(QDialog):
    """软件日志窗口：按日期 / 类型 / 关键词筛选，只读显示，方便用户查和上报。"""

    ALL_DATES = "全部日期"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"软件日志 · {APP_NAME} {APP_VERSION}")
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint
                            | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        apply_window_icon(self)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(900, max(600, screen.width() - 220)),
                    min(700, max(460, screen.height() - 200)))
        self.setMinimumSize(560, 380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel(f"{APP_NAME} 软件日志")
        title.setFont(QFont("微软雅黑", 13, QFont.Bold))
        layout.addWidget(title)

        hint = QLabel(f"日志保存在软件目录的 {LOG_DIR_NAME} 文件夹里，只记在本机，不会上传。")
        hint.setWordWrap(True)
        hint.setFont(QFont("微软雅黑", 9))
        hint.setStyleSheet("color: #6b7280;")
        layout.addWidget(hint)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        date_label = QLabel("日期：")
        date_label.setFont(QFont("微软雅黑", 10))
        filters.addWidget(date_label)
        self.date_combo = QComboBox()
        self.date_combo.setFont(QFont("微软雅黑", 10))
        self.date_combo.setMinimumWidth(150)
        self.date_combo.currentIndexChanged.connect(lambda _index: self.render_log())
        filters.addWidget(self.date_combo)

        level_label = QLabel("类型：")
        level_label.setFont(QFont("微软雅黑", 10))
        filters.addWidget(level_label)
        self.level_combo = QComboBox()
        self.level_combo.setFont(QFont("微软雅黑", 10))
        self.level_combo.addItem("全部类型", "all")
        for key, text in LOG_LEVELS:
            self.level_combo.addItem(text, key)
        self.level_combo.currentIndexChanged.connect(lambda _index: self.render_log())
        filters.addWidget(self.level_combo)

        keyword_label = QLabel("关键词：")
        keyword_label.setFont(QFont("微软雅黑", 10))
        filters.addWidget(keyword_label)
        self.keyword_edit = QLineEdit()
        self.keyword_edit.setFont(QFont("微软雅黑", 10))
        self.keyword_edit.setPlaceholderText("例如文件名、科目")
        self.keyword_edit.textChanged.connect(lambda _text: self.render_log())
        filters.addWidget(self.keyword_edit, 1)

        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setFont(QFont("微软雅黑", 10))
        self.refresh_btn.clicked.connect(self.reload)
        filters.addWidget(self.refresh_btn)

        self.open_dir_btn = QPushButton("打开日志文件夹")
        self.open_dir_btn.setFont(QFont("微软雅黑", 10))
        self.open_dir_btn.clicked.connect(self.open_log_dir)
        filters.addWidget(self.open_dir_btn)
        layout.addLayout(filters)

        self.browser = LogBrowser(self)
        self.browser.setFont(QFont("微软雅黑", 10))
        self.browser.document().setDefaultFont(QFont("微软雅黑", 10))
        layout.addWidget(self.browser, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.status_label = QLabel("")
        self.status_label.setFont(QFont("微软雅黑", 9))
        self.status_label.setStyleSheet("color: #6b7280;")
        bottom.addWidget(self.status_label, 1)
        close_btn = QPushButton("关闭")
        close_btn.setFont(QFont("微软雅黑", 10))
        close_btn.setMinimumSize(96, 32)
        close_btn.clicked.connect(self.close)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

        self.entries = []
        self.reload()

    # ---------- 读 / 筛 / 显示 ----------

    def reload(self):
        """重新扫一遍日志文件，并把日期下拉刷新成最新（尽量保留当前选择）。"""
        previous = self.date_combo.currentText() if self.date_combo.count() else ""
        files = list_log_files()
        dates = [path.stem for path in files]
        self.date_combo.blockSignals(True)
        self.date_combo.clear()
        self.date_combo.addItem(self.ALL_DATES, self.ALL_DATES)
        for date in dates:
            self.date_combo.addItem(date, date)
        index = self.date_combo.findData(previous)
        self.date_combo.setCurrentIndex(index if index >= 0 else 0)
        self.date_combo.blockSignals(False)
        self.log_files = files
        self.render_log()

    def selected_files(self):
        """当前日期筛出来的日志文件（“全部日期”就是全部，新的排前面）。"""
        chosen = self.date_combo.currentData()
        files = list(self.log_files)
        if chosen and chosen != self.ALL_DATES:
            files = [path for path in files if path.stem == chosen]
        return files

    def render_log(self):
        """按当前筛选条件把日志显示到正文里。"""
        files = self.selected_files()
        entries = []
        for path in files:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception as exc:
                log_warn(f"读日志失败：{path}（{exc}）")
                continue
            for entry in parse_log_entries(text):
                entry["date"] = path.stem
                entries.append(entry)
        entries.sort(key=lambda item: (item.get("date", ""), item.get("time", "")),
                     reverse=True)
        self.entries = entries
        level = self.level_combo.currentData() or "all"
        keyword = self.keyword_edit.text()
        shown = filter_log_entries(entries, level=level, keyword=keyword)
        if not files:
            body = (f"还没有日志。\n\n"
                    f"开启“记录软件日志”之后，软件就会把运行情况写进：\n{log_dir()}")
        elif not shown:
            body = "没有符合当前筛选条件的日志。"
        else:
            body = format_log_entries(shown)
            if len(files) > 1:
                body = f"（下面按时间从新到旧，来自 {len(files)} 个日志文件）\n\n" + body
        self.browser.setPlainText(body)
        try:
            self.browser.moveCursor(QTextCursor.Start)
            bar = self.browser.verticalScrollBar()
            if bar is not None:
                bar.setValue(0)
        except Exception:
            pass
        self.status_label.setText(
            f"共 {len(entries)} 条，显示 {len(shown)} 条"
            f"{'（日志未开启或还没有记录）' if not entries else ''}")
        return len(shown)

    def guard_pending(self):
        """有待处理的文件时拦住“打开”类操作（和设置里其它入口一致）。"""
        return parent_guard_pending(self)

    def open_log_dir(self):
        """打开日志文件夹（方便把日志文件发给开发者）。

        和“打开软件目录”“打开视频 / 教程”一样：还有待移动的文件时先拦一下，
        否则置顶的提示窗口会被资源管理器挡在后面。
        """
        if self.guard_pending():
            return
        try:
            folder = log_dir()
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))
        except Exception:
            QMessageBox.warning(self, "打不开", f"没能打开日志文件夹：\n{log_dir()}")
            restore_window_soon(self)


def force_layout_refresh(widget):
    """收起/展开后立刻把布局和重绘做实。

    低配机器（比如虚拟机）上光靠 Qt 自己排队的 update() 有时要等到下一个事件
    （比如鼠标划过去）才重画，看起来就像“收起了但控件还留着老样子、长长的一块”。
    这里主动把布局激活一次、把祖先链上的 updateGeometry/update 都走一遍，
    最后同步 repaint 一下，保证点完立刻就是对的。
    """
    if widget is None:
        return
    try:
        chain = []
        current = widget
        while current is not None:
            chain.append(current)
            current = current.parentWidget()
        for item in chain:
            layout = item.layout()
            if layout is not None:
                layout.activate()
            item.updateGeometry()
        for item in chain:
            if isinstance(item, QScrollArea):
                content = item.widget()
                if content is not None:
                    content.adjustSize()
                try:
                    item.viewport().update()
                except Exception:
                    pass
        for item in chain:
            item.update()
        widget.repaint()
    except Exception:
        pass


class CollapsibleSection(QWidget):
    """像 Word 标题那样可以点小三角收起／展开的一块内容。"""

    def __init__(self, title, parent=None, expanded=False, indent=14):
        super().__init__(parent)
        self._expanded = bool(expanded)
        self._title = title

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setFlat(True)
        self.toggle_btn.setFixedSize(22, 22)
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.setFocusPolicy(Qt.NoFocus)
        self.toggle_btn.clicked.connect(self.toggle)

        self.header_label = QLabel(title)
        self.header_label.setFont(QFont("微软雅黑", 12, QFont.Bold))
        self.header_label.setCursor(Qt.PointingHandCursor)

        row.addWidget(self.toggle_btn)
        row.addWidget(self.header_label)
        row.addStretch(1)
        layout.addLayout(row)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(indent, 0, 0, 0)
        self.body_layout.setSpacing(8)
        layout.addWidget(self.body)

        self.body.setVisible(self._expanded)
        self._update_arrow()

    def is_expanded(self):
        return self._expanded

    def set_expanded(self, expanded):
        expanded = bool(expanded)
        if expanded == self._expanded and self.body.isVisible() == expanded:
            return
        self._expanded = expanded
        self.body.setVisible(self._expanded)
        self._update_arrow()
        # 收起/展开后立刻刷新布局和画面（低配机器上不然会残留旧画面）
        self.refresh_layout_now()

    def refresh_layout_now(self):
        force_layout_refresh(self)
        # 有些情况下父级要等一拍才把新的高度算完，这里再补一次
        QTimer.singleShot(0, lambda: force_layout_refresh(self))

    def toggle(self):
        self.set_expanded(not self._expanded)

    def _update_arrow(self):
        self.toggle_btn.setText("▼" if self._expanded else "▶")

    def mousePressEvent(self, event):
        """点标题文字也能收起／展开。"""
        if event.button() == Qt.LeftButton and self.header_label.geometry().contains(event.pos()):
            self.toggle()
            return
        super().mousePressEvent(event)


# ---------------- 学科选择窗口 ----------------

class SubjectCell(QWidget):
    """主界面里的一个科目格子（防误触）。

    只有“真正点一下”才算选中这个科目：
      · 在“抬起”时才触发，不是一按下就触发；
      · 按下到抬起之间，手指/鼠标移动超过阈值 → 当成在滑动页面，不触发；
      · 期间列表被滚动过（触屏拖动滚动）→ 也不触发；
      · 图标和文字都不接收鼠标事件，事件统一由格子处理。
    """

    clicked = pyqtSignal(str)
    MOVE_TOLERANCE = 12
    SCROLL_TOLERANCE = 4

    def __init__(self, subject, parent=None):
        super().__init__(parent)
        self.subject = subject
        self._press_pos = None
        self._press_scroll = None
        self._dragged = False
        self.setObjectName("subjectCell")
        # QWidget 子类必须显式打开这个属性，样式表里的边框/底色才会画出来
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)

    def _scroll_value(self):
        """往上找滚动区，取当前竖直滚动位置（用来判断这次是不是在滑页面）。"""
        widget = self.parentWidget()
        while widget is not None:
            if isinstance(widget, QScrollArea):
                bar = widget.verticalScrollBar()
                return bar.value() if bar is not None else None
            widget = widget.parentWidget()
        return None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_pos = event.pos()
            self._press_scroll = self._scroll_value()
            self._dragged = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press_pos is not None:
            delta = event.pos() - self._press_pos
            if abs(delta.x()) > self.MOVE_TOLERANCE or abs(delta.y()) > self.MOVE_TOLERANCE:
                self._dragged = True
        super().mouseMoveEvent(event)

    def _is_real_click(self, event):
        if self._press_pos is None or self._dragged:
            return False
        pos = event.pos()
        if not self.rect().contains(pos):
            return False
        if abs(pos.x() - self._press_pos.x()) > self.MOVE_TOLERANCE:
            return False
        if abs(pos.y() - self._press_pos.y()) > self.MOVE_TOLERANCE:
            return False
        if self._press_scroll is not None:
            value = self._scroll_value()
            if value is not None and abs(value - self._press_scroll) > self.SCROLL_TOLERANCE:
                return False
        return True

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            super().mouseReleaseEvent(event)
            return
        selected = self._is_real_click(event)
        self._press_pos = None
        self._press_scroll = None
        self._dragged = False
        if selected:
            event.accept()
            self.clicked.emit(self.subject)
            return
        super().mouseReleaseEvent(event)


class SubjectSelector(QDialog):
    def __init__(self, file_path, background_window, desktop_monitor, subject_paths=None):
        super().__init__(None)
        self.file_path = file_path
        self.file_name = os.path.basename(file_path)
        self.selected_subject = None
        self.moving = False
        self.background_window = background_window
        self.desktop_monitor = desktop_monitor
        self.config = load_config()
        self.subject_paths = subject_paths or self.config.get("subject_paths") or default_subject_paths()
        self.subjects = active_subjects(self.config)
        self.subject_widgets = []
        self.settings_dialog = None
        self._highlight_timer = None
        self._highlight_watch_timer = None
        self._watching_highlight = False
        self._highlight_origin = None
        # 弹窗这一刻的文件状态；后面判断“是不是还在复制”时和它比一下
        self.open_snapshot, _newest = inspect_item(file_path)
        self.initUI()

    def start_highlight_cleanup(self):
        """弹窗显示后压住“光标下面那个控件凭空亮着”的悬停高亮。

        弹窗正好出现在光标下面时 —— 用触屏拖文件的话，光标就在手指抬起的位置 ——
        系统会把那里当成“鼠标停在这儿”，把按钮或科目格子点亮，而且可能反复点亮。
        所以在弹窗刚出来的这段时间里持续压着它：

        - 光标一直没动 → 每隔 0.15 秒清一次，一直压到 2.5 秒；
        - 光标动了（真的在用鼠标）/ 按了键 / 滚了轮 / 点了按钮 → 立刻收手，之后照常。

        这样“弹窗上凭空亮着”没有了，正常操作的悬停、点击一点也不受影响。
        """
        if self._watching_highlight:
            return
        self._watching_highlight = True
        self._highlight_origin = QCursor.pos()
        try:
            for target in [self] + self.findChildren(QWidget):
                target.installEventFilter(self)
        except Exception:
            pass
        if self._highlight_timer is None:
            self._highlight_timer = QTimer(self)
            self._highlight_timer.timeout.connect(self.highlight_tick)
        self._highlight_timer.start(HIGHLIGHT_CLEAR_INTERVAL_MS)
        if self._highlight_watch_timer is None:
            self._highlight_watch_timer = QTimer(self)
            self._highlight_watch_timer.setSingleShot(True)
            self._highlight_watch_timer.timeout.connect(self.stop_highlight_watch)
        self._highlight_watch_timer.start(HIGHLIGHT_WATCH_MS)

    def mouse_moved_away(self):
        """光标相对弹窗刚出现时移动过吗（移动过就说明是真人在操作）。"""
        origin = getattr(self, "_highlight_origin", None)
        if origin is None:
            return True
        try:
            return (QCursor.pos() - origin).manhattanLength() > HIGHLIGHT_MOVE_TOLERANCE
        except Exception:
            return True

    def highlight_tick(self):
        """定时清一次；发现光标动过就收手，不再干涉。"""
        if not self._watching_highlight:
            return 0
        if self.mouse_moved_away() or QApplication.mouseButtons() != Qt.NoButton:
            self.stop_highlight_watch()
            return 0
        return clear_hover_highlight(self)

    def stop_highlight_watch(self):
        """不再压着高亮（清理时间到、或者发现用户真的在操作）。"""
        for attr in ("_highlight_timer", "_highlight_watch_timer"):
            timer = getattr(self, attr, None)
            if timer is not None:
                timer.stop()
        if not self._watching_highlight:
            return
        self._watching_highlight = False
        try:
            for target in [self] + self.findChildren(QWidget):
                target.removeEventFilter(self)
        except Exception:
            pass

    def clear_stale_highlight(self):
        """清一次残留高亮（也会在测试里单独调用）。"""
        return clear_hover_highlight(self)

    def eventFilter(self, obj, event):
        if not self._watching_highlight:
            return super().eventFilter(obj, event)
        kind = event.type()
        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                    QEvent.MouseButtonDblClick, QEvent.Wheel, QEvent.KeyPress):
            # 用户真的在操作了：不干涉，把悬停/按下的效果还给他
            self.stop_highlight_watch()
        elif kind in (QEvent.MouseMove, QEvent.Enter,
                      QEvent.HoverEnter, QEvent.HoverMove):
            if self.mouse_moved_away():
                self.stop_highlight_watch()
            else:
                clear_hover_highlight(self)
        return super().eventFilter(obj, event)

    def hideEvent(self, event):
        # 窗口关掉时把定时器/过滤器都收干净
        self.stop_highlight_watch()
        super().hideEvent(event)

    def initUI(self):
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(1120, screen.width() - 20), min(800, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.CustomizeWindowHint | Qt.WindowTitleHint)

        apply_window_icon(self)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(14, 10, 14, 10)
        main_layout.setSpacing(4)

        title_label = QLabel("文件移动提示")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 15, QFont.Bold))
        main_layout.addWidget(title_label)

        # 文件名单独一行：过长时用省略号，不会把窗口撑高
        file_label = QLabel(f"检测到：{self.file_name}")
        file_label.setAlignment(Qt.AlignCenter)
        file_label.setStyleSheet("color: #0a58ca; font-weight: bold;")
        file_label.setFont(QFont("楷体", 12))
        file_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._file_label = file_label
        main_layout.addWidget(file_label)

        # 说明文字：分两行固定高度，窄屏也不会撑高窗口
        desc_label = QLabel("检测到您向桌面添加文件或文件夹，请选择学科并将文件移动到指定位置，以便整理桌面。")
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setFont(QFont("楷体", 11))
        desc_label.setStyleSheet("color: #444444;")
        desc_label.setWordWrap(False)
        self._desc_label = desc_label
        main_layout.addWidget(desc_label)

        tip_label = QLabel("也可以选择“删除文件”或“保留在桌面”。")
        tip_label.setAlignment(Qt.AlignCenter)
        tip_label.setFont(QFont("楷体", 10))
        tip_label.setStyleSheet("color: #777777;")
        self._tip_label = tip_label
        main_layout.addWidget(tip_label)

        self.scroll_area = TouchScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_widget = QWidget()
        self.scroll_layout = QGridLayout(self.scroll_widget)
        self.scroll_layout.setSpacing(10)
        self.scroll_layout.setContentsMargins(6, 6, 6, 6)
        self.scroll_area.setWidget(self.scroll_widget)

        # 整个科目选择区外面套一个细黑框
        self.grid_frame = QWidget()
        self.grid_frame.setObjectName("subjectGridFrame")
        self.grid_frame.setStyleSheet(
            "QWidget#subjectGridFrame { border: 1px solid #000000; border-radius: 6px;"
            " background: transparent; }"
        )
        frame_layout = QVBoxLayout(self.grid_frame)
        frame_layout.setContentsMargins(6, 6, 6, 6)
        frame_layout.addWidget(self.scroll_area)
        main_layout.addWidget(self.grid_frame, 1)

        button_layout = QHBoxLayout()
        self.settings_btn = QPushButton("设置")
        self.settings_btn.setFont(QFont("微软雅黑", 12))
        self.settings_btn.clicked.connect(self.open_settings)
        button_layout.addWidget(self.settings_btn)

        self.delete_btn = QPushButton("删除文件")
        self.delete_btn.setFont(QFont("微软雅黑", 12))
        self.delete_btn.clicked.connect(self.delete_file)
        button_layout.addWidget(self.delete_btn)

        self.keep_btn = QPushButton("保留在桌面")
        self.keep_btn.setFont(QFont("微软雅黑", 12))
        self.keep_btn.clicked.connect(self.keep_on_desktop)
        button_layout.addWidget(self.keep_btn)
        main_layout.addLayout(button_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFormat("%p%")
        main_layout.addWidget(self.progress_bar)

        self.setLayout(main_layout)
        self.rebuild_subject_grid(initial=True)

    def _clear_subject_grid(self):
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.subject_widgets = []

    def rebuild_subject_grid(self, initial=False):
        """按当前启用的科目与网格规则重建主界面科目区。"""
        if self.moving:
            return
        self._clear_subject_grid()

        if not self.subjects:
            hint = QLabel("当前没有启用的科目，请在“设置 → 科目”中启用。")
            hint.setAlignment(Qt.AlignCenter)
            hint.setFont(QFont("微软雅黑", 13, QFont.Bold))
            hint.setStyleSheet("color: #b34a00;")
            self.scroll_layout.addWidget(hint, 0, 0)
            self._sync_window_height()
            return

        grid_row = 0
        index = 0
        for per_row, row_count in grid_layout_for(len(self.subjects)):
            for _ in range(row_count):
                col = 0
                while col < per_row and index < len(self.subjects):
                    subject = self.subjects[index]
                    widget = self.create_subject_widget(subject)
                    self.subject_widgets.append(widget)
                    self.scroll_layout.addWidget(widget, grid_row, col)
                    index += 1
                    col += 1
                grid_row += 1

        self._elide_file_name()
        self._sync_window_height()
        QTimer.singleShot(0, self._sync_window_height)

    def _grid_content_height(self, rows=None):
        """按行数算出网格需要的高度（含网格四周留白）。"""
        if rows is None:
            rows = subject_grid_rows(len(self.subjects)) or 1
        rows = max(1, int(rows))
        spacing = self.scroll_layout.spacing()
        margins = self.scroll_layout.contentsMargins()
        return (
            margins.top() + margins.bottom()
            + rows * SUBJECT_CELL_HEIGHT
            + max(0, rows - 1) * spacing
        )

    def _visible_grid_rows(self):
        """窗口最多按几行撑高：10 个以内就是实际行数，超过 10 个固定 2 行。"""
        total = max(1, subject_grid_rows(len(self.subjects)))
        return min(total, SUBJECT_VISIBLE_ROWS)

    def _chrome_height(self):
        """网格区以外需要的高度：标题、说明、按钮、边距（按当前布局实算）。"""
        try:
            layout = self.layout()
            if layout is None:
                return 0
            margins = layout.contentsMargins()
            total = margins.top() + margins.bottom()
            spacing = layout.spacing()
            counted = 0
            for index in range(layout.count()):
                item = layout.itemAt(index)
                widget = item.widget()
                if widget is self.grid_frame:
                    continue
                if widget is getattr(self, "progress_bar", None) and not widget.isVisible():
                    continue
                if widget is not None:
                    total += widget.sizeHint().height()
                    counted += 1
                    continue
                sub_layout = item.layout()
                if sub_layout is not None:
                    total += sub_layout.sizeHint().height()
                    counted += 1
            if counted > 1:
                total += spacing * (counted - 1)
            # 网格外框自己的边距和 1px 边框
            return total + 14
        except Exception:
            return 0

    def _elide_file_name(self):
        try:
            metrics = self._file_label.fontMetrics()
            available = max(120, self.width() - 60)
            text = f"检测到：{self.file_name}"
            self._file_label.setText(metrics.elidedText(text, Qt.ElideMiddle, available))
        except Exception:
            pass

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide_file_name()

    def showEvent(self, event):
        super().showEvent(event)
        self._elide_file_name()
        self._sync_window_height()
        # 弹窗正好出现在光标/手指抬起的位置时，别让那里一直亮着
        self.start_highlight_cleanup()

    def _sync_window_height(self):
        """按科目行数调整窗口高度。

        10 个以内（2 行）会把窗口撑到刚好放下；超过 10 个就固定在这个高度，
        多出来的行由滚动区上下滑动（右侧出现竖直滚动条）。
        """
        try:
            screen = primary_screen_geometry()
            if screen is None:
                return
            max_height = max(400, screen.height() - 20)
            width = min(1160, screen.width() - 20) if screen.width() > 40 else 900
            total_rows = max(1, subject_grid_rows(len(self.subjects)))
            visible_rows = min(total_rows, SUBJECT_VISIBLE_ROWS)

            # 内容高度必须能放下所有行，否则窗口受限时会把两行挤在一起
            self.scroll_widget.setMinimumHeight(self._grid_content_height(total_rows))

            needed = self._grid_content_height(visible_rows)
            target = min(max_height, max(460, self._chrome_height() + needed + 4))
            self.setFixedSize(width, target)

            # 显示后再按真实布局校正一次：保证“看得见的那几行”刚好放得下，
            # 多出来的行才交给滚动区（10 个以内不会出现滚动条）
            if self.isVisible():
                self.layout().activate()
                shortage = needed - self.scroll_area.viewport().height()
                if shortage > 0 and target < max_height:
                    self.setFixedSize(width, min(max_height, target + shortage + 4))

            self.scroll_widget.updateGeometry()
            self.scroll_layout.activate()
        except Exception:
            pass

    def create_subject_widget(self, subject):
        widget = SubjectCell(subject)
        widget.setMinimumSize(SUBJECT_CELL_WIDTH, SUBJECT_CELL_HEIGHT)
        # 每个科目用细线圆角框住，更整齐
        widget.setStyleSheet(
            "QWidget#subjectCell { border: 1px solid #d3d8e2; border-radius: 8px;"
            " background: #fbfcfe; }"
            "QWidget#subjectCell:hover { border: 1px solid #0a58ca; background: #f2f7ff; }"
        )
        widget.clicked.connect(lambda subject: self.select_subject(subject))
        layout = QVBoxLayout(widget)
        layout.setSpacing(4)
        layout.setContentsMargins(6, 6, 6, 6)

        pixmap = load_subject_pixmap(subject, SUBJECT_ICON_SIZE, self.config)
        image_label = QLabel()
        image_label.setPixmap(pixmap)
        image_label.setAlignment(Qt.AlignCenter)
        image_label.setFixedSize(SUBJECT_ICON_SIZE, SUBJECT_ICON_SIZE)
        image_label.setStyleSheet("border: none; background: transparent;")
        # 鼠标事件交给格子统一处理，才能区分“点击”和“滑动”
        image_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        image_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(image_label, alignment=Qt.AlignHCenter)

        text_label = QLabel(subject)
        text_label.setAlignment(Qt.AlignCenter)
        text_label.setFont(QFont("楷体", 13, QFont.Bold))
        text_label.setStyleSheet("border: none; background: transparent;")
        text_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        text_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(text_label)

        widget.setFixedWidth(SUBJECT_CELL_WIDTH)
        return widget

    def refresh_subjects(self):
        """设置改过科目后立即同步主界面：科目列表、网格、路径。

        这里只重建网格，不抢焦点：设置窗口还开着的时候抢焦点会让 Windows
        发出提示音并闪烁任务栏窗口。
        """
        self.config = load_config()
        self.subject_paths = self.config.get("subject_paths") or default_subject_paths()
        self.subjects = active_subjects(self.config)
        self.rebuild_subject_grid()
        self.set_bottom_buttons_enabled(not self.moving)

    def set_subject_grid_enabled(self, enabled):
        for widget in self.subject_widgets:
            widget.setEnabled(enabled)
            widget.setCursor(Qt.PointingHandCursor if enabled else Qt.ForbiddenCursor)

    def set_bottom_buttons_enabled(self, enabled):
        self.settings_btn.setEnabled(enabled)
        self.delete_btn.setEnabled(enabled)
        self.keep_btn.setEnabled(enabled)

    def select_subject(self, subject):
        if self.moving:
            return
        self.selected_subject = subject
        self.move_file()

    def item_still_copying(self):
        """移动前再判断一次“是不是还在复制”。

        只看“文件被占用”会误判（文件夹里有正在运行的 exe、被网盘/杀毒占着的文件
        也会打不开），所以这里改成：
          · 有复制窗口 → 认为还在复制；
          · 和刚弹窗那一刻比，大小/文件数/修改时间变了 → 认为还在复制；
          · 只是被独占占用、但内容一点没变 → 当成“只是被占用”，允许移动
            （真搬不动的话，移动线程会正常报错，不会卡住）。
        """
        try:
            detected, _ = copy_window_status()
            if detected:
                return True
            snapshot, _newest_files = inspect_item(self.file_path)
            if (
                snapshot is not None
                and self.open_snapshot is not None
                and snapshot != self.open_snapshot
            ):
                return True
        except Exception:
            return False
        return False

    def move_file(self):
        if self.moving or not self.selected_subject:
            return

        # 移动前最后确认一次：仍在复制就拒绝移动，避免搬走半成品
        if self.item_still_copying():
            log_warn(f"文件仍在复制，暂不移动：{self.file_path}")
            QMessageBox.warning(
                self,
                "文件仍在复制",
                "检测到文件仍在复制到桌面，请等待复制完成后再选择学科。",
            )
            self.selected_subject = None
            restore_window_soon(self)
            return

        dest_dir = subject_path_for(self.config, self.selected_subject)
        decision = self.resolve_move_conflict(dest_dir)
        if decision is None:
            # 用户在“同名怎么处理”里点了取消：不移动，留在这一屏让他重选
            self.selected_subject = None
            restore_window_soon(self)
            return
        dest_path, mode = decision
        log_info(f"选择学科：{self.selected_subject}\n"
                 f"来源：{self.file_path}\n"
                 f"目标：{dest_path}"
                 f"{f'（处理方式 {mode}）' if mode != 'move' else ''}")

        self.moving = True
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.set_subject_grid_enabled(False)
        self.set_bottom_buttons_enabled(False)

        self.mover_thread = FileMoverThread(self.file_path, dest_path, mode)
        self.mover_thread.progress_update.connect(self.progress_bar.setValue)
        self.mover_thread.finished.connect(self.on_move_finished)
        self.mover_thread.start()

    def resolve_move_conflict(self, dest_dir):
        """目标目录里已经有同名文件（夹）时，弹窗问用户怎么处理。

        返回 (目标路径, 处理方式)；用户取消时返回 None。
        """
        name = os.path.basename(self.file_path)
        dest_path = os.path.join(dest_dir, name)
        if not os.path.exists(dest_path):
            return dest_path, "move"

        src_is_dir = os.path.isdir(self.file_path)
        dest_is_dir = os.path.isdir(dest_path)

        if src_is_dir and dest_is_dir:
            options = [
                ("merge", "合并文件夹",
                 "把桌面上这个文件夹里的内容合并进目标文件夹：目标里原有的文件都保留，"
                 "碰到同名的文件会自动改名（例如 笔记 (2).txt）保存，不会覆盖。"
                 "合并后不能用“撤销”一键还原。"),
                ("rename", "重命名后移入",
                 f"把桌面上的文件夹换一个名字再整体移进去（例如 {name} (2)），"
                 "目标里原来的那个文件夹不动。"),
                ("replace", "删除并替换",
                 "先删掉目标里已有的同名文件夹（连同里面所有文件），再把桌面上的文件夹移过去。"
                 "被删掉的内容无法恢复，请确认该文件夹里的内容确实不需要了。"),
            ]
            text = (f"目标文件夹里已经有同名的文件夹：\n{name}\n\n"
                    "你希望怎么处理？")
            icon = QMessageBox.Warning
        elif not src_is_dir and not dest_is_dir:
            options = [
                ("rename", "重命名文件",
                 f"把桌面上的文件换一个名字再移进去（例如 {name} (2)），"
                 "目标里原来的文件和它同时保留。"),
                ("replace", "替换文件",
                 "用桌面上的这个文件覆盖目标里已有的同名文件，原来的那个文件会被删除，"
                 "不能恢复。"),
            ]
            text = (f"目标文件夹里已经有同名的文件：\n{name}\n\n"
                    "要保留哪一个？")
            icon = QMessageBox.Question
        else:
            options = [
                ("rename", "重命名后移入",
                 f"给桌面上的这个{'文件夹' if src_is_dir else '文件'}换个名字再移进去"
                 "（目标里那个同名的是另一种类型，不能合并）。"),
                ("replace", "删除并替换",
                 "先删掉目标里已有的同名文件（夹），再把桌面上的这个移过去。"
                 "被删掉的内容无法恢复。"),
            ]
            text = (f"目标文件夹里已经有同名的{('文件夹' if dest_is_dir else '文件')}，"
                    f"但桌面上的这个是{'文件夹' if src_is_dir else '文件'}：\n{name}\n\n"
                    "你希望怎么处理？")
            icon = QMessageBox.Warning

        choice = CommandLinkDialog.ask(
            self, "目标文件夹里已有同名文件（夹）", text, options, icon=icon
        )
        restore_window_soon(self)
        if choice is None:
            log_info(f"撞名处理：{name} 选择了取消")
            return None
        log_info(f"撞名处理：{name} 选择了"
                 f"{dict((key, label) for key, label, _desc in options).get(choice, choice)}")
        if choice == "rename":
            return unique_destination_path(dest_dir, name, src_is_dir), "move"
        return dest_path, choice

    def delete_file(self):
        if not confirm_box(
            self, "确认删除", f'确定要删除 "{self.file_name}" 吗？此操作不可恢复！'
        ):
            restore_window_soon(self)
            return
        try:
            if os.path.isfile(self.file_path):
                os.remove(self.file_path)
            else:
                shutil.rmtree(self.file_path)
            log_info(f"删除文件：{self.file_path}")
            self.background_window.hide()
            self.accept()
        except Exception as exc:
            log_error(f"删除文件失败：{self.file_path}\n原因：{exc}")
            QMessageBox.critical(self, "错误", "删除文件失败")
            restore_window_soon(self)

    def keep_on_desktop(self):
        self.set_bottom_buttons_enabled(False)
        try:
            if not ask_admin_password(self, scope="keep"):
                return
            try:
                is_folder = os.path.isdir(self.file_path)
                entry = self.file_name + "\\" if is_folder else self.file_name
                # 只对“这个文件所在的桌面目录”生效：其它桌面上的同名文件照常整理
                try:
                    scope = os.path.dirname(os.path.abspath(self.file_path))
                except Exception:
                    scope = None
                add_ignore_entry(entry, scope)
                self.desktop_monitor.load_ignore_list()
                log_info(f"保留在桌面（加入忽略）：{entry}\n"
                         f"只对桌面目录生效：{scope}")
                self.background_window.hide()
                self.accept()
            except Exception as exc:
                log_error(f"保存忽略列表失败：{exc}")
                QMessageBox.critical(self, "错误", "保存忽略列表失败")
        finally:
            self.set_bottom_buttons_enabled(True)
            restore_window_soon(self)

    def open_settings(self):
        existing = self.settings_dialog
        if existing is not None and existing.isVisible():
            restore_window_soon(existing)
            return

        # 这里不能用 exec_()：设置窗口内部会隐藏自己再打开“快速修改”，
        # 隐藏一个正在 exec_() 的对话框会残留不可见的模态窗口，导致之后全部控件点不动。
        dialog = SettingsWindow(self, monitor=self.desktop_monitor)
        dialog.setWindowModality(Qt.ApplicationModal)
        dialog.finished.connect(self.on_settings_closed)
        self.settings_dialog = dialog
        dialog.show()
        restore_window_soon(dialog)

    def on_settings_closed(self, _result=0):
        # 延迟释放引用，避免在 finished 信号发射过程中销毁对话框
        QTimer.singleShot(0, self._clear_settings_dialog)
        self.refresh_subjects()
        restore_window_soon(self)

    def _clear_settings_dialog(self):
        self.settings_dialog = None

    def on_move_finished(self, success, src_path, dest_path, message):
        if success:
            merged = bool(getattr(self.mover_thread, "mode", "move") == "merge")
            log_info(f"移动完成：{os.path.basename(src_path)}\n"
                     f"落地位置：{dest_path}"
                     f"{'（合并进目标文件夹，不能撤销）' if merged else ''}")
            self.background_window.hide()
            self.accept()
            self.show_completion_dialog(dest_path, allow_undo=not merged)
        else:
            log_error(f"移动失败：{os.path.basename(src_path)}\n"
                      f"来源：{src_path}\n目标：{dest_path}\n原因：{message}")
            QMessageBox.critical(self, "移动失败", message or f"移动文件失败: {os.path.basename(src_path)}")
            self.moving = False
            self.set_subject_grid_enabled(True)
            self.set_bottom_buttons_enabled(True)
            restore_window_soon(self)

    def show_completion_dialog(self, dest_path, allow_undo=True):
        # 重命名过的话，这里显示的是真正落地的名字
        name = os.path.basename(dest_path) or self.file_name
        dialog = CompletionDialog(
            name, dest_path, origin_path=self.file_path, allow_undo=allow_undo
        )
        dialog.exec_()


# ---------------- 设置相关窗口 ----------------

# 只美化标签页本身；按钮、复选框等控件保持系统原生样式
TABS_STYLE = """
QTabWidget::pane { border: 1px solid #d0d5dd; background: #ffffff; top: -1px; }
QTabBar::tab { background: #eef1f6; color: #333333; padding: 9px 18px; margin-right: 3px;
               border: 1px solid #d0d5dd; border-bottom: none;
               border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #ffffff; color: #0a58ca; font-weight: bold; }
QTabBar::tab:hover:!selected { background: #e2e8f2; }
"""


class AboutTab(QWidget):
    """关于软件内容，直接作为设置的一个标签页。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.docs_window = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 20)
        layout.setSpacing(12)

        # 图标 + 名字
        head = QHBoxLayout()
        head.setSpacing(14)
        icon_path = resource_path(APP_ICON_NAME)
        if icon_path.exists():
            icon_label = QLabel()
            pixmap = QPixmap(str(icon_path))
            if not pixmap.isNull():
                icon_label.setPixmap(
                    pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            head.addWidget(icon_label, 0, Qt.AlignTop)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        name_label = QLabel(f"{APP_FULL_NAME} {APP_VERSION}")
        name_label.setFont(QFont("微软雅黑", 15, QFont.Bold))
        title_box.addWidget(name_label)
        desc_label = QLabel("自动发现桌面上新增的文件和文件夹，按学科归类到对应的文件夹。")
        desc_label.setWordWrap(True)
        desc_label.setFont(QFont("微软雅黑", 10))
        desc_label.setStyleSheet("color: #4b5563;")
        title_box.addWidget(desc_label)
        head.addLayout(title_box, 1)
        layout.addLayout(head)

        # 常用入口（和别处一样：还有待处理的文件时先拦一下）
        layout.addWidget(self._section("教程与反馈"))
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        video_btn = QPushButton(TUTORIAL_VIDEO_TEXT)
        video_btn.setMinimumHeight(34)
        video_btn.setFont(QFont("微软雅黑", 10, QFont.Bold))
        video_btn.clicked.connect(lambda: self.open_link(TUTORIAL_URL))
        buttons.addWidget(video_btn)

        github_btn = QPushButton("代码仓库（GitHub）")
        github_btn.setMinimumHeight(34)
        github_btn.setFont(QFont("微软雅黑", 10))
        if GITHUB_URL:
            github_btn.clicked.connect(lambda: self.open_link(GITHUB_URL))
        else:
            github_btn.setEnabled(False)
            github_btn.setToolTip("仓库还在准备中")
        buttons.addWidget(github_btn)

        doc_btn = QPushButton("打开使用说明")
        doc_btn.setMinimumHeight(34)
        doc_btn.setFont(QFont("微软雅黑", 10))
        doc_btn.clicked.connect(self.open_docs)
        buttons.addWidget(doc_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        # 版本信息
        layout.addWidget(self._section("版本信息"))
        info = QGridLayout()
        info.setHorizontalSpacing(16)
        info.setVerticalSpacing(6)
        facts = [
            ("版本", f"{APP_VERSION}"),
            ("发布日期", APP_RELEASE_DATE),
        ]
        for row, (key, value) in enumerate(facts):
            key_label = QLabel(key)
            key_label.setFont(QFont("微软雅黑", 9))
            key_label.setStyleSheet("color: #6b7280;")
            key_label.setFixedWidth(76)
            value_label = QLabel(str(value))
            value_label.setFont(QFont("微软雅黑", 9))
            value_label.setWordWrap(True)
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            info.addWidget(key_label, row, 0, Qt.AlignTop)
            info.addWidget(value_label, row, 1)
        info.setColumnStretch(1, 1)
        layout.addLayout(info)

        layout.addStretch(1)
        scroll = TouchScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

    def _section(self, text):
        label = QLabel(text)
        label.setFont(QFont("微软雅黑", 11, QFont.Bold))
        return label

    def guard_pending(self):
        """有待处理文件时拦住“打开”类操作（和设置窗口其它入口一致）。"""
        window = self.window()
        if window is not None and hasattr(window, "guard_pending"):
            try:
                return bool(window.guard_pending())
            except Exception:
                return False
        return False

    def open_link(self, target):
        if self.guard_pending():
            return
        target = (target or "").strip()
        if not target:
            return
        try:
            os.startfile(target)
        except Exception:
            QMessageBox.warning(self, "打不开", f"没能打开：\n{target}")
            restore_window_soon(self)

    def open_docs(self):
        """弹出软件内的“使用说明”窗口（渲染 说明.md，鼠标/触屏都能上下滑）。

        它不打开外部程序、也不碰任何文件，所以不做“还有待处理文件”那一层拦截。
        """
        existing = getattr(self, "docs_window", None)
        if existing is not None:
            try:
                if existing.isVisible():
                    restore_window_soon(existing)
                    return existing
            except RuntimeError:
                self.docs_window = None
        window = DocsWindow(self)
        self.docs_window = window
        window.show()
        restore_window_soon(window)
        return window


class AdminPasswordDialog(QDialog):
    """设置 / 修改管理员密码：从无到有无需验证，修改需验证原密码。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config = load_config()
        self.password_set = password_enabled(self.config)

        self.setWindowTitle("修改管理员密码" if self.password_set else "设置管理员密码")
        self.setFixedSize(400, 260 if self.password_set else 210)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        apply_window_icon(self, PASSWORD_ICON_NAME)

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(8)
        title_label = QLabel("修改管理员密码" if self.password_set else "设置管理员密码")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 13, QFont.Bold))
        layout.addWidget(title_label)
        layout.addSpacing(4)

        self.current_edit = None
        if self.password_set:
            self.current_edit = QLineEdit()
            self.current_edit.setEchoMode(QLineEdit.Password)
            self.current_edit.setPlaceholderText("原密码")
            self.current_edit.setFont(QFont("微软雅黑", 11))
            layout.addWidget(self.current_edit)

        self.new_edit = QLineEdit()
        self.new_edit.setEchoMode(QLineEdit.Password)
        self.new_edit.setPlaceholderText("新密码")
        self.new_edit.setFont(QFont("微软雅黑", 11))
        layout.addWidget(self.new_edit)

        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.Password)
        self.confirm_edit.setPlaceholderText("确认新密码")
        self.confirm_edit.setFont(QFont("微软雅黑", 11))
        layout.addWidget(self.confirm_edit)

        button_layout = QHBoxLayout()
        ok_btn = QPushButton("确定")
        ok_btn.setFont(QFont("微软雅黑", 10))
        ok_btn.setMinimumWidth(80)
        ok_btn.clicked.connect(self.submit)
        cancel_btn = QPushButton("取消")
        cancel_btn.setFont(QFont("微软雅黑", 10))
        cancel_btn.setMinimumWidth(80)
        cancel_btn.clicked.connect(self.reject)
        button_layout.addStretch(1)
        button_layout.addWidget(ok_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)
        layout.addStretch(1)
        self.setLayout(layout)

    def submit(self):
        if self.current_edit is not None and not verify_password(self.current_edit.text()):
            QMessageBox.warning(self, "密码错误", "原密码错误，请重新输入。")
            restore_window_soon(self)
            return
        new_password = self.new_edit.text()
        if not new_password:
            QMessageBox.warning(self, "密码为空", "新密码不能为空。")
            restore_window_soon(self)
            return
        if len(new_password) < 4:
            QMessageBox.warning(self, "密码过短", "为了安全，密码至少需要 4 位。")
            restore_window_soon(self)
            return
        if new_password != self.confirm_edit.text():
            QMessageBox.warning(self, "密码不一致", "两次输入的新密码不一致。")
            restore_window_soon(self)
            return

        config = load_config()
        config["password"]["hash"] = hash_password(new_password)
        config["password"]["enabled"] = True
        for key, _ in PASSWORD_SCOPES:
            config["password"]["scopes"].setdefault(key, True)
        error = commit_config(config)
        if error:
            QMessageBox.critical(self, "保存失败", f"密码保存失败：{error}")
            restore_window_soon(self)
            return
        QMessageBox.information(self, "修改成功", "管理员密码已保存。")
        self.accept()


class ChangePasswordDialog(AdminPasswordDialog):
    """兼容旧调用名。"""


class QuickSetDialog(QDialog):
    def __init__(self, current_path, parent=None, subject_names=None, anchor_subject="语文"):
        super().__init__(parent)
        self.result_paths = None
        self.subject_names = [name for name in (subject_names or SUBJECTS) if name]
        self.anchor_subject = anchor_subject if anchor_subject in self.subject_names else (
            self.subject_names[0] if self.subject_names else anchor_subject
        )
        self.setWindowTitle("快速修改")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(720, screen.width() - 20), min(340, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        apply_window_icon(self)

        layout = QVBoxLayout()
        info_label = QLabel(
            f"请输入或浏览选择名为“{self.anchor_subject}”的文件夹，我们会自动设置其他学科的文件夹，"
            f"各科文件夹位置将与“{self.anchor_subject}”位于同一目录下。"
        )
        info_label.setWordWrap(True)
        info_label.setFont(QFont("微软雅黑", 11))
        layout.addWidget(info_label)

        row = QHBoxLayout()
        name_label = QLabel(f"{self.anchor_subject}：")
        name_label.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.path_edit = QLineEdit(normalize_path(current_path or ""))
        self.path_edit.setFont(QFont("微软雅黑", 11))
        browse_btn = QPushButton("浏览…")
        browse_btn.setFont(QFont("微软雅黑", 10))
        browse_btn.clicked.connect(self.browse)
        row.addWidget(name_label)
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse_btn)
        layout.addLayout(row)

        layout.addStretch(1)

        button_layout = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.setFont(QFont("微软雅黑", 11))
        save_btn.clicked.connect(self.save)
        cancel_btn = QPushButton("取消")
        cancel_btn.setFont(QFont("微软雅黑", 11))
        cancel_btn.clicked.connect(self.reject)
        button_layout.addStretch(1)
        button_layout.addWidget(save_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def browse(self):
        start = self.path_edit.text().strip() or str(APP_DIR)
        selected = QFileDialog.getExistingDirectory(self, f"选择名为“{self.anchor_subject}”的文件夹", start)
        if selected:
            self.path_edit.setText(normalize_path(selected))
        restore_window_soon(self)

    def save(self):
        path = normalize_path(self.path_edit.text().strip().rstrip("\\/"))
        if not path or not os.path.isabs(path) or os.path.basename(path) != self.anchor_subject:
            QMessageBox.warning(
                self,
                "路径无效",
                f"请选择或输入名为“{self.anchor_subject}”的文件夹，例如 D:\\{self.anchor_subject}。\n"
                f"路径最后一级必须是“{self.anchor_subject}”，否则无法自动生成其他学科文件夹。",
            )
            restore_window_soon(self)
            return

        parent = os.path.dirname(path)
        paths = {name: os.path.join(parent, name) for name in self.subject_names}

        summary = "\n".join(f"{name}：{paths[name]}" for name in self.subject_names)
        box = QMessageBox(self)
        box.setWindowTitle("确认保存？")
        box.setIcon(QMessageBox.Question)
        box.setText(f"各科文件夹路径将设置为：\n{summary}\n\n是否确认保存？")
        ok_button = box.addButton("确定", QMessageBox.AcceptRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(ok_button)
        box.exec_()
        if box.clickedButton() is not ok_button:
            self.reject()
            return

        self.result_paths = paths
        self.accept()


class QuickIconSetDialog(QDialog):
    """图标快速设置：选一个图标目录，按科目名自动匹配并套用到所有科目。

    prefer="ico" 对应“各科文件夹图标”（资源管理器中显示的图标），
    prefer="png" 对应“软件内学科文件夹图标”（软件界面里显示的图标）。
    """

    def __init__(self, icon_dir, parent=None, subject_names=None, prefer="ico"):
        super().__init__(parent)
        # 注意不能叫 self.result，那会盖住 QDialog.result()
        self.result_data = None
        self.prefer = prefer
        self.subject_names = [name for name in (subject_names or SUBJECTS) if name]
        suffix = ".ico" if prefer == "ico" else ".png"
        self.setWindowTitle("图标快速设置")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(720, screen.width() - 20), min(300, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        apply_window_icon(self)

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(8)

        info_label = QLabel(
            f"选择图标目录后，程序会按科目名（例如 语文{suffix}）自动匹配里面的图标，"
            "套用到所有科目。"
        )
        info_label.setWordWrap(True)
        info_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(info_label)

        row = QHBoxLayout()
        dir_label = QLabel("图标目录：")
        dir_label.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.path_edit = QLineEdit(normalize_path(icon_dir or ""))
        self.path_edit.setFont(QFont("微软雅黑", 11))
        browse_dir_btn = QPushButton("浏览目录")
        browse_dir_btn.setFont(QFont("微软雅黑", 10))
        browse_dir_btn.clicked.connect(self.browse_dir)
        row.addWidget(dir_label)
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse_dir_btn)
        layout.addLayout(row)

        layout.addStretch(1)

        button_layout = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.setFont(QFont("微软雅黑", 11))
        save_btn.clicked.connect(self.save)
        cancel_btn = QPushButton("取消")
        cancel_btn.setFont(QFont("微软雅黑", 11))
        cancel_btn.clicked.connect(self.reject)
        button_layout.addStretch(1)
        button_layout.addWidget(save_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def browse_dir(self):
        start = self.path_edit.text().strip() or str(APP_DIR)
        selected = QFileDialog.getExistingDirectory(self, "选择图标目录", start)
        if selected:
            self.path_edit.setText(normalize_path(selected))
        restore_window_soon(self)

    def save(self):
        icon_dir = normalize_path(self.path_edit.text().strip())
        if not icon_dir:
            QMessageBox.warning(self, "还没选目录", "请先选择图标目录。")
            restore_window_soon(self)
            return
        if not os.path.isdir(icon_dir):
            confirmed = confirm_box(
                self,
                "目录不存在",
                f"找不到这个目录：\n{icon_dir}\n\n仍要使用这个路径吗？",
            )
            restore_window_soon(self)
            if not confirmed:
                return

        suffix = ".ico" if self.prefer == "ico" else ".png"
        box = QMessageBox(self)
        box.setWindowTitle("确认保存？")
        box.setIcon(QMessageBox.Question)
        box.setText(
            f"图标目录：{icon_dir}\n程序会按科目名（例如 语文{suffix}）自动匹配。"
            "\n\n是否确认保存？"
        )
        ok_button = box.addButton("确定", QMessageBox.AcceptRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(ok_button)
        box.exec_()
        if box.clickedButton() is not ok_button:
            restore_window_soon(self)
            return

        self.result_data = {
            "icon_dir": icon_dir,
            "subject_names": list(self.subject_names),
        }
        self.accept()


class IgnoreSettingsDialog(QDialog):
    """在程序内部编辑 ignore.txt：按桌面目录分页设置忽略规则。"""

    def __init__(self, parent=None, on_saved=None):
        super().__init__(parent)
        self.on_saved = on_saved
        self.setWindowTitle("设置忽略文件")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(820, screen.width() - 20), min(680, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        apply_window_icon(self)

        layout = QVBoxLayout()

        info_label = QLabel(
            "一行一个文件（夹），逐一排除（软件不会要求移动它们到学科文件夹）。\n"
            "注意：需要忽略的文件夹名称末尾需要加上“\\”，否则会被识别为文件。\n"
            "如某个桌面上需要保留“视频”文件夹，就在对应那一页里写“视频\\”。\n"
            "注意：默认情况下，所有快捷方式和系统文件、系统文件夹、系统图标均会被忽略。\n"
            "每一页对应一个桌面目录，本页的规则只对这个目录生效；\n"
            "“通用”页里的规则对所有桌面目录都生效。"
        )
        info_label.setWordWrap(True)
        info_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(info_label)

        self.data = read_ignore_data()
        self.scopes = self._build_scopes(self.data)
        self.editors = {}

        self.tabs = QTabWidget()
        for scope, title, description in self.scopes:
            page = QWidget()
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(10, 10, 10, 10)
            page_layout.setSpacing(6)

            scope_label = QLabel(description)
            scope_label.setWordWrap(True)
            scope_label.setFont(QFont("微软雅黑", 9))
            scope_label.setStyleSheet("color: #6b7280;")
            page_layout.addWidget(scope_label)

            editor = TouchPlainTextEdit()
            editor.setFont(QFont("Consolas", 11))
            editor.setLineWrapMode(QPlainTextEdit.NoWrap)
            editor.setPlaceholderText("一行一个文件（夹）")
            editor.setPlainText("\n".join(ignore_entries_for(self.data, scope)))
            page_layout.addWidget(editor, 1)

            self.editors[scope] = editor
            self.tabs.addTab(page, title)
        layout.addWidget(self.tabs, 1)

        button_layout = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.setFont(QFont("微软雅黑", 11))
        save_btn.clicked.connect(self.save)
        cancel_btn = QPushButton("取消")
        cancel_btn.setFont(QFont("微软雅黑", 11))
        cancel_btn.clicked.connect(self.reject)
        button_layout.addStretch(1)
        button_layout.addWidget(save_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)

        self.setLayout(layout)

    def _build_scopes(self, data):
        """整理出分页结构：先是“通用”，再是按当前桌面目录顺序的每一页。"""
        scopes = [(IGNORE_SCOPE_ALL, IGNORE_ALL_TITLE, "这里的规则对所有桌面目录都生效。")]
        known = set()
        for index, path in enumerate(desktop_paths_of(load_config())):
            scope = normalize_ignore_scope(path)
            if scope in known:
                continue
            known.add(scope)
            name = os.path.basename(path.rstrip("\\/")) or path
            scopes.append((scope, f"{index + 1}. {name}", f"这里的规则只对这个桌面目录生效：\n{path}"))
        # 规则里还留着已经不扫描的目录：也给它一页，避免保存时被悄悄丢掉
        for scope in sorted(data):
            if scope == IGNORE_SCOPE_ALL or scope in known:
                continue
            name = os.path.basename(scope.rstrip("\\/")) or scope
            scopes.append((
                scope,
                f"其他 · {name}",
                f"这个目录已经不在扫描列表里了，规则先留着：\n{scope}\n"
                "（把该目录重新添加到“基本 → 桌面目录”后，这些规则会继续生效）",
            ))
        return scopes

    def save(self):
        data = {}
        for scope, _title, _description in self.scopes:
            editor = self.editors.get(scope)
            if editor is not None:
                data[scope] = editor.toPlainText().splitlines()
        try:
            save_ignore_data(data)
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", f"无法写入忽略文件：{exc}")
            restore_window_soon(self)
            return
        if callable(self.on_saved):
            try:
                self.on_saved()
            except Exception:
                pass
        self.accept()


class SettingsWindow(QDialog):
    """分标签页设置窗口：基本 / 文件夹位置 / 图标设置 / 科目 / 其他设置 / 关于软件。

    所有设置项改动后立即写入 config.json，不需要点击保存按钮。
    """

    def __init__(self, parent=None, monitor=None):
        super().__init__(parent)
        self.monitor = monitor
        self.setWindowTitle(f"{APP_NAME} 设置 {APP_VERSION}")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(
            min(1000, screen.width() - 20),
            min(880, max(560, screen.height() - 40)),
        )
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        apply_window_icon(self)

        self.config = load_config()
        self.path_rows = []
        self.subject_rows = []
        self.icon_rows = {}
        self.desktop_rows = []
        self.schedule_rows = []
        self.mode_buttons = {}
        self.clock_buttons = {}
        self._updating = False
        self._refresh_pending = False
        self._keepone_warned = False
        self.log_window = None
        self._clock = clock_service()
        self._icon_timer = QTimer(self)
        self._icon_timer.setSingleShot(True)
        self._icon_timer.setInterval(250)
        self._icon_timer.timeout.connect(self.apply_folder_icons)
        # “时钟设置”里的当前时间每秒刷新一次
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start()
        try:
            self._clock.changed.connect(self._tick_clock)
        except Exception:
            pass

        # 只给标签页加样式，其他控件保持系统原生外观
        self.setStyleSheet(TABS_STYLE)
        self.initUI()
        self.refresh_desktop_tab()
        self.refresh_scan_mode_state()
        self.refresh_subject_views()
        self.refresh_password_scope_state()

    # ---------- 基础工具 ----------

    def persist(self, silent=False):
        """立即保存配置；失败时弹窗提示并返回 False。"""
        error = commit_config(self.config)
        if error:
            if not silent:
                QMessageBox.critical(self, "保存失败", f"设置保存失败：{error}")
                restore_window_soon(self)
            return False
        return True

    def notify_subjects_changed(self, defer=False):
        """科目变化后：同步监控目标路径、主界面网格，并刷新其它标签页。

        defer=True 用于从按钮/勾选框的信号处理里调用，界面重建延后一拍执行。
        """
        if self.monitor is not None:
            try:
                self.monitor.refresh_subject_paths()
                selector = getattr(self.monitor, "current_selector", None)
                if selector is not None and selector.isVisible():
                    selector.refresh_subjects()
            except Exception:
                pass
        self.refresh_subject_views(defer=defer)
        self.schedule_folder_icons()

    def subjects(self):
        return self.config.get("subjects", [])

    def icon_dirs(self):
        return self.config.get("icon_settings", {})

    def has_pending_files(self):
        """是否存在待处理的桌面文件（此时不允许打开文件夹 / 文件 / 视频）。"""
        if self.monitor is not None:
            try:
                if getattr(self.monitor, "busy", False) or getattr(self.monitor, "pending_paths", None):
                    return True
                selector = getattr(self.monitor, "current_selector", None)
                if selector is not None and selector.isVisible():
                    return True
            except Exception:
                return False
        return False

    def guard_pending(self):
        """有待处理文件时阻止打开操作；返回 True 表示被拦截。"""
        if not self.has_pending_files():
            return False
        QMessageBox.warning(
            self,
            "请先处理待整理文件",
            "检测到还有待移动的文件（夹）。\n\n"
            "请先回到“文件移动提示”窗口，把待处理文件移动（或删除、保留）处理完，\n"
            "再从托盘图标打开设置，才能执行打开文件夹 / 打开视频等操作。",
        )
        restore_window_soon(self)
        return True

    def open_with_shell(self, target):
        """用系统默认方式打开路径或链接；路径不存在时给出提示。"""
        target = (target or "").strip()
        if not target:
            QMessageBox.information(self, "未设置", "请先设置路径或链接。")
            restore_window_soon(self)
            return
        is_url = bool(re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", target))
        if not is_url and not os.path.exists(target):
            QMessageBox.warning(self, "路径不存在", f"找不到路径：\n{target}")
            restore_window_soon(self)
            return
        try:
            os.startfile(target)
        except Exception:
            QMessageBox.warning(self, "打开失败", f"无法打开：\n{target}")
            restore_window_soon(self)

    def open_folder_of(self, path):
        """打开文件夹；如果给的是文件则打开它所在的目录。"""
        path = (path or "").strip()
        if not path:
            QMessageBox.information(self, "未设置", "请先设置路径。")
            restore_window_soon(self)
            return
        target = path if os.path.isdir(path) else os.path.dirname(path)
        if not target or not os.path.isdir(target):
            QMessageBox.warning(self, "路径不存在", f"找不到文件夹：\n{path}")
            restore_window_soon(self)
            return
        try:
            os.startfile(target)
        except Exception:
            QMessageBox.warning(self, "打开失败", f"无法打开文件夹：\n{target}")
            restore_window_soon(self)

    def gate(self, scope, reason=""):
        """按密码作用范围要求验证管理员密码；返回 True 表示允许继续。"""
        if not password_scope_enabled(self.config, scope):
            return True
        return ask_admin_password(self, scope=scope, reason=reason)

    # ---------- 界面 ----------

    def initUI(self):
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.build_general_tab(), "基本")
        self.tabs.addTab(self.build_folders_tab(), "文件夹位置")
        self.tabs.addTab(self.build_icons_tab(), "图标")
        self.tabs.addTab(self.build_subjects_tab(), "科目")
        self.tabs.addTab(self.build_other_tab(), "其他")
        self.tabs.addTab(AboutTab(self), "关于软件")
        main_layout.addWidget(self.tabs, 1)

        bottom_layout = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setFont(QFont("微软雅黑", 9))
        self.status_label.setStyleSheet("color: #6b7280;")
        bottom_layout.addWidget(self.status_label)
        bottom_layout.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.setFont(QFont("微软雅黑", 11))
        close_btn.setMinimumWidth(96)
        close_btn.clicked.connect(self.close)
        bottom_layout.addWidget(close_btn)
        main_layout.addLayout(bottom_layout)

        self.setLayout(main_layout)

    def _content_layout(self):
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        return content, layout

    def _wrap_scroll(self, content):
        scroll = TouchScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(content)
        return scroll

    def _title(self, text):
        label = QLabel(text)
        label.setFont(QFont("微软雅黑", 12, QFont.Bold))
        return label

    def _hint(self, text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setFont(QFont("微软雅黑", 9))
        label.setStyleSheet("color: #6b7280;")
        return label

    def _hline(self):
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        return line

    # ---------- 基本 ----------

    def build_general_tab(self):
        content, layout = self._content_layout()
        layout.addWidget(self._title("启动"))

        self.autostart_checkbox = QCheckBox("开机自启动")
        self.autostart_checkbox.setFont(QFont("微软雅黑", 11))
        self.autostart_checkbox.setChecked(is_autostart_enabled())
        self.autostart_checkbox.toggled.connect(self.on_autostart_toggled)
        layout.addWidget(self.autostart_checkbox)

        self.autostart_check_checkbox = QCheckBox("启动时检测是否已设置自启动")
        self.autostart_check_checkbox.setFont(QFont("微软雅黑", 11))
        self.autostart_check_checkbox.setChecked(bool(self.config.get("check_autostart_on_start", True)))
        self.autostart_check_checkbox.toggled.connect(self.on_check_autostart_toggled)
        layout.addWidget(self.autostart_check_checkbox)

        layout.addWidget(self._hline())
        layout.addWidget(self._title("桌面目录"))
        layout.addWidget(self._hint(
            "软件会扫描下面这些目录，把新出现的文件（夹）按科目整理。\n"
            "可以添加多个目录，例如同时整理多个文件夹、多个用户的桌面；扫描顺序从上到下。\n"
            "桌面路径保存在 config.json 里，第一次运行时软件会自动识别当前用户的桌面。"
        ))

        self.desktop_box = QWidget()
        self.desktop_layout = QVBoxLayout(self.desktop_box)
        self.desktop_layout.setContentsMargins(0, 2, 0, 2)
        self.desktop_layout.setSpacing(8)
        layout.addWidget(self.desktop_box)

        self.desktop_status_label = self._hint("")
        layout.addWidget(self.desktop_status_label)

        self.add_desktop_btn = QPushButton("添加路径")
        self.add_desktop_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.add_desktop_btn.setMinimumHeight(40)
        self.add_desktop_btn.setToolTip("选择一个要扫描的桌面目录，可以添加多个")
        self.add_desktop_btn.clicked.connect(self.add_desktop_path)
        layout.addWidget(self.add_desktop_btn)

        self.build_scan_mode_area(layout)

        layout.addStretch(1)
        return self._wrap_scroll(content)

    def on_autostart_toggled(self, checked):
        if self._updating:
            return
        self.config["autostart_enabled"] = bool(checked)
        try:
            set_autostart(bool(checked))
        except Exception as exc:
            QMessageBox.warning(self, "设置失败", f"开机自启动设置失败：{exc}")
            self._updating = True
            self.autostart_checkbox.setChecked(is_autostart_enabled())
            self._updating = False
        self.persist(silent=True)

    def on_check_autostart_toggled(self, checked):
        if self._updating:
            return
        self.config["check_autostart_on_start"] = bool(checked)
        self.persist(silent=True)

    # ---------- 基本 · 桌面目录 ----------

    def desktop_paths(self):
        """当前设置里的桌面目录（遵循 config 里的顺序）。"""
        return desktop_paths_of(self.config)

    def refresh_desktop_tab(self):
        """重建“桌面目录”列表：一行是 序号 + 路径输入框 + 更改 + 删除。"""
        if not hasattr(self, "desktop_layout"):
            return
        focused = self._focused_desktop_row()
        while self.desktop_layout.count():
            item = self.desktop_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.desktop_rows = []

        for index, path in enumerate(self.desktop_paths()):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            index_label = QLabel(f"{index + 1}.")
            index_label.setFixedWidth(30)
            index_label.setFont(QFont("微软雅黑", 10, QFont.Bold))

            edit = QLineEdit(path)
            edit.setFont(QFont("微软雅黑", 10))
            edit.setProperty("desktop_row", index)
            edit.setProperty("kind", "desktop")
            edit.editingFinished.connect(
                lambda i=index, e=edit: self.on_desktop_path_edited(i, e)
            )

            change_btn = QPushButton("更改")
            change_btn.setFixedWidth(80)
            change_btn.setToolTip("选择一个文件夹作为要扫描的桌面目录")
            change_btn.clicked.connect(
                lambda _, i=index, e=edit: self.browse_desktop_path(i, e)
            )

            delete_btn = QPushButton("删除")
            delete_btn.setFixedWidth(80)
            delete_btn.setToolTip("把这个目录从扫描列表里去掉（不会删除磁盘上的文件）")
            delete_btn.clicked.connect(lambda _, i=index: self.delete_desktop_path(i))

            row.addWidget(index_label)
            row.addWidget(edit, 1)
            row.addWidget(change_btn)
            row.addWidget(delete_btn)

            self.desktop_layout.addWidget(row_widget)
            self.desktop_rows.append({"index": index, "edit": edit})
            self._mark_desktop_row(edit, path)

        self._update_desktop_status()
        self._restore_desktop_row_focus(focused)
        self._reset_input_scroll()

    def _mark_desktop_row(self, edit, path):
        exists = os.path.isdir(path)
        edit.setToolTip("该目录会被扫描" if exists else "找不到这个目录，扫描时会自动跳过")
        edit.setStyleSheet("" if exists else "color: #b91c1c;")

    def _update_desktop_status(self):
        if not hasattr(self, "desktop_status_label"):
            return
        paths = self.desktop_paths()
        if not paths:
            text = "还没有桌面目录，请点下面的“添加路径”添加一个。"
        else:
            missing = [path for path in paths if not os.path.isdir(path)]
            if missing:
                text = (
                    f"共 {len(paths)} 个目录，其中 {len(missing)} 个暂时找不到"
                    "（扫描时会自动跳过，修改正确后立刻生效）。"
                )
            else:
                text = f"共 {len(paths)} 个目录，按从上到下的顺序扫描。"
        self.desktop_status_label.setText(text)

    def _focused_desktop_row(self):
        """记录当前有焦点的是第几行桌面目录输入框。"""
        try:
            widget = QApplication.focusWidget()
            if widget is None:
                return None
            value = widget.property("desktop_row")
            if value is not None and widget.property("kind") == "desktop":
                return int(value)
        except Exception:
            pass
        return None

    def _restore_desktop_row_focus(self, index):
        if index is None:
            return
        for row in self.desktop_rows:
            if row["index"] == index:
                row["edit"].setFocus(Qt.OtherFocusReason)
                return

    def notify_desktop_paths_changed(self):
        """桌面目录改动后，通知监控立即刷新扫描目录。"""
        if self.monitor is not None:
            try:
                self.monitor.refresh_desktop_paths()
            except Exception:
                pass

    def on_desktop_path_edited(self, index, edit):
        """手动改完路径后校验并保存；空值、重复、非法输入都会还原。"""
        if self._updating:
            return
        paths = self.desktop_paths()
        if index >= len(paths):
            return
        old_path = paths[index]
        value = normalize_path(edit.text())

        if not value:
            self._updating = True
            edit.setText(old_path)
            self._updating = False
            self._mark_desktop_row(edit, old_path)
            return
        if os.path.normcase(value) == os.path.normcase(old_path):
            return

        others = [os.path.normcase(p) for i, p in enumerate(paths) if i != index]
        if os.path.normcase(value) in others:
            QMessageBox.information(self, "路径重复", "这个目录已经在列表里了。")
            self._updating = True
            edit.setText(old_path)
            self._updating = False
            self._mark_desktop_row(edit, old_path)
            restore_window_soon(self)
            return

        if not os.path.isdir(value):
            confirmed = confirm_box(
                self,
                "目录不存在",
                f"找不到文件夹：\n{value}\n\n仍要使用这个路径吗？\n"
                "（多用户桌面、移动硬盘里的桌面，暂时接不上也没关系，接上后就会自动开始扫描）",
            )
            restore_window_soon(self)
            if not confirmed:
                self._updating = True
                edit.setText(old_path)
                self._updating = False
                self._mark_desktop_row(edit, old_path)
                return

        paths[index] = value
        set_desktop_paths(self.config, paths)
        if not self.persist():
            return
        self.refresh_desktop_tab()
        self.notify_desktop_paths_changed()
        self.status_label.setText("桌面目录已更新")
        QTimer.singleShot(4000, self._reset_status_text)

    def browse_desktop_path(self, index, edit):
        paths = self.desktop_paths()
        current = paths[index] if index < len(paths) else edit.text()
        start = current if os.path.isdir(current) else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "选择桌面目录", start)
        restore_window_soon(self)
        if not chosen:
            return
        edit.setText(normalize_path(chosen))
        self.on_desktop_path_edited(index, edit)

    def add_desktop_path(self):
        paths = self.desktop_paths()
        start = ""
        for path in reversed(paths):
            if os.path.isdir(path):
                start = path
                break
        chosen = QFileDialog.getExistingDirectory(self, "添加桌面目录", start or str(Path.home()))
        restore_window_soon(self)
        if not chosen:
            return
        value = normalize_path(chosen)
        if os.path.normcase(value) in [os.path.normcase(p) for p in paths]:
            QMessageBox.information(self, "路径重复", "这个目录已经在列表里了。")
            restore_window_soon(self)
            return
        paths.append(value)
        set_desktop_paths(self.config, paths)
        if not self.persist():
            return
        self.refresh_desktop_tab()
        self.notify_desktop_paths_changed()
        self.status_label.setText(f"已添加桌面目录：{value}")
        QTimer.singleShot(4000, self._reset_status_text)

    def delete_desktop_path(self, index):
        paths = self.desktop_paths()
        if index >= len(paths):
            return
        if len(paths) <= 1:
            QMessageBox.information(
                self,
                "无法删除",
                "至少要保留一个桌面目录。\n如果要换位置，请点这一行的“更改”选择别的目录。",
            )
            restore_window_soon(self)
            return
        if not confirm_box(
            self,
            "确认删除",
            f"不再扫描这个目录吗？\n{paths[index]}\n\n（只从扫描列表里去掉，不会删除磁盘上的文件）",
        ):
            restore_window_soon(self)
            return
        removed = paths.pop(index)
        set_desktop_paths(self.config, paths)
        if not self.persist():
            return
        self.refresh_desktop_tab()
        self.notify_desktop_paths_changed()
        self.status_label.setText(f"已删除桌面目录：{removed}")
        QTimer.singleShot(4000, self._reset_status_text)

    # ---------- 基本 · 识别模式 ----------

    def build_scan_mode_area(self, layout):
        """识别模式：单选 + 实时/定时/手动三种模式各自的设置。"""
        layout.addWidget(self._hline())
        layout.addWidget(self._title("识别模式"))
        layout.addWidget(self._hint(
            "实时模式：桌面上多出文件（夹）就立刻识别并弹窗；\n"
            "定时模式 / 手动模式：平时不做时刻检测，只在设定的时间点或启动时整理一次。"
        ))

        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        mode_row = QHBoxLayout()
        mode_row.setSpacing(18)
        for key, text in SCAN_MODES:
            button = QRadioButton(text)
            button.setFont(QFont("微软雅黑", 11))
            button.toggled.connect(
                lambda checked, k=key: self.on_scan_mode_toggled(k, checked)
            )
            self.mode_group.addButton(button)
            self.mode_buttons[key] = button
            mode_row.addWidget(button)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        self.mode_hint = self._hint("")
        layout.addWidget(self.mode_hint)

        layout.addWidget(self._build_realtime_box())
        layout.addWidget(self._build_schedule_box())
        layout.addWidget(self._build_manual_box())

    def _build_realtime_box(self):
        """实时模式：检测间隔 + 微调箭头。"""
        self.realtime_box = QWidget()
        box_layout = QVBoxLayout(self.realtime_box)
        box_layout.setContentsMargins(24, 2, 0, 2)
        box_layout.setSpacing(4)

        interval_row = QHBoxLayout()
        interval_row.setSpacing(6)
        interval_label = QLabel("检测间隔：")
        interval_label.setFont(QFont("微软雅黑", 10))

        self.interval_edit = QLineEdit(format_interval_ms(scan_interval_ms_of(self.config)))
        self.interval_edit.setFixedWidth(90)
        self.interval_edit.setFont(QFont("微软雅黑", 10))
        self.interval_edit.setToolTip(
            "每隔多少毫秒检查一次桌面；只能输入整数，最小 10"
        )
        self.interval_edit.textChanged.connect(self.on_interval_text_changed)
        self.interval_edit.editingFinished.connect(self.on_interval_finished)

        spin_widget = QWidget()
        spin_widget.setFixedWidth(24)
        spin_layout = QVBoxLayout(spin_widget)
        spin_layout.setContentsMargins(0, 0, 0, 0)
        spin_layout.setSpacing(0)
        self.interval_up_btn = QPushButton("▲")
        self.interval_down_btn = QPushButton("▼")
        for button, tip in (
            (self.interval_up_btn, "加大检测间隔"),
            (self.interval_down_btn, "减小检测间隔"),
        ):
            button.setFixedSize(24, 15)
            button.setFont(QFont("微软雅黑", 7))
            button.setFocusPolicy(Qt.NoFocus)
            button.setToolTip(tip)
        self.interval_up_btn.clicked.connect(lambda: self.nudge_interval(INTERVAL_STEP_MS))
        self.interval_down_btn.clicked.connect(lambda: self.nudge_interval(-INTERVAL_STEP_MS))
        spin_layout.addWidget(self.interval_up_btn)
        spin_layout.addWidget(self.interval_down_btn)

        self.interval_unit_label = QLabel("ms")
        self.interval_unit_label.setFont(QFont("微软雅黑", 10))

        interval_row.addWidget(interval_label)
        interval_row.addWidget(self.interval_edit)
        interval_row.addWidget(spin_widget)
        interval_row.addWidget(self.interval_unit_label)
        interval_row.addStretch(1)
        box_layout.addLayout(interval_row)

        self.interval_hint = QLabel("")
        self.interval_hint.setFont(QFont("微软雅黑", 9))
        self.interval_hint.setStyleSheet("color: #c62828;")
        self.interval_hint.setWordWrap(True)
        self.interval_hint.setVisible(False)
        box_layout.addWidget(self.interval_hint)
        return self.realtime_box

    def _build_schedule_box(self):
        """定时模式：时间点 + 启动整理 + 时钟设置。"""
        self.schedule_box = QWidget()
        box_layout = QVBoxLayout(self.schedule_box)
        box_layout.setContentsMargins(24, 2, 0, 2)
        box_layout.setSpacing(6)

        box_layout.addWidget(self._hint(
            "时间点（可以设置一个或多个）：到点后按“桌面目录”的顺序逐个整理，\n"
            "一个目录整理干净（扫描不到需要整理的文件）了，再整理下一个。"
        ))

        self.schedule_list_box = QWidget()
        self.schedule_list_layout = QVBoxLayout(self.schedule_list_box)
        self.schedule_list_layout.setContentsMargins(0, 0, 0, 0)
        self.schedule_list_layout.setSpacing(6)
        box_layout.addWidget(self.schedule_list_box)

        self.schedule_status_label = self._hint("")
        box_layout.addWidget(self.schedule_status_label)

        self.add_time_btn = QPushButton("添加时间点")
        self.add_time_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.add_time_btn.setMinimumHeight(38)
        self.add_time_btn.setToolTip("再加一个整理时间")
        self.add_time_btn.clicked.connect(self.add_schedule_time)
        box_layout.addWidget(self.add_time_btn)

        self.organize_on_start_checkbox = QCheckBox("启动软件时整理桌面")
        self.organize_on_start_checkbox.setFont(QFont("微软雅黑", 11))
        self.organize_on_start_checkbox.setToolTip("启动软件后自动跑一次整理（默认不勾选）")
        self.organize_on_start_checkbox.toggled.connect(self.on_organize_on_start_toggled)
        box_layout.addWidget(self.organize_on_start_checkbox)

        clock_title = QLabel("时钟设置")
        clock_title.setFont(QFont("微软雅黑", 10, QFont.Bold))
        box_layout.addWidget(clock_title)

        self.clock_group = QButtonGroup(self)
        self.clock_buttons = {}
        clock_row = QHBoxLayout()
        clock_row.setSpacing(18)
        for key, text in CLOCK_SOURCES:
            button = QRadioButton(text)
            button.setFont(QFont("微软雅黑", 10))
            button.toggled.connect(
                lambda checked, k=key: self.on_clock_source_toggled(k, checked)
            )
            self.clock_group.addButton(button)
            self.clock_buttons[key] = button
            clock_row.addWidget(button)
        clock_row.addStretch(1)
        box_layout.addLayout(clock_row)

        self.clock_now_label = QLabel("")
        self.clock_now_label.setFont(QFont("微软雅黑", 10))
        self.clock_now_label.setContentsMargins(18, 0, 0, 0)
        box_layout.addWidget(self.clock_now_label)

        self.network_clock_box = QWidget()
        net_layout = QVBoxLayout(self.network_clock_box)
        net_layout.setContentsMargins(18, 0, 0, 0)
        net_layout.setSpacing(4)
        server_row = QHBoxLayout()
        server_row.setSpacing(6)
        server_label = QLabel("NTP 服务器：")
        server_label.setFont(QFont("微软雅黑", 10))
        self.ntp_edit = QLineEdit(ntp_server_of(self.config))
        self.ntp_edit.setFont(QFont("微软雅黑", 10))
        self.ntp_edit.setToolTip(
            f"默认 {DEFAULT_NTP_SERVER}；取不到网络时间时会自动回退使用系统时间"
        )
        self.ntp_edit.editingFinished.connect(self.on_ntp_server_edited)
        self.sync_btn = QPushButton("立即同步")
        self.sync_btn.setFixedWidth(96)
        self.sync_btn.setToolTip("立刻向 NTP 服务器对一次时间")
        self.sync_btn.clicked.connect(self.sync_network_time)
        server_row.addWidget(server_label)
        server_row.addWidget(self.ntp_edit, 1)
        server_row.addWidget(self.sync_btn)
        net_layout.addLayout(server_row)

        interval_row = QHBoxLayout()
        interval_row.setSpacing(6)
        interval_label = QLabel("同步间隔：")
        interval_label.setFont(QFont("微软雅黑", 10))
        self.ntp_interval_spin = QSpinBox()
        self.ntp_interval_spin.setFont(QFont("微软雅黑", 10))
        self.ntp_interval_spin.setRange(MIN_NTP_INTERVAL_MINUTES, MAX_NTP_INTERVAL_MINUTES)
        self.ntp_interval_spin.setSingleStep(1)
        self.ntp_interval_spin.setSuffix(" 分钟")
        self.ntp_interval_spin.setKeyboardTracking(False)
        self.ntp_interval_spin.setFixedWidth(112)
        self.ntp_interval_spin.setValue(ntp_interval_minutes_of(self.config))
        self.ntp_interval_spin.setToolTip("每隔这么多分钟自动向 NTP 服务器同步一次（1 ~ 1440）")
        self.ntp_interval_spin.valueChanged.connect(self.on_ntp_interval_changed)
        interval_row.addWidget(interval_label)
        interval_row.addWidget(self.ntp_interval_spin)
        interval_row.addWidget(self._hint("到点自动重新同步"))
        interval_row.addStretch(1)
        net_layout.addLayout(interval_row)

        self.network_time_label = QLabel("")
        self.network_time_label.setFont(QFont("微软雅黑", 9))
        self.network_time_label.setStyleSheet("color: #6b7280;")
        self.network_time_label.setWordWrap(True)
        net_layout.addWidget(self.network_time_label)
        box_layout.addWidget(self.network_clock_box)
        return self.schedule_box

    def _build_manual_box(self):
        """手动模式：只有“启动软件时整理桌面”。"""
        self.manual_box = QWidget()
        box_layout = QVBoxLayout(self.manual_box)
        box_layout.setContentsMargins(24, 2, 0, 2)
        box_layout.setSpacing(6)
        box_layout.addWidget(self._hint(
            "手动模式不会自动检测桌面；勾选下面这项后，每次启动软件时会整理一次。"
        ))
        self.manual_organize_checkbox = QCheckBox("启动软件时整理桌面")
        self.manual_organize_checkbox.setFont(QFont("微软雅黑", 11))
        self.manual_organize_checkbox.setToolTip("启动软件后自动跑一次整理（默认不勾选）")
        self.manual_organize_checkbox.toggled.connect(self.on_organize_on_start_toggled)
        box_layout.addWidget(self.manual_organize_checkbox)
        return self.manual_box

    def refresh_scan_mode_state(self):
        """按配置回填识别模式区域，并只显示当前模式的那一块设置。"""
        if not hasattr(self, "mode_buttons"):
            return
        mode = scan_mode_of(self.config)
        self._updating = True
        try:
            button = self.mode_buttons.get(mode)
            if button is not None:
                button.setChecked(True)
            self.mode_hint.setText(SCAN_MODE_HINTS.get(mode, ""))
            self.realtime_box.setVisible(mode == "realtime")
            self.schedule_box.setVisible(mode == "schedule")
            self.manual_box.setVisible(mode == "manual")
            self.interval_edit.setText(format_interval_ms(scan_interval_ms_of(self.config)))
            self._set_interval_error(False)
            self.organize_on_start_checkbox.setChecked(organize_on_start_of(self.config))
            self.manual_organize_checkbox.setChecked(organize_on_start_of(self.config))
            source = clock_source_of(self.config)
            clock_button = self.clock_buttons.get(source)
            if clock_button is not None:
                clock_button.setChecked(True)
            self.ntp_edit.setText(ntp_server_of(self.config))
            self.ntp_interval_spin.setValue(ntp_interval_minutes_of(self.config))
        finally:
            self._updating = False
        self.refresh_schedule_times()
        self.refresh_clock_state()

    def notify_scan_settings_changed(self):
        """识别模式/检测间隔/时间点/时钟改动后，立即通知监控线程。"""
        if self.monitor is not None:
            try:
                self.monitor.apply_scan_settings()
            except Exception:
                pass

    # ----- 识别模式单选 -----

    def on_scan_mode_toggled(self, key, checked):
        if self._updating or not checked:
            return
        current = scan_mode_of(self.config)
        if key == current:
            return
        if not self.gate("mode", f"请输入管理员密码以切换识别模式（{scan_mode_title(key)}）："):
            self.refresh_scan_mode_state()
            return
        self.config["scan_mode"] = key
        if not self.persist():
            self.refresh_scan_mode_state()
            return
        log_info(f"识别模式切换为：{scan_mode_title(key)}")
        self.refresh_scan_mode_state()
        self.notify_scan_settings_changed()
        self._show_status(f"识别模式已切换为{scan_mode_title(key)}")

    # ----- 实时模式：检测间隔 -----

    def _set_interval_error(self, show):
        if not hasattr(self, "interval_hint"):
            return
        self.interval_hint.setText(INTERVAL_INVALID_TEXT if show else "")
        self.interval_hint.setVisible(bool(show))

    def _apply_interval(self, value):
        self.config["scan_interval_ms"] = int(value)
        if self.persist():
            self.notify_scan_settings_changed()

    def on_interval_text_changed(self, text):
        """输入合法就立刻保存；不合法只提示红字，不写配置文件。"""
        if self._updating:
            return
        status, value = parse_interval_text(text)
        if status == "incomplete":
            self._set_interval_error(False)
            return
        if status != "ok" or value is None:
            self._set_interval_error(True)
            return
        self._set_interval_error(False)
        if value == scan_interval_ms_of(self.config):
            return
        self._apply_interval(value)

    def on_interval_finished(self):
        """失去焦点：还不合法就复原成配置里的值（红字一起清掉）。"""
        if self._updating:
            return
        status, value = parse_interval_text(self.interval_edit.text())
        if status != "ok" or value is None:
            self._updating = True
            self.interval_edit.setText(format_interval_ms(scan_interval_ms_of(self.config)))
            self._updating = False
            self._set_interval_error(False)
            return
        self._set_interval_error(False)

    def nudge_interval(self, delta):
        """▲▼ 微调：在当前数值上加/减 1 毫秒，最小 10。"""
        status, value = parse_interval_text(self.interval_edit.text())
        if status != "ok" or value is None:
            value = scan_interval_ms_of(self.config)
        new_value = max(MIN_SCAN_INTERVAL_MS, int(value) + int(delta))
        self._updating = True
        self.interval_edit.setText(format_interval_ms(new_value))
        self._updating = False
        self._set_interval_error(False)
        if new_value == scan_interval_ms_of(self.config):
            return
        self._apply_interval(new_value)

    # ----- 定时模式：时间点 -----

    def refresh_schedule_times(self):
        if not hasattr(self, "schedule_list_layout"):
            return
        while self.schedule_list_layout.count():
            item = self.schedule_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.schedule_rows = []

        times = schedule_times_of(self.config)
        for index, value in enumerate(times):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            index_label = QLabel(f"{index + 1}.")
            index_label.setFixedWidth(30)
            index_label.setFont(QFont("微软雅黑", 10, QFont.Bold))

            edit = QTimeEdit()
            edit.setDisplayFormat("HH:mm")
            edit.setFont(QFont("微软雅黑", 10))
            edit.setFixedWidth(110)
            edit.setToolTip("软件在这个时间点开始整理桌面")
            parsed = QTime.fromString(value, "HH:mm")
            if parsed.isValid():
                edit.setTime(parsed)
            edit.timeChanged.connect(lambda _value, i=index: self.on_schedule_time_changed(i))

            delete_btn = QPushButton("删除")
            delete_btn.setFixedWidth(80)
            delete_btn.setToolTip("删掉这个时间点")
            delete_btn.clicked.connect(lambda _, i=index: self.delete_schedule_time(i))

            row.addWidget(index_label)
            row.addWidget(edit)
            row.addWidget(delete_btn)
            row.addStretch(1)
            self.schedule_list_layout.addWidget(row_widget)
            self.schedule_rows.append({"index": index, "edit": edit})

        if times:
            self.schedule_status_label.setText(
                f"共 {len(times)} 个时间点；到点时如果正在整理，会等这次整理完再开始下一次。"
            )
        else:
            self.schedule_status_label.setText(
                "还没有时间点，定时整理不会执行；先点下面的“添加时间点”。"
            )

    def _default_schedule_time(self, times):
        """挑一个还没被占用的时间，优先工作时间。"""
        order = list(range(7, 23)) + list(range(0, 7))
        for hour in order:
            for minute in (0, 30):
                value = f"{hour:02d}:{minute:02d}"
                if value not in times:
                    return value
        return "08:00"

    def add_schedule_time(self):
        times = schedule_times_of(self.config)
        times.append(self._default_schedule_time(times))
        self.config["schedule_times"] = _coerce_schedule_times(times)
        if not self.persist():
            return
        self.refresh_schedule_times()
        self.notify_scan_settings_changed()
        self._show_status("已添加时间点")

    def on_schedule_time_changed(self, index):
        if self._updating:
            return
        times = schedule_times_of(self.config)
        if index >= len(times):
            return
        row = next((item for item in self.schedule_rows if item["index"] == index), None)
        if row is None:
            return
        value = row["edit"].time().toString("HH:mm")
        if value == times[index]:
            return
        if value in [item for i, item in enumerate(times) if i != index]:
            # 重复的时间点没有意义，直接还原
            self._updating = True
            row["edit"].setTime(QTime.fromString(times[index], "HH:mm"))
            self._updating = False
            self._show_status(f"时间点 {value} 已经有了")
            return
        times[index] = value
        self.config["schedule_times"] = _coerce_schedule_times(times)
        if not self.persist():
            return
        self.notify_scan_settings_changed()
        self._show_status(f"时间点已改为 {value}")

    def delete_schedule_time(self, index):
        times = schedule_times_of(self.config)
        if index >= len(times):
            return
        removed = times.pop(index)
        self.config["schedule_times"] = _coerce_schedule_times(times)
        if not self.persist():
            return
        self.refresh_schedule_times()
        self.notify_scan_settings_changed()
        self._show_status(f"已删除时间点 {removed}")

    # ----- 启动软件时整理桌面 -----

    def on_organize_on_start_toggled(self, checked):
        if self._updating:
            return
        self.config["organize_on_start"] = bool(checked)
        if not self.persist():
            return
        self._updating = True
        try:
            self.organize_on_start_checkbox.setChecked(bool(checked))
            self.manual_organize_checkbox.setChecked(bool(checked))
        finally:
            self._updating = False
        self.notify_scan_settings_changed()

    # ----- 时钟设置 -----

    def refresh_clock_state(self):
        if not hasattr(self, "clock_buttons"):
            return
        source = clock_source_of(self.config)
        self._updating = True
        try:
            button = self.clock_buttons.get(source)
            if button is not None:
                button.setChecked(True)
            self.network_clock_box.setVisible(source == "network")
        finally:
            self._updating = False
        try:
            self._clock.configure(
                source, ntp_server_of(self.config), ntp_interval_minutes_of(self.config)
            )
        except Exception:
            pass
        self._tick_clock()

    def _tick_clock(self):
        """每秒刷新一次“当前时间”。"""
        if not hasattr(self, "clock_now_label") or not self.isVisible():
            return
        source = clock_source_of(self.config)
        if source == "network":
            now = self._clock.now()
            self.clock_now_label.setText("当前网络时间：" + now.strftime("%Y-%m-%d %H:%M:%S"))
        else:
            now = datetime.datetime.now()
            self.clock_now_label.setText("当前系统时间：" + now.strftime("%Y-%m-%d %H:%M:%S"))
        self.network_time_label.setText(self._clock.status_text())

    def on_clock_source_toggled(self, key, checked):
        if self._updating or not checked:
            return
        if key == clock_source_of(self.config):
            self.refresh_clock_state()
            return
        self.config["clock_source"] = key
        if not self.persist():
            self.refresh_clock_state()
            return
        self.refresh_clock_state()
        self.notify_scan_settings_changed()
        if key == "network":
            self.sync_network_time()

    def on_ntp_server_edited(self):
        if self._updating:
            return
        value = (self.ntp_edit.text() or "").strip() or DEFAULT_NTP_SERVER
        if value == ntp_server_of(self.config):
            return
        self.config["network_time_server"] = value
        if not self.persist():
            return
        self._updating = True
        self.ntp_edit.setText(value)
        self._updating = False
        self.notify_scan_settings_changed()
        self.sync_network_time()
        self._show_status(f"NTP 服务器已改为 {value}")

    def on_ntp_interval_changed(self, value):
        """改了自动同步间隔：写配置，并让时钟服务按新间隔走。"""
        if self._updating:
            return
        value = max(MIN_NTP_INTERVAL_MINUTES, min(MAX_NTP_INTERVAL_MINUTES, int(value)))
        if value == ntp_interval_minutes_of(self.config):
            return
        self.config["ntp_interval_minutes"] = value
        if not self.persist():
            return
        try:
            self._clock.configure(
                clock_source_of(self.config),
                ntp_server_of(self.config),
                value,
            )
        except Exception:
            pass
        self.notify_scan_settings_changed()
        self._show_status(f"同步间隔已改为 {value} 分钟")

    def sync_network_time(self):
        """手动/自动向 NTP 服务器校时一次（取不到就回退系统时间）。"""
        try:
            self._clock.configure(
                "network", ntp_server_of(self.config), ntp_interval_minutes_of(self.config)
            )
            self._clock.sync()
        except Exception:
            pass
        self._tick_clock()

    # ---------- 文件夹位置 ----------

    def build_folders_tab(self):
        content, layout = self._content_layout()
        layout.addWidget(self._title("科目文件夹位置"))

        top_row = QHBoxLayout()
        self.quick_btn = QPushButton("快速修改")
        self.quick_btn.setToolTip("选择一个科目文件夹后，自动把其他科目设置到同一目录下")
        self.quick_btn.setMinimumHeight(38)
        self.quick_btn.setMinimumWidth(160)
        self.quick_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.quick_btn.clicked.connect(self.open_quick_set)
        top_row.addWidget(self.quick_btn)

        self.folder_fix_btn = QPushButton("文件夹修复工具")
        self.folder_fix_btn.setToolTip(
            "单独窗口：按科目顺序创建 / 重新创建学科文件夹、重写文件夹图标、\n"
            "在桌面放文件夹快捷方式、固定到快速访问和开始菜单"
        )
        self.folder_fix_btn.setMinimumHeight(38)
        self.folder_fix_btn.setMinimumWidth(180)
        self.folder_fix_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.folder_fix_btn.setIcon(fix_folder_tool_icon())
        self.folder_fix_btn.clicked.connect(self.open_folder_fix_tool)
        top_row.addWidget(self.folder_fix_btn)
        top_row.addStretch(1)
        layout.addLayout(top_row)

        self.folders_box = QWidget()
        self.folders_layout = QVBoxLayout(self.folders_box)
        self.folders_layout.setContentsMargins(0, 4, 0, 4)
        self.folders_layout.setSpacing(10)
        layout.addWidget(self.folders_box)
        layout.addStretch(1)
        return self._wrap_scroll(content)

    def refresh_folders_tab(self):
        # 重建时记住焦点所在的输入框，重建后还给它，避免焦点乱跳
        focused = self._focused_folder_key()
        while self.folders_layout.count():
            item = self.folders_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.path_rows = []

        subjects = self.subjects()
        if not subjects:
            self.folders_layout.addWidget(self._hint("还没有科目，请先到“科目”标签页添加。"))
            return

        first_subject = subjects[0]["name"]
        if hasattr(self, "quick_btn"):
            self.quick_btn.setToolTip(f"选择“{first_subject}”文件夹后，自动把其他科目设置到同一目录下")

        # 每个科目一行：目标文件夹
        for index, item in enumerate(subjects):
            name = item["name"]
            enabled = bool(item.get("enabled", True))
            row_widget = QWidget()
            row1 = QHBoxLayout(row_widget)
            row1.setContentsMargins(0, 0, 0, 0)
            row1.setSpacing(8)

            name_label = QLabel(f"{index + 1}. {name}" + ("" if enabled else "（已禁用）"))
            name_label.setFixedWidth(150)
            name_label.setFont(QFont("微软雅黑", 10, QFont.Bold if enabled else QFont.Normal))
            if not enabled:
                name_label.setStyleSheet("color: #9aa1ab;")

            edit = QLineEdit(subject_path_for(self.config, name))
            edit.setFont(QFont("微软雅黑", 10))
            edit.setProperty("subject", name)
            edit.setProperty("kind", "folder")
            edit.setToolTip("该科目的目标文件夹")
            edit.editingFinished.connect(lambda n=name, e=edit: self.on_path_edited(n, e))
            if not enabled:
                edit.setStyleSheet("color: #9aa1ab;")

            browse_btn = QPushButton("浏览")
            browse_btn.setFixedWidth(80)
            browse_btn.clicked.connect(lambda _, n=name, e=edit: self.browse_path(n, e))

            row1.addWidget(name_label)
            row1.addWidget(edit, 1)
            row1.addWidget(browse_btn)

            self.folders_layout.addWidget(row_widget)
            self.path_rows.append({"name": name, "edit": edit})

        self._restore_folder_focus(focused)
        self._reset_input_scroll()

    def _focused_folder_key(self):
        """记录当前有焦点的路径输入框属于哪个科目/哪一行。"""
        try:
            widget = QApplication.focusWidget()
            if widget is None:
                return None
            subject = widget.property("subject")
            kind = widget.property("kind")
            if subject and kind:
                return (str(subject), str(kind))
        except Exception:
            pass
        return None

    def _restore_folder_focus(self, key):
        if not key:
            return
        for row in self.path_rows:
            if row["name"] != key[0]:
                continue
            target = row["edit"]
            if target is not None:
                target.setFocus(Qt.OtherFocusReason)
            return

    def _reset_input_scroll(self):
        """把所有输入框滚到最左边，默认就能看到路径开头的文字。"""
        try:
            for edit in self.findChildren(QLineEdit):
                keep_text_left(edit)
        except Exception:
            pass

    def on_subject_icon_edited(self, subject, edit):
        """输入框内容变化：有路径就用它，删空了就用默认图标。"""
        if self._updating:
            return
        value = normalize_path(edit.text())
        if not value:
            # 把输入框里的内容删空 —— 用默认图标
            self._apply_subject_icon_disabled(subject, edit)
            return
        if not os.path.isfile(value):
            confirmed = confirm_box(
                self,
                "图标文件不存在",
                f"找不到图标文件：\n{value}\n\n仍要使用这个路径吗？",
            )
            restore_window_soon(self)
            if not confirmed:
                self._updating = True
                edit.setText(self._app_icon_row_value(subject))
                self._updating = False
                return
        set_subject_override(self.config, subject, value)
        self.persist()
        # 只刷新科目表里的图标，不重建图标页，免得把输入框里正在编辑的内容冲掉
        edit.setToolTip(self._icon_row_tooltip(subject, prefer="png"))
        self.refresh_subjects_tab_icons_only()
        self.refresh_selector_icons()

    def _apply_subject_icon_disabled(self, subject, edit=None):
        """该科目的软件内图标改成“默认图标”（清空单科指定）。"""
        set_subject_override(self.config, subject, "")
        set_subject_icon_disabled(self.config, subject, True)
        self.persist()
        if edit is not None:
            self._updating = True
            edit.setText("")
            self._updating = False
            edit.setToolTip(self._icon_row_tooltip(subject, prefer="png"))
        self.refresh_subjects_tab_icons_only()
        self.refresh_selector_icons()
        restore_window_soon(self)

    def on_folder_icon_edited(self, subject, edit):
        """输入框内容变化：有路径就写 desktop.ini，删空了就删掉 desktop.ini。"""
        if self._updating:
            return
        value = normalize_path(edit.text())
        if not value:
            # 把输入框里的内容删空 —— 不要文件夹图标
            self._apply_folder_icon_disabled(subject, edit)
            return
        if not os.path.isfile(value):
            confirmed = confirm_box(
                self,
                "图标文件不存在",
                f"找不到图标文件：\n{value}\n\n仍要使用这个路径吗？",
            )
            restore_window_soon(self)
            if not confirmed:
                self._updating = True
                edit.setText(self._folder_icon_row_value(subject))
                self._updating = False
                return
        elif os.path.splitext(value)[1].lower() not in (".ico", ".png"):
            # 资源管理器的文件夹图标只认 ico（png 一般不显示），这里拦一下
            confirmed = confirm_box(
                self,
                "建议用 .ico 图标",
                f"资源管理器的文件夹图标最好用 .ico 文件：\n{value}\n\n"
                "用这个文件有可能不显示，仍要使用吗？",
            )
            restore_window_soon(self)
            if not confirmed:
                self._updating = True
                edit.setText(self._folder_icon_row_value(subject))
                self._updating = False
                return
        set_subject_folder_icon_override(self.config, subject, value)
        self.persist()
        # 立刻把该科目文件夹的 desktop.ini 指到这个图标
        folder = subject_path_for(self.config, subject)
        if os.path.isdir(folder):
            write_desktop_ini(folder, value)
        edit.setToolTip(self._icon_row_tooltip(subject, prefer="ico"))
        self.refresh_subjects_tab_icons_only()

    def _apply_folder_icon_disabled(self, subject, edit=None):
        """该科目的文件夹图标改成“不要”：清空指定并删掉 desktop.ini。"""
        set_subject_folder_icon_override(self.config, subject, "")
        set_subject_folder_icon_disabled(self.config, subject, True)
        self.persist()
        folder = subject_path_for(self.config, subject)
        removed = remove_desktop_ini(folder)
        if edit is not None:
            self._updating = True
            edit.setText("")
            self._updating = False
            edit.setToolTip(self._icon_row_tooltip(subject, prefer="ico"))
        if os.path.isdir(folder):
            if removed:
                self._show_status(f"已删除“{subject}”文件夹的 {DESKTOP_INI_NAME}，恢复默认文件夹图标")
            else:
                self._show_status(f"已清空“{subject}”的文件夹图标，但删除 {DESKTOP_INI_NAME} 失败")
        else:
            self._show_status(f"已清空“{subject}”的文件夹图标（文件夹不存在，跳过删除）")
        self.refresh_subjects_tab_icons_only()
        restore_window_soon(self)

    def browse_folder_icon(self, subject, edit):
        current = edit.text().strip()
        start = current if os.path.isfile(current) else str(find_bundled_icon_dir()["ico"])
        selected, _ = QFileDialog.getOpenFileName(
            self, f"选择“{subject}”文件夹图标", start, "图标文件 (*.ico);;所有文件 (*.*)"
        )
        if selected:
            edit.setText(normalize_path(selected))
            self.on_folder_icon_edited(subject, edit)
        restore_window_soon(self)

    def browse_subject_icon(self, subject, edit):
        current = edit.text().strip()
        start = current if os.path.isfile(current) else str(find_bundled_icon_dir()["png"])
        selected, _ = QFileDialog.getOpenFileName(
            self, f"选择“{subject}”的图标", start, "图标文件 (*.png *.ico);;所有文件 (*.*)"
        )
        if selected:
            edit.setText(normalize_path(selected))
            self.on_subject_icon_edited(subject, edit)
        restore_window_soon(self)

    def clear_subject_icon(self, subject, edit=None):
        """“×”：清空该科目软件内图标设置，改用默认图标。"""
        self._apply_subject_icon_disabled(subject, edit)

    def clear_subject_folder_icon(self, subject, edit=None):
        """“×”：清空该科目文件夹图标设置，并删掉对应文件夹的 desktop.ini。"""
        self._apply_folder_icon_disabled(subject, edit)

    def _show_status(self, message):
        try:
            self.status_label.setText(message)
            self.status_label.setToolTip(message)
            QTimer.singleShot(6000, self._reset_status_text)
        except Exception:
            pass

    def refresh_subjects_tab_icons(self):
        """图标变化后刷新科目表里的图标、文件夹图标和界面图标。"""
        try:
            self.refresh_subjects_tab(defer=False)
        except Exception:
            pass
        self.schedule_folder_icons()
        self.refresh_selector_icons()

    def refresh_selector_icons(self):
        """让还开着的主界面立刻换上新图标。"""
        try:
            if self.monitor is not None:
                selector = getattr(self.monitor, "current_selector", None)
                if selector is not None and selector.isVisible():
                    selector.refresh_subjects()
        except Exception:
            pass

    # ---------- 图标设置 ----------

    def _quick_btn(self, text, tooltip, slot):
        """和“文件夹位置”页里“快速修改”同款的大按钮。"""
        button = QPushButton(text)
        button.setToolTip(tooltip)
        button.setMinimumHeight(38)
        button.setMinimumWidth(160)
        button.setFont(QFont("微软雅黑", 11, QFont.Bold))
        button.clicked.connect(slot)
        return button

    def build_icons_tab(self):
        """图标页：两个选项卡 —— 内置图标 / 自定义图标。

        选项卡就是“图标来源”：停在内置图标就用软件自带的教材封面，
        停在自定义图标就用原来那套目录设置。切换立即生效。
        """
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        self.icon_source_tabs = QTabWidget()
        self.icon_source_tabs.setFont(QFont("微软雅黑", 10))
        # 旧名字保留，避免外部脚本按老名字取值
        self.icon_tabs = self.icon_source_tabs
        self.icon_source_tabs.addTab(self.build_builtin_icons_page(), "内置图标")
        self.icon_source_tabs.addTab(self.build_custom_icons_page(), "自定义图标")
        index = 0 if icon_source_of(self.config) == ICON_SOURCE_BUILTIN else 1
        self.icon_source_tabs.setCurrentIndex(index)
        self.icon_source_tabs.currentChanged.connect(self.on_icon_source_changed)
        page_layout.addWidget(self.icon_source_tabs)
        return page

    def build_custom_icons_page(self):
        """自定义图标：原来的两段（各科文件夹图标 / 软件内学科文件夹图标）+ 教程。"""
        content, layout = self._content_layout()
        self.icon_sections = {}

        # ① 各科文件夹图标（资源管理器里显示的图标）
        folder_section = CollapsibleSection("各科文件夹图标")
        folder_body = folder_section.body_layout

        self.quick_folder_icons_btn = self._quick_btn(
            "快速设置",
            "选择一个图标目录，按科目名自动匹配并套用到所有科目的文件夹图标",
            self.open_quick_folder_icons,
        )
        folder_quick_row = QHBoxLayout()
        folder_quick_row.addWidget(self.quick_folder_icons_btn)
        folder_quick_row.addStretch(1)
        folder_body.addLayout(folder_quick_row)

        folder_body.addWidget(self._hint(
            "请将各科目的 ico 图标放在文件夹中，资源管理器会自动显示出来。"
            "若更改图标后没有刷新，请重启电脑。"
        ))

        # 每个科目一行：文件夹图标路径 + 浏览 + 清空（×）
        self.folder_icons_box = QWidget()
        self.folder_icons_layout = QVBoxLayout(self.folder_icons_box)
        self.folder_icons_layout.setContentsMargins(0, 6, 0, 0)
        self.folder_icons_layout.setSpacing(8)
        folder_body.addWidget(self.folder_icons_box)
        folder_body.addStretch(1)
        layout.addWidget(folder_section)
        self.icon_sections["folder"] = folder_section

        layout.addWidget(self._hline())

        # ② 软件内学科文件夹图标
        app_section = CollapsibleSection("软件内学科文件夹图标")
        app_body = app_section.body_layout

        self.quick_app_icons_btn = self._quick_btn(
            "快速设置",
            "选择一个图标目录，按科目名自动匹配并套用到所有科目的界面图标",
            self.open_quick_app_icons,
        )
        app_quick_row = QHBoxLayout()
        app_quick_row.addWidget(self.quick_app_icons_btn)
        app_quick_row.addStretch(1)
        app_body.addLayout(app_quick_row)

        app_body.addWidget(self._hint(
            "这里设置每个科目在软件界面里显示的图标（PNG 更清晰，也支持 ICO），"
            "“浏览”可单独指定路径，“×”清空该科目设置。"
        ))

        # 每个科目一行：图标路径 + 浏览 + 清空（×）
        self.icon_box = QWidget()
        self.app_icons_layout = QVBoxLayout(self.icon_box)
        self.app_icons_layout.setContentsMargins(0, 6, 0, 0)
        self.app_icons_layout.setSpacing(8)
        app_body.addWidget(self.icon_box)
        app_body.addStretch(1)
        layout.addWidget(app_section)
        self.icon_sections["app"] = app_section
        # 旧名字保留，避免外部脚本按老名字取值
        self.subject_icons_layout = self.app_icons_layout

        layout.addWidget(self._hline())

        # ③ 替换图标教程
        tutorial_section = CollapsibleSection("替换图标教程")
        tutorial_btn = QPushButton("替换图标教程")
        tutorial_btn.setMinimumHeight(38)
        tutorial_btn.setMinimumWidth(180)
        tutorial_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        tutorial_btn.clicked.connect(self.open_tutorial)
        tutorial_section.body_layout.addWidget(tutorial_btn, alignment=Qt.AlignLeft)
        layout.addWidget(tutorial_section)
        self.icon_sections["tutorial"] = tutorial_section

        layout.addStretch(1)
        return self._wrap_scroll(content)

    def build_builtin_icons_page(self):
        """内置图标：每个科目四个下拉（学段 / 版本 / 图标科目 / 册次）+ 预览。"""
        content, layout = self._content_layout()
        layout.addWidget(self._hint(
            "内置图标是随软件附带的教材封面，选好学段、版本、科目和册次即可生效，"
            "不需要自己准备图标文件。"
        ))

        self.builtin_rows = {}
        self.builtin_box = QWidget()
        self.builtin_layout = QVBoxLayout(self.builtin_box)
        self.builtin_layout.setContentsMargins(0, 6, 0, 0)
        self.builtin_layout.setSpacing(8)
        layout.addWidget(self.builtin_box)

        self.builtin_hint = self._hint("")
        layout.addWidget(self.builtin_hint)
        layout.addStretch(1)
        return self._wrap_scroll(content)

    def _builtin_combo(self, items, current, width):
        combo = QComboBox()
        combo.setFont(QFont("微软雅黑", 9))
        combo.setFixedWidth(width)
        combo.addItems(items)
        if current:
            combo.setCurrentText(current)
        return combo

    def _builtin_icon_row(self, name, choice):
        """内置图标页里的一行：科目名 + 四个下拉 + 预览。"""
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        name_label = QLabel(name)
        name_label.setFixedWidth(72)
        name_label.setFont(QFont("微软雅黑", 10, QFont.Bold))

        subjects = builtin_icon_subjects() or list(BUILTIN_ICON_SUBJECTS)
        stage_combo = self._builtin_combo(BUILTIN_ICON_STAGES, choice["stage"], 76)
        version_combo = self._builtin_combo(BUILTIN_ICON_VERSIONS, choice["version"], 88)
        subject_combo = self._builtin_combo(subjects, choice["subject"], 76)
        stage_combo.setToolTip("学段")
        version_combo.setToolTip("教材版本")
        subject_combo.setToolTip("用哪个科目的封面")

        books = builtin_book_choices(choice["subject"], choice["version"])
        book = choice["book"]
        if book and book not in books:
            books = [book] + books
        book_combo = self._builtin_combo(books, book, 120)
        book_combo.setToolTip("册次")

        preview = QLabel()
        preview.setFixedSize(30, 30)
        preview.setAlignment(Qt.AlignCenter)

        widgets = {
            "stage": stage_combo, "version": version_combo,
            "subject": subject_combo, "book": book_combo, "preview": preview,
        }
        self.builtin_rows[name] = widgets

        for field in ("stage", "version", "subject", "book"):
            widgets[field].currentIndexChanged.connect(
                lambda _index, n=name, f=field: self.on_builtin_choice_changed(n, f)
            )

        row.addWidget(name_label)
        row.addWidget(stage_combo)
        row.addWidget(version_combo)
        row.addWidget(subject_combo)
        row.addWidget(book_combo)
        row.addWidget(preview)
        row.addStretch(1)
        self.builtin_layout.addWidget(row_widget)
        self._refresh_builtin_preview(name)

    def refresh_builtin_rows(self):
        """按当前科目与配置重建内置图标页的行。"""
        if not hasattr(self, "builtin_layout"):
            return
        self._clear_rows(self.builtin_layout)
        self.builtin_rows = {}
        previous = self._updating
        self._updating = True
        try:
            subjects = [item["name"] for item in self.subjects()]
            if not subjects:
                self.builtin_layout.addWidget(self._hint("还没有科目，请先到“科目”标签页添加。"))
                return
            for name in subjects:
                self._builtin_icon_row(name, builtin_icon_choice(self.config, name))
        finally:
            self._updating = previous
        self.refresh_builtin_hint()

    def _fill_builtin_books(self, name, icon_subject, version, keep=""):
        widgets = self.builtin_rows.get(name)
        if not widgets:
            return
        combo = widgets["book"]
        books = builtin_book_choices(icon_subject, version)
        # 配置里存着的册次在这套素材里没有（比如换了版本）就用第一册，不硬留一个空的选项
        target = keep if keep in books else (books[0] if books else "")
        previous = self._updating
        self._updating = True
        try:
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(books)
            if target:
                combo.setCurrentText(target)
            combo.blockSignals(False)
        finally:
            self._updating = previous

    def on_builtin_choice_changed(self, name, field):
        """某个下拉换了 → 存配置、更新预览、必要时重排册次下拉。"""
        if self._updating:
            return
        widgets = self.builtin_rows.get(name)
        if not widgets:
            return
        stage = widgets["stage"].currentText()
        icon_subject = widgets["subject"].currentText()
        if field == "subject":
            # 换了图标科目：版本跟着这个科目实有的那套走（物理是粤教版）
            material = builtin_icon_version_of(icon_subject)
            if widgets["version"].currentText() != material:
                previous = self._updating
                self._updating = True
                try:
                    widgets["version"].setCurrentText(material)
                finally:
                    self._updating = previous
        version = widgets["version"].currentText()
        if field in ("subject", "version"):
            self._fill_builtin_books(name, icon_subject, version,
                                     keep=widgets["book"].currentText())
        book = widgets["book"].currentText()
        set_builtin_icon_choice(self.config, name, stage=stage, version=version,
                                icon_subject=icon_subject, book=book)
        self._refresh_builtin_preview(name)
        self.refresh_builtin_hint()
        if not self.persist():
            return
        self.schedule_folder_icons()

    def _refresh_builtin_preview(self, name):
        widgets = self.builtin_rows.get(name)
        if not widgets:
            return
        label = widgets["preview"]
        path = (builtin_icon_file(self.config, name, "png")
                or builtin_icon_file(self.config, name, "ico"))
        if path is None:
            label.clear()
            label.setToolTip(BUILTIN_ICON_EMPTY_TEXT)
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            label.clear()
            label.setToolTip(BUILTIN_ICON_EMPTY_TEXT)
            return
        label.setPixmap(pixmap.scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        label.setToolTip(str(path))

    def refresh_builtin_hint(self):
        """底部提示：有多少科目选的组合目前没有图标。"""
        if not hasattr(self, "builtin_hint"):
            return
        names = [item["name"] for item in self.subjects()]
        if not names:
            self.builtin_hint.setText("")
            return
        missing = [name for name in names
                   if builtin_icon_file(self.config, name, "ico") is None
                   and builtin_icon_file(self.config, name, "png") is None]
        if not missing:
            self.builtin_hint.setText("全部科目都已选到图标。")
            return
        self.builtin_hint.setText(
            "这些科目选的组合还没有图标（现有素材只有高中人教版，物理是粤教版）："
            + "、".join(missing)
        )

    def on_icon_source_changed(self, index):
        """切换选项卡 = 切换图标来源，立即生效。"""
        if self._updating:
            return
        source = ICON_SOURCE_BUILTIN if index == 0 else ICON_SOURCE_CUSTOM
        if icon_source_of(self.config) == source:
            return
        self.config.setdefault("icon_settings", {})["icon_source"] = source
        if not self.persist():
            return
        self.refresh_icons_tab()
        self.schedule_folder_icons()
        self.notify_subjects_changed(defer=True)
        restore_window_soon(self)

    def _custom_view_config(self):
        """把来源当成“自定义图标”的配置副本（自定义图标页显示的就是这一套）。"""
        icons = dict(self.config.get("icon_settings") or {})
        icons["icon_source"] = ICON_SOURCE_CUSTOM
        view = dict(self.config)
        view["icon_settings"] = icons
        return view

    def _clear_rows(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _icon_subject_row(self, layout, name, path, kind, on_edited, on_browse, on_clear):
        """图标页里的一行：科目名 + 图标路径 + 浏览 + 清空（×）。"""
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        name_label = QLabel(name)
        name_label.setFixedWidth(90)
        name_label.setFont(QFont("微软雅黑", 10, QFont.Bold))

        edit = QLineEdit(path)
        edit.setFont(QFont("微软雅黑", 10))
        edit.setProperty("subject", name)
        edit.setProperty("kind", kind)
        edit.setPlaceholderText(ICON_UNSET_TEXT)
        edit.editingFinished.connect(lambda n=name, e=edit: on_edited(n, e))

        browse_btn = QPushButton("浏览")
        browse_btn.setFixedWidth(80)
        browse_btn.clicked.connect(lambda _, n=name, e=edit: on_browse(n, e))

        clear_btn = QPushButton("×")
        clear_btn.setFixedWidth(34)
        clear_btn.setToolTip("清空这个科目的图标设置")
        clear_btn.clicked.connect(lambda _, n=name, e=edit: on_clear(n, e))

        row.addWidget(name_label)
        row.addWidget(edit, 1)
        row.addWidget(browse_btn)
        row.addWidget(clear_btn)
        layout.addWidget(row_widget)
        return edit

    def refresh_icons_tab(self):
        """重建“图标”页里每个科目的图标路径行（文件夹图标 + 软件内图标）。"""
        if not hasattr(self, "app_icons_layout"):
            return
        focused = self._focused_folder_key()
        self._clear_rows(self.app_icons_layout)
        self._clear_rows(self.folder_icons_layout)
        self.icon_overrides = {}
        self.folder_icon_overrides = {}

        subjects = self.subjects()
        if not subjects:
            self.app_icons_layout.addWidget(self._hint("还没有科目，请先到“科目”标签页添加。"))
            self.folder_icons_layout.addWidget(self._hint("还没有科目，请先到“科目”标签页添加。"))
            self.refresh_builtin_rows()
            return

        for name in [item["name"] for item in subjects]:
            # 软件内图标：读配置文件里记录的图标路径
            icon_edit = self._icon_subject_row(
                self.app_icons_layout, name,
                self._app_icon_row_value(name),
                "icon", self.on_subject_icon_edited, self.browse_subject_icon,
                self.clear_subject_icon,
            )
            icon_edit.setToolTip(self._icon_row_tooltip(name, prefer="png"))
            icon_edit.setProperty("row_index", len(self.icon_overrides))
            self.icon_overrides[name] = icon_edit

            # 文件夹图标：读该科目文件夹里的 desktop.ini（资源管理器真正用的就是这个）
            folder_edit = self._icon_subject_row(
                self.folder_icons_layout, name,
                self._folder_icon_row_value(name),
                "foldericon", self.on_folder_icon_edited, self.browse_folder_icon,
                self.clear_subject_folder_icon,
            )
            folder_edit.setToolTip(self._icon_row_tooltip(name, prefer="ico"))
            self.folder_icon_overrides[name] = folder_edit

        self._restore_folder_focus(focused)
        self._reset_input_scroll()
        self.refresh_builtin_rows()

    def _app_icon_row_value(self, subject):
        """软件内图标输入框显示什么：程序实际会用的那个图标路径。

        被“清空”过（想要默认图标）时不显示路径，输入框留空 + 灰色“未设置”。
        没有单科指定时按“软件内图标目录 → 各科文件夹图标目录 → 软件目录 foldericons”
        的顺序找同名图标（和新建配置时的判断顺序一致），都找不到就留空（未设置）。
        单科指定指向的文件已经不在了（例如旧版本写成了 exe 解压出来的临时目录）
        也当成“没设置”，不会再显示一个用不了的旧路径。
        """
        if subject_icon_disabled(self.config, subject):
            return ""
        found = find_subject_icon_file(subject, self._custom_view_config())
        return str(found) if found is not None else ""

    def _folder_icon_row_value(self, subject):
        """文件夹图标输入框显示什么：优先读 desktop.ini，其次配置文件里的单科指定。

        资源管理器只认 desktop.ini：没有 ini 也没有单科指定时就是没有图标，
        这里就显示空（灰色“未设置”），不会再骗人显示一个“好像设了”的路径。
        ini 里指的图标文件已经不存在了（比如指向 exe 解压出来的临时目录，
        或者图标被删了）也算“没设置”，免得显示一个用不了的旧路径。
        """
        ini_icon = read_desktop_ini_icon(subject_path_for(self.config, subject))
        if ini_icon and os.path.isfile(ini_icon):
            return ini_icon
        if subject_folder_icon_disabled(self.config, subject):
            return ""
        return subject_folder_icon_override(self.config, subject)

    def _icon_row_tooltip(self, subject, prefer="ico"):
        """输入框提示：这个科目当前用什么图标（自定义图标这一套）。"""
        view = self._custom_view_config()
        try:
            found = (find_subject_ico_file(subject, view) if prefer == "ico"
                     else find_subject_icon_file(subject, view))
        except Exception:
            found = None
        if found is not None:
            return f"当前使用的图标：\n{found}"
        if prefer == "ico":
            return "当前没有设置文件夹图标（资源管理器显示系统默认文件夹图标）"
        return "当前没有设置软件内图标（界面显示默认的灰色单字图标）"

    def on_path_edited(self, subject, edit):
        if self._updating:
            return
        path = normalize_path(edit.text())
        if not path:
            QMessageBox.warning(self, "路径为空", f"“{subject}”的文件夹路径不能为空。")
            self._updating = True
            edit.setText(subject_path_for(self.config, subject))
            self._updating = False
            restore_window_soon(self)
            return
        self.config["subject_paths"][subject] = path
        if edit.text() != path:
            self._updating = True
            edit.setText(path)
            self._updating = False
        self.persist()
        self.schedule_folder_icons()

    def browse_path(self, subject, edit):
        current = edit.text().strip() or str(APP_DIR)
        selected = QFileDialog.getExistingDirectory(self, f"选择“{subject}”文件夹", current)
        if selected:
            edit.setText(normalize_path(selected))
            self.on_path_edited(subject, edit)
        restore_window_soon(self)

    def open_subject_folder(self, path):
        if self.guard_pending():
            return
        self.open_folder_of(path)

    def open_quick_set(self):
        subjects = self.subjects()
        if not subjects:
            QMessageBox.information(self, "没有科目", "请先到“科目”标签页添加科目。")
            restore_window_soon(self)
            return
        anchor = subjects[0]["name"]
        current_path = subject_path_for(self.config, anchor)
        # 父窗口设置为 None：设置窗口在快速修改期间会隐藏，隐藏父窗口会让子对话框难以激活
        dialog = QuickSetDialog(current_path, None, subject_names=[item["name"] for item in subjects],
                                anchor_subject=anchor)
        self.hide()
        try:
            dialog.exec_()
        finally:
            restore_window_soon(self, ensure_visible=True)

        if dialog.result() == QDialog.Accepted and dialog.result_paths:
            for name, path in dialog.result_paths.items():
                self.config["subject_paths"][name] = normalize_path(path)
            if not self.persist():
                return
            self.refresh_folders_tab()
            self.notify_subjects_changed(defer=True)
            restore_window_soon(self, ensure_visible=True)

    # ---------- 文件夹修复工具 ----------

    def open_folder_fix_tool(self):
        """打开“文件夹修复工具”单独窗口；关掉之后自动回到设置窗口。"""
        existing = getattr(self, "folder_fix_window", None)
        if existing is not None:
            try:
                if existing.isVisible():
                    restore_window_soon(existing)
                    return
            except RuntimeError:
                self.folder_fix_window = None

        window = FolderFixWindow(None, config=self.config)
        window.finished.connect(lambda _result=0: self._after_folder_fix_tool())
        self.folder_fix_window = window
        self.hide()
        window.show()
        restore_window_soon(window)

    def _after_folder_fix_tool(self):
        """工具关掉后：重新读配置、刷新文件夹和图标页，再把设置窗口请回来。"""
        self.folder_fix_window = None
        try:
            self.config = load_config()
            self.refresh_folders_tab()
            self.refresh_icons_tab()
        except Exception:
            pass
        restore_window_soon(self, ensure_visible=True)

    # ---------- 图标路径（旧接口：目录输入框已移除，保留给脚本/兼容调用）----------

    def on_icon_path_edited(self, key, edit):
        """保存图标目录并立即更新各科文件夹图标。"""
        if self._updating:
            return
        try:
            self._icon_timer.stop()
        except Exception:
            pass
        prefer = "ico" if key == "ico_dir" else "png"
        self._save_icon_path(key, edit.text(), prefer=prefer)

    def on_icon_path_typing(self, edit, prefer="ico"):
        """图标目录改动后的防抖保存（旧接口）。"""
        if self._updating:
            return
        try:
            self._icon_timer.start(700)
        except Exception:
            pass

    def _drop_overrides_inside(self, key, old_dir):
        """把“指向旧目录”的单科图标清掉。

        默认配置时会把 foldericons 里的同名图标认下来写进 overrides；目录一旦换掉，
        这些指向旧目录的条目就成了“挡路的例外”，不清掉新目录对这些科目就不生效
        （和“快速设置”里清空单科指定是同一个道理）。指向别处的单科指定保持不动。
        """
        icons = self.config.get("icon_settings") or {}
        overrides = icons.get(key)
        if not isinstance(overrides, dict) or not overrides:
            return
        try:
            old = os.path.normcase(os.path.normpath(str(old_dir)))
        except Exception:
            return
        if not old:
            return
        keep = {}
        for name, path in overrides.items():
            try:
                normalized = os.path.normcase(os.path.normpath(str(path)))
            except Exception:
                keep[name] = path
                continue
            if normalized == old or normalized.startswith(old + os.sep):
                continue
            keep[name] = path
        icons[key] = keep

    def _save_icon_path(self, key, text, prefer=None):
        value = normalize_path(text)
        old_value = normalize_path((self.config.get("icon_settings") or {}).get(key, ""))
        self.config["icon_settings"][key] = value
        if self.icon_rows.get(key) is not None and self.icon_rows[key].text() != value:
            self._updating = True
            self.icon_rows[key].setText(value)
            self._updating = False
        if prefer == "png" and value != old_value:
            self._drop_overrides_inside("overrides", old_value)
        self.persist()
        if prefer == "png":
            # 软件内图标目录变了：只需重建界面图标，不用碰 desktop.ini
            self.refresh_icons_tab()
            self.refresh_selector_icons()
            self.refresh_subjects_tab_icons_only()
            return
        self.finish_folder_icons()

    def refresh_subjects_tab_icons_only(self):
        """只刷新科目表里的图标列，不触发 desktop.ini 更新。"""
        try:
            self.refresh_subjects_tab(defer=False)
        except Exception:
            pass

    # ---------- 图标快速设置 ----------

    def open_quick_folder_icons(self):
        """各科文件夹图标的快速设置（对应资源管理器里显示的图标）。"""
        self._open_quick_icons("ico")

    def open_quick_app_icons(self):
        """软件内学科图标的快速设置。"""
        self._open_quick_icons("png")

    def _open_quick_icons(self, prefer):
        if not self.subjects():
            QMessageBox.information(self, "没有科目", "请先到“科目”标签页添加科目。")
            restore_window_soon(self)
            return
        names = [item["name"] for item in self.subjects()]
        key = "ico_dir" if prefer == "ico" else "png_dir"
        icon_dir = (self.icon_dirs() or {}).get(key, "")
        # 父窗口设置为 None：设置窗口在快速设置期间会隐藏，隐藏父窗口会让子对话框难以激活
        dialog = QuickIconSetDialog(icon_dir, None, subject_names=names, prefer=prefer)
        self.hide()
        try:
            dialog.exec_()
        finally:
            restore_window_soon(self, ensure_visible=True)

        if dialog.result() != QDialog.Accepted or not dialog.result_data:
            return
        data = dialog.result_data
        chosen_dir = normalize_path(data.get("icon_dir", ""))
        if chosen_dir:
            self.apply_quick_icons(prefer, chosen_dir)
        restore_window_soon(self, ensure_visible=True)

    def apply_quick_icons(self, prefer, chosen_dir):
        """把某个图标目录套用到所有科目（“快速设置”的实际动作）。

        prefer="ico" 处理资源管理器文件夹图标，prefer="png" 处理软件界面图标。
        """
        chosen_dir = normalize_path(chosen_dir)
        if not chosen_dir:
            return
        key = "ico_dir" if prefer == "ico" else "png_dir"
        self.config["icon_settings"][key] = chosen_dir
        # 快速设置是在配“自定义图标”这一套：来源跟着切回自定义，否则设了看着没反应
        self.config["icon_settings"]["icon_source"] = ICON_SOURCE_CUSTOM
        if hasattr(self, "icon_source_tabs"):
            self.icon_source_tabs.setCurrentIndex(1)
        # 快速设置是“对所有科目统一生效”：清掉各科的单科指定和“清空”标记，
        # 让每个科目都按新目录里的同名图标走，避免出现“有的科没变”
        overrides_key = "ico_overrides" if prefer == "ico" else "overrides"
        disabled_key = "ico_disabled" if prefer == "ico" else "icon_disabled"
        self.config["icon_settings"][overrides_key] = {}
        self.config["icon_settings"][disabled_key] = {}
        if not self.persist():
            return
        if prefer == "ico":
            # 必须先按新目录重写各科 desktop.ini，再重建图标页：
            # 文件夹图标那一栏读的就是 desktop.ini，顺序反了会显示旧路径
            self.finish_folder_icons(icon_dir=chosen_dir)
            self.refresh_icons_tab()
        else:
            self.refresh_icons_tab()
            self.refresh_selector_icons()
        self.refresh_subjects_tab_icons_only()
        self._report_quick_icons(prefer, chosen_dir)

    def _report_quick_icons(self, prefer, chosen_dir):
        """快速设置后报告结果：哪些科目在新目录里找到了图标、哪些没找到。"""
        names = [item["name"] for item in self.subjects()]
        view = self._custom_view_config()
        missing = [name for name in names
                   if (find_subject_ico_file(name, view) if prefer == "ico"
                       else find_subject_icon_file(name, view)) is None]
        found = len(names) - len(missing)
        if not missing:
            self._show_status(f"已按“{os.path.basename(chosen_dir) or chosen_dir}”设置全部 "
                              f"{len(names)} 个科目的图标")
            return
        self._show_status(
            f"{found} 个科目已用上“{os.path.basename(chosen_dir) or chosen_dir}”里的图标；"
            f"没找到图标的 {len(missing)} 个科目（{'、'.join(missing)}）暂时显示默认图标 — "
            f"请把 <科目名>{'.ico' if prefer == 'ico' else '.png'} 放进该目录"
        )

    def finish_folder_icons(self, icon_dir=None):
        """把图标目录存盘，并立刻更新各科文件夹图标。

        不管是点“浏览”、失焦、手动输入后的防抖，还是“快速设置”，最后都走这里。
        icon_dir 不为空时以它为准（快速设置刚选好的目录）；否则以输入框里的当前
        内容为准，避免两处逻辑不一致。
        """
        try:
            self._icon_timer.stop()
        except Exception:
            pass
        edit = self.icon_rows.get("ico_dir")
        if icon_dir:
            value = normalize_path(icon_dir)
            self.config["icon_settings"]["ico_dir"] = value
            if edit is not None and edit.text() != value:
                self._updating = True
                edit.setText(value)
                self._updating = False
            self.persist()
        elif edit is not None:
            value = normalize_path(edit.text())
            if value != normalize_path(self.config["icon_settings"].get("ico_dir", "")):
                self.config["icon_settings"]["ico_dir"] = value
                self.persist()
            elif edit.text() != value and value:
                self._updating = True
                edit.setText(value)
                self._updating = False
        self.apply_folder_icons()
        # 再兜一次：万一有的文件夹当时被占用，过一会儿自动重试一遍，
        # 避免出现“提示改好了但实际还是原图标”的情况
        QTimer.singleShot(1200, self._retry_folder_icons)

    def _retry_folder_icons(self):
        try:
            if self.isVisible():
                self.apply_folder_icons()
        except Exception:
            pass

    def browse_icon_path(self, key, edit, is_dir=True):
        current = edit.text().strip() or str(APP_DIR)
        if is_dir:
            selected = QFileDialog.getExistingDirectory(self, "选择图标目录", current)
        else:
            selected, _ = QFileDialog.getOpenFileName(
                self, "选择图标文件", current, "图标文件 (*.png *.ico);;所有文件 (*.*)"
            )
        if selected:
            edit.setText(normalize_path(selected))
            self.on_icon_path_edited(key, edit)
        restore_window_soon(self)

    def reset_icon_path(self, key, edit):
        """恢复默认图标目录（仅供“恢复默认设置”等内部调用）。"""
        value = str(find_bundled_icon_dir()["png" if key == "png_dir" else "ico"])
        self._updating = True
        edit.setText(value)
        self._updating = False
        self.config["icon_settings"][key] = value

    def open_app_dir(self):
        if self.guard_pending():
            return
        self.open_folder_of(str(APP_DIR))

    def open_tutorial(self):
        if self.guard_pending():
            return
        url = (self.config["icon_settings"].get("tutorial_url") or "").strip() or TUTORIAL_URL
        self.open_with_shell(url)

    def schedule_folder_icons(self):
        """图标或科目变化后，延迟更新各科文件夹里的 desktop.ini。"""
        try:
            self._icon_timer.start()
        except Exception:
            self.apply_folder_icons()

    def apply_folder_icons(self):
        """把各科文件夹的 desktop.ini 图标换成当前图标目录里的对应图标。"""
        try:
            # 以磁盘上的配置为准，避免内存里的旧配置把图标改回去
            self.config = load_config()
            report = folder_icon_report(self.config)
        except Exception:
            return
        done = report["done"]
        skipped = report["no_folder"] + report["no_icon"] + report["failed"]
        icon_dir = normalize_path((self.config.get("icon_settings") or {}).get("ico_dir", ""))
        icon_dir_label = os.path.basename(icon_dir) or icon_dir or "默认目录"
        message = ""
        if done:
            message = f"已按“{icon_dir_label}”更新 {len(done)} 个文件夹图标"
            if report["no_icon"]:
                message += f"，{len(report['no_icon'])} 个科目在该目录里没找到图标"
            elif skipped:
                message += f"，{len(skipped)} 个跳过"
        elif report["failed"]:
            message = f"更新文件夹图标失败：{'、'.join(report['failed'])}"
        elif report["no_icon"]:
            message = f"没找到图标：{'、'.join(report['no_icon'])}"
            if icon_dir:
                message += f"（请把 <科目名>.ico 放进 {icon_dir}）"
        elif report["no_folder"]:
            message = f"没有找到学科文件夹：{'、'.join(report['no_folder'])}"

        if message:
            self._show_status(message)

    def _reset_status_text(self):
        try:
            if self.isVisible():
                self.status_label.setText("")
        except Exception:
            pass

    # ---------- 科目 ----------

    def build_subjects_tab(self):
        content, layout = self._content_layout()
        layout.addWidget(self._title("科目设置"))

        self.subject_table = TouchTableWidget(0, 5)
        self.subject_table.setHorizontalHeaderLabels(["启用", "科目名称", "", "排序", ""])
        self.subject_table.verticalHeader().setVisible(False)
        self.subject_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.subject_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.subject_table.setAlternatingRowColors(True)
        self.subject_table.setShowGrid(False)
        self.subject_table.verticalHeader().setDefaultSectionSize(54)
        header = self.subject_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.subject_table.setColumnWidth(0, 60)
        self.subject_table.setColumnWidth(2, 124)
        self.subject_table.setColumnWidth(3, 112)
        self.subject_table.setColumnWidth(4, 104)
        layout.addWidget(self.subject_table, 1)

        bottom = QHBoxLayout()
        self.add_subject_btn = QPushButton("添加科目")
        self.add_subject_btn.setFont(QFont("微软雅黑", 10))
        self.add_subject_btn.clicked.connect(self.add_subject)
        bottom.addWidget(self.add_subject_btn)

        self.subject_count_label = QLabel("")
        self.subject_count_label.setFont(QFont("微软雅黑", 10))
        self.subject_count_label.setStyleSheet("color: #6b7280;")
        bottom.addWidget(self.subject_count_label)
        bottom.addStretch(1)
        layout.addLayout(bottom)
        return content

    def refresh_subjects_tab(self, defer=False):
        if not hasattr(self, "subject_table"):
            return
        focused = self._focused_subject_key()
        self._updating = True
        try:
            self.subject_table.setRowCount(0)
            self.subject_rows = []
            subjects = self.subjects()
            self.subject_table.setRowCount(len(subjects))

            for row, item in enumerate(subjects):
                name = item["name"]
                enabled = bool(item.get("enabled", True))

                check = QCheckBox()
                check.setChecked(enabled)
                check.setProperty("subject", name)
                check.setProperty("kind", "enable")
                if enabled and len(active_subjects(self.config)) <= 1:
                    # 只剩一个启用科目时不让取消勾选，避免出现“没有可选科目”的情况
                    check.setEnabled(False)
                    check.setToolTip("至少需要保留一个启用的科目")
                else:
                    check.setToolTip("勾选启用该科目，取消勾选只是禁用")
                check.toggled.connect(lambda checked, n=name: self.on_subject_toggled(n, checked))
                check_wrap = QWidget()
                check_layout = QHBoxLayout(check_wrap)
                check_layout.setContentsMargins(6, 0, 0, 0)
                check_layout.addWidget(check)
                self.subject_table.setCellWidget(row, 0, check_wrap)

                icon_label = QLabel()
                pixmap = load_subject_pixmap(name, 32, self.config)
                if not pixmap.isNull():
                    icon_label.setPixmap(pixmap)
                icon_path = subject_icon_display_path(name, self.config)
                icon_label.setToolTip(f"图标：{icon_path}")
                name_label = QLabel(name)
                name_label.setFont(QFont("微软雅黑", 10, QFont.Bold if enabled else QFont.Normal))
                name_label.setToolTip(f"{name}\n文件夹：{subject_path_for(self.config, name)}\n图标：{icon_path}")
                if not enabled:
                    name_label.setStyleSheet("color: #9aa1ab;")
                name_wrap = QWidget()
                name_layout = QHBoxLayout(name_wrap)
                name_layout.setContentsMargins(0, 0, 0, 0)
                name_layout.setSpacing(6)
                name_layout.addWidget(icon_label)
                name_layout.addWidget(name_label, 1)
                self.subject_table.setCellWidget(row, 1, name_wrap)

                rename_btn = QPushButton("修改名称")
                rename_btn.setProperty("subject", name)
                rename_btn.setProperty("kind", "rename")
                rename_btn.clicked.connect(lambda _, n=name: self.rename_subject(n))
                self.subject_table.setCellWidget(row, 2, rename_btn)

                sort_wrap = QWidget()
                sort_layout = QHBoxLayout(sort_wrap)
                sort_layout.setContentsMargins(0, 0, 0, 0)
                sort_layout.setSpacing(6)
                up_btn = QPushButton("↑")
                up_btn.setFixedWidth(44)
                up_btn.setToolTip("上移")
                up_btn.setEnabled(row > 0)
                up_btn.clicked.connect(lambda _, n=name: self.move_subject(n, -1))
                down_btn = QPushButton("↓")
                down_btn.setFixedWidth(44)
                down_btn.setToolTip("下移")
                down_btn.setEnabled(row < len(subjects) - 1)
                down_btn.clicked.connect(lambda _, n=name: self.move_subject(n, 1))
                sort_layout.addWidget(up_btn)
                sort_layout.addWidget(down_btn)
                self.subject_table.setCellWidget(row, 3, sort_wrap)

                delete_btn = QPushButton("删除")
                delete_btn.setProperty("subject", name)
                delete_btn.setProperty("kind", "delete")
                delete_btn.clicked.connect(lambda _, n=name: self.delete_subject(n))
                self.subject_table.setCellWidget(row, 4, delete_btn)

                self.subject_rows.append({
                    "name": name,
                    "checkbox": check,
                    "rename": rename_btn,
                    "delete": delete_btn,
                })
        finally:
            self._updating = False

        active_count = len(active_subjects(self.config))
        self.subject_count_label.setText(
            f"已启用 {active_count} / 共 {len(self.subjects())} 个（数量不限）"
        )
        self.add_subject_btn.setEnabled(True)

        if not self.subjects():
            self.subject_count_label.setText("当前没有任何科目，请点击“添加科目”")

        self._restore_subject_focus(focused)

    def _focused_subject_key(self):
        """记录科目表里当前有焦点的控件（勾选框/按钮）属于哪个科目。"""
        try:
            widget = QApplication.focusWidget()
            if widget is None:
                return None
            subject = widget.property("subject")
            kind = widget.property("kind")
            if subject and kind:
                return (str(subject), str(kind))
        except Exception:
            pass
        return None

    def _restore_subject_focus(self, key):
        """重建表格后把焦点还给同一个科目的同一个控件，避免焦点丢失导致窗口闪烁。"""
        if not key:
            return
        for row in self.subject_rows:
            if row["name"] != key[0]:
                continue
            target = row.get(key[1])
            if target is not None:
                target.setFocus(Qt.OtherFocusReason)
            return

    def refresh_subject_views(self, defer=False):
        """重建“文件夹位置”和“科目”两个标签页的界面内容。

        重建会销毁旧的控件（勾选框、按钮），所以从控件自己的信号处理函数里调用时
        要传 defer=True，等事件循环空闲后再重建，避免控件在信号处理过程中被销毁。
        """
        self.refresh_folders_tab()
        if defer:
            self._schedule_subject_table_refresh()
        else:
            self.refresh_subjects_tab()
        self.refresh_icons_tab()

    def _schedule_subject_table_refresh(self):
        if self._refresh_pending:
            return
        self._refresh_pending = True
        QTimer.singleShot(0, self._deferred_refresh)

    def _deferred_refresh(self):
        self._refresh_pending = False
        self.refresh_subjects_tab()

    def on_subject_toggled(self, name, checked):
        if self._updating:
            return
        if not checked and len(active_subjects(self.config)) <= 1 and self._is_only_active(name):
            # 至少保留一个启用科目：把勾选恢复回去，并提示（提示延后到信号处理结束之后，
            # 避免在勾选框自己的信号里弹出模态窗口导致界面异常）
            self._updating = True
            try:
                for row in self.subject_rows:
                    if row["name"] == name:
                        row["checkbox"].setChecked(True)
            finally:
                self._updating = False
            self.refresh_subject_views(defer=True)
            self._warn_keep_one_later()
            return
        for item in self.subjects():
            if item["name"] == name:
                item["enabled"] = bool(checked)
                break
        if not self.persist():
            return
        self.notify_subjects_changed(defer=True)

    def _warn_keep_one_later(self):
        if self._keepone_warned:
            return
        self._keepone_warned = True

        def show():
            self._keepone_warned = False
            if not self.isVisible():
                return
            QMessageBox.information(
                self,
                "至少保留一个科目",
                "至少需要保留一个启用的科目，否则文件移动提示将没有可选科目。",
            )
            restore_window_soon(self)

        QTimer.singleShot(0, show)

    def _is_only_active(self, name):
        actives = active_subjects(self.config)
        return len(actives) == 1 and actives[0] == name

    def add_subject(self):
        default_name = self._suggest_subject_name()
        text = text_input_box(self, "添加科目", "请输入科目名称：", default_name)
        if text is None:
            restore_window_soon(self)
            return
        name = self._validate_new_name(text)
        if name is None:
            return

        self.config["subjects"].append({"name": name, "enabled": True})
        self.config["subject_paths"].setdefault(name, f"D:\\{name}")
        if not self.persist():
            self.config["subjects"].pop()
            return
        self.notify_subjects_changed(defer=True)
        self.tabs.setCurrentIndex(3)
        restore_window_soon(self)

    def _suggest_subject_name(self):
        """给一个没被占用的默认名（科目数量不限，所以一直往后找）。"""
        existing = set(all_subject_names(self.config))
        index = 1
        while index <= 10000:
            candidate = f"新科目{index}"
            if candidate not in existing:
                return candidate
            index += 1
        return "新科目"

    def _validate_new_name(self, raw_name):
        name = sanitize_subject_name(raw_name)
        if not name:
            QMessageBox.warning(self, "名称无效", "科目名称不能为空，也不能包含 \\ / : * ? \" < > | 等字符。")
            restore_window_soon(self)
            return None
        if name in all_subject_names(self.config):
            QMessageBox.warning(self, "名称重复", f"已经存在名为“{name}”的科目。")
            restore_window_soon(self)
            return None
        return name

    def rename_subject(self, old_name):
        text = text_input_box(self, "修改科目名称", "新的科目名称：", old_name)
        if text is None:
            restore_window_soon(self)
            return
        new_name = sanitize_subject_name(text)
        if not new_name:
            QMessageBox.warning(self, "名称无效", "科目名称不能为空，也不能包含 \\ / : * ? \" < > | 等字符。")
            restore_window_soon(self)
            return
        if new_name == old_name:
            restore_window_soon(self)
            return
        if new_name in all_subject_names(self.config):
            QMessageBox.warning(self, "名称重复", f"已经存在名为“{new_name}”的科目。")
            restore_window_soon(self)
            return

        # 改名时把原来的文件夹位置和图标都固定下来：
        # 语文 → 语 之后，文件夹还是 D:\语文，图标还是 foldericons\语文.png
        # （这段逻辑和向导共用 rename_subject_in_config，别写两套）
        if not rename_subject_in_config(self.config, old_name, new_name):
            restore_window_soon(self)
            return
        if not self.persist():
            return
        self.notify_subjects_changed(defer=True)
        restore_window_soon(self)

    def delete_subject(self, name):
        subjects = self.subjects()
        if len(subjects) <= 1:
            QMessageBox.information(self, "无法删除", "至少需要保留一个科目。")
            restore_window_soon(self)
            return
        if not confirm_box(
            self,
            "确认删除科目",
            f"确定要删除科目“{name}”吗？\n\n"
            "只会从软件的科目列表中移除，不会删除磁盘上的任何文件（夹）。\n"
            "对应的文件夹路径设置也会一并移除。",
        ):
            restore_window_soon(self)
            return

        self.config["subjects"] = [item for item in subjects if item["name"] != name]
        self.config["subject_paths"].pop(name, None)
        choices = (self.config.get("icon_settings") or {}).get("builtin")
        if isinstance(choices, dict):
            choices.pop(name, None)
        if not self.persist():
            return
        self.notify_subjects_changed(defer=True)
        restore_window_soon(self)

    def move_subject(self, name, offset):
        subjects = self.subjects()
        index = next((i for i, item in enumerate(subjects) if item["name"] == name), -1)
        target = index + offset
        if index < 0 or target < 0 or target >= len(subjects):
            return
        subjects[index], subjects[target] = subjects[target], subjects[index]
        if not self.persist():
            return
        self.notify_subjects_changed(defer=True)
        restore_window_soon(self)

    # ---------- 其他设置 ----------

    # ---------- 其他 · 背景图 ----------

    def build_background_area(self, layout):
        """“其他”最上面：修改全屏背景图（文件移动提示窗口后面那张）。"""
        layout.addWidget(self._title("背景图"))
        layout.addWidget(self._hint(
            "“文件移动提示”窗口后面的那张全屏背景图；支持 png / jpg / jpeg / bmp / "
            "gif / webp / ico / tif 等常见图片格式。\n"
            "留空或点右边的“用默认图”，就用软件目录里的 background.png。"
        ))

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)

        self.background_edit = QLineEdit(background_image_of(self.config))
        self.background_edit.setFont(QFont("微软雅黑", 10))
        self.background_edit.setPlaceholderText(default_background_image())
        self.background_edit.setToolTip("背景图片的路径")
        self.background_edit.editingFinished.connect(self.on_background_edited)

        self.background_browse_btn = QPushButton("浏览")
        self.background_browse_btn.setFixedWidth(80)
        self.background_browse_btn.setToolTip("选一张图片当背景")
        self.background_browse_btn.clicked.connect(self.browse_background)

        self.background_reset_btn = QPushButton("用默认图")
        self.background_reset_btn.setFixedWidth(96)
        self.background_reset_btn.setToolTip("改回软件目录里的 background.png（默认背景图）")
        self.background_reset_btn.clicked.connect(self.reset_background)

        row_layout.addWidget(self.background_edit, 1)
        row_layout.addWidget(self.background_browse_btn)
        row_layout.addWidget(self.background_reset_btn)
        layout.addWidget(row)

        fill_row = QHBoxLayout()
        fill_row.setSpacing(8)
        fill_label = QLabel("填充模式：")
        fill_label.setFont(QFont("微软雅黑", 10))
        self.background_fill_combo = QComboBox()
        self.background_fill_combo.setFont(QFont("微软雅黑", 10))
        self.background_fill_combo.setMinimumWidth(300)
        self.background_fill_combo.setToolTip("背景图怎么铺满屏幕；下面的缩略图就是实际效果")
        for key, text in BACKGROUND_FILL_MODES:
            self.background_fill_combo.addItem(text, key)
        self.background_fill_combo.currentIndexChanged.connect(self.on_background_fill_changed)
        fill_row.addWidget(fill_label)
        fill_row.addWidget(self.background_fill_combo)
        fill_row.addStretch(1)
        layout.addLayout(fill_row)

        brightness_row = QHBoxLayout()
        brightness_row.setSpacing(8)
        brightness_label = QLabel("亮度：")
        brightness_label.setFont(QFont("微软雅黑", 10))
        self.background_brightness_slider = QSlider(Qt.Horizontal)
        self.background_brightness_slider.setMinimum(MIN_BACKGROUND_BRIGHTNESS)
        self.background_brightness_slider.setMaximum(MAX_BACKGROUND_BRIGHTNESS)
        self.background_brightness_slider.setSingleStep(BACKGROUND_BRIGHTNESS_STEP)
        self.background_brightness_slider.setPageStep(10)
        self.background_brightness_slider.setValue(DEFAULT_BACKGROUND_BRIGHTNESS)
        self.background_brightness_slider.setMinimumWidth(300)
        self.background_brightness_slider.setToolTip(
            "背景图上那层蒙层的明暗：100% 就是原图（和直接打开图片一样），"
            "往左变暗（0% 全黑）、往右变亮（200% 全白）"
        )
        self.background_brightness_slider.valueChanged.connect(
            self.on_background_brightness_changed
        )
        self.background_brightness_value = QLabel(f"{DEFAULT_BACKGROUND_BRIGHTNESS}%")
        self.background_brightness_value.setFont(QFont("微软雅黑", 10))
        self.background_brightness_value.setFixedWidth(56)
        brightness_row.addWidget(brightness_label)
        brightness_row.addWidget(self.background_brightness_slider)
        brightness_row.addWidget(self.background_brightness_value)
        brightness_row.addStretch(1)
        layout.addLayout(brightness_row)

        # 拖动滑块时不要每一步都重画/写盘，停一下再统一处理
        self._brightness_timer = QTimer(self)
        self._brightness_timer.setSingleShot(True)
        self._brightness_timer.setInterval(150)
        self._brightness_timer.timeout.connect(self.apply_background_brightness)

        preview_row = QHBoxLayout()
        preview_row.setSpacing(10)
        self.background_preview = QLabel()
        self.background_preview.setFixedSize(BACKGROUND_PREVIEW_WIDTH, BACKGROUND_PREVIEW_HEIGHT)
        self.background_preview.setAlignment(Qt.AlignCenter)
        self.background_preview.setStyleSheet(
            "background: #f4f6fa; border: 1px solid #c9d2e0; border-radius: 6px;"
            " color: #9aa1ab;"
        )
        preview_row.addWidget(self.background_preview, 0, Qt.AlignTop)

        self.background_info_label = QLabel("")
        self.background_info_label.setFont(QFont("微软雅黑", 9))
        self.background_info_label.setStyleSheet("color: #6b7280;")
        self.background_info_label.setWordWrap(True)
        preview_row.addWidget(self.background_info_label, 1)
        layout.addLayout(preview_row)

        self.refresh_background_area()

    def on_background_brightness_changed(self, value):
        """拖动亮度滑块：先即时更新数字，停一下再重画预览、写配置。"""
        if not hasattr(self, "background_brightness_value"):
            return
        try:
            self.background_brightness_value.setText(f"{int(value)}%")
        except Exception:
            pass
        if self._updating:
            return
        self._brightness_timer.start()

    def apply_background_brightness(self):
        """亮度落定：写进配置，并让缩略图和全屏背景一起用上新亮度。"""
        if not hasattr(self, "background_brightness_slider"):
            return
        value = background_brightness_of(
            {"background_brightness": self.background_brightness_slider.value()}
        )
        if value != background_brightness_of(self.config):
            self.config["background_brightness"] = value
            if not self.persist():
                return
        else:
            self.config["background_brightness"] = value
        self.refresh_background_area()
        self._show_status(f"背景图亮度：{value}%")

    def refresh_background_area(self):
        """按配置刷新背景图输入框、填充模式、预览和说明文字。"""
        if not hasattr(self, "background_edit"):
            return
        configured = background_image_of(self.config)
        fill = background_fill_of(self.config)
        brightness = background_brightness_of(self.config)
        self._updating = True
        try:
            self.background_edit.setText(configured)
            index = self.background_fill_combo.findData(fill)
            if index >= 0:
                self.background_fill_combo.setCurrentIndex(index)
            if self.background_brightness_slider.value() != brightness:
                self.background_brightness_slider.setValue(brightness)
            self.background_brightness_value.setText(f"{brightness}%")
        finally:
            self._updating = False

        effective = resolve_background_image(self.config)
        raw = load_background_pixmap(effective)
        # 缩略图 = 先按真实屏幕尺寸渲染一遍，再等比缩小；所以预览就是实际效果
        screen_size = background_canvas_size()
        preview_size = QSize(BACKGROUND_PREVIEW_WIDTH - 2, BACKGROUND_PREVIEW_HEIGHT - 2)
        full_canvas = (
            render_background_canvas(raw, screen_size, fill, brightness=brightness)
            if screen_size else None
        )
        if full_canvas is not None:
            preview_canvas = full_canvas.scaled(
                preview_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.background_preview.setPixmap(preview_canvas)
            self.background_preview.setText("")
        else:
            preview_canvas = render_background_canvas(
                raw, preview_size, fill, brightness=brightness
            )
            if preview_canvas is not None:
                self.background_preview.setPixmap(preview_canvas)
                self.background_preview.setText("")
            else:
                # 未设置：缩略图也是全黑，并且写清楚
                black = QPixmap(preview_size)
                black.fill(QColor(0, 0, 0))
                self.background_preview.setPixmap(black)
                self.background_preview.setText("")

        if raw is None:
            self.background_info_label.setText(
                "背景图：未设置（没有找到背景图文件，提示窗口后面是全黑的）。\n"
                "点“浏览”选一张图，或把 background.png 放进软件目录。"
            )
        else:
            lines = [
                f"当前使用：{effective}",
                f"图片尺寸：{raw.width()} × {raw.height()}",
                f"填充模式：{background_fill_title(fill)}",
                f"亮度：{brightness}%" + ("（原图）" if brightness == BRIGHTNESS_NEUTRAL else ""),
            ]
            if os.path.normcase(effective) != os.path.normcase(configured):
                lines.append("（配置的这张找不到，已临时退回默认背景图）")
            elif os.path.normcase(effective) == os.path.normcase(default_background_image()):
                lines.append("（这是软件目录里的默认背景图）")
            self.background_info_label.setText("\n".join(lines))
        self.notify_background_changed()

    def on_background_fill_changed(self, _index=0):
        """换了填充模式：立即保存并重画缩略图。"""
        if self._updating or not hasattr(self, "background_fill_combo"):
            return
        key = self.background_fill_combo.currentData()
        if not key or key == background_fill_of(self.config):
            return
        self.config["background_fill"] = key
        if not self.persist():
            return
        self.refresh_background_area()
        self._show_status(f"背景图填充模式：{background_fill_title(key)}")

    def notify_background_changed(self):
        """背景图（或填充模式）改了以后，马上应用到底下那张全屏背景上。"""
        if self.monitor is None:
            return
        try:
            window = getattr(self.monitor, "background_window", None)
            if window is not None:
                window.apply_background(
                    resolve_background_image(self.config),
                    background_fill_of(self.config),
                    background_brightness_of(self.config),
                )
        except Exception:
            pass

    def on_background_edited(self):
        """手动改路径：校验格式和能不能读出来，然后保存并立即生效。"""
        if self._updating:
            return
        value = normalize_path(self.background_edit.text())
        if not value:
            # 清空 = 用软件目录里的默认背景图
            self.config["background_image"] = default_background_setting()
            if self.persist():
                self.refresh_background_area()
                self._show_status("已改回默认背景图")
            return

        if not is_supported_image(value):
            QMessageBox.warning(
                self,
                "格式不支持",
                "背景图只支持常见图片格式：png、jpg、jpeg、bmp、gif、webp、ico、tif 等。\n\n"
                + value,
            )
            restore_window_soon(self)
            self.refresh_background_area()
            return

        if not os.path.isfile(value):
            if not confirm_box(
                self, "图片不存在", f"找不到图片文件：\n{value}\n\n仍要使用这个路径吗？"
            ):
                restore_window_soon(self)
                self.refresh_background_area()
                return
            restore_window_soon(self)
        elif load_background_pixmap(value) is None:
            QMessageBox.warning(self, "图片打不开", f"这个文件没法当作图片读取：\n{value}")
            restore_window_soon(self)
            self.refresh_background_area()
            return

        if os.path.normcase(value) == os.path.normcase(background_image_of(self.config)):
            self.refresh_background_area()
            return
        self.config["background_image"] = value
        if not self.persist():
            return
        self.refresh_background_area()
        self._show_status("背景图已更新")

    def browse_background(self):
        current = background_image_of(self.config)
        start = current if os.path.isfile(current) else str(APP_DIR)
        chosen, _selected_filter = QFileDialog.getOpenFileName(
            self, "选择背景图", start, IMAGE_FILE_FILTER
        )
        restore_window_soon(self)
        if not chosen:
            return
        self.background_edit.setText(normalize_path(chosen))
        self.on_background_edited()

    def reset_background(self):
        """改回软件目录里的 background.png。"""
        if os.path.normcase(background_image_of(self.config)) == os.path.normcase(
            default_background_image()
        ):
            self.refresh_background_area()
            self._show_status("现在用的就是默认背景图")
            return
        self.config["background_image"] = default_background_setting()
        if not self.persist():
            return
        self.refresh_background_area()
        self._show_status("已恢复默认背景图")

    def build_other_tab(self):
        content, layout = self._content_layout()
        self.build_background_area(layout)

        layout.addWidget(self._hline())
        layout.addWidget(self._title("管理员密码"))

        self.password_checkbox = QCheckBox("启用管理员密码")
        self.password_checkbox.setFont(QFont("微软雅黑", 11))
        self.password_checkbox.setChecked(password_enabled(self.config))
        self.password_checkbox.toggled.connect(self.on_password_toggled)
        layout.addWidget(self.password_checkbox)

        self.scope_box = QWidget()
        scope_layout = QVBoxLayout(self.scope_box)
        scope_layout.setContentsMargins(24, 2, 0, 2)
        scope_layout.setSpacing(4)
        scope_label = QLabel("密码作用范围")
        scope_label.setFont(QFont("微软雅黑", 10, QFont.Bold))
        scope_layout.addWidget(scope_label)

        self.scope_boxes = {}
        scopes = self.config["password"].get("scopes", {})
        for key, text in PASSWORD_SCOPES:
            box = QCheckBox(text)
            box.setFont(QFont("微软雅黑", 10))
            box.setChecked(bool(scopes.get(key, True)))
            box.toggled.connect(lambda checked, k=key: self.on_scope_toggled(k, checked))
            scope_layout.addWidget(box)
            self.scope_boxes[key] = box
        layout.addWidget(self.scope_box)

        password_btn_row = QHBoxLayout()
        self.password_btn = QPushButton("设置管理员密码" if not password_enabled(self.config) else "修改管理员密码")
        self.password_btn.setFont(QFont("微软雅黑", 10))
        self.password_btn.clicked.connect(self.change_password)
        password_btn_row.addWidget(self.password_btn)
        password_btn_row.addStretch(1)
        layout.addLayout(password_btn_row)

        layout.addWidget(self._hline())
        layout.addWidget(self._title("忽略文件"))
        ignore_btn = QPushButton("设置忽略文件")
        ignore_btn.setFont(QFont("微软雅黑", 10))
        ignore_btn.setToolTip("编辑 ignore.txt：列出的文件（夹）不会被要求移动")
        ignore_btn.clicked.connect(self.open_ignore_settings)
        layout.addWidget(ignore_btn, alignment=Qt.AlignLeft)

        layout.addWidget(self._hline())
        layout.addWidget(self._title("软件日志"))
        self.logging_checkbox = QCheckBox("记录软件日志（保存在软件目录的 log 文件夹）")
        self.logging_checkbox.setFont(QFont("微软雅黑", 11))
        self.logging_checkbox.setChecked(log_enabled(self.config))
        self.logging_checkbox.setToolTip(
            "记录新文件、移动结果、报错等信息，只保存在本机；出问题时方便查看和上报")
        self.logging_checkbox.toggled.connect(self.on_logging_toggled)
        layout.addWidget(self.logging_checkbox)

        log_row = QHBoxLayout()
        self.view_log_btn = QPushButton("查看软件日志")
        self.view_log_btn.setFont(QFont("微软雅黑", 10))
        self.view_log_btn.setToolTip("按日期 / 类型查看日志，也可以打开日志文件夹")
        self.view_log_btn.clicked.connect(self.open_log_window)
        log_row.addWidget(self.view_log_btn)
        log_row.addStretch(1)
        layout.addLayout(log_row)

        layout.addWidget(self._hline())
        layout.addWidget(self._title("恢复"))
        reset_row = QHBoxLayout()
        reset_btn = QPushButton("恢复默认设置")
        reset_btn.setFont(QFont("微软雅黑", 10))
        reset_btn.setToolTip("把科目、文件夹位置、图标、密码等全部设置恢复为出厂状态")
        reset_btn.clicked.connect(self.reset_all_settings)
        reset_row.addWidget(reset_btn)
        reset_row.addStretch(1)
        layout.addLayout(reset_row)

        layout.addWidget(self._hline())
        layout.addWidget(self._title("程序"))
        program_row = QHBoxLayout()
        open_dir_btn = QPushButton("打开软件目录")
        open_dir_btn.setFont(QFont("微软雅黑", 10))
        open_dir_btn.clicked.connect(self.open_app_dir)
        exit_btn = QPushButton("退出程序")
        exit_btn.setFont(QFont("微软雅黑", 10))
        exit_btn.clicked.connect(self.exit_program)
        program_row.addWidget(open_dir_btn)
        program_row.addWidget(exit_btn)
        program_row.addStretch(1)
        layout.addLayout(program_row)

        layout.addStretch(1)
        return self._wrap_scroll(content)

    def on_logging_toggled(self, checked):
        """日志开关（设置 → 其他 → 软件日志）。"""
        if self._updating:
            return
        enabled = bool(checked)
        self.config["logging_enabled"] = enabled
        self.persist(silent=True)
        if enabled:
            log_info("已开启软件日志（设置）", self.config)
        else:
            log_info("已关闭软件日志（设置）", self.config)
        self.status_label.setText("已开启软件日志" if enabled else "已关闭软件日志")
        QTimer.singleShot(4000, self._reset_status_text)
        restore_window_soon(self)

    def open_log_window(self):
        """弹窗查看日志（和“打开使用说明”一样是软件内的窗口）。"""
        existing = getattr(self, "log_window", None)
        if existing is not None:
            try:
                if existing.isVisible():
                    existing.reload()
                    restore_window_soon(existing)
                    return existing
            except RuntimeError:
                self.log_window = None
        window = LogWindow(self)
        self.log_window = window
        window.show()
        restore_window_soon(window)
        return window

    def reset_all_settings(self):
        """恢复默认设置：重写 config.json（科目、路径、图标、密码等全部回默认值）。"""
        confirmed = confirm_box(
            self,
            "确认恢复默认设置",
            "将把以下内容全部恢复为默认值并重写 config.json：\n"
            "    科目列表（语文、数学……其他，全部启用）\n"
            "    各科文件夹位置（D:\\科目名）\n"
            "    图标目录（程序目录下的 foldericons）\n"
            "    桌面目录（重新自动识别当前用户的桌面）\n"
            "    识别模式（实时模式，检测间隔回到当前版本的间隔）\n"
            "    管理员密码（关闭）、开机自启动等\n\n"
            "磁盘上的文件不会被删除。确定要恢复吗？",
        )
        restore_window_soon(self)
        if not confirmed:
            return
        log_info("恢复默认设置：重建 config.json")
        # 重建一份默认配置：科目、路径、图标目录、桌面目录都会回到默认值
        self.config = load_config()
        # 图标设置整块换成出厂默认（里面会把软件目录 foldericons 里已有的同名图标
        # 认下来写进“软件内图标”；没有 foldericons 或没有同名图标就留空 = 未设置）
        self.config["subjects"] = default_subject_records()
        self.config["subject_paths"] = default_subject_paths()
        self.config["icon_settings"] = default_icon_settings()
        self.config["desktop_paths"] = default_desktop_paths()
        self.config["scan_mode"] = DEFAULT_SCAN_MODE
        self.config["scan_interval_ms"] = DEFAULT_SCAN_INTERVAL_MS
        self.config["schedule_times"] = []
        self.config["organize_on_start"] = False
        self.config["clock_source"] = DEFAULT_CLOCK_SOURCE
        self.config["network_time_server"] = DEFAULT_NTP_SERVER
        self.config["ntp_interval_minutes"] = DEFAULT_NTP_INTERVAL_MINUTES
        self.config["background_image"] = default_background_setting()
        self.config["background_fill"] = DEFAULT_BACKGROUND_FILL
        self.config["background_brightness"] = DEFAULT_BACKGROUND_BRIGHTNESS
        self.config["password"] = {
            "enabled": False,
            "hash": hash_password(DEFAULT_PASSWORD),
            "scopes": {scope: True for scope, _ in PASSWORD_SCOPES},
        }
        self.config["check_autostart_on_start"] = True
        if not self.persist():
            return

        # 重新读一次，拿到 load_config 补全后的默认结构
        self.config = load_config()
        # 界面回填默认值
        for key, edit in self.icon_rows.items():
            self._updating = True
            edit.setText(self.config["icon_settings"].get(key, ""))
            self._updating = False
        if hasattr(self, "autostart_check_checkbox"):
            self._updating = True
            self.autostart_check_checkbox.setChecked(True)
            self._updating = False
        self.refresh_password_scope_state()
        self.refresh_desktop_tab()
        self.refresh_scan_mode_state()
        self.refresh_subject_views()
        self.notify_subjects_changed(defer=True)
        self.notify_desktop_paths_changed()
        self.notify_scan_settings_changed()
        self.status_label.setText("已恢复默认设置")
        QTimer.singleShot(4000, self._reset_status_text)
        restore_window_soon(self)

    def refresh_password_scope_state(self):
        if not hasattr(self, "password_checkbox"):
            return
        enabled = password_enabled(self.config)
        self._updating = True
        try:
            self.password_checkbox.setChecked(enabled)
            self.scope_box.setEnabled(enabled)
            self.password_btn.setText("修改管理员密码" if enabled else "设置管理员密码")
        finally:
            self._updating = False

    def on_password_toggled(self, checked):
        if self._updating:
            return
        if checked:
            # 从无到有：先设置密码，取消勾选则不写入
            dialog = AdminPasswordDialog(self)
            if dialog.exec_() != QDialog.Accepted:
                self._updating = True
                self.password_checkbox.setChecked(False)
                self._updating = False
                restore_window_soon(self)
                return
            self.config = load_config()
            self.config["password"]["enabled"] = True
            for key, _ in PASSWORD_SCOPES:
                self.config["password"]["scopes"][key] = True
            self.persist()
        else:
            if not self.gate("open", "请输入管理员密码以关闭密码保护："):
                self._updating = True
                self.password_checkbox.setChecked(True)
                self._updating = False
                restore_window_soon(self)
                return
            self.config["password"]["enabled"] = False
            self.persist()
        self.refresh_password_scope_state()
        restore_window_soon(self)

    def on_scope_toggled(self, key, checked):
        if self._updating:
            return

        if not checked and password_enabled(self.config):
            # 勾选作用范围不需要密码，取消勾选需要验证管理员密码。
            # 这里直接用 ask_admin_password，不走 gate()，
            # 否则会被刚要关掉的那个范围本身挡住（等于不用验证）。
            label = dict(PASSWORD_SCOPES).get(key, key)
            if not ask_admin_password(
                self, scope=key, reason=f"请输入管理员密码以取消“{label}”范围："
            ):
                self._updating = True
                try:
                    box = self.scope_boxes.get(key)
                    if box is not None:
                        box.setChecked(True)
                finally:
                    self._updating = False
                restore_window_soon(self)
                return

        self.config["password"]["scopes"][key] = bool(checked)
        self.persist(silent=True)

    def change_password(self):
        dialog = AdminPasswordDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.config = load_config()
            self.refresh_password_scope_state()
        restore_window_soon(self)

    def open_ignore_settings(self):
        # 这里打开的是软件内部的编辑窗口（不是 txt 文件），
        # 所以不要求先处理完待移动文件；只有开了密码并在作用范围内才验证。
        if not self.gate("ignore", "请输入管理员密码以设置忽略文件："):
            return
        dialog = IgnoreSettingsDialog(self, on_saved=self.on_ignore_saved)
        dialog.exec_()
        restore_window_soon(self)

    def on_ignore_saved(self):
        if self.monitor is not None:
            try:
                self.monitor.load_ignore_list()
                self.monitor.update_known_files_for_all()
            except Exception:
                pass

    def exit_program(self):
        if not self.gate("exit", "请输入管理员密码以退出程序："):
            return
        QApplication.quit()


# ---------------- 桌面监控 ----------------

class DesktopMonitor(QObject):
    # 定时/启动整理跑完时发一次（参数是触发原因），托盘用来提示
    organize_finished = pyqtSignal(str)

    def __init__(self, test_dir=None):
        super().__init__()
        self.test_dir = test_dir
        self.test_dest_root = None
        self.config = load_config()
        if test_dir:
            test_path = Path(test_dir).resolve()
            self.desktop_paths = [str(test_path)]
            self.test_dest_root = test_path.parent / (test_path.name + "_目标")
            self.subject_paths = self._test_subject_paths()
        else:
            self.desktop_paths = desktop_paths_of(self.config)
            self.subject_paths = active_subject_paths(self.config)

        self.valid_desktop_paths = []
        self.known_files = {}
        self.ignore_files = set()
        self.ignore_folders = set()
        self.ignore_scoped = {}
        self.load_ignore_list()

        # 识别模式与时钟
        self.scan_mode = DEFAULT_SCAN_MODE
        self.scan_interval_ms = DEFAULT_SCAN_INTERVAL_MS
        self.schedule_times = []
        self.organize_on_start = False
        self.clock_source = DEFAULT_CLOCK_SOURCE
        self.ntp_server = DEFAULT_NTP_SERVER
        self.ntp_interval_minutes = DEFAULT_NTP_INTERVAL_MINUTES
        # 定时/启动整理的状态
        self.organize_active = False
        self.organize_queue = []
        self.organize_index = -1
        self.organize_path = None
        self.organize_reason = ""
        self.last_scan_found = True
        self.schedule_fired = set()

        for path in self.desktop_paths:
            if os.path.isdir(path):
                self.valid_desktop_paths.append(path)
                self.known_files[path] = set()

        if not self.valid_desktop_paths and not self._recover_desktop_paths():
            self.show_error("错误", "未找到桌面目录，程序将退出。")
            sys.exit(1)

        for desktop_path in self.valid_desktop_paths:
            self.update_known_files(desktop_path)

        self.background_window = BackgroundWindow()
        self.waiting_hint = CopyWaitHint()

        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(timer_interval_ms(DEFAULT_SCAN_INTERVAL_MS))
        self.scan_timer.timeout.connect(self.scan_once)

        # 整理过程中用来看“这个目录是不是已经整理干净了”
        self.organize_watch_timer = QTimer(self)
        self.organize_watch_timer.setInterval(ORGANIZE_WATCH_MS)
        self.organize_watch_timer.timeout.connect(self.check_organize_progress)

        # 定时模式：每秒看一眼是不是到了时间点
        self.schedule_timer = QTimer(self)
        self.schedule_timer.setInterval(1000)
        self.schedule_timer.timeout.connect(self.check_schedule)

        self.stability_timer = QTimer(self)
        self.stability_timer.setInterval(STABILITY_TICK_MS)
        self.stability_timer.timeout.connect(self.on_stability_tick)

        self.focus_watchdog = QTimer(self)
        self.focus_watchdog.setInterval(800)
        self.focus_watchdog.timeout.connect(self.ensure_prompt_focus)

        self.pending_paths = []
        self.pending_set = set()
        self.busy = False
        self.current_path = None
        self.current_desktop = None
        self.current_selector = None
        self.reset_stability_state()

    def start(self):
        self.apply_scan_settings()
        self.focus_watchdog.start()
        if self.organize_on_start and self.scan_mode != "realtime":
            QTimer.singleShot(
                ORGANIZE_ON_START_DELAY_MS,
                lambda: self.start_organize_run("启动软件时整理"),
            )

    def apply_scan_settings(self):
        """按配置里的识别模式调整检测定时器。

        实时模式：按“检测间隔”一直检测；
        定时/手动模式：平时不做时刻检测，只在校时/到点时整理。
        """
        self.config = load_config()
        self.scan_mode = scan_mode_of(self.config)
        self.scan_interval_ms = scan_interval_ms_of(self.config)
        self.schedule_times = schedule_times_of(self.config)
        self.organize_on_start = organize_on_start_of(self.config)
        self.clock_source = clock_source_of(self.config)
        self.ntp_server = ntp_server_of(self.config)
        self.ntp_interval_minutes = ntp_interval_minutes_of(self.config)
        try:
            clock_service().configure(
                self.clock_source, self.ntp_server, self.ntp_interval_minutes
            )
        except Exception:
            pass

        if self.organize_active:
            # 正在整理：整理完会自动回到模式对应的状态
            return
        if self.scan_mode == "realtime":
            self.scan_timer.setInterval(timer_interval_ms(self.scan_interval_ms))
            self.scan_timer.start()
            self.schedule_timer.stop()
        else:
            self.scan_timer.stop()
            if self.scan_mode == "schedule":
                self.schedule_timer.start()
            else:
                self.schedule_timer.stop()

    def current_time(self):
        """当前的“软件时间”：系统时间或网络时间。"""
        try:
            return clock_service().now()
        except Exception:
            return datetime.datetime.now()

    # ---------- 定时触发 ----------

    def check_schedule(self):
        """定时模式：到了设定的时间点就开始整理。

        如果这一刻已经在整理（例如刚点过托盘“立即整理”，或者上一次整理还没结束），
        就把这个时间点记成“已经处理过”，不再重复跑一遍，也不会报错。
        """
        if self.scan_mode != "schedule":
            return
        if not self.schedule_times:
            return
        now = self.current_time()
        day = now.strftime("%Y-%m-%d")
        # 只保留今天的触发记录，避免集合一直长大
        self.schedule_fired = {item for item in self.schedule_fired if item[0] == day}
        hour_minute = now.strftime("%H:%M")
        for point in self.schedule_times:
            if point != hour_minute:
                continue
            mark = (day, point)
            if mark in self.schedule_fired:
                continue
            self.schedule_fired.add(mark)
            if self.organize_active:
                # 正在整理中：桌面本来就在被整理，这一次时间点算已经完成
                return
            self.start_organize_run(f"定时整理 {point}")
            return

    # ---------- 逐个桌面目录整理 ----------

    def start_organize_run(self, reason=""):
        """开始一轮整理：按桌面目录顺序，一个整理干净了再整理下一个。

        返回 True 表示这次真的开始了；已经在整理、或没有可用目录时返回 False
        （调用方用它来决定要不要提示一句，不抛异常）。
        """
        if self.organize_active or not self.valid_desktop_paths:
            return False
        self.organize_queue = list(self.valid_desktop_paths)
        self.organize_index = 0
        self.organize_path = self.organize_queue[0]
        self.organize_reason = reason or "整理桌面"
        self.organize_active = True
        self.last_scan_found = True
        self.scan_timer.setInterval(ORGANIZE_TICK_MS)
        self.scan_timer.start()
        self.organize_watch_timer.start()
        self.scan_once()
        return True

    def check_organize_progress(self):
        """整理过程中：一个目录扫不到需要整理的文件了，就换下一个。"""
        if not self.organize_active:
            return
        if self.busy or self.pending_paths or self.last_scan_found:
            return
        self._advance_organize()

    def _advance_organize(self):
        if not self.organize_active:
            return
        self.organize_index += 1
        while self.organize_index < len(self.organize_queue):
            path = self.organize_queue[self.organize_index]
            if path in self.valid_desktop_paths:
                self.organize_path = path
                self.last_scan_found = True
                self.scan_once()
                return
            self.organize_index += 1
        self.finish_organize_run()

    def finish_organize_run(self):
        reason = self.organize_reason
        self.organize_active = False
        self.organize_queue = []
        self.organize_index = -1
        self.organize_path = None
        self.organize_reason = ""
        self.last_scan_found = True
        self.organize_watch_timer.stop()
        self.apply_scan_settings()
        try:
            self.organize_finished.emit(reason)
        except Exception:
            pass

    def load_ignore_list(self):
        self.ignore_files, self.ignore_folders, self.ignore_scoped = parse_ignore_entries()

    def update_known_files_for_all(self):
        """忽略列表变化后，把已被忽略的条目补进已知文件，避免它们再次弹出提示。"""
        for desktop_path in self.valid_desktop_paths:
            self.update_known_files(desktop_path)

    def _test_subject_paths(self):
        """--test 模式：用配置里的科目名，但目标目录放在临时目录旁边。"""
        return {name: str(self.test_dest_root / name) for name in active_subjects(self.config)}

    def _recover_desktop_paths(self):
        """配置里的桌面目录一个都用不了时，退回自动识别到的可用目录。

        多用户桌面、移动硬盘里的桌面暂时接不上时，配置先留着；
        这里保证软件不会因为一个路径接不上就直接退出，
        并把退回的目录写回配置，避免下次启动又对不上。
        返回 True 表示已经拿到可用的目录。
        """
        if self.test_dir:
            return False
        available = [path for path in default_desktop_paths() if os.path.isdir(path)]
        if not available:
            return False
        self.desktop_paths = available
        for path in available:
            if path not in self.valid_desktop_paths:
                self.valid_desktop_paths.append(path)
                self.known_files[path] = set()
        try:
            self.config = load_config()
            set_desktop_paths(self.config, available)
            commit_config(self.config)
        except Exception:
            pass
        try:
            QMessageBox.warning(
                None,
                "桌面目录不可用",
                "配置里的桌面目录都找不到了，已改回自动识别到的桌面目录：\n"
                + "\n".join(available),
            )
        except Exception:
            pass
        return True

    def refresh_subject_paths(self):
        """设置里改过科目或路径后，立即同步监控使用的目标目录。"""
        self.config = load_config()
        if self.test_dir:
            self.subject_paths = self._test_subject_paths()
            return
        self.subject_paths = active_subject_paths(self.config)

    def refresh_desktop_paths(self):
        """设置里改过桌面目录后，立即同步要扫描的目录（不用重启软件）。

        新增的目录会被纳入扫描；被删掉的目录会停止扫描，
        它的历史快照也会一起清掉，不会影响其它目录。
        """
        if self.test_dir:
            return
        self.config = load_config()
        self.desktop_paths = desktop_paths_of(self.config)
        valid = [path for path in self.desktop_paths if os.path.isdir(path)]
        for path in valid:
            self.known_files.setdefault(path, set())
        for path in list(self.known_files):
            if path not in valid:
                self.known_files.pop(path, None)
        self.valid_desktop_paths = valid
        # 桌面目录变了，按目录分组的忽略规则要重新匹配一次
        self.load_ignore_list()
        for path in valid:
            self.update_known_files(path)

    def is_ignored(self, item_path):
        """按 ignore.txt 规则判断。

        规则分两档：“通用”条目对所有桌面目录生效，带目录分组的条目
        只对它自己那个桌面目录生效（这样可以“在 A 桌面忽略、在 B 桌面照常整理”）。
        条目末尾带反斜杠才是文件夹，否则只匹配文件。
        """
        name = os.path.basename(item_path)
        if not name:
            return False
        try:
            is_dir = os.path.isdir(item_path)
        except OSError:
            is_dir = False

        checks = [(self.ignore_files, self.ignore_folders)]
        try:
            parent = os.path.dirname(os.path.abspath(item_path))
            scoped = self.ignore_scoped.get(ignore_scope_key(parent))
        except Exception:
            scoped = None
        if scoped:
            checks.append(scoped)

        for files, folders in checks:
            if is_dir:
                if name in folders:
                    return True
            elif name in files:
                return True
        return False

    def update_known_files(self, desktop_path):
        if not desktop_path:
            return
        try:
            for item in os.listdir(desktop_path):
                item_path = os.path.join(desktop_path, item)
                if (
                    item.startswith(".")
                    or item.lower() in ["desktop.ini", "回收站", "此电脑", "recycle.bin", "system volume information"]
                    or item.endswith(".lnk")
                    or item.endswith(".url")
                    or self.is_hidden_file(item_path)
                    or self.is_ignored(item_path)
                ):
                    self.known_files[desktop_path].add(item)
        except Exception:
            pass

    def is_hidden_file(self, filepath):
        try:
            filename = os.path.basename(filepath).lower()
            system_files = ["desktop.ini", "thumbs.db", "$recycle.bin", "system volume information"]
            if filename in system_files:
                return True
            try:
                import win32api
                import win32con

                attributes = win32api.GetFileAttributes(filepath)
                return bool(attributes & (win32con.FILE_ATTRIBUTE_HIDDEN | win32con.FILE_ATTRIBUTE_SYSTEM))
            except ImportError:
                import stat

                file_stat = os.stat(filepath)
                return bool(file_stat.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
        except Exception:
            return False

    def scan_desktop(self, desktop_path):
        if not desktop_path:
            return None
        try:
            new_files = []
            for item in os.listdir(desktop_path):
                item_path = os.path.join(desktop_path, item)
                if (
                    item in self.known_files[desktop_path]
                    or item.startswith(".")
                    or item.lower() in ["desktop.ini", "回收站", "此电脑", "recycle.bin", "system volume information"]
                    or item.endswith(".lnk")
                    or item.endswith(".url")
                    or self.is_ignored(item_path)
                    or self.is_hidden_file(item_path)
                ):
                    continue
                new_files.append(item_path)
            return new_files
        except Exception:
            return None

    def _desktop_of(self, path):
        for desktop_path in self.valid_desktop_paths:
            try:
                if os.path.commonpath([desktop_path, path]) == os.path.normcase(desktop_path):
                    return desktop_path
            except ValueError:
                continue
        return self.valid_desktop_paths[0] if self.valid_desktop_paths else None

    def active_scan_paths(self):
        """这一次要扫哪些桌面目录。

        整理过程中只扫“正在整理的那一个”（整理完一个再整下一个）；
        实时模式扫全部；定时/手动模式平时不扫（不做时刻检测）。
        """
        if self.organize_active:
            return [self.organize_path] if self.organize_path else []
        if self.scan_mode == "realtime":
            return list(self.valid_desktop_paths)
        return []

    def scan_once(self):
        found = False
        try:
            for desktop_path in self.active_scan_paths():
                new_files = self.scan_desktop(desktop_path)
                if not new_files:
                    continue
                found = True
                for file_path in new_files:
                    if file_path not in self.pending_set and file_path != self.current_path:
                        self.pending_paths.append(file_path)
                        self.pending_set.add(file_path)
                        log_info(f"桌面“{desktop_path}”发现新文件："
                                 f"{os.path.basename(file_path)}\n"
                                 f"完整路径：{file_path}")
        except Exception:
            # 扫描出错时当成“还有文件要整理”，别误判成整理完了
            found = True
        self.last_scan_found = found
        self.handle_next_pending()

    def handle_next_pending(self):
        if self.busy or not self.pending_paths:
            return
        path = self.pending_paths.pop(0)
        self.pending_set.discard(path)
        self.busy = True
        self.current_path = path
        self.current_desktop = self._desktop_of(path)
        self.reset_stability_state()
        self.background_window.show_full()
        self.waiting_hint.show_hint("正在检测文件状态，请稍等...")
        self.stability_timer.start()

    def reset_stability_state(self):
        """开始检测一个新条目：把“复制识别”的状态清零。"""
        self.last_snapshot = None
        self.copy_seen = False
        self.window_seen = False
        self.stable_count = 0
        self.missing_count = 0
        self.wait_ticks = 0
        self.change_ticks = 0
        self.growth_ticks = 0
        self.quiet_lock_ticks = 0
        self.unreadable_ticks = 0

    def on_stability_tick(self):
        if not self.busy or not self.current_path:
            return
        path = self.current_path
        if not os.path.exists(path):
            self.missing_count += 1
            if self.missing_count >= 3:
                self.finish_waiting()
            return

        self.missing_count = 0
        self.wait_ticks += 1

        # 兜底：连续很久“大小/文件数”都没变过，才认为卡住了。
        # 真在复制时大小会一直涨（growth_ticks 会被刷新），所以大文件想等多久都行。
        if (self.wait_ticks - self.growth_ticks) >= MAX_NO_PROGRESS_TICKS:
            self.show_selector(path)
            return

        snapshot, newest_files = inspect_item(path)
        detected, percent = copy_window_status()
        in_use = files_in_use(newest_files[:IN_USE_CHECK_LIMIT])
        if snapshot is not None:
            self.unreadable_ticks = 0
            if self.last_snapshot is None:
                # 第一次拿到状态：还不知道有没有在变，所以先不算“有活动”，
                # 这样已经复制完的文件只会提示“正在检测”（不会误报“正在复制”）
                changed = False
                self.growth_ticks = self.wait_ticks
            else:
                changed = snapshot != self.last_snapshot
                # 大小或文件数变了 = 确实在往桌面写东西（这种就一直等下去）
                if snapshot[:2] != self.last_snapshot[:2]:
                    self.growth_ticks = self.wait_ticks
            self.last_snapshot = snapshot
        else:
            # 读不到状态（权限、被独占导致遍历失败）：先等两秒，之后不再当成“在复制”
            self.unreadable_ticks += 1
            changed = self.unreadable_ticks < UNREADABLE_GRACE_TICKS

        if changed:
            self.change_ticks = self.wait_ticks
            self.quiet_lock_ticks = 0
        elif in_use:
            self.quiet_lock_ticks += 1
        else:
            self.quiet_lock_ticks = 0

        # 一直被独占占用、内容却一点没变（比如文件夹里有正在运行的 exe、
        # 被杀毒/网盘占着的文件）：当成“只是被占用”，不算还在复制
        if self.quiet_lock_ticks >= LOCK_GRACE_TICKS:
            in_use = False
        # 复制窗口挂了很久、内容却一直没变：多半不是这个文件（夹）的复制
        if detected and (self.wait_ticks - self.change_ticks) >= STALE_WINDOW_TICKS:
            detected = False

        if detected:
            self.window_seen = True
        # 只有“内容真的在变”或“出现复制窗口”才算看到复制，
        # 光是被占用不足以说“文件正在复制”
        if changed or detected:
            self.copy_seen = True

        if changed or detected or in_use:
            self.stable_count = 0
        else:
            self.stable_count += 1

        # 复制窗口还在（例如“正在复制…已完成 xx%”）就继续等，窗口消失后再做很短的稳定确认
        if detected:
            text = "文件正在复制到桌面，请稍等..."
            if percent is not None:
                text += f"（已完成 {percent}%）"
            self.waiting_hint.show_hint(text)
            return

        required_ticks = self._required_ticks(path)
        if self.stable_count < required_ticks:
            if self.copy_seen:
                text = "文件正在复制到桌面，请稍等..."
            else:
                text = "正在检测文件状态，请稍等..."
            self.waiting_hint.show_hint(text)
            return

        self.show_selector(path)

    def _required_ticks(self, path):
        """按已观察到的信号决定还需要连续稳定多少个 250ms 才认为复制结束。"""
        if os.path.isdir(path):
            if self.window_seen:
                return 6      # 1.5 秒：复制窗口已消失，可以较快确认
            if self.copy_seen:
                return 12     # 3.0 秒：没有复制窗口，给多文件之间的间隔留余量
            if self.last_snapshot is not None and self.last_snapshot[1] == 0:
                return 24     # 6.0 秒：空文件夹，可能刚刚开始复制
            return 8          # 2.0 秒：没有活动也要留出“第一批文件还没落盘”的余量
        if self.window_seen:
            return 3          # 0.75 秒
        if self.copy_seen:
            return 6          # 1.5 秒
        return 2              # 0.5 秒

    def show_selector(self, path):
        self.stability_timer.stop()
        selector = SubjectSelector(path, self.background_window, self, self.subject_paths)
        self.current_selector = selector
        selector.show()
        self.waiting_hint.hide()
        restore_window(selector)
        QApplication.processEvents()
        selector.exec_()
        self.current_selector = None
        # 选择窗口期间桌面可能发生变化（例如“撤销”把文件移回桌面），
        # 重新采集一次桌面快照，这样刚回到桌面的文件会立刻被重新发现。
        self.refresh_desktop_snapshot()
        self.finish_waiting()

    def refresh_desktop_snapshot(self):
        """重新采集桌面上的已知文件（不触发提示）。"""
        for desktop_path in self.valid_desktop_paths:
            self.known_files[desktop_path] = set()
            self.update_known_files(desktop_path)

    def ensure_prompt_focus(self):
        """设置/密码等模态窗口关闭后，把焦点和置顶还给选择窗口。"""
        selector = self.current_selector
        if selector is None or not selector.isVisible():
            return
        if selector.isActiveWindow():
            return
        if QApplication.activeModalWidget() is not None:
            return

        # 还有其它可见的顶层窗口（设置、文件选择框、消息框、托盘菜单等）时不要抢焦点
        for widget in QApplication.topLevelWidgets():
            if widget is selector or widget is self.background_window or widget is self.waiting_hint:
                continue
            if widget.isVisible():
                return

        restore_window_soon(selector)

    def finish_waiting(self):
        self.waiting_hint.hide()
        self.stability_timer.stop()
        self.background_window.hide()
        self.current_selector = None
        self.current_path = None
        self.current_desktop = None
        self.reset_stability_state()
        self.busy = False
        self.handle_next_pending()

    def show_error(self, title, message):
        msg_box = QMessageBox()
        msg_box.setWindowTitle(title)
        msg_box.setText(message)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.exec_()


# ---------------- 文件夹修复工具窗口 ----------------

FIX_LOG_STATUS_MARKS = {"ok": "✓", "skip": "–", "fail": "✗"}


class FolderFixThread(QThread):
    """按“科目”里的顺序，一个一个修文件夹。

    每个科目都按同一套顺序做：文件夹（创建/重新创建）→ 文件夹图标 →
    桌面快捷方式 → 快速访问 → 开始菜单。做完一个再下一个，顺序不会乱。
    """

    subject_done = pyqtSignal(int, str, list)   # 第几个、科目名、每一步的结果
    log_line = pyqtSignal(str)
    all_done = pyqtSignal(dict)
    def __init__(self, subjects, config, options, desktop_path=None, parent=None):
        super().__init__(parent)
        self.subjects = list(subjects or [])
        self.config = dict(config or {})
        self.options = dict(options or {})
        self.desktop_path = desktop_path
        self.cancelled = False

    def cancel(self):
        self.cancelled = True

    def run(self):
        # win32com 建快捷方式、调资源管理器的固定命令，都要先在这个线程里初始化 COM
        pythoncom = None
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except Exception:
            pythoncom = None
        summary = {"total": len(self.subjects), "done": 0, "ok": 0, "skip": 0,
                   "fail": 0, "failures": []}
        try:
            for index, subject in enumerate(self.subjects):
                if self.cancelled:
                    break
                try:
                    results = fix_one_subject(subject, self.config, self.options,
                                              self.desktop_path)
                except Exception as exc:
                    results = [fix_result("folder", "fail", f"出错了：{exc}")]
                for item in results:
                    status = item.get("status")
                    if status == "ok":
                        summary["ok"] += 1
                    elif status == "fail":
                        summary["fail"] += 1
                        summary["failures"].append(
                            f"{subject} · {item['title']}：{item['message']}"
                        )
                    else:
                        summary["skip"] += 1
                summary["done"] = index + 1
                self.subject_done.emit(index, subject, results)
        finally:
            if pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
        self.all_done.emit(summary)


class FolderFixWindow(QDialog):
    """文件夹修复工具：单独窗口，托盘右键菜单和设置里都能打开。

    能干的事：按科目顺序创建 / 重新创建学科文件夹、重写文件夹图标、
    在桌面放学科文件夹快捷方式、把学科文件夹固定到“快速访问”和“开始”屏幕。
    """

    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.config = config or load_config()
        self.thread = None
        self.subject_rows = []
        self._multi_desktop = False

        self.setWindowTitle("文件夹修复工具")
        self.setWindowModality(Qt.ApplicationModal)
        self.setWindowFlags(
            Qt.Window | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint
            | Qt.WindowCloseButtonHint | Qt.WindowMinMaxButtonsHint
        )
        apply_window_icon_from(self, FIX_FOLDER_ICON_NAMES)

        screen = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(760, 600)
        self.resize(min(900, max(600, screen.width() - 60)),
                    min(780, max(540, screen.height() - 80)))

        self.build_ui()
        self.reload_subjects()

    # ---------- 界面 ----------

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(10)

        hint = QLabel(
            "按“科目”标签页里的顺序，一个科目一个科目地做，做完一个再做下一个。\n"
            "“重新创建”会先把这个文件夹里的全部内容删掉（会先问你一次），请看清楚再勾。"
        )
        hint.setWordWrap(True)
        hint.setFont(QFont("微软雅黑", 10))
        hint.setStyleSheet("color: #374151;")
        layout.addWidget(hint)

        task_box = QGroupBox("要做的操作")
        task_box.setFont(QFont("微软雅黑", 10, QFont.Bold))
        task_grid = QGridLayout(task_box)
        task_grid.setContentsMargins(14, 12, 14, 10)
        task_grid.setHorizontalSpacing(18)
        task_grid.setVerticalSpacing(6)

        self.create_checkbox = QCheckBox("创建缺少的文件夹")
        self.create_checkbox.setChecked(True)
        self.create_checkbox.setToolTip("文件夹不在就新建一个；已经有了就什么都不做")

        self.recreate_checkbox = QCheckBox("重新创建（清空文件夹里的全部内容）")
        self.recreate_checkbox.setChecked(False)
        self.recreate_checkbox.setToolTip("先把文件夹里的文件和子文件夹全删掉，再重新创建好这个文件夹")
        self.recreate_checkbox.toggled.connect(self.on_recreate_toggled)

        self.icon_checkbox = QCheckBox("重写文件夹图标（desktop.ini）")
        self.icon_checkbox.setChecked(True)
        self.icon_checkbox.setToolTip("按“图标”标签页里的设置为每个文件夹写 desktop.ini")

        self.shortcut_checkbox = QCheckBox("在桌面放置文件夹快捷方式")
        self.shortcut_checkbox.setChecked(True)
        self.shortcut_checkbox.setToolTip("快捷方式名字就是科目名，指向学科文件夹，不单独设图标")
        self.shortcut_checkbox.toggled.connect(self.refresh_desktop_picker)

        self.quick_access_checkbox = QCheckBox("添加到快速访问")
        self.quick_access_checkbox.setChecked(True)
        self.quick_access_checkbox.setToolTip("固定到资源管理器左侧的“快速访问”")

        self.start_menu_checkbox = QCheckBox("添加到开始菜单")
        self.start_menu_checkbox.setChecked(True)
        self.start_menu_checkbox.setToolTip(
            "在开始菜单里建一个“学科”文件夹，把各科快捷方式收进去，\n"
            "再尽量固定到“开始”屏幕（先钉文件夹本身，快捷方式删了也不受影响）\n"
            "（Windows 10 能固定；Windows 11 从 22H2 起不允许程序固定，只能手动钉）"
        )

        task_grid.addWidget(self.create_checkbox, 0, 0)
        task_grid.addWidget(self.icon_checkbox, 0, 1)
        task_grid.addWidget(self.recreate_checkbox, 1, 0)
        task_grid.addWidget(self.shortcut_checkbox, 1, 1)
        task_grid.addWidget(self.quick_access_checkbox, 2, 0)
        task_grid.addWidget(self.start_menu_checkbox, 2, 1)
        layout.addWidget(task_box)

        self.recreate_warning = QLabel(
            "⚠ 勾了“重新创建”：下面列出的每个学科文件夹里的文件都会被删掉，删了就找不回来。"
        )
        self.recreate_warning.setWordWrap(True)
        self.recreate_warning.setFont(QFont("微软雅黑", 9, QFont.Bold))
        self.recreate_warning.setStyleSheet("color: #b91c1c;")
        self.recreate_warning.setVisible(False)
        layout.addWidget(self.recreate_warning)

        desktop_row = QHBoxLayout()
        desktop_row.setSpacing(8)
        desktop_label = QLabel("快捷方式放到哪个桌面：")
        desktop_label.setFont(QFont("微软雅黑", 10))
        self.desktop_combo = QComboBox()
        self.desktop_combo.setFont(QFont("微软雅黑", 10))
        self.desktop_combo.setMinimumWidth(420)
        self.desktop_combo.setToolTip("快捷方式放在哪个桌面；默认第一个，想换就在这里选")
        desktop_row.addWidget(desktop_label)
        desktop_row.addWidget(self.desktop_combo, 1)
        layout.addLayout(desktop_row)

        subject_head = QHBoxLayout()
        subject_head.setSpacing(10)
        subject_title = QLabel("要处理的科目（顺序 = “科目”里的顺序）")
        subject_title.setFont(QFont("微软雅黑", 11, QFont.Bold))
        subject_head.addWidget(subject_title)
        subject_head.addStretch(1)
        self.include_disabled_checkbox = QCheckBox("包含已禁用的科目")
        self.include_disabled_checkbox.setFont(QFont("微软雅黑", 10))
        self.include_disabled_checkbox.toggled.connect(self.reload_subjects)
        subject_head.addWidget(self.include_disabled_checkbox)
        layout.addLayout(subject_head)

        self.subject_table = TouchTableWidget()
        self.subject_table.setColumnCount(5)
        self.subject_table.setHorizontalHeaderLabels(["执行", "序号", "科目", "目标文件夹", "结果"])
        self.subject_table.verticalHeader().setVisible(False)
        self.subject_table.verticalHeader().setDefaultSectionSize(40)
        self.subject_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.subject_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.subject_table.setWordWrap(False)
        self.subject_table.setFont(QFont("微软雅黑", 10))
        header = self.subject_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.subject_table.setColumnWidth(0, 62)
        self.subject_table.setColumnWidth(1, 56)
        self.subject_table.setColumnWidth(2, 130)
        self.subject_table.setColumnWidth(4, 230)
        layout.addWidget(self.subject_table, 3)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        self.progress_label = QLabel("还没开始")
        self.progress_label.setFont(QFont("微软雅黑", 10))
        progress_row.addWidget(self.progress_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setFormat("%v / %m")
        self.progress_bar.setValue(0)
        progress_row.addWidget(self.progress_bar, 1)
        layout.addLayout(progress_row)

        self.log_view = TouchPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 10))
        self.log_view.setPlaceholderText("这里会一行一行显示做了什么")
        self.log_view.setMinimumHeight(120)
        layout.addWidget(self.log_view, 2)

        bottom = QHBoxLayout()
        self.error_label = QLabel("")
        self.error_label.setFont(QFont("微软雅黑", 9))
        self.error_label.setStyleSheet("color: #b91c1c;")
        bottom.addWidget(self.error_label, 1)
        self.start_btn = QPushButton("开始执行")
        self.start_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.start_btn.setMinimumHeight(38)
        self.start_btn.setMinimumWidth(130)
        self.start_btn.clicked.connect(self.on_start)
        bottom.addWidget(self.start_btn)
        self.close_btn = QPushButton("关闭")
        self.close_btn.setFont(QFont("微软雅黑", 10))
        self.close_btn.setMinimumHeight(38)
        self.close_btn.clicked.connect(self.close)
        bottom.addWidget(self.close_btn)
        layout.addLayout(bottom)

    # ---------- 科目清单 / 桌面目录 ----------

    def subject_names(self):
        """要处理的科目名，顺序就是配置里的顺序。"""
        names = []
        for item in self.config.get("subjects", []):
            name = sanitize_subject_name(item.get("name", ""))
            if not name:
                continue
            if not item.get("enabled", True) and not self.include_disabled_checkbox.isChecked():
                continue
            names.append(name)
        return names

    def reload_subjects(self):
        """重建科目表（每一项默认都勾上，可以单独取消）。"""
        names = self.subject_names()
        disabled = set(all_subject_names(self.config)) - set(active_subjects(self.config))
        self.subject_rows = []
        self.subject_table.setRowCount(len(names))
        for row, name in enumerate(names):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if name not in disabled else Qt.Unchecked)
            self.subject_table.setItem(row, 0, check)

            for column, text in ((1, str(row + 1)), (2, name),
                                 (3, subject_path_for(self.config, name)), (4, "")):
                cell = QTableWidgetItem(text)
                cell.setFlags(Qt.ItemIsEnabled)
                if name in disabled:
                    cell.setForeground(QColor("#9aa1ab"))
                self.subject_table.setItem(row, column, cell)
            self.subject_rows.append({"name": name, "row": row, "disabled": name in disabled})
        self.refresh_desktop_picker()
        self.progress_bar.setMaximum(max(1, len(names)))
        self.progress_bar.setValue(0)
        self.progress_label.setText(f"准备就绪（{len(names)} 个科目）" if names else "没有要处理的科目")

    def selected_subjects(self):
        names = []
        for entry in self.subject_rows:
            item = self.subject_table.item(entry["row"], 0)
            if item is not None and item.checkState() == Qt.Checked:
                names.append(entry["name"])
        return names

    def refresh_desktop_picker(self):
        """桌面目录下拉框：默认用第一个桌面，想换再自己选。

        刷新时（勾选变化、重新读配置等）要**保住已经选好的那个**，
        否则一按“开始执行”就会被重置回默认项。
        """
        previous = self.selected_desktop()
        paths = desktop_paths_of(self.config)
        self._multi_desktop = len(paths) > 1
        self.desktop_combo.blockSignals(True)
        try:
            self.desktop_combo.clear()
            if not paths:
                self.desktop_combo.addItem("（没有可用的桌面目录）", None)
                self.desktop_combo.setEnabled(False)
                return
            for index, path in enumerate(paths):
                self.desktop_combo.addItem(f"{index + 1}. {path}", path)
            # 之前选过的那个还在就继续选它，否则就用第一个
            target = 0
            if previous:
                for index in range(self.desktop_combo.count()):
                    if self.desktop_combo.itemData(index) == previous:
                        target = index
                        break
            self.desktop_combo.setCurrentIndex(target)
            # 只要不止一个桌面就可以随时换（不看“桌面快捷方式”有没有勾，
            # 免得跑完一轮想换个桌面，却发现下拉框点不动）
            self.desktop_combo.setEnabled(self._multi_desktop)
        finally:
            self.desktop_combo.blockSignals(False)

    def selected_desktop(self):
        return self.desktop_combo.currentData()

    def on_recreate_toggled(self, checked):
        self.recreate_warning.setVisible(bool(checked))
        if checked:
            self.create_checkbox.setChecked(True)
            self.create_checkbox.setEnabled(False)
        else:
            self.create_checkbox.setEnabled(True)

    # ---------- 执行 ----------

    def collect_options(self):
        return fix_task_options(
            create=self.create_checkbox.isChecked(),
            recreate=self.recreate_checkbox.isChecked(),
            icon=self.icon_checkbox.isChecked(),
            shortcut=self.shortcut_checkbox.isChecked(),
            quick_access=self.quick_access_checkbox.isChecked(),
            start_menu=self.start_menu_checkbox.isChecked(),
        )

    def validate(self, options, subjects):
        if not subjects:
            return "请先在上面勾选要处理的科目。"
        if not any(options.get(key) for key in
                   ("create", "recreate", "icon", "shortcut", "quick_access", "start_menu")):
            return "请至少勾选一个要做的操作。"
        if options.get("shortcut") and not self.selected_desktop():
            return "没有可用的桌面目录，快捷方式没地方放，请先到“设置 → 基本”里添加桌面目录。"
        return ""

    def plan_text(self, options, subjects):
        """确认框里要显示的内容（重新创建会把要清空的文件夹列出来）。"""
        lines = [f"将按下面的顺序处理 {len(subjects)} 个科目（一个一个来）：",
                 "、".join(subjects[:8]) + ("……" if len(subjects) > 8 else ""), ""]
        steps = []
        if options.get("recreate"):
            steps.append("重新创建文件夹（清空里面的全部内容）")
        elif options.get("create"):
            steps.append("创建缺少的文件夹")
        if options.get("icon"):
            steps.append("重写文件夹图标（desktop.ini）")
        if options.get("shortcut"):
            desktop = self.selected_desktop()
            steps.append(f"在桌面放置文件夹快捷方式（{desktop}）" if desktop else "在桌面放置文件夹快捷方式")
        if options.get("quick_access"):
            steps.append("固定到快速访问")
        if options.get("start_menu"):
            steps.append("固定到开始菜单")
        lines.append("要做的操作：" + "、".join(steps))
        if options.get("recreate"):
            lines.append("")
            lines.append("⚠ 下面这些文件夹里的东西会被全部删掉，删了就找不回来：")
            for name in subjects:
                lines.append(f"    · {subject_path_for(self.config, name)}")
        return "\n".join(lines)

    def on_start(self):
        """点“开始执行”：不弹多余的确认框，直接开跑。

        只有勾了“重新创建”（会删文件）时才先问一次 —— 这一步是破坏性的，
        按之前的要求必须警告并列出会被清空的文件夹。
        """
        if self.thread is not None and self.thread.isRunning():
            return
        self.config = load_config()
        self.refresh_desktop_picker()
        options = self.collect_options()
        subjects = self.selected_subjects()
        error = self.validate(options, subjects)
        if error:
            self.error_label.setText(error)
            return
        self.error_label.setText("")

        if options.get("recreate"):
            choice = CommandLinkDialog.ask(
                self, "确认重新创建文件夹？",
                self.plan_text(options, subjects),
                [("go", "→ 我明白，开始执行（会删掉列出的文件夹里的文件）",
                  "按上面的顺序一个一个来，做完一个再做下一个")],
                icon=QMessageBox.Warning,
            )
            if choice != "go":
                return
        self.start_run(options, subjects)

    def start_run(self, options, subjects):
        for entry in self.subject_rows:
            item = self.subject_table.item(entry["row"], 4)
            if item is not None:
                item.setText("")
                item.setToolTip("")
        self.log_view.clear()
        self.progress_bar.setMaximum(max(1, len(subjects)))
        self.progress_bar.setValue(0)
        self.log_view.appendPlainText(
            f"开始处理 {len(subjects)} 个科目：{'、'.join(subjects)}\n"
        )
        if options.get("shortcut"):
            self.log_view.appendPlainText(
                "桌面快捷方式会按科目顺序一个一个有新建；它们在桌面上怎么排列，"
                "由 Windows 自己决定（工具不去改桌面的排列设置）。\n"
            )
        self.start_btn.setEnabled(False)
        self.log_view.setReadOnly(True)

        self.thread = FolderFixThread(subjects, self.config, options,
                                      self.selected_desktop(), self)
        self.thread.subject_done.connect(self.on_subject_done)
        self.thread.log_line.connect(self.log_view.appendPlainText)
        self.thread.all_done.connect(self.on_all_done)
        self.thread.finished.connect(self.on_thread_finished)
        self.thread.start()

    def on_subject_done(self, index, subject, results):
        total = self.progress_bar.maximum()
        self.progress_bar.setValue(index + 1)
        self.progress_label.setText(f"正在处理：{subject}（{index + 1}/{total}）")
        self.log_view.appendPlainText(f"{index + 1}/{total} {subject}"
                                      f"  →  {subject_path_for(self.config, subject)}")
        marks = []
        details = []
        for item in results:
            mark = FIX_LOG_STATUS_MARKS.get(item["status"], "?")
            self.log_view.appendPlainText(f"    {mark} {item['title']}：{item['message']}")
            marks.append(f"{mark} {item['title']}")
            details.append(f"{item['title']}：{item['message']}")
        for entry in self.subject_rows:
            if entry["name"] != subject:
                continue
            cell = self.subject_table.item(entry["row"], 4)
            if cell is not None:
                cell.setText("  ".join(marks))
                cell.setToolTip("\n".join(details))
            break

    def on_all_done(self, summary):
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.progress_label.setText(
            f"完成：{summary.get('done', 0)}/{summary.get('total', 0)} 个科目"
        )
        self.log_view.appendPlainText(
            f"\n全部做完：成功 {summary.get('ok', 0)} 项，"
            f"跳过 {summary.get('skip', 0)} 项，失败 {summary.get('fail', 0)} 项。"
        )
        failures = summary.get("failures") or []
        if failures:
            self.log_view.appendPlainText("失败的地方：")
            for line in failures:
                self.log_view.appendPlainText(f"    ✗ {line}")
            QMessageBox.warning(
                self, "有没能完成的操作",
                f"处理完了，但有 {len(failures)} 项没成功：\n\n"
                + "\n".join(failures[:10])
                + ("\n……" if len(failures) > 10 else "")
                + "\n\n详细情况看窗口下面的记录。",
            )
        else:
            QMessageBox.information(
                self, "处理完成",
                f"{summary.get('done', 0)} 个科目都处理完了，"
                f"成功 {summary.get('ok', 0)} 项，跳过 {summary.get('skip', 0)} 项。",
            )
        restore_window_soon(self)

    def on_thread_finished(self):
        self.start_btn.setEnabled(True)
        self.config = load_config()
        self.refresh_desktop_picker()

    def closeEvent(self, event):
        if self.thread is not None and self.thread.isRunning():
            QMessageBox.information(self, "正在执行", "还在处理文件夹，等这一轮做完再关这个窗口。")
            event.ignore()
            return
        super().closeEvent(event)


# ---------------- 新手向导（第一次运行时） ----------------

WIZARD_LINK_STYLE = (
    "QPushButton { border: none; background: transparent; color: #0a58ca;"
    " text-decoration: underline; padding: 2px 4px; }"
    "QPushButton:hover { color: #084298; }"
    "QPushButton:disabled { color: #9aa1ab; text-decoration: none; }"
)
# 向导里的动画时长（毫秒）：淡入 + 轻微上滑，看着柔和一点
WIZARD_ANIM_MS = 220
# 向导里带编号的设置步骤数（欢迎页和最后一页不算步数），要和各页标题对上
GUIDE_STEP_COUNT = 8


def animate_fade_slide(widget, offset=0, duration=WIZARD_ANIM_MS, keep=None):
    """让控件淡入（默认只淡入、不移动位置）。

    控件的位置是布局管的，做“位置动画”布局会同时把它摆回去，看起来就是一跳一跳的；
    所以整页切换不用这个，改用 crossfade_pages（抓上一页的画面淡出）。
    offset 只在少数地方用来做一点点上滑，平时的默认值是 0（纯淡入）。

    keep 传一个 list 用来存动画对象，不然动画会被当成垃圾回收掉，效果就没了。
    """
    if widget is None:
        return None
    animations = []
    try:
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", widget)
        fade.setDuration(duration)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        animations.append(fade)
    except Exception:
        fade = None
    try:
        if offset:
            start = widget.pos()
            widget.move(start.x(), start.y() + int(offset))
            slide = QPropertyAnimation(widget, b"pos", widget)
            slide.setDuration(duration)
            slide.setStartValue(QPoint(start.x(), start.y() + int(offset)))
            slide.setEndValue(start)
            slide.setEasingCurve(QEasingCurve.OutCubic)
            animations.append(slide)
    except Exception:
        pass

    def _finish():
        try:
            widget.setGraphicsEffect(None)     # 动画结束后去掉透明效果，免得字发虚
        except Exception:
            pass

    for animation in animations:
        try:
            if animation is animations[-1]:
                animation.finished.connect(_finish)
            animation.start()
        except Exception:
            continue
    if keep is not None:
        keep.extend(animations)
        # 只保留最近的几个，别越攒越多
        del keep[:-6]
    return animations


def crossfade_pages(stack, previous, keep=None, duration=WIZARD_ANIM_MS,
                    shift_ratio=0.12, direction=1):
    """切页动画：把上一页的画面盖在新页上淡出，并轻轻退开一点（像翻页）。

    direction=1 是往后翻（“下一步”，上一页往左退开）；
    direction=-1 是往回翻（“上一步”，上一页往右退开）。

    直接对页面做“位置动画”会和布局打架（布局会把页面摆回原位），看上去一跳一跳的；
    这里改成给上一页抓一张截图当遮罩：新页立刻显示，旧页画面渐渐淡掉、横向滑走，
    就是一次干净的淡入淡出 + 翻页感。抓不到画面时返回 None，调用方退回纯淡入。

    返回遮盖用的 QLabel（已经接好自动清理），失败返回 None。
    """
    if stack is None or previous is None:
        return None
    try:
        if previous is stack.currentWidget():
            return None
        pixmap = previous.grab()
    except Exception:
        return None
    if pixmap is None or pixmap.isNull():
        return None
    try:
        overlay = QLabel(stack)
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        overlay.setPixmap(pixmap)
        overlay.setGeometry(0, 0, stack.width(), stack.height())
        effect = QGraphicsOpacityEffect(overlay)
        overlay.setGraphicsEffect(effect)
        overlay.show()
        overlay.raise_()

        fade = QPropertyAnimation(effect, b"opacity", overlay)
        fade.setDuration(duration)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)

        shift = max(1, int(stack.width() * shift_ratio))
        if direction < 0:
            shift = -shift          # 往回翻：上一页往右退
        slide = QPropertyAnimation(overlay, b"pos", overlay)
        slide.setDuration(duration)
        slide.setStartValue(QPoint(0, 0))
        slide.setEndValue(QPoint(-shift, 0))
        slide.setEasingCurve(QEasingCurve.OutCubic)

        def _done():
            try:
                overlay.hide()
                overlay.setGraphicsEffect(None)
                overlay.deleteLater()
            except Exception:
                pass

        fade.finished.connect(_done)
    except Exception:
        return None
    for animation in (fade, slide):
        try:
            animation.start()
        except Exception:
            pass
    if keep is not None:
        keep.extend([fade, slide])
        del keep[:-6]
    return overlay


class GifCarousel(QWidget):
    """操作动图轮播：一次只显示一张，切到哪张才开始播哪张。

    新手向导第 7 步和“使用说明”窗口各用一份实例。动图只用来显示，
    不写进配置，所以从 exe 内部的临时目录读也没关系。
    """

    def __init__(self, parent=None, gifs=None):
        super().__init__(parent)
        self.gifs = tuple(WELCOME_GIFS if gifs is None else gifs)
        self.index = 0
        self.movies = {}            # 文件名 -> QMovie（留着引用，不然会被回收）
        self._keep = []             # 动画对象也要留引用

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.gif_box = QWidget()
        self.gif_box.setAttribute(Qt.WA_StyledBackground, True)
        self.gif_box.setStyleSheet(
            "background: #ffffff; border: 1px solid #e5e7eb; border-radius: 8px;")
        gif_layout = QVBoxLayout(self.gif_box)
        gif_layout.setContentsMargins(10, 8, 10, 8)
        gif_layout.setSpacing(6)
        self.gif_caption = QLabel("")
        self.gif_caption.setWordWrap(True)
        self.gif_caption.setFont(QFont("微软雅黑", 9))
        self.gif_caption.setStyleSheet("color: #374151; border: none;")
        gif_layout.addWidget(self.gif_caption)
        self.gif_view = QLabel()
        self.gif_view.setAlignment(Qt.AlignCenter)
        self.gif_view.setMinimumHeight(120)
        self.gif_view.setStyleSheet("border: none; background: transparent;")
        gif_layout.addWidget(self.gif_view, 0, Qt.AlignHCenter)
        layout.addWidget(self.gif_box)

        nav = QHBoxLayout()
        nav.setSpacing(10)
        nav.addStretch(1)
        self.gif_prev_btn = QPushButton("◀ 上一张")
        self.gif_prev_btn.setFont(QFont("微软雅黑", 10))
        self.gif_prev_btn.setMinimumHeight(30)
        self.gif_prev_btn.clicked.connect(lambda: self.step_gif(-1))
        nav.addWidget(self.gif_prev_btn)
        self.gif_counter = QLabel("")
        self.gif_counter.setFont(QFont("微软雅黑", 9))
        self.gif_counter.setStyleSheet("color: #6b7280;")
        self.gif_counter.setAlignment(Qt.AlignCenter)
        self.gif_counter.setFixedWidth(78)
        nav.addWidget(self.gif_counter)
        self.gif_next_btn = QPushButton("下一张 ▶")
        self.gif_next_btn.setFont(QFont("微软雅黑", 10))
        self.gif_next_btn.setMinimumHeight(30)
        self.gif_next_btn.clicked.connect(lambda: self.step_gif(1))
        nav.addWidget(self.gif_next_btn)
        nav.addStretch(1)
        layout.addLayout(nav)
        self.show_gif(0)

    @staticmethod
    def available_count(gifs=None):
        """有几张动图是真在的（都没放就别显示轮播了）。"""
        try:
            return len([name for name, _caption in (gifs or WELCOME_GIFS)
                        if tutorial_gif_path(name) is not None])
        except Exception:
            return 0

    def show_gif(self, index):
        """显示第 index 张动图：只播这一张，其它几张贴图停掉。"""
        total = len(self.gifs)
        if total == 0:
            return
        index = max(0, min(total - 1, int(index)))
        self.index = index
        name, caption = self.gifs[index]
        self.gif_caption.setText(caption)
        self.gif_counter.setText(f"第 {index + 1} / {total} 张")
        self.gif_prev_btn.setEnabled(index > 0)
        self.gif_next_btn.setEnabled(index < total - 1)

        for other_name, movie in self.movies.items():
            if other_name != name and movie.state() == QMovie.Running:
                movie.stop()

        movie = self.movies.get(name)
        if movie is None:
            movie = self._make_movie(name)
            if movie is not None:
                self.movies[name] = movie
        if movie is None:
            self.gif_view.setMovie(None)
            self.gif_view.setText(f"（待添加：{name}）")
            self.gif_view.setStyleSheet("color: #9aa1ab; border: none;")
            self.gif_view.setFixedSize(320, 180)
            return
        self.gif_view.setText("")
        self.gif_view.setStyleSheet("border: none; background: transparent;")
        size = movie.property("displaySize")
        if isinstance(size, QSize) and size.width() > 0:
            self.gif_view.setFixedSize(size)
        self.gif_view.setMovie(movie)
        if movie.state() != QMovie.Running:
            movie.start()
        # 换图时让画面淡入一下，切得没那么生硬
        try:
            animate_fade_slide(self.gif_view, offset=0, duration=180, keep=self._keep)
        except Exception:
            pass

    def step_gif(self, delta):
        self.show_gif(self.index + int(delta))

    def stop(self):
        """把正在播的动图停掉（收起轮播、关窗口时用，别白占 CPU）。"""
        for movie in self.movies.values():
            try:
                if movie.state() == QMovie.Running:
                    movie.stop()
            except Exception:
                continue

    def _make_movie(self, name):
        """给这张动图建一个 QMovie（文件不存在或打不开就返回 None）。"""
        path = tutorial_gif_path(name)
        if path is None:
            return None
        movie = QMovie(str(path))
        if not movie.isValid():
            return None
        try:
            movie.jumpToFrame(0)
            frame = movie.currentPixmap().size()
            width, height = fit_gif_size(frame.width(), frame.height())
            if width and height:
                if (width, height) != (frame.width(), frame.height()):
                    movie.setScaledSize(QSize(width, height))
                movie.setProperty("displaySize", QSize(width, height))
        except Exception:
            pass
        return movie


class WelcomeWizard(QDialog):
    """第一次使用时的向导：把最基本的设置过一遍，再给上手教程。

    向导期间**不启动托盘图标、也不做任何桌面检测和整理**；全部走完（或者直接
    关掉窗口）之后，程序才按正常流程启动。每一步的改动都是即时保存的。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config = load_config()
        self.folder_fix_window = None
        self._movies = []          # 动图要留引用，不然会被回收掉
        self._desktop_rows = []
        self._updating = False
        self._index = 0
        self._animations = []

        self.setWindowTitle(f"欢迎使用 {APP_NAME} {APP_VERSION}")
        self.setWindowModality(Qt.ApplicationModal)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint
                            | Qt.WindowCloseButtonHint)
        apply_window_icon(self)
        screen = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(760, 560)
        self.resize(min(920, max(660, screen.width() - 160)),
                    min(720, max(540, screen.height() - 160)))

        self.build_ui()
        self.goto_page(0)

    # ---------- 界面骨架 ----------

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        footer = QWidget()
        footer.setAttribute(Qt.WA_StyledBackground, True)
        footer.setStyleSheet("background: #f8fafc; border-top: 1px solid #e5e7eb;")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(20, 10, 20, 12)
        footer_layout.setSpacing(8)
        self.step_label = QLabel("")
        self.step_label.setFont(QFont("微软雅黑", 9))
        self.step_label.setStyleSheet("color: #6b7280; border: none;")
        footer_layout.addWidget(self.step_label)

        # 左下角两颗小按钮（按当前页二选一显示）：使用推荐设置 / 跳过这一步
        self.recommended_btn = QPushButton("使用推荐设置")
        self.recommended_btn.setFont(QFont("微软雅黑", 9))
        self.recommended_btn.setAutoDefault(False)
        self.recommended_btn.setCursor(Qt.PointingHandCursor)
        self.recommended_btn.setStyleSheet(WIZARD_LINK_STYLE)
        self.recommended_btn.setToolTip("全部用推荐（默认）设置，直接到最后一页")
        self.recommended_btn.clicked.connect(self.use_recommended)
        footer_layout.addWidget(self.recommended_btn)

        self.skip_step_btn = QPushButton("跳过这一步")
        self.skip_step_btn.setFont(QFont("微软雅黑", 9))
        self.skip_step_btn.setAutoDefault(False)
        self.skip_step_btn.setCursor(Qt.PointingHandCursor)
        self.skip_step_btn.setStyleSheet(WIZARD_LINK_STYLE)
        self.skip_step_btn.setToolTip("这一步不设了，写入推荐的默认值，然后继续下一步")
        self.skip_step_btn.clicked.connect(self.skip_current_step)
        footer_layout.addWidget(self.skip_step_btn)
        footer_layout.addStretch(1)

        self.prev_btn = QPushButton("上一步")
        self.prev_btn.setFont(QFont("微软雅黑", 10))
        self.prev_btn.setMinimumSize(110, 46)
        self.prev_btn.setAutoDefault(False)
        self.prev_btn.clicked.connect(self.prev_page)
        footer_layout.addWidget(self.prev_btn)

        self.next_btn = QPushButton("下一步")
        self.next_btn.setFont(QFont("微软雅黑", 12, QFont.Bold))
        self.next_btn.setMinimumSize(180, 46)
        self.next_btn.setIcon(wizard_next_icon())
        self.next_btn.setIconSize(QSize(26, 26))
        self.next_btn.setDefault(True)
        self.next_btn.clicked.connect(self.next_page)
        footer_layout.addWidget(self.next_btn)
        layout.addWidget(footer)

        self.pages = [
            self.build_welcome_page(),
            self.build_desktop_page(),
            self.build_subjects_page(),
            self.build_paths_page(),
            self.build_icons_page(),
            self.build_mode_page(),
            self.build_autostart_page(),
            self.build_password_page(),
            self.build_tutorial_page(),
            self.build_finish_page(),
        ]
        for page in self.pages:
            self.stack.addWidget(page)

    def _page(self, title, subtitle=""):
        """一页的骨架：大标题 + 说明 + 内容区（可滚动）。"""
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(26, 22, 26, 16)
        layout.setSpacing(10)

        title_label = QLabel(title)
        title_label.setFont(QFont("微软雅黑", 15, QFont.Bold))
        title_label.setWordWrap(True)
        layout.addWidget(title_label)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setWordWrap(True)
            sub.setFont(QFont("微软雅黑", 10))
            sub.setStyleSheet("color: #4b5563;")
            layout.addWidget(sub)

        scroll = TouchScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        page.content_layout = layout
        page.scroll = scroll
        return page, layout

    def _hint(self, text, color="#6b7280"):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setFont(QFont("微软雅黑", 9))
        label.setStyleSheet(f"color: {color};")
        return label

    # ---------- 各页 ----------

    def build_welcome_page(self):
        page, layout = self._page(
            f"欢迎使用 {APP_NAME}",
            f"版本 {APP_VERSION}",
        )
        body = QLabel(
            "监视桌面新增的文件（夹）：选好学科后，移动到对应文件夹。\n\n"
            "下面把设置过一遍，最后看一遍上手教程。"
        )
        body.setWordWrap(True)
        body.setFont(QFont("微软雅黑", 11))
        layout.addWidget(body)
        layout.addWidget(self._hint(
            "向导期间不检测桌面；完成后程序自动启动并最小化到托盘。"
        ))

        # 日志开关放在欢迎页（和设置 → 其他 → 软件日志 是同一个配置项）
        self.logging_checkbox = QCheckBox("记录软件日志")
        self.logging_checkbox.setFont(QFont("微软雅黑", 10))
        self.logging_checkbox.setChecked(log_enabled(self.config))
        self.logging_checkbox.setToolTip(
            "把软件运行情况（新文件、移动结果、报错等）写进软件目录的 log 文件夹，"
            "只保存在本机；出问题时可以到“设置 → 其他 → 查看软件日志”里查看")
        self.logging_checkbox.toggled.connect(self.on_logging_toggled)
        layout.addWidget(self.logging_checkbox)
        layout.addWidget(self._hint(
            "日志只保存在软件目录的 log 文件夹里，不会上传；以后随时能在设置里关掉。"
        ))
        layout.addStretch(1)
        return page

    def on_logging_toggled(self, checked):
        """欢迎页上的日志开关：改动即时写入配置。"""
        if self._updating:
            return
        enabled = bool(checked)
        self.config["logging_enabled"] = enabled
        self._save()
        if enabled:
            log_info("已开启软件日志（新手向导）", self.config)
        else:
            log_info("已关闭软件日志（新手向导）", self.config)
        self.sync_controls_from_config()

    def build_desktop_page(self):
        page, layout = self._page(
            "第一步 · 监视哪些桌面",
            "列出要监视的文件夹，可以多个。",
        )
        self.desktop_box = QWidget()
        self.desktop_layout = QVBoxLayout(self.desktop_box)
        self.desktop_layout.setContentsMargins(0, 4, 0, 4)
        self.desktop_layout.setSpacing(6)
        layout.addWidget(self.desktop_box)

        add_btn = QPushButton("添加路径")
        add_btn.setFont(QFont("微软雅黑", 10))
        add_btn.setMinimumHeight(32)
        add_btn.clicked.connect(self.add_desktop_path)
        layout.addWidget(add_btn)
        layout.addWidget(self._hint(
            "已自动识别当前桌面；如需监视其它位置（多用户、移动硬盘），可添加路径。"
        ))
        layout.addStretch(1)
        self.refresh_desktop_rows()
        return page

    def refresh_desktop_rows(self):
        """按配置重建桌面目录行。"""
        while self.desktop_layout.count():
            item = self.desktop_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._desktop_rows = []
        for index, path in enumerate(desktop_paths_of(self.config)):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            number = QLabel(f"{index + 1}.")
            number.setFixedWidth(28)
            number.setFont(QFont("微软雅黑", 10, QFont.Bold))
            edit = QLineEdit(path)
            edit.setFont(QFont("微软雅黑", 10))
            edit.editingFinished.connect(self.save_desktop_paths)
            change_btn = QPushButton("更改")
            change_btn.setFixedWidth(72)
            change_btn.clicked.connect(lambda _, e=edit: self.browse_desktop_path(e))
            remove_btn = QPushButton("删除")
            remove_btn.setFixedWidth(72)
            remove_btn.clicked.connect(lambda _, i=index: self.remove_desktop_path(i))

            row.addWidget(number)
            row.addWidget(edit, 1)
            row.addWidget(change_btn)
            row.addWidget(remove_btn)
            self.desktop_layout.addWidget(row_widget)
            self._desktop_rows.append(edit)

    def browse_desktop_path(self, edit):
        chosen = QFileDialog.getExistingDirectory(
            self, "选择要扫描的桌面目录", edit.text() or str(Path.home()))
        if chosen:
            edit.setText(normalize_path(chosen))
            self.save_desktop_paths()
        restore_window_soon(self)

    def add_desktop_path(self):
        chosen = QFileDialog.getExistingDirectory(
            self, "选择要添加的桌面目录", str(Path.home()))
        if not chosen:
            restore_window_soon(self)
            return
        paths = desktop_paths_of(self.config) + [normalize_path(chosen)]
        set_desktop_paths(self.config, paths)
        self._save()
        self.refresh_desktop_rows()
        restore_window_soon(self)

    def remove_desktop_path(self, index):
        paths = desktop_paths_of(self.config)
        if len(paths) <= 1:
            self.wizard_status("至少要保留一个桌面目录（可以“更改”成别的目录）。")
            return
        if 0 <= index < len(paths):
            paths.pop(index)
        set_desktop_paths(self.config, paths)
        self._save()
        self.refresh_desktop_rows()

    def save_desktop_paths(self):
        """把当前输入框里的路径存下来；不合法就还原并提示。"""
        if self._updating:
            return True
        texts = [edit.text().strip() for edit in self._desktop_rows]
        cleaned = _coerce_desktop_paths(texts)
        if not cleaned:
            self.wizard_status("桌面目录不能为空，至少要留一个。", error=True)
            self.refresh_desktop_rows()
            return False
        if cleaned != [normalize_path(text) for text in texts if text.strip()]:
            self.wizard_status("有重复或无效的路径，已经自动去掉。")
        set_desktop_paths(self.config, cleaned)
        self._save()
        self.refresh_desktop_rows()
        return True

    def build_subjects_page(self):
        page, layout = self._page(
            "第二步 · 科目",
            "选择窗口里列出的科目：可以改名、增删、停用。",
        )
        self.subject_rows_box = QWidget()
        self.subject_rows_layout = QVBoxLayout(self.subject_rows_box)
        self.subject_rows_layout.setContentsMargins(0, 4, 0, 4)
        self.subject_rows_layout.setSpacing(6)
        layout.addWidget(self.subject_rows_box)

        add_btn = QPushButton("添加科目")
        add_btn.setFont(QFont("微软雅黑", 10))
        add_btn.setMinimumHeight(32)
        add_btn.clicked.connect(self.add_wizard_subject)
        layout.addWidget(add_btn)

        self.subjects_status = QLabel("")
        self.subjects_status.setWordWrap(True)
        self.subjects_status.setFont(QFont("微软雅黑", 10, QFont.Bold))
        self.subjects_status.setStyleSheet("color: #0a58ca;")
        layout.addWidget(self.subjects_status)
        layout.addWidget(self._hint(
            "停用的科目不会出现在选择窗口里，至少要留一个启用的。"
            "改名后文件夹位置和图标会一起跟过去。"
        ))
        layout.addStretch(1)
        self.refresh_subject_rows()
        return page

    def subject_status(self, text, error=False):
        """科目页上的提示。"""
        label = getattr(self, "subjects_status", None)
        if label is None:
            return
        label.setStyleSheet("color: #b91c1c;" if error else "color: #0a58ca;")
        label.setText(text)

    def refresh_subject_rows(self):
        """按配置重建科目行：启用勾选 + 名称 + 删除。"""
        layout = getattr(self, "subject_rows_layout", None)
        if layout is None:
            return
        previous = self._updating
        self._updating = True
        try:
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            for record in self.config.get("subjects", []):
                name = record.get("name", "")
                row_widget = QWidget()
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(8)

                check = QCheckBox()
                check.setChecked(bool(record.get("enabled", True)))
                check.setToolTip("勾选 = 出现在选择窗口里")
                check.toggled.connect(
                    lambda checked, n=name: self.on_wizard_subject_toggled(n, checked))
                row.addWidget(check)

                edit = QLineEdit(name)
                edit.setFont(QFont("微软雅黑", 10))
                edit.setMinimumHeight(30)
                edit.setToolTip("改名后，文件夹位置和图标会一起跟过去")
                edit.editingFinished.connect(
                    lambda n=name, e=edit: self.on_wizard_subject_renamed(n, e))
                row.addWidget(edit, 1)

                remove_btn = QPushButton("删除")
                remove_btn.setFont(QFont("微软雅黑", 9))
                remove_btn.setFixedSize(56, 28)
                remove_btn.clicked.connect(
                    lambda _checked=False, n=name: self.remove_wizard_subject(n))
                row.addWidget(remove_btn)

                layout.addWidget(row_widget)
        finally:
            self._updating = previous

    def on_wizard_subject_toggled(self, name, checked):
        """勾选/取消勾选：至少留一个启用的科目。"""
        if self._updating:
            return
        records = self.config.get("subjects", [])
        if not any(item.get("name") == name for item in records):
            return
        if not checked:
            others = [item for item in records
                      if item.get("name") != name and item.get("enabled", True)]
            if not others:
                self.refresh_subject_rows()
                self.subject_status("至少保留一个启用的科目。", error=True)
                return
        for item in records:
            if item.get("name") == name:
                item["enabled"] = bool(checked)
        self._save()
        self.subject_status(f"已停用“{name}”" if not checked else f"已启用“{name}”")

    def on_wizard_subject_renamed(self, old_name, edit):
        """名称改完：校验、写配置，路径和图标跟着改名。"""
        if self._updating:
            return
        if not any(item.get("name") == old_name
                   for item in self.config.get("subjects", [])):
            return                      # 这一行已经被重建掉了，不用再管
        new_name = sanitize_subject_name(edit.text())
        if new_name == old_name:
            edit.setText(old_name)
            return
        if not new_name:
            edit.setText(old_name)
            self.subject_status("科目名不能为空。", error=True)
            return
        if any(item.get("name") == new_name
               for item in self.config.get("subjects", [])):
            edit.setText(old_name)
            self.subject_status(f"已经有“{new_name}”这个科目了。", error=True)
            return
        if not rename_subject_in_config(self.config, old_name, new_name):
            edit.setText(old_name)
            return
        self._save()
        self.subject_status(f"“{old_name}”已改名为“{new_name}”。")
        self.refresh_subject_rows()
        self.refresh_path_rows()

    def add_wizard_subject(self):
        """添加一个科目（文件夹位置默认 D:\\<科目名>，下一步可改）。"""
        name = text_input_box(self, "添加科目", "科目名称：", self._suggest_wizard_subject_name())
        if name is None:
            return
        clean = sanitize_subject_name(name)
        if not clean:
            self.subject_status("科目名不能为空。", error=True)
            return
        if clean in all_subject_names(self.config):
            self.subject_status(f"已经有“{clean}”这个科目了。", error=True)
            return
        self.config.setdefault("subjects", []).append({"name": clean, "enabled": True})
        self.config.setdefault("subject_paths", {})[clean] = f"D:\\{clean}"
        self._save()
        self.refresh_subject_rows()
        self.refresh_path_rows()
        self.subject_status(f"已添加“{clean}”，文件夹位置在下一步。")

    def _suggest_wizard_subject_name(self):
        existing = set(all_subject_names(self.config))
        for index in range(1, 100):
            candidate = f"新科目{index}"
            if candidate not in existing:
                return candidate
        return "新科目"

    def remove_wizard_subject(self, name):
        """删掉一个科目（只删配置，磁盘上的文件夹不动）。"""
        records = self.config.get("subjects", [])
        remaining = [item for item in records if item.get("name") != name]
        if len(remaining) == len(records):
            return
        if not remaining:
            self.subject_status("至少要留一个科目。", error=True)
            return
        if not any(item.get("enabled", True) for item in remaining):
            self.subject_status("至少要留一个启用的科目。", error=True)
            return
        self.config["subjects"] = remaining
        (self.config.get("subject_paths") or {}).pop(name, None)
        icons = self.config.setdefault("icon_settings", {})
        for key in ("overrides", "ico_overrides", "icon_disabled", "ico_disabled"):
            (icons.get(key) or {}).pop(name, None)
        builtin_choices = icons.get("builtin")
        if isinstance(builtin_choices, dict):
            builtin_choices.pop(name, None)
        self._save()
        self.refresh_subject_rows()
        self.refresh_path_rows()
        self.subject_status(f"已删除“{name}”（磁盘上的文件夹没动）。")

    def build_paths_page(self):
        page, layout = self._page(
            "第三步 · 文件夹位置",
            "文件按学科移动到这里的文件夹，可以分别放在不同的盘上。",
        )
        self.path_rows_box = QWidget()
        self.path_rows_layout = QVBoxLayout(self.path_rows_box)
        self.path_rows_layout.setContentsMargins(0, 4, 0, 4)
        self.path_rows_layout.setSpacing(6)
        layout.addWidget(self.path_rows_box)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        create_btn = QPushButton("立即创建这些文件夹")
        create_btn.setFont(QFont("微软雅黑", 10))
        create_btn.setMinimumHeight(34)
        create_btn.clicked.connect(self.create_subject_folders)
        buttons.addWidget(create_btn)

        tool_btn = QPushButton("打开文件夹修复工具")
        tool_btn.setFont(QFont("微软雅黑", 11, QFont.Bold))
        tool_btn.setMinimumHeight(34)
        tool_btn.setIcon(fix_folder_tool_icon())
        tool_btn.setToolTip("建文件夹、重写文件夹图标、放桌面快捷方式、"
                            "固定到快速访问和开始菜单")
        tool_btn.clicked.connect(self.open_folder_fix_tool)
        buttons.addWidget(tool_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.folders_status = QLabel("")
        self.folders_status.setWordWrap(True)
        self.folders_status.setFont(QFont("微软雅黑", 10, QFont.Bold))
        self.folders_status.setStyleSheet("color: #0a58ca;")
        layout.addWidget(self.folders_status)
        layout.addWidget(self._hint(
            "文件夹还不存在也没关系，第一次归类时会自动建。"
        ))
        layout.addStretch(1)
        self.refresh_path_rows()
        return page

    def refresh_path_rows(self):
        """按配置重建“科目 → 文件夹”行。"""
        layout = getattr(self, "path_rows_layout", None)
        if layout is None:
            return
        previous = self._updating
        self._updating = True
        try:
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            for name in all_subject_names(self.config):
                row_widget = QWidget()
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(8)

                name_label = QLabel(name)
                name_label.setFont(QFont("微软雅黑", 10, QFont.Bold))
                name_label.setFixedWidth(78)
                row.addWidget(name_label)

                edit = QLineEdit(subject_path_for(self.config, name))
                edit.setFont(QFont("微软雅黑", 10))
                edit.setMinimumHeight(30)
                edit.editingFinished.connect(
                    lambda n=name, e=edit: self.on_wizard_path_edited(n, e))
                row.addWidget(edit, 1)

                change_btn = QPushButton("更改")
                change_btn.setFixedWidth(72)
                change_btn.clicked.connect(
                    lambda _checked=False, n=name, e=edit: self.browse_wizard_path(n, e))
                row.addWidget(change_btn)

                layout.addWidget(row_widget)
        finally:
            self._updating = previous

    def on_wizard_path_edited(self, name, edit):
        """路径输入框改完：写进配置。"""
        if self._updating:
            return
        path = normalize_path(edit.text())
        if not path:
            edit.setText(subject_path_for(self.config, name))
            self.wizard_status("文件夹位置不能为空。", error=True)
            return
        if path == subject_path_for(self.config, name):
            return
        self.config.setdefault("subject_paths", {})[name] = path
        self._save()
        self.wizard_status(f"“{name}”的文件夹改为 {path}")

    def browse_wizard_path(self, name, edit):
        start = subject_path_for(self.config, name)
        chosen = QFileDialog.getExistingDirectory(self, f"选择“{name}”的文件夹", start)
        if not chosen:
            return
        path = normalize_path(chosen)
        edit.setText(path)
        self.config.setdefault("subject_paths", {})[name] = path
        self._save()
        self.wizard_status(f"“{name}”的文件夹改为 {path}")

    def build_icons_page(self):
        page, layout = self._page(
            "第四步 · 图标",
            "给科目文件夹和软件界面换图标；不设也行，直接跳过。",
        )
        self.icon_dir_edits = {}
        rows = (
            ("png_dir", "界面图标（.png）", "选择窗口里各科目用的图标"),
            ("ico_dir", "文件夹图标（.ico）", "资源管理器里各科文件夹的图标"),
        )
        for key, title, note in rows:
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            title_label = QLabel(title)
            title_label.setFont(QFont("微软雅黑", 10, QFont.Bold))
            title_label.setFixedWidth(136)
            title_label.setToolTip(note)
            row.addWidget(title_label)

            edit = QLineEdit(self.icon_dir_of(key))
            edit.setFont(QFont("微软雅黑", 9))
            edit.setReadOnly(True)
            edit.setMinimumHeight(30)
            row.addWidget(edit, 1)
            self.icon_dir_edits[key] = edit

            change_btn = QPushButton("更改")
            change_btn.setFixedWidth(72)
            change_btn.clicked.connect(lambda _checked=False, k=key: self.browse_icon_dir(k))
            row.addWidget(change_btn)

            reset_btn = QPushButton("用默认")
            reset_btn.setFixedWidth(72)
            reset_btn.clicked.connect(lambda _checked=False, k=key: self.reset_icon_dir(k))
            row.addWidget(reset_btn)

            layout.addWidget(row_widget)

        self.icons_status = QLabel("")
        self.icons_status.setWordWrap(True)
        self.icons_status.setFont(QFont("微软雅黑", 10, QFont.Bold))
        self.icons_status.setStyleSheet("color: #0a58ca;")
        layout.addWidget(self.icons_status)
        layout.addWidget(self._hint(
            "目录里的图标按“科目名.png / 科目名.ico”命名；"
            "也可以以后在“设置 → 图标”里给单个科目指定图标。"
        ))
        layout.addStretch(1)
        return page

    def icon_dir_of(self, key):
        """当前用的图标目录（没设置过就用默认）。"""
        icons = self.config.get("icon_settings") or {}
        value = normalize_path(icons.get(key, ""))
        if value:
            return value
        return normalize_path(default_icon_settings(detect=False).get(key, ""))

    def icon_status(self, text, error=False):
        """图标页上的提示。"""
        label = getattr(self, "icons_status", None)
        if label is None:
            return
        label.setStyleSheet("color: #b91c1c;" if error else "color: #0a58ca;")
        label.setText(text)

    def refresh_icon_dir_rows(self):
        edits = getattr(self, "icon_dir_edits", None)
        if not edits:
            return
        previous = self._updating
        self._updating = True
        try:
            for key, edit in edits.items():
                edit.setText(self.icon_dir_of(key))
        finally:
            self._updating = previous

    def browse_icon_dir(self, key):
        chosen = QFileDialog.getExistingDirectory(self, "选择图标文件夹", self.icon_dir_of(key))
        if not chosen:
            return
        self.apply_icon_dir(key, chosen)

    def reset_icon_dir(self, key):
        self.apply_icon_dir(key, default_icon_settings(detect=False).get(key, ""))

    def apply_icon_dir(self, key, path):
        """写图标目录（设置 → 图标 里改的是同一份配置）。"""
        path = normalize_path(path)
        icons = self.config.setdefault("icon_settings", {})
        icons[key] = path
        self._save()
        self.refresh_icon_dir_rows()
        self.icon_status(f"图标目录已改为 {path}")

    def create_subject_folders(self):
        """一键把各科文件夹建好（等价于文件夹修复工具里只勾“创建”）。"""
        done, failed = [], []
        for name in all_subject_names(self.config):
            ok, _message = ensure_folder(subject_path_for(self.config, name))
            (done if ok else failed).append(name)
        if failed:
            self.folders_status.setStyleSheet("color: #b91c1c;")
            self.folders_status.setText(
                f"建好了 {len(done)} 个，{len(failed)} 个没建成：{'、'.join(failed)}"
                "（可能是路径所在盘不存在，或没有权限）")
        else:
            self.folders_status.setStyleSheet("color: #166534;")
            self.folders_status.setText(f"已经建好 {len(done)} 个学科文件夹。")

    def open_folder_fix_tool(self):
        """在新手向导里直接打开文件夹修复工具。"""
        existing = self.folder_fix_window
        if existing is not None:
            try:
                if existing.isVisible():
                    restore_window_soon(existing)
                    return existing
            except RuntimeError:
                self.folder_fix_window = None
        window = FolderFixWindow(self, config=self.config)
        window.finished.connect(lambda _r=0: self._after_folder_fix_tool())
        self.folder_fix_window = window
        window.show()
        restore_window_soon(window)
        return window

    def _after_folder_fix_tool(self):
        self.folder_fix_window = None
        self.config = load_config()
        restore_window_soon(self)

    def build_mode_page(self):
        page, layout = self._page(
            "第五步 · 什么时候整理桌面",
            "选择检测桌面新文件的时机。",
        )
        mode_tips = {
            "realtime": "出现新文件（夹）立即询问是否整理。",
            "schedule": "只在设定的时间点整理（时间点就在本页添加）。",
            "manual": "需要时从托盘菜单点“立即整理”。",
        }
        self.mode_buttons = {}
        group = QButtonGroup(self)
        for key, text in SCAN_MODES:
            radio = QRadioButton(text + ("（推荐）" if key == DEFAULT_SCAN_MODE else ""))
            radio.setFont(QFont("微软雅黑", 11))
            radio.setToolTip(mode_tips.get(key, ""))
            radio.toggled.connect(self.on_mode_changed)
            group.addButton(radio)
            layout.addWidget(radio)
            self.mode_buttons[key] = radio
        self.mode_group = group

        interval_row = QWidget()
        interval_layout = QHBoxLayout(interval_row)
        interval_layout.setContentsMargins(24, 0, 0, 0)
        interval_layout.setSpacing(8)
        interval_label = QLabel("检测间隔：")
        interval_label.setFont(QFont("微软雅黑", 10))
        self.interval_edit = QLineEdit(format_interval_ms(scan_interval_ms_of(self.config)))
        self.interval_edit.setFont(QFont("微软雅黑", 10))
        self.interval_edit.setFixedWidth(90)
        self.interval_edit.textChanged.connect(self.check_interval_text)
        unit = QLabel("毫秒（整数，最小 10）")
        unit.setFont(QFont("微软雅黑", 9))
        unit.setStyleSheet("color: #6b7280;")
        interval_layout.addWidget(interval_label)
        interval_layout.addWidget(self.interval_edit)
        interval_layout.addWidget(unit)
        interval_layout.addStretch(1)
        layout.addWidget(interval_row)
        self.interval_row = interval_row

        self.interval_error = QLabel("")
        self.interval_error.setFont(QFont("微软雅黑", 9))
        self.interval_error.setStyleSheet("color: #b91c1c;")
        self.interval_error.setVisible(False)
        layout.addWidget(self.interval_error)

        self.organize_on_start_checkbox = QCheckBox("启动软件时先整理一次桌面")
        self.organize_on_start_checkbox.setFont(QFont("微软雅黑", 10))
        self.organize_on_start_checkbox.setChecked(
            bool(self.config.get("organize_on_start", False)))
        layout.addWidget(self.organize_on_start_checkbox)

        # 定时模式的时间点（和设置里的“定时模式”完全一样：一行一个，可加可删）
        self.schedule_box = QWidget()
        schedule_layout = QVBoxLayout(self.schedule_box)
        schedule_layout.setContentsMargins(24, 0, 0, 0)
        schedule_layout.setSpacing(6)
        schedule_title = QLabel("时间点（到点整理一次）：")
        schedule_title.setFont(QFont("微软雅黑", 10))
        schedule_layout.addWidget(schedule_title)
        self.schedule_list = QWidget()
        self.schedule_list_layout = QVBoxLayout(self.schedule_list)
        self.schedule_list_layout.setContentsMargins(0, 0, 0, 0)
        self.schedule_list_layout.setSpacing(6)
        schedule_layout.addWidget(self.schedule_list)
        self.add_schedule_btn = QPushButton("添加时间点")
        self.add_schedule_btn.setFont(QFont("微软雅黑", 10))
        self.add_schedule_btn.setFixedWidth(120)
        self.add_schedule_btn.clicked.connect(self.add_schedule_time)
        schedule_layout.addWidget(self.add_schedule_btn)
        self.schedule_status = QLabel("")
        self.schedule_status.setWordWrap(True)
        self.schedule_status.setFont(QFont("微软雅黑", 9))
        self.schedule_status.setStyleSheet("color: #6b7280;")
        schedule_layout.addWidget(self.schedule_status)
        layout.addWidget(self.schedule_box)
        self.schedule_rows = []
        self.refresh_schedule_times()

        layout.addStretch(1)

        mode = scan_mode_of(self.config)
        (self.mode_buttons.get(mode) or self.mode_buttons[DEFAULT_SCAN_MODE]).setChecked(True)
        self.refresh_mode_rows()
        return page

    # ----- 定时模式的时间点（和设置里那套一致） -----

    def refresh_schedule_times(self):
        """按配置重建时间点行。"""
        while self.schedule_list_layout.count():
            item = self.schedule_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.schedule_rows = []
        times = schedule_times_of(self.config)
        updating = self._updating
        self._updating = True
        try:
            for index, value in enumerate(times):
                row_widget = QWidget()
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(8)
                index_label = QLabel(f"{index + 1}.")
                index_label.setFixedWidth(30)
                index_label.setFont(QFont("微软雅黑", 10, QFont.Bold))
                edit = QTimeEdit()
                edit.setDisplayFormat("HH:mm")
                edit.setFont(QFont("微软雅黑", 10))
                edit.setFixedWidth(110)
                parsed = QTime.fromString(value, "HH:mm")
                if parsed.isValid():
                    edit.setTime(parsed)
                edit.timeChanged.connect(
                    lambda _value, i=index: self.on_schedule_time_changed(i))
                delete_btn = QPushButton("删除")
                delete_btn.setFixedWidth(70)
                delete_btn.clicked.connect(lambda _, i=index: self.delete_schedule_time(i))
                row.addWidget(index_label)
                row.addWidget(edit)
                row.addWidget(delete_btn)
                row.addStretch(1)
                self.schedule_list_layout.addWidget(row_widget)
                self.schedule_rows.append({"index": index, "edit": edit})
        finally:
            self._updating = updating
        if times:
            self.schedule_status.setText(f"共 {len(times)} 个时间点。")
        else:
            self.schedule_status.setText("还没有时间点，定时整理不会执行。")

    def _default_schedule_time(self, times):
        """挑一个还没被占用的时间，优先白天。"""
        order = list(range(7, 23)) + list(range(0, 7))
        for hour in order:
            for minute in (0, 30):
                value = f"{hour:02d}:{minute:02d}"
                if value not in times:
                    return value
        return "08:00"

    def add_schedule_time(self):
        times = schedule_times_of(self.config)
        times.append(self._default_schedule_time(times))
        self.config["schedule_times"] = _coerce_schedule_times(times)
        self._save()
        self.refresh_schedule_times()

    def on_schedule_time_changed(self, index):
        if self._updating:
            return
        times = schedule_times_of(self.config)
        if index >= len(times):
            return
        row = next((item for item in self.schedule_rows if item["index"] == index), None)
        if row is None:
            return
        value = row["edit"].time().toString("HH:mm")
        if value == times[index]:
            return
        if value in [item for i, item in enumerate(times) if i != index]:
            # 重复的时间点没意义，直接还原
            self._updating = True
            row["edit"].setTime(QTime.fromString(times[index], "HH:mm"))
            self._updating = False
            self.wizard_status(f"时间点 {value} 已经有了。")
            return
        times[index] = value
        self.config["schedule_times"] = _coerce_schedule_times(times)
        self._save()

    def delete_schedule_time(self, index):
        times = schedule_times_of(self.config)
        if index >= len(times):
            return
        times.pop(index)
        self.config["schedule_times"] = _coerce_schedule_times(times)
        self._save()
        self.refresh_schedule_times()

    def on_mode_changed(self, _checked=False):
        if self._updating:
            return
        self.refresh_mode_rows()

    def refresh_mode_rows(self):
        """按当前选的模式显示/隐藏检测间隔、启动时整理、定时时间点。"""
        mode = self.current_mode()
        self.interval_row.setVisible(mode == "realtime")
        self.interval_error.setVisible(mode == "realtime" and bool(self.interval_error.text()))
        self.organize_on_start_checkbox.setVisible(mode in ("schedule", "manual"))
        self.schedule_box.setVisible(mode == "schedule")
        pages = getattr(self, "pages", None)
        if pages and 0 <= getattr(self, "_index", 0) < len(pages):
            force_layout_refresh(pages[self._index])

    def current_mode(self):
        for key, radio in self.mode_buttons.items():
            if radio.isChecked():
                return key
        return DEFAULT_SCAN_MODE

    def check_interval_text(self, text):
        """检测间隔输入框的即时校验（不合法就显示红字）。"""
        self._updating = True
        try:
            status, _value = parse_interval_text(text)
            if status == "invalid":
                self.interval_error.setText(
                    f"输入不合法，请检查！只能输入整数，最小为{MIN_SCAN_INTERVAL_MS}。")
            else:
                self.interval_error.setText("")
            self.interval_error.setVisible(
                status == "invalid" and self.current_mode() == "realtime")
        finally:
            self._updating = False

    def save_scan_mode(self):
        """保存识别模式（含检测间隔、启动时整理）。"""
        mode = self.current_mode()
        if mode == "realtime":
            status, value = parse_interval_text(self.interval_edit.text())
            if status != "ok":
                self.interval_error.setText(
                    f"输入不合法，请检查！只能输入整数，最小为{MIN_SCAN_INTERVAL_MS}。")
                self.interval_error.setVisible(True)
                self.interval_edit.setFocus()
                return False
            self.config["scan_interval_ms"] = int(value)
        self.config["scan_mode"] = mode
        self.config["organize_on_start"] = bool(self.organize_on_start_checkbox.isChecked())
        self._save()
        return True

    def build_autostart_page(self):
        page, layout = self._page(
            "第六步 · 开机自启动",
            "开机后在托盘后台运行，随时可手动打开。",
        )
        self.autostart_checkbox = QCheckBox("开机自动启动")
        self.autostart_checkbox.setFont(QFont("微软雅黑", 11))
        self.autostart_checkbox.setChecked(is_autostart_enabled())
        layout.addWidget(self.autostart_checkbox)
        layout.addStretch(1)
        return page

    def build_password_page(self):
        """第七步：管理员密码（和“设置 → 其他 → 管理员密码”里的完全一样）。"""
        page, layout = self._page(
            "第七步 · 管理员密码（可选）",
            "给下列操作加一道密码；不需要就直接跳过。",
        )
        self.password_checkbox = QCheckBox("启用管理员密码")
        self.password_checkbox.setFont(QFont("微软雅黑", 11))
        self.password_checkbox.setChecked(password_enabled(self.config))
        self.password_checkbox.toggled.connect(self.on_password_toggled)
        layout.addWidget(self.password_checkbox)

        self.scope_box = QWidget()
        scope_layout = QVBoxLayout(self.scope_box)
        scope_layout.setContentsMargins(24, 2, 0, 2)
        scope_layout.setSpacing(4)
        scope_label = QLabel("密码作用范围")
        scope_label.setFont(QFont("微软雅黑", 10, QFont.Bold))
        scope_layout.addWidget(scope_label)
        self.scope_boxes = {}
        scopes = self.config.get("password", {}).get("scopes", {})
        for key, text in PASSWORD_SCOPES:
            box = QCheckBox(text)
            box.setFont(QFont("微软雅黑", 10))
            box.setChecked(bool(scopes.get(key, True)))
            box.toggled.connect(lambda checked, k=key: self.on_scope_toggled(k, checked))
            scope_layout.addWidget(box)
            self.scope_boxes[key] = box
        layout.addWidget(self.scope_box)

        password_row = QHBoxLayout()
        self.password_btn = QPushButton(
            "设置管理员密码" if not password_enabled(self.config) else "修改管理员密码")
        self.password_btn.setFont(QFont("微软雅黑", 10))
        self.password_btn.setMinimumHeight(32)
        self.password_btn.clicked.connect(self.change_password)
        password_row.addWidget(self.password_btn)
        password_row.addStretch(1)
        layout.addLayout(password_row)

        self.password_status = QLabel("")
        self.password_status.setWordWrap(True)
        self.password_status.setFont(QFont("微软雅黑", 10))
        self.password_status.setStyleSheet("color: #0a58ca;")
        layout.addWidget(self.password_status)

        layout.addWidget(self._hint(
            "取消勾选作用范围、关闭密码都要先输入当前密码。"
            "忘记密码：用“设置 → 其他 → 恢复默认设置”把它关掉"
            "（其它设置也会一起回到默认值）。"
        ))
        self.refresh_password_scope_state()
        layout.addStretch(1)
        return page

    def refresh_password_scope_state(self):
        """按配置回填密码页的勾选状态和按钮文字。"""
        if not hasattr(self, "password_checkbox"):
            return
        enabled = password_enabled(self.config)
        self._updating = True
        try:
            self.password_checkbox.setChecked(enabled)
            self.scope_box.setEnabled(enabled)
            self.password_btn.setText("修改管理员密码" if enabled else "设置管理员密码")
        finally:
            self._updating = False

    def on_password_toggled(self, checked):
        """勾上=设置密码；取消=验证当前密码后关闭（和设置里那套一致）。"""
        if self._updating:
            return
        if checked:
            dialog = AdminPasswordDialog(self)
            if run_dialog(dialog) != QDialog.Accepted:
                # 没设成密码：勾选还原，配置里也不留记录
                self.refresh_password_scope_state()
                self.password_status.setText("没有设置密码，这一步保持未启用。")
                restore_window_soon(self)
                return
            self.config = load_config()
            self.config["password"]["enabled"] = True
            for key, _ in PASSWORD_SCOPES:
                self.config["password"]["scopes"][key] = True
            self._save()
            self.password_status.setText("管理员密码已启用，下面四项默认全选。")
        else:
            if not ask_admin_password(
                    self, scope="open", reason="请输入管理员密码以关闭密码保护："):
                self.refresh_password_scope_state()
                restore_window_soon(self)
                return
            self.config = load_config()
            self.config["password"]["enabled"] = False
            self._save()
            self.password_status.setText("管理员密码已关闭。")
        self.config = load_config()
        self.refresh_password_scope_state()
        restore_window_soon(self)

    def on_scope_toggled(self, key, checked):
        """勾选作用范围不用密码；取消勾选要验证（防止别人随手关掉保护）。"""
        if self._updating:
            return
        if not checked and password_enabled(self.config):
            label = dict(PASSWORD_SCOPES).get(key, key)
            if not ask_admin_password(
                    self, scope=key, reason=f"请输入管理员密码以取消“{label}”范围："):
                self._updating = True
                try:
                    box = self.scope_boxes.get(key)
                    if box is not None:
                        box.setChecked(True)
                finally:
                    self._updating = False
                restore_window_soon(self)
                return
        self.config.setdefault("password", {}).setdefault("scopes", {})[key] = bool(checked)
        self._save()

    def change_password(self):
        dialog = AdminPasswordDialog(self)
        if run_dialog(dialog) == QDialog.Accepted:
            self.config = load_config()
            self.refresh_password_scope_state()
            self.password_status.setText("管理员密码已保存。")
        restore_window_soon(self)

    def build_tutorial_page(self):
        page, layout = self._page(
            "第八步 · 上手教程",
            "六张动图逐张查看，也可以直接看完整视频。",
        )
        steps = QLabel(
            "1. 把文件拖到桌面；\n"
            "2. 在提示窗口里选学科，文件自动归位；\n"
            "3. 需要还原时，在“移动完成”窗口点“撤销”。"
        )
        steps.setWordWrap(True)
        steps.setFont(QFont("微软雅黑", 10))
        layout.addWidget(steps)

        # 动图一次只显示一张：切到哪张才开始播哪张（轮播控件和“使用说明”窗口共用）
        self.gif_carousel = GifCarousel()
        self.gif_view = self.gif_carousel.gif_view
        self.gif_caption = self.gif_carousel.gif_caption
        self.gif_counter = self.gif_carousel.gif_counter
        self.gif_prev_btn = self.gif_carousel.gif_prev_btn
        self.gif_next_btn = self.gif_carousel.gif_next_btn
        self.gif_movies = self.gif_carousel.movies
        layout.addWidget(self.gif_carousel)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        video_btn = QPushButton(TUTORIAL_VIDEO_TEXT)
        video_btn.setFont(QFont("微软雅黑", 10, QFont.Bold))
        video_btn.setMinimumHeight(34)
        video_btn.clicked.connect(lambda: self.open_link(TUTORIAL_URL))
        buttons.addWidget(video_btn)

        github_btn = QPushButton("代码仓库（GitHub）")
        github_btn.setFont(QFont("微软雅黑", 10))
        github_btn.setMinimumHeight(34)
        if GITHUB_URL:
            github_btn.clicked.connect(lambda: self.open_link(GITHUB_URL))
        else:
            github_btn.setEnabled(False)
            github_btn.setToolTip("仓库还在准备中")
        buttons.addWidget(github_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addStretch(1)
        return page

    def show_gif(self, index):
        """兼容旧调用：动图轮播在 GifCarousel 里。"""
        return self.gif_carousel.show_gif(index)

    def step_gif(self, delta):
        return self.gif_carousel.step_gif(delta)

    def open_link(self, target):
        """用系统默认方式打开链接或目录。"""
        target = (target or "").strip()
        if not target:
            return
        try:
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", target):
                os.startfile(target)      # noqa: S606 - 打开网页
            else:
                os.startfile(target)
        except Exception:
            QMessageBox.warning(self, "打不开", f"没能打开：\n{target}")
            restore_window_soon(self)

    def build_finish_page(self):
        page, layout = self._page(
            "准备好了",
            "点“开始使用”，程序进入托盘并开始监视桌面。",
        )
        body = QLabel(
            "托盘图标右键：打开设置 / 文件夹修复工具 / 立即整理；双击打开设置。"
        )
        body.setWordWrap(True)
        body.setFont(QFont("微软雅黑", 10))
        layout.addWidget(body)

        self.tutorial_back_btn = QPushButton("再看一遍上手教程")
        self.tutorial_back_btn.setFont(QFont("微软雅黑", 10))
        self.tutorial_back_btn.setMinimumHeight(34)
        self.tutorial_back_btn.clicked.connect(lambda: self.goto_page(8))
        layout.addWidget(self.tutorial_back_btn)
        layout.addStretch(1)
        return page

    # ---------- 翻页 ----------

    def goto_page(self, index):
        index = max(0, min(len(self.pages) - 1, int(index)))
        previous = self.stack.currentWidget()      # 先记下上一页，切完拿它做翻页动画
        old_index = self._index
        self._index = index
        self.stack.setCurrentIndex(index)
        self.prev_btn.setEnabled(index > 0)
        last = index == len(self.pages) - 1
        self.next_btn.setText("开始使用" if last else "下一步")
        # 页脚步数和各页标题（第一步…第八步）保持同一套编号
        if index == 0:
            self.step_label.setText(f"共 {GUIDE_STEP_COUNT} 步")
        elif last:
            self.step_label.setText("设置完成")
        else:
            self.step_label.setText(f"第 {index} / {GUIDE_STEP_COUNT} 步")
        # 左下角的小按钮：欢迎页给“使用推荐设置”，有设置项的几步给“跳过这一步”
        self.recommended_btn.setVisible(index == 0)
        self.skip_step_btn.setVisible(index in RECOMMENDED_STEP_KEYS)
        page = self.pages[index]
        if hasattr(page, "scroll"):
            force_layout_refresh(page.scroll)
        # 换页：抓上一页的画面淡出（翻页感），不做位置动画，页面不会上下抖
        self.animate_page_change(previous, 1 if index >= old_index else -1)

    def animate_page_change(self, previous, direction=1):
        """换页动画：淡入淡出 + 轻微翻页（下一步往左、上一步往右）；抓不到画面就纯淡入。"""
        try:
            overlay = crossfade_pages(self.stack, previous, keep=self._animations,
                                      direction=direction)
        except Exception:
            overlay = None
        if overlay is not None:
            return overlay
        try:
            return animate_fade_slide(self.stack.currentWidget(), keep=self._animations)
        except Exception:
            return None

    def showEvent(self, event):
        """打开向导时整窗淡入一下。"""
        super().showEvent(event)
        if getattr(self, "_fade_done", False):
            return
        self._fade_done = True
        try:
            self.setWindowOpacity(0.0)
            animation = QPropertyAnimation(self, b"windowOpacity", self)
            animation.setDuration(260)
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.OutCubic)
            animation.finished.connect(lambda: self.setWindowOpacity(1.0))
            animation.start()
            self._animations.append(animation)
        except Exception:
            try:
                self.setWindowOpacity(1.0)
            except Exception:
                pass

    def next_page(self):
        if not self.apply_current_page():
            return
        if self._index >= len(self.pages) - 1:
            self.accept()
            return
        self.goto_page(self._index + 1)

    def prev_page(self):
        self.apply_current_page()
        self.goto_page(self._index - 1)

    def current_index(self):
        return self._index

    def apply_current_page(self):
        """离开这一页之前把这一页的设置存下来；有问题返回 False 留在这一页。"""
        if self._index == 1:
            return self.save_desktop_paths()
        if self._index == 3:
            # 科目、文件夹位置、图标都是改完即时保存的，离开时不用再写
            return True
        if self._index == 5:
            return self.save_scan_mode()
        if self._index == 6:
            return self.save_autostart()
        return True

    def save_autostart(self):
        checked = bool(self.autostart_checkbox.isChecked())
        try:
            set_autostart(checked)
        except Exception as exc:
            QMessageBox.warning(self, "设置失败",
                                f"没能设置开机自启动：{exc}\n可以先跳过，以后再设。")
            restore_window_soon(self)
        self.config["autostart_enabled"] = checked
        self._save()
        return True

    # ---------- 跳过 / 使用推荐设置 ----------

    def apply_recommended(self, keys=None):
        """把推荐（默认）值写进配置。

        keys 为空表示全部；否则只写这几项。写完顺手把界面上的控件回填一遍。
        """
        recommended = recommended_settings()
        for key, value in recommended.items():
            if keys is not None and key not in keys:
                continue
            if key == "subjects":
                # 科目回到默认那几科；文件夹位置下面会补齐
                self.config["subjects"] = default_subject_records()
                ensure_default_subject_paths(self.config)
                continue
            if key == "icon_settings":
                # 推荐的图标设置 = 按默认目录重新认一遍（不会留下清空标记）
                self.config["icon_settings"] = default_icon_settings(detect=True)
                continue
            if key == "subject_paths":
                # 学科文件夹不覆盖用户已有的设置，只把缺的补上
                ensure_default_subject_paths(self.config)
                continue
            if key == "password_enabled":
                # 推荐值 = 不启用密码。已经设了密码就不在这儿偷偷关掉（要关得输密码）
                password = self.config.setdefault("password", {})
                if not password.get("enabled"):
                    password["enabled"] = bool(value)
                continue
            self.config[key] = value
        self._save()
        self.sync_controls_from_config()
        return True

    def skip_current_step(self):
        """跳过这一步：写入推荐设置，然后去下一步。"""
        keys = RECOMMENDED_STEP_KEYS.get(self._index)
        if keys:
            self.apply_recommended(keys)
            self.wizard_status("这一步已按推荐设置填好，以后随时能在设置里改。")
        if self._index >= len(self.pages) - 1:
            self.accept()
            return
        self.goto_page(self._index + 1)

    def use_recommended(self):
        """欢迎页上的“使用推荐设置”：全部用推荐值，直接到最后一页。"""
        self.apply_recommended(None)
        self.goto_page(len(self.pages) - 1)

    def sync_controls_from_config(self):
        """把配置里的值回填到各页控件（用推荐设置之后调用）。"""
        self._updating = True
        try:
            self.refresh_desktop_rows()
            self.refresh_subject_rows()
            self.refresh_path_rows()
            self.refresh_icon_dir_rows()
            mode = scan_mode_of(self.config)
            for key, radio in self.mode_buttons.items():
                radio.setChecked(key == mode)
            self.interval_edit.setText(format_interval_ms(scan_interval_ms_of(self.config)))
            self.interval_error.setText("")
            self.organize_on_start_checkbox.setChecked(
                bool(self.config.get("organize_on_start", False)))
            self.refresh_mode_rows()
            self.autostart_checkbox.setChecked(
                bool(self.config.get("autostart_enabled", False)))
            self.refresh_password_scope_state()
            if hasattr(self, "password_status"):
                self.password_status.setText("")
            if hasattr(self, "logging_checkbox"):
                self.logging_checkbox.setChecked(log_enabled(self.config))
        finally:
            self._updating = False

    # ---------- 小工具 ----------

    def _save(self):
        error = commit_config(self.config)
        if error:
            QMessageBox.warning(self, "保存失败", f"设置没能保存：{error}")
            restore_window_soon(self)
            return False
        return True

    def wizard_status(self, text, error=False):
        """向导里的提示文字：就近显示在“学科文件夹”那一页的状态行上。"""
        label = getattr(self, "folders_status", None)
        if label is not None:
            label.setStyleSheet("color: #b91c1c;" if error else "color: #0a58ca;")
            label.setText(text)
        if error:
            QMessageBox.information(self, "请检查", text)
            restore_window_soon(self)

    def closeEvent(self, event):
        # 关掉窗口 = 跳过向导：设置保留，程序照常启动
        super().closeEvent(event)


# ---------------- 托盘 ----------------

class TrayController(QObject):
    def __init__(self, monitor):
        super().__init__()
        self.monitor = monitor
        self.settings_dialog = None
        self.folder_fix_window = None
        self.tray = QSystemTrayIcon(resource_icon(APP_ICON_NAME), self)
        self.tray.setToolTip(f"{APP_NAME} {APP_VERSION}")
        try:
            monitor.organize_finished.connect(self.on_organize_finished)
        except Exception:
            pass

        # 左键单击托盘图标也弹这个菜单；等一下确认不是双击再弹
        self._menu_timer = QTimer(self)
        self._menu_timer.setSingleShot(True)
        self._menu_timer.setInterval(TRAY_MENU_DELAY_MS)
        self._menu_timer.timeout.connect(self.show_tray_menu)

        menu = QMenu()
        menu.setStyleSheet(TRAY_MENU_STYLE)
        menu.setMinimumWidth(196)

        # 只有非实时模式才需要手动触发（实时模式本来就在一直检测），放最上面
        self.organize_action = menu.addAction("立即整理")
        self.organize_action.setToolTip("马上按“桌面目录”的顺序整理一次，直到全部整理完")
        self.organize_action.setIcon(
            load_icon_or_standard(ORGANIZE_ICON_NAMES, QStyle.SP_BrowserReload)
        )
        self.organize_action.triggered.connect(self.start_organize_now)

        self.settings_action = menu.addAction("打开设置")
        self.settings_action.setToolTip("打开设置窗口（双击托盘图标也可以）")
        self.settings_action.setIcon(
            load_icon_or_standard(SETTINGS_ICON_NAME, QStyle.SP_FileDialogDetailedView)
        )
        self.settings_action.triggered.connect(self.open_settings)

        self.folder_fix_action = menu.addAction("文件夹修复工具")
        self.folder_fix_action.setToolTip("创建 / 重新创建学科文件夹、重写文件夹图标、放桌面快捷方式、固定到快速访问和开始菜单")
        self.folder_fix_action.setIcon(fix_folder_tool_icon())
        self.folder_fix_action.triggered.connect(self.open_folder_fix_tool)

        menu.addSeparator()

        self.exit_action = menu.addAction("退出程序")
        self.exit_action.setToolTip("退出软件")
        self.exit_action.setIcon(
            load_icon_or_standard(EXIT_ICON_NAME, QStyle.SP_DialogCloseButton)
        )
        self.exit_action.triggered.connect(self.exit_program)

        # 每次弹出菜单前刷新一下（模式可能刚被改过、也可能正在整理）
        menu.aboutToShow.connect(self.refresh_tray_menu)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_activated)
        self.tray.show()
        self.refresh_tray_menu()

    def show_tray_menu(self):
        """把菜单弹在鼠标位置（右键自动弹，左键点托盘图标也走这里）。"""
        menu = self.tray.contextMenu()
        if menu is None:
            return
        self.refresh_tray_menu()
        try:
            menu.popup(QCursor.pos())
        except Exception:
            pass

    def scan_mode_now(self):
        """当前配置里的识别模式（每次现读，避免和设置窗口不同步）。"""
        try:
            return scan_mode_of(load_config())
        except Exception:
            return DEFAULT_SCAN_MODE

    def refresh_tray_menu(self):
        """“立即整理”只在非实时模式出现；正在整理时变成不可点的状态提示。"""
        try:
            mode = self.scan_mode_now()
            if mode == "realtime":
                self.organize_action.setVisible(False)
                return
            self.organize_action.setVisible(True)
            busy = bool(getattr(self.monitor, "organize_active", False))
            self.organize_action.setText("正在整理桌面…" if busy else "立即整理")
            self.organize_action.setEnabled(not busy)
        except Exception:
            pass

    def show_tray_message(self, text, timeout=3000):
        try:
            self.tray.showMessage(APP_NAME, text, QSystemTrayIcon.Information, timeout)
        except Exception:
            pass

    def start_organize_now(self):
        """托盘“立即整理”：马上跑一次整理，做法和定时到点完全一样。

        这里刻意不抛任何错误：正在整理、刚到定时时间、没有可用桌面目录
        这些情况都只用气泡提示一下。
        """
        monitor = self.monitor
        self.refresh_tray_menu()
        if monitor is None:
            return False
        try:
            mode = self.scan_mode_now()
        except Exception:
            mode = DEFAULT_SCAN_MODE
        if mode == "realtime":
            self.show_tray_message("实时模式下会一直自动检测桌面，不需要手动整理。")
            return False
        if getattr(monitor, "organize_active", False):
            # 可能是上一次还没整理完，也可能是定时任务刚好在这一刻开始
            self.show_tray_message("正在整理桌面，请等这一次整理完。")
            return False
        try:
            monitor.apply_scan_settings()
        except Exception:
            pass
        started = False
        try:
            started = bool(monitor.start_organize_run("立即整理"))
        except Exception:
            started = False
        if started:
            self.show_tray_message("开始整理桌面……")
        else:
            self.show_tray_message("没有可用的桌面目录，暂时不能整理。")
        self.refresh_tray_menu()
        return started

    def on_activated(self, reason):
        """托盘图标点击：左键单击弹菜单，双击打开设置。"""
        if reason == QSystemTrayIcon.Trigger:
            # 单击也弹菜单；稍等一下，如果紧接着来了双击就改成打开设置
            self._menu_timer.start()
        elif reason == QSystemTrayIcon.DoubleClick:
            self._menu_timer.stop()
            self.open_settings()

    def on_organize_finished(self, reason):
        """定时/启动/手动整理跑完后用托盘气泡提示一句。"""
        self.show_tray_message((reason or "整理桌面") + "完成。", 4000)

    def restore_selector_if_open(self):
        selector = self.monitor.current_selector
        if selector is not None and selector.isVisible():
            restore_window_soon(selector)

    def open_settings(self):
        existing = self.settings_dialog
        if existing is not None and existing.isVisible():
            restore_window_soon(existing)
            return
        dialog = SettingsWindow(monitor=self.monitor)
        dialog.setWindowModality(Qt.ApplicationModal)
        dialog.finished.connect(self.on_settings_closed)
        self.settings_dialog = dialog
        dialog.show()
        restore_window_soon(dialog)

    def on_settings_closed(self, _result=0):
        QTimer.singleShot(0, self._clear_settings_dialog)
        self.restore_selector_if_open()

    def _clear_settings_dialog(self):
        self.settings_dialog = None

    def open_folder_fix_tool(self, config=None):
        """文件夹修复工具：单独窗口（托盘右键菜单和设置里都能打开）。"""
        existing = getattr(self, "folder_fix_window", None)
        if existing is not None:
            try:
                if existing.isVisible():
                    restore_window_soon(existing)
                    return existing
            except RuntimeError:
                self.folder_fix_window = None
        if not isinstance(config, dict):
            # 从菜单触发时 Qt 会把 checked 传进来，这里要当没传
            config = None
        try:
            window = FolderFixWindow(None, config=config)
        except Exception as exc:
            QMessageBox.warning(None, "打开失败", f"文件夹修复工具打不开：{exc}")
            return None
        self.folder_fix_window = window
        window.show()
        restore_window_soon(window)
        return window

    def exit_program(self):
        if not ask_admin_password(None, scope="exit"):
            self.restore_selector_if_open()
            return
        QApplication.quit()


# ---------------- 只允许开一个：同名进程检测 ----------------

def iter_process_ids():
    """当前所有进程的进程号（拿不到就返回空列表）。"""
    try:
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        capacity = 4096
        while True:
            buffer = (ctypes.c_ulong * capacity)()
            needed = ctypes.c_ulong()
            if not psapi.EnumProcesses(ctypes.byref(buffer),
                                       ctypes.sizeof(buffer),
                                       ctypes.byref(needed)):
                return []
            count = needed.value // ctypes.sizeof(ctypes.c_ulong)
            if count < capacity:
                return [int(buffer[i]) for i in range(count) if buffer[i]]
            capacity *= 2
            if capacity > 262144:
                return []
    except Exception:
        return []


def process_image_path(pid):
    """某个进程的可执行文件完整路径（拿不到返回空串）。"""
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = ctypes.c_ulong(1024)
            buffer = ctypes.create_unicode_buffer(size.value)
            ok = kernel32.QueryFullProcessImageNameW(
                handle, 0, buffer, ctypes.byref(size))
            return buffer.value if ok else ""
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return ""


def process_command_lines():
    """{进程号: 命令行}（拿不到就返回空字典，用来认出“同一个脚本的另一次运行”）。"""
    try:
        import win32com.client
        service = win32com.client.GetObject("winmgmts:")
        result = {}
        for item in service.ExecQuery("SELECT ProcessId, CommandLine FROM Win32_Process"):
            try:
                result[int(item.ProcessId)] = str(item.CommandLine or "")
            except Exception:
                continue
        return result
    except Exception:
        return {}


def is_same_app(image_path, command_line=""):
    """这个进程是不是“本软件的另一个实例”。

    · 打包成 exe 之后：可执行文件名一样就算（复制到别的目录、改了名的也算同一个软件）；
    · 用源码跑的时候：只认 python / pythonw，而且命令行里要带着这个脚本
      （不然会把别人在跑的 Python 脚本一起算进来）。
    """
    name = os.path.basename(str(image_path or "")).lower()
    if not name:
        return False
    if getattr(sys, "frozen", False):
        return name == os.path.basename(str(sys.executable)).lower()
    if name not in ("python.exe", "pythonw.exe"):
        return False
    script = os.path.basename(str(__file__)).lower()
    return bool(script) and script in str(command_line or "").lower()


def instance_pid_path():
    """记着“上次运行的是哪个进程”的小文件（放在软件目录里）。"""
    return Path(APP_DIR) / "instance.pid"


def read_instance_pid():
    """读上次运行记下的进程号（没有/不合法返回 0）。"""
    try:
        text = instance_pid_path().read_text(encoding="utf-8").strip()
        pid = int(text)
        return pid if pid > 0 else 0
    except Exception:
        return 0


def write_instance_pid():
    """把自己的进程号记下来（下次启动就能认出“谁在运行”）。"""
    try:
        instance_pid_path().write_text(str(os.getpid()), encoding="utf-8")
        return True
    except Exception:
        return False


def clear_instance_pid():
    """退出时把自己那份进程号删掉（只删属于当前进程的）。"""
    try:
        path = instance_pid_path()
        if path.exists() and read_instance_pid() == os.getpid():
            path.unlink()
    except Exception:
        pass


def _looks_like_our_process(pid, command_lines=None):
    """粗略判断这个进程像不像本软件（进程号可能被系统回收，所以只看种类）。"""
    image = process_image_path(pid)
    if not image:
        return False
    if is_same_app(image, (command_lines or {}).get(int(pid), "")):
        return True
    name = os.path.basename(image).lower()
    if getattr(sys, "frozen", False):
        return name == os.path.basename(str(sys.executable)).lower()
    return name in ("python.exe", "pythonw.exe")


def same_app_processes():
    """所有“本软件的另一个实例”：[{pid, name, path}]，不含自己（和自己的启动器）。

    打包成单文件 exe 时，PyInstaller 会先起一个和自己同名的引导进程，再起真正的程序，
    那个引导进程就是自己的父进程，所以要把它排除掉，否则每次启动都会误报。
    除了按名字找，还会看一眼实例记录文件（instance.pid）—— 这样源码方式运行时
    即使拿不到命令行，也能认出已经在跑的那个。
    """
    me = {os.getpid()}
    try:
        me.add(os.getppid())
    except Exception:
        pass
    command_lines = process_command_lines()
    alive = set(iter_process_ids())
    others = {}
    for pid in sorted(alive):
        if pid in me:
            continue
        image = process_image_path(pid)
        if not image:
            continue
        if not is_same_app(image, command_lines.get(pid, "")):
            continue
        others[int(pid)] = {"pid": int(pid), "name": os.path.basename(image), "path": image}

    recorded = read_instance_pid()
    if recorded and recorded not in me and recorded in alive and recorded not in others:
        if _looks_like_our_process(recorded, command_lines):
            others[int(recorded)] = {
                "pid": int(recorded),
                "name": os.path.basename(process_image_path(recorded))
                        or os.path.basename(str(sys.executable)),
                "path": process_image_path(recorded),
            }
    return [others[pid] for pid in sorted(others)]


def terminate_process(pid):
    """强制结束一个进程（成功返回 True）。"""
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x0001 | 0x1000, False, int(pid))  # TERMINATE | QUERY_LIMITED
        if not handle:
            return False
        try:
            return bool(kernel32.TerminateProcess(handle, 1))
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return False


def wait_processes_gone(pids, timeout=5.0):
    """等这些进程真的结束掉；返回还没结束的进程号列表。"""
    targets = {int(pid) for pid in pids}
    if not targets:
        return []
    deadline = time.time() + max(0.5, float(timeout))
    while True:
        alive = set(iter_process_ids())
        remaining = sorted(targets & alive)
        if not remaining:
            return []
        if time.time() >= deadline:
            return remaining
        time.sleep(0.15)


def ask_restart_or_close(parent, others):
    """已经有实例在运行时的小对话框：重启软件 / 关闭提示（两个平级按钮）。

    返回 True 表示用户选择“重启软件”。
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"{APP_NAME} 已经在运行")
    dialog.setFont(QFont("微软雅黑", 10))
    dialog.setWindowFlags(
        Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
    )
    apply_window_icon(dialog)
    dialog.setMinimumWidth(420)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 18, 20, 14)
    layout.setSpacing(12)

    row = QHBoxLayout()
    row.setSpacing(12)
    icon_label = QLabel()
    icon_label.setFixedSize(32, 32)
    icon = resource_icon(APP_ICON_NAME)
    if not icon.isNull():
        icon_label.setPixmap(icon.pixmap(32, 32))
    icon_label.setAlignment(Qt.AlignTop)
    row.addWidget(icon_label, 0, Qt.AlignTop)

    count = len(others or [])
    text = (f"已经有一个“{APP_NAME}”在运行。\n"
            + (f"（还检测到 {count - 1} 个）\n" if count > 1 else "")
            + "要结束它并重新启动吗？")
    text_label = QLabel(text)
    text_label.setWordWrap(True)
    text_label.setFont(QFont("微软雅黑", 10))
    row.addWidget(text_label, 1)
    layout.addLayout(row)

    bottom = QHBoxLayout()
    bottom.setSpacing(10)
    bottom.addStretch(1)
    restart_btn = QPushButton("重启软件")
    restart_btn.setMinimumSize(120, 34)
    restart_btn.setToolTip("结束已经在运行的那个，用这次启动的继续（"
                           "如果它正在移动文件，这次移动会被中断）")
    restart_btn.clicked.connect(dialog.accept)
    bottom.addWidget(restart_btn)

    close_btn = QPushButton("关闭提示")
    close_btn.setMinimumSize(120, 34)
    close_btn.setDefault(True)          # 回车 = 什么都不做，避免误杀
    close_btn.setAutoDefault(True)
    close_btn.clicked.connect(dialog.reject)
    bottom.addWidget(close_btn)
    layout.addLayout(bottom)

    accepted = run_dialog(dialog) == QDialog.Accepted
    if parent is not None:
        restore_window_soon(parent)
    return accepted


def handle_duplicate_instance(parent=None):
    """启动时发现有另一个实例：让用户选“重启软件”还是“关闭提示”。

    返回 True = 继续启动这次的程序；False = 这次不启动（直接退出）。
    """
    try:
        others = same_app_processes()
    except Exception:
        return True
    if not others:
        return True

    if not ask_restart_or_close(parent, others):
        return False

    for item in others:
        terminate_process(item["pid"])
    remaining = wait_processes_gone([item["pid"] for item in others], timeout=5.0)
    if remaining:
        QMessageBox.warning(
            parent, "没能结束已经在运行的那个",
            "还有进程在运行：" + "、".join(str(pid) for pid in remaining)
            + "\n请到任务管理器里结束它，然后再启动本软件。",
        )
        return False
    return True


# ---------------- 入口 ----------------

def should_check_autostart(config):
    """是否需要启动时检测并提示开机自启动。"""
    return bool(config.get("check_autostart_on_start", True)) and not is_autostart_enabled()


def show_autostart_prompt():
    """启动时询问是否开启开机自启动：使用程序图标，并提供“不再提醒”。"""
    box = QMessageBox()
    box.setWindowTitle("开机自启动")

    icon_path = resource_path(APP_ICON_NAME)
    if icon_path.exists():
        box.setWindowIcon(QIcon(str(icon_path)))
        pixmap = QPixmap(str(icon_path))
        if not pixmap.isNull():
            box.setIconPixmap(pixmap.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    else:
        box.setIcon(QMessageBox.Question)

    box.setText("未开启开机自启动，是否现在开启？")
    ok_btn = box.addButton("确定", QMessageBox.AcceptRole)
    box.addButton("取消", QMessageBox.RejectRole)
    box.setDefaultButton(ok_btn)

    remind_checkbox = QCheckBox("不再提醒")
    remind_checkbox.setChecked(False)
    box.setCheckBox(remind_checkbox)

    box.exec_()

    if remind_checkbox.isChecked():
        config = load_config()
        config["check_autostart_on_start"] = False
        save_config(config)

    if box.clickedButton() is ok_btn:
        try:
            set_autostart(True)
        except Exception:
            pass


def resource_report():
    """把附带资源的解析结果拼成一段文字（打包后自查用）。"""
    lines = [
        f"程序目录 APP_DIR   ：{APP_DIR}",
        f"资源目录 resource_dir：{resource_dir()}",
        f"打包临时目录 _MEIPASS：{getattr(sys, '_MEIPASS', '（没有，说明没打包）')}",
        "",
    ]
    for name in (APP_ICON_NAME, PASSWORD_ICON_NAME, COMPLETE_ICON_NAME,
                 SETTINGS_ICON_NAME, EXIT_ICON_NAME, BACKGROUND_IMAGE_NAME,
                 FIX_FOLDER_ICON_NAME):
        path = resource_path(name)
        try:
            ok = path.is_file()
        except Exception:
            ok = False
        lines.append(f"{'[有]' if ok else '[缺]'} {name:16s} {path}")
    icon_dir = find_bundled_icon_dir()["png"]
    lines.append(f"{'[有]' if Path(icon_dir).is_dir() else '[缺]'} 软件目录图标夹    {icon_dir}")
    ico_dir = Path(normalize_path(FOLDER_ICON_DIR_DEFAULT))
    lines.append(f"{'[有]' if ico_dir.is_dir() else '[缺]'} 各科文件夹图标夹  {ico_dir}")
    arrow = resource_path(WIZARD_ARROW_ICON_NAME)
    lines.append(f"{'[有]' if arrow.is_file() else '[缺]'} 向导右箭头图标    {arrow}"
                 "（没有也没关系，程序会自己画一个）")
    found_gifs = [name for name, _caption in WELCOME_GIFS
                  if tutorial_gif_path(name) is not None]
    lines.append(f"{found_gifs and '[有]' or '[缺]'} 新手教程动图      "
                 f"找到 {len(found_gifs)} / {len(WELCOME_GIFS)} 张"
                 f"（放在 {TUTORIAL_DIR_NAME} 文件夹里）")
    builtin_root = builtin_icon_root()
    builtin_index = builtin_icon_index()
    builtin_books = sum(len(books) for books in builtin_index.values())
    lines.append(f"{'[有]' if builtin_index else '[缺]'} 内置图标          {builtin_root}"
                 f"（{len(builtin_index)} 个科目 / {builtin_books} 册；"
                 f"设置“图标”页可在内置图标和自定义图标之间切换）")
    docs_text, docs_path = read_docs_text()
    lines.append(f"{docs_path and '[有]' or '[缺]'} 使用说明文件      "
                 f"{docs_path if docs_path else '没找到（说明窗口里显示内置简介）'}"
                 f"（{len(docs_text)} 字）")
    image_dir = ((docs_path.parent if docs_path else APP_DIR) / DOCS_IMAGE_DIR_NAME)
    images = []
    try:
        if image_dir.is_dir():
            images = [p for p in sorted(image_dir.iterdir())
                      if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".webp")]
    except Exception:
        images = []
    lines.append(f"{images and '[有]' or '[缺]'} 说明插图          "
                 f"{image_dir}（找到 {len(images)} 张；缺的会显示“截图待补充”占位框）")
    log_folder = log_dir()
    log_ok = False
    try:
        log_folder.mkdir(parents=True, exist_ok=True)
        probe = log_folder / ".write_test"
        probe.write_text("1", encoding="utf-8")
        probe.unlink()
        log_ok = True
    except Exception:
        log_ok = False
    lines.append(f"{'[有]' if log_ok else '[缺]'} 日志目录          {log_folder}"
                 f"（{'可写' if log_ok else '写不进去，日志会自动跳过'}）")
    lines.append("")
    lines.append("（上面那几行图标是软件自己的窗口/托盘图标，打包时必须 [有]；")
    lines.append("  向导右箭头、新手教程动图、使用说明和最后两行学科图标都属于可选：")
    lines.append("  箭头图标没有时程序会自己画一个，动图没放时向导里显示“待添加”，")
    lines.append("  说明文件没打进去时说明窗口显示内置简介，")
    lines.append("  学科图标不随 exe 打包，要带就把 foldericons 文件夹放在 exe 旁边，"
                 "文件夹图标放 D:\\foldericons；")
    lines.append("  两处都没有时，各科图标就是“未设置”，界面显示默认的灰色单字图标；")
    lines.append("  内置图标（文件夹图标目录里的教材封面）会被打进 exe，"
                 "设置里选“内置图标”就有图标了。）")
    return "\n".join(lines)


def main():
    args = sys.argv[1:]
    test_dir = None
    if "--check-resources" in args:
        # 自查：确认图标、背景图这些附带资源能不能从当前运行位置取到
        report = resource_report()
        print(report)
        try:
            Path(APP_DIR / "资源自查.txt").write_text(report, encoding="utf-8")
        except Exception:
            pass
        sys.exit(0)
    if "--test" in args:
        index = args.index("--test")
        if index + 1 >= len(args):
            print("用法: python V1.6.py --test <临时目录>")
            sys.exit(2)
        test_dir = args[index + 1]

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    # 没被捕获的异常也记进日志（用户上报时能看到完整堆栈）
    install_exception_logger()

    # 只能开一个：发现已经有同名进程时，让用户选“重启软件”还是“关闭提示”
    try:
        if not handle_duplicate_instance():
            sys.exit(0)
    except SystemExit:
        raise
    except Exception:
        pass
    # 记下自己的进程号；退出时再删掉（方便下次启动认出“谁在运行”）
    try:
        write_instance_pid()
        app.aboutToQuit.connect(clear_instance_pid)
    except Exception:
        pass

    # 没有配置文件 = 第一次运行（新装 / 刚拿到 exe）：走一遍新手向导
    first_run = welcome_wizard_needed()
    config = load_config()
    # 启动记一条，顺手清掉太旧的日志文件
    prune_logs()
    log_startup(config)
    try:
        app.aboutToQuit.connect(log_shutdown)
    except Exception:
        pass
    if first_run:
        # 第一次运行：写入默认配置（含自动识别到的桌面目录）
        save_config(config)
    else:
        # 历史配置里可能存着正斜杠路径、也可能还没有 desktop_paths，
        # 启动时自动修正路径并补上识别到的桌面目录
        migrate_config_paths()

    if first_run and not test_dir:
        # 向导期间不启动托盘、也不做任何检测和整理；走完（或者直接关掉）再继续。
        # 第一次运行也不弹“开机自启动”那个提示 —— 这件事向导里已经问过了。
        try:
            wizard = WelcomeWizard()
            wizard.exec_()
            wizard.deleteLater()
            config = load_config()
            finish_welcome(config)
            # 选了实时模式的话，先问一句要不要马上开始检测（免得一完成就弹窗）
            if scan_mode_of(config) == "realtime":
                config = ask_first_run_scan_mode(None, config)
        except Exception:
            pass
    elif not first_run and not test_dir:
        try:
            if should_check_autostart(config):
                show_autostart_prompt()
        except Exception:
            pass

    monitor = DesktopMonitor(test_dir=test_dir)
    monitor.start()
    tray_controller = TrayController(monitor)

    # 启动时按当前图标设置刷新各科文件夹图标（找不到图标或文件夹会自动跳过）
    try:
        apply_subject_folder_icons(load_config())
    except Exception:
        pass
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
