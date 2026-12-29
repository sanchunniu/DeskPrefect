# -*- coding: utf-8 -*-
"""桌面文件整理助手 V1.5

功能：
- 监控桌面新增文件/文件夹，复制完成后弹出学科选择窗口
- 全屏背景遮罩置顶并抢焦点
- 按启用科目数量自动排布网格（1x1、2x1、3x1、2x2、2+3、3x2、3+4、4x2、4+5、5x2）
- 分标签页设置中心（基本 / 文件夹位置 / 图标设置 / 科目 / 其他设置 / 关于软件）
- 科目可添加、改名、删除、启用或禁用，所有设置改动即时保存
- 系统托盘图标
- --test <临时目录> 模式：监控临时目录，便于测试
"""

import ctypes
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

from PyQt5.QtCore import QEvent, QObject, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "桌面文件整理助手"
APP_VERSION = "V1.5"
APP_RELEASE_DATE = "2026-08-30"
SUBJECTS = ["语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理", "其他"]
DEFAULT_PASSWORD = "2580"
DESKTOP_PATHS = [r"C:\Users\Administrator\Desktop", r"D:\Desktop"]
MAX_SUBJECTS = 10
SUBJECT_ICON_SIZE = 180
SUBJECT_CELL_WIDTH = 196
SUBJECT_CELL_HEIGHT = 228
SOFTWARE_ICON_DIR_NAME = "foldericons"
FOLDER_ICON_DIR_DEFAULT = r"D:\foldericons"
TUTORIAL_URL = "https://space.bilibili.com/650793568"
# 图标输入框留空时的灰色提示文字（表示这个科目没有单独指定图标）
ICON_UNSET_TEXT = "未设置"
PASSWORD_SCOPES = [
    ("keep", "保留在桌面"),
    ("ignore", "设置忽略文件"),
    ("exit", "退出程序"),
]

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent

CONFIG_PATH = APP_DIR / "config.json"
IGNORE_PATH = APP_DIR / "ignore.txt"
LEGACY_IGNORE_PATH = APP_DIR / "忽略.txt"
IGNORE_FILE_HEADER = (
    "# 一行一个文件（夹），逐一排除（软件不会要求移动它们到学科文件夹）。\n"
    "# 需要忽略的文件夹，名称末尾要加反斜杠，例如：视频\\\n"
    "# 不带反斜杠的条目只会匹配文件。\n"
    "# 所有快捷方式和系统文件、系统文件夹、系统图标默认忽略。\n"
)


# ---------------- 配置 ----------------

def default_subject_paths():
    return {subject: f"D:\\{subject}" for subject in SUBJECTS}


def default_subject_records():
    return [{"name": subject, "enabled": True} for subject in SUBJECTS]


def default_icon_settings():
    """默认图标目录。

    png_dir：软件界面（软件内学科文件夹图标）用的图标，默认是安装目录下的 foldericons；
    ico_dir：资源管理器里学科文件夹显示的图标，默认是 D:\\foldericons。
    overrides / ico_overrides：单科单独指定的图标路径；
    icon_disabled / ico_disabled：该科目被“清空”过，明确表示不用图标
    （软件内用默认图标，文件夹则删掉 desktop.ini）。
    """
    bundled = find_bundled_icon_dir()
    return {
        "png_dir": str(bundled["png"]),
        "ico_dir": normalize_path(FOLDER_ICON_DIR_DEFAULT),
        "tutorial_url": TUTORIAL_URL,
        "overrides": {},
        "ico_overrides": {},
        "icon_disabled": {},
        "ico_disabled": {},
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
    """返回程序附带图标目录（安装目录下的 foldericons）。"""
    software = APP_DIR / SOFTWARE_ICON_DIR_NAME
    if not software.is_dir():
        # 兼容早期的 fileicons / 文件夹图标目录
        for legacy in (APP_DIR / "fileicons",
                       APP_DIR / "文件夹图标" / "PNG图标" / "必修一PNG图标"):
            if legacy.is_dir():
                return {"png": legacy, "ico": legacy}
    return {"png": software, "ico": software}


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
    return hashlib.sha256(("桌面文件整理助手:" + password).encode("utf-8")).hexdigest()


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
        if len(records) >= MAX_SUBJECTS:
            break

    # 兼容旧配置：没有 subjects 字段时，用 subject_paths 的键或默认科目补齐
    if not records:
        source = list(raw_paths.keys()) if isinstance(raw_paths, dict) and raw_paths else list(SUBJECTS)
        for name in source:
            name = sanitize_subject_name(name)
            if not name or name in seen:
                continue
            seen.add(name)
            records.append({"name": name, "enabled": True})
            if len(records) >= MAX_SUBJECTS:
                break
    return records


def _looks_like_bundled_icon_dir(path):
    """判断这个路径是不是程序自带的图标目录。"""
    try:
        value = Path(normalize_path(path))
        if value.name.lower() not in (SOFTWARE_ICON_DIR_NAME, "fileicons"):
            return False
        return str(value.parent).lower() == str(APP_DIR).lower()
    except Exception:
        return False


def _coerce_icon_settings(raw_icons, legacy_tutorial):
    icons = default_icon_settings()
    if isinstance(raw_icons, dict):
        for key in ("png_dir", "ico_dir"):
            value = raw_icons.get(key)
            if isinstance(value, str) and value.strip():
                icons[key] = normalize_path(value)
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
        "password": {
            "enabled": False,
            "hash": hash_password(DEFAULT_PASSWORD),
            "scopes": {key: True for key, _ in PASSWORD_SCOPES},
        },
        "autostart_enabled": False,
        "check_autostart_on_start": True,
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
                if isinstance(legacy_tutorial, str):
                    config["tutorial_url"] = legacy_tutorial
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


def password_enabled(config):
    return bool(config.get("password", {}).get("enabled", False))


def verify_password(password):
    return hash_password(password) == load_config().get("password", {}).get("hash")


def password_scope_enabled(config, scope):
    if not password_enabled(config):
        return False
    return bool(config.get("password", {}).get("scopes", {}).get(scope, True))


def migrate_config_paths():
    """历史配置修正：正斜杠路径改为反斜杠；旧图标目录改名为 foldericons。"""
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
        if not isinstance(raw_data, dict) or "subjects" not in raw_data or "icon_settings" not in raw_data:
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


def grid_layout_for(count):
    """按科目数量返回 (每行个数, 行数) 列表：1x1、2x1、3x1、2x2、2+3、3x2、3+4、4x2、4+5、5x2。"""
    plans = {
        1: [(1, 1)],
        2: [(2, 1)],
        3: [(3, 1)],
        4: [(2, 2)],
        5: [(2, 1), (3, 1)],
        6: [(3, 2)],
        7: [(3, 1), (4, 1)],
        8: [(4, 2)],
        9: [(4, 1), (5, 1)],
        10: [(5, 2)],
    }
    if count <= 0:
        return []
    if count in plans:
        return list(plans[count])
    # 兜底：尽量按 5 列排布
    rows = []
    remaining = count
    while remaining > 0:
        take = min(5, remaining)
        rows.append((take, 1))
        remaining -= take
    return rows


def desktop_folder_exists(name):
    for desktop in DESKTOP_PATHS:
        try:
            if os.path.isdir(os.path.join(desktop, name)):
                return True
        except Exception:
            continue
    return False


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

    content = IGNORE_FILE_HEADER
    if entries:
        content += "\n".join(entries) + "\n"
    try:
        IGNORE_PATH.write_text(content, encoding="utf-8")
        LEGACY_IGNORE_PATH.unlink()
    except Exception:
        pass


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


def parse_ignore_entries():
    """读取 ignore.txt，返回（文件名集合, 文件夹名集合）。"""
    files = set()
    folders = set()
    try:
        ensure_ignore_file()
        if IGNORE_PATH.exists():
            with open(IGNORE_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    entry = line.strip()
                    if not entry or entry.startswith("#"):
                        continue
                    if entry.endswith("\\"):
                        name = entry[:-1].strip()
                        if name:
                            folders.add(name)
                    else:
                        files.add(entry)
    except Exception:
        pass
    return files, folders


def read_ignore_data_lines():
    """读取 ignore.txt 中除注释/空行以外的内容，保持原有顺序。"""
    ensure_ignore_file()
    lines = []
    try:
        if IGNORE_PATH.exists():
            for line in IGNORE_PATH.read_text(encoding="utf-8").splitlines():
                entry = line.strip()
                if not entry or entry.startswith("#"):
                    continue
                lines.append(entry)
    except Exception:
        pass
    return lines


def save_ignore_data_lines(data_lines):
    """写回 ignore.txt：保留原文件中的注释行不变，只替换数据行。"""
    comments = []
    try:
        if IGNORE_PATH.exists():
            for line in IGNORE_PATH.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("#"):
                    comments.append(line.rstrip())
    except Exception:
        comments = []
    if not comments:
        comments = IGNORE_FILE_HEADER.rstrip("\n").splitlines()

    entries = []
    for line in data_lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        entries.append(entry)

    content = "\n".join(comments) + "\n"
    if entries:
        content += "\n".join(entries) + "\n"
    IGNORE_PATH.write_text(content, encoding="utf-8")


# ---------------- 通用界面辅助 ----------------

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
    if (APP_DIR / "icon.ico").exists():
        dialog.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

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
    if dialog.exec_() != QDialog.Accepted:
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
    """返回 ((总大小, 文件数, 最新修改时间), 最新文件列表)。读取失败时 snapshot 为 None。"""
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
        newest.sort(reverse=True)
        return (total, count, latest), [file_path for _, file_path in newest[:100]]
    except OSError:
        return None, []


def files_in_use(paths):
    """独占打开文件；出现共享冲突说明文件仍被复制程序占用。"""
    try:
        import pywintypes
        import win32con
        import win32file
    except ImportError:
        return False

    for file_path in paths:
        try:
            handle = win32file.CreateFile(
                file_path,
                win32con.GENERIC_READ,
                0,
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

def startup_shortcut_path():
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / f"{APP_NAME}.lnk"


def is_autostart_enabled():
    return startup_shortcut_path().exists()


def set_autostart(enabled):
    shortcut = startup_shortcut_path()
    if not enabled:
        if shortcut.exists():
            shortcut.unlink()
        return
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
    icon_path = APP_DIR / "icon.ico"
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

        if (APP_DIR / "password.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "password.ico")))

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
        self.setStyleSheet("background-color: rgba(0, 0, 0, 120);")
        self.setGeometry(QApplication.desktop().geometry())

        self.background_label = QLabel(self)
        self.background_label.setGeometry(self.rect())
        bg_path = APP_DIR / "background.png"
        if bg_path.exists():
            pixmap = QPixmap(str(bg_path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                overlay = QPixmap(scaled.size())
                overlay.fill(QColor(0, 0, 0, 0))
                painter = QPainter(overlay)
                painter.drawPixmap(0, 0, scaled)
                painter.fillRect(overlay.rect(), QColor(0, 0, 0, 100))
                painter.end()
                self.background_label.setPixmap(overlay)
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
    progress_update = pyqtSignal(int)
    finished = pyqtSignal(bool, str, str, str)

    def __init__(self, src_path, dest_dir):
        super().__init__()
        self.src_path = src_path
        self.dest_dir = dest_dir

    def run(self):
        dest_path = os.path.join(self.dest_dir, os.path.basename(self.src_path))
        dest_existed = os.path.exists(dest_path)
        try:
            os.makedirs(self.dest_dir, exist_ok=True)
            before_snapshot, _ = inspect_item(self.src_path)
            total_size = 0
            if os.path.isfile(self.src_path):
                total_size = os.path.getsize(self.src_path)
            elif os.path.isdir(self.src_path):
                for dirpath, dirnames, filenames in os.walk(self.src_path):
                    for f in filenames:
                        fp = os.path.join(dirpath, f)
                        total_size += os.path.getsize(fp)

            copied_size = 0

            if os.path.isfile(self.src_path):
                with open(self.src_path, "rb") as src_file:
                    with open(dest_path, "wb") as dest_file:
                        while True:
                            chunk = src_file.read(8192)
                            if not chunk:
                                break
                            dest_file.write(chunk)
                            copied_size += len(chunk)
                            progress = int((copied_size / total_size) * 100) if total_size > 0 else 0
                            self.progress_update.emit(progress)
            else:
                shutil.copytree(self.src_path, dest_path, copy_function=self.copy_with_progress)

            # 复制过程中源文件还在变化 -> 说明桌面上的复制尚未结束，撤销这次移动
            after_snapshot, newest_files = inspect_item(self.src_path)
            if after_snapshot != before_snapshot or files_in_use(newest_files):
                self._cleanup_destination(dest_path, dest_existed)
                self.finished.emit(
                    False,
                    self.src_path,
                    "",
                    "检测到文件仍在复制到桌面，已取消本次移动。\n请等复制完成后再选择学科。",
                )
                return

            if os.path.isfile(self.src_path):
                os.remove(self.src_path)
            else:
                shutil.rmtree(self.src_path)

            self.progress_update.emit(100)
            self.finished.emit(True, self.src_path, dest_path, "")
        except Exception:
            self._cleanup_destination(dest_path, dest_existed)
            self.finished.emit(False, self.src_path, "", f"移动文件失败: {os.path.basename(self.src_path)}")

    def _cleanup_destination(self, dest_path, dest_existed):
        if dest_existed:
            return
        try:
            if os.path.isfile(dest_path):
                os.remove(dest_path)
            elif os.path.isdir(dest_path):
                shutil.rmtree(dest_path, ignore_errors=True)
        except Exception:
            pass

    def copy_with_progress(self, src, dst):
        total_size = os.path.getsize(src)
        copied_size = 0
        with open(src, "rb") as src_file:
            with open(dst, "wb") as dest_file:
                while True:
                    chunk = src_file.read(8192)
                    if not chunk:
                        break
                    dest_file.write(chunk)
                    copied_size += len(chunk)
                    progress = min(90, int((copied_size / total_size) * 90)) if total_size > 0 else 0
                    self.progress_update.emit(progress)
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
    def __init__(self, file_name, dest_path, parent=None, origin_path=""):
        super().__init__(parent)
        self.file_name = file_name
        self.dest_path = dest_path
        self.origin_path = origin_path          # 原桌面路径，撤销时移回这里
        self.undoing = False
        self.undo_thread = None
        screen = QApplication.primaryScreen().availableGeometry()
        self.setWindowTitle("移动完成")
        self.setFixedSize(min(640, screen.width() - 20), min(300, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        if (APP_DIR / "complete.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "complete.ico")))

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

        # 撤销单独靠左，另外三个按钮一起靠右，四个在同一行
        self.undo_btn = QPushButton("撤销")
        self.undo_btn.setFont(QFont("微软雅黑", 10))
        self.undo_btn.setMinimumWidth(88)
        self.undo_btn.setEnabled(bool(self.origin_path))
        self.undo_btn.clicked.connect(self.undo_move)

        self.open_file_btn = QPushButton("打开文件(夹)")
        self.open_file_btn.setFont(QFont("微软雅黑", 10))
        self.open_file_btn.clicked.connect(self.open_file)

        self.open_dir_btn = QPushButton("打开目录")
        self.open_dir_btn.setFont(QFont("微软雅黑", 10))
        self.open_dir_btn.clicked.connect(self.open_directory)

        self.close_btn = QPushButton("关闭")
        self.close_btn.setFont(QFont("微软雅黑", 10))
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

        self.undo_thread = FileMoverThread(self.dest_path, str(target.parent))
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
            self.accept()
            return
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
    """
    config = config or load_config()
    name = sanitize_subject_name(subject)
    if not name:
        return None
    if subject_icon_disabled(config, name):
        return None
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
    """查找学科文件夹（资源管理器）用的图标：单科指定优先，其次 .ico，最后退回 .png。

    被“清空”过的科目不再返回图标，资源管理器就用默认文件夹图标。
    """
    config = config or load_config()
    name = sanitize_subject_name(subject)
    if not name:
        return None
    if subject_folder_icon_disabled(config, name):
        return None
    override = subject_folder_icon_override(config, name)
    if override and os.path.isfile(override):
        return Path(override)
    for suffix in (".ico", ".png"):
        for folder in resolve_icon_search_dirs(config, prefer="ico"):
            found = find_icon_in_dir(folder, name, suffix)
            if found is not None:
                return found
    return None


def folder_icon_display_path(subject, config=None):
    """界面上展示该科目资源管理器文件夹图标当前用的路径。"""
    config = config or load_config()
    name = sanitize_subject_name(subject)
    override = subject_folder_icon_override(config, name)
    if override:
        return override
    found = find_subject_ico_file(name, config)
    if found is not None:
        return str(found)
    ico_dir = normalize_path((config.get("icon_settings") or {}).get("ico_dir", ""))
    if ico_dir:
        return str(Path(ico_dir) / f"{name}.ico")
    return str(find_bundled_icon_dir()["ico"] / f"{name}.ico")


def subject_icon_display_path(subject, config=None):
    """界面上展示该科目当前的图标路径（单独指定优先，找不到就显示默认目录下的期望文件名）。"""
    config = config or load_config()
    name = sanitize_subject_name(subject)
    override = subject_override_path(config, name)
    if override:
        return override
    found = find_subject_icon_file(name, config)
    if found is not None:
        return str(found)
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


class TouchScrollArea(QScrollArea):
    """支持单指上下滑动的滚动区（像资源管理器那样），鼠标滚轮行为不变。

    触摸屏上 Qt 默认把拖动当成“平移”，滚轮能滚、手指不行；
    这里自己接管触摸事件，按手指纵向移动量滚垂直滚动条。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._touch_scrolling = False
        self._touch_y = None
        try:
            self.viewport().setAttribute(Qt.WA_AcceptTouchEvents, True)
            self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        except Exception:
            pass

    @staticmethod
    def _points(event):
        try:
            return list(event.touchPoints())
        except Exception:
            return []

    def viewportEvent(self, event):
        try:
            if event.type() == QEvent.TouchBegin:
                points = self._points(event)
                if len(points) == 1:
                    self._touch_scrolling = True
                    self._touch_y = points[0].pos().y()
                    event.accept()
                    return True
            elif event.type() == QEvent.TouchUpdate and self._touch_scrolling:
                points = self._points(event)
                if len(points) != 1:
                    self._touch_scrolling = False
                    self._touch_y = None
                    return True
                current = points[0].pos().y()
                if self._touch_y is not None:
                    delta = current - self._touch_y
                    bar = self.verticalScrollBar()
                    if bar is not None and delta:
                        bar.setValue(int(bar.value() - delta))
                self._touch_y = current
                event.accept()
                return True
            elif event.type() in (QEvent.TouchEnd, QEvent.TouchCancel):
                self._touch_scrolling = False
                self._touch_y = None
                event.accept()
                return True
        except Exception:
            self._touch_scrolling = False
            self._touch_y = None
        return super().viewportEvent(event)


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
        self._expanded = bool(expanded)
        self.body.setVisible(self._expanded)
        self._update_arrow()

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
        self.initUI()

    def initUI(self):
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(1120, screen.width() - 20), min(800, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.CustomizeWindowHint | Qt.WindowTitleHint)

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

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

    def _grid_content_height(self):
        """按当前科目行数算出网格需要的精确高度，保证窗口一打开就能完整显示。"""
        plan = grid_layout_for(len(self.subjects)) if self.subjects else [(1, 1)]
        rows = sum(row_count for _, row_count in plan) or 1
        spacing = self.scroll_layout.spacing()
        return rows * SUBJECT_CELL_HEIGHT + max(0, rows - 1) * spacing + 2 * spacing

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

    def _sync_window_height(self):
        """按科目行数调整窗口高度：优先一屏放下，屏幕不够时由滚动区滚动。"""
        try:
            screen = QApplication.primaryScreen().availableGeometry()
            max_height = max(400, screen.height() - 20)
            width = min(1160, screen.width() - 20) if screen.width() > 40 else 900
            needed = self._grid_content_height()
            # 头部高度按实际控件需求算，说明文字换行也不会被压掉
            header_height = 130
            for name in ("_file_label", "_desc_label", "_tip_label"):
                label = getattr(self, name, None)
                if label is not None:
                    header_height += label.sizeHint().height() + 8
            self.setFixedSize(width, min(max_height, max(460, header_height + needed)))
            # 内容高度必须能放下所有行，否则窗口受限时会把两行挤在一起
            self.scroll_widget.setMinimumHeight(needed + 2 * self.scroll_layout.spacing())
            self.scroll_widget.updateGeometry()
            self.scroll_layout.activate()
        except Exception:
            pass

    def create_subject_widget(self, subject):
        widget = QWidget()
        widget.setObjectName("subjectCell")
        widget.setMinimumSize(SUBJECT_CELL_WIDTH, SUBJECT_CELL_HEIGHT)
        # 每个科目用细线圆角框住，更整齐
        widget.setStyleSheet(
            "QWidget#subjectCell { border: 1px solid #d3d8e2; border-radius: 8px;"
            " background: #fbfcfe; }"
            "QWidget#subjectCell:hover { border: 1px solid #0a58ca; background: #f2f7ff; }"
        )
        layout = QVBoxLayout(widget)
        layout.setSpacing(4)
        layout.setContentsMargins(6, 6, 6, 6)

        pixmap = load_subject_pixmap(subject, SUBJECT_ICON_SIZE, self.config)
        image_label = QLabel()
        image_label.setPixmap(pixmap)
        image_label.setAlignment(Qt.AlignCenter)
        image_label.setFixedSize(SUBJECT_ICON_SIZE, SUBJECT_ICON_SIZE)
        image_label.setStyleSheet("border: none; background: transparent;")
        image_label.mousePressEvent = lambda event, s=subject: self.select_subject(s)
        image_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(image_label, alignment=Qt.AlignHCenter)

        text_label = QLabel(subject)
        text_label.setAlignment(Qt.AlignCenter)
        text_label.setFont(QFont("楷体", 13, QFont.Bold))
        text_label.setStyleSheet("border: none; background: transparent;")
        text_label.mousePressEvent = lambda event, s=subject: self.select_subject(s)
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

    def move_file(self):
        if self.moving or not self.selected_subject:
            return

        # 移动前最后确认一次：仍在复制就拒绝移动，避免搬走半成品
        _, newest_files = inspect_item(self.file_path)
        detected, _ = copy_window_status()
        if detected or files_in_use(newest_files):
            QMessageBox.warning(
                self,
                "文件仍在复制",
                "检测到文件仍在复制到桌面，请等待复制完成后再选择学科。",
            )
            self.selected_subject = None
            restore_window_soon(self)
            return

        dest_dir = subject_path_for(self.config, self.selected_subject)
        self.moving = True
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.set_subject_grid_enabled(False)
        self.set_bottom_buttons_enabled(False)

        self.mover_thread = FileMoverThread(self.file_path, dest_dir)
        self.mover_thread.progress_update.connect(self.progress_bar.setValue)
        self.mover_thread.finished.connect(self.on_move_finished)
        self.mover_thread.start()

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
            self.background_window.hide()
            self.accept()
        except Exception:
            QMessageBox.critical(self, "错误", "删除文件失败")
            restore_window_soon(self)

    def keep_on_desktop(self):
        self.set_bottom_buttons_enabled(False)
        try:
            if not ask_admin_password(self, scope="keep"):
                return
            try:
                is_folder = os.path.isdir(self.file_path)
                ensure_ignore_file()
                entry = self.file_name + "\\" if is_folder else self.file_name
                with open(IGNORE_PATH, "a", encoding="utf-8") as f:
                    f.write(entry + "\n")
                if is_folder:
                    self.desktop_monitor.ignore_folders.add(self.file_name)
                else:
                    self.desktop_monitor.ignore_files.add(self.file_name)
                self.background_window.hide()
                self.accept()
            except Exception:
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
            self.background_window.hide()
            self.accept()
            self.show_completion_dialog(dest_path)
        else:
            QMessageBox.critical(self, "移动失败", message or f"移动文件失败: {os.path.basename(src_path)}")
            self.moving = False
            self.set_subject_grid_enabled(True)
            self.set_bottom_buttons_enabled(True)
            restore_window_soon(self)

    def show_completion_dialog(self, dest_path):
        dialog = CompletionDialog(self.file_name, dest_path, origin_path=self.file_path)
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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 26)
        layout.setSpacing(10)

        icon_path = APP_DIR / "icon.ico"
        if icon_path.exists():
            icon_label = QLabel()
            pixmap = QPixmap(str(icon_path))
            if not pixmap.isNull():
                icon_label.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            icon_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(icon_label)

        name_label = QLabel(f"{APP_NAME} {APP_VERSION}")
        name_label.setAlignment(Qt.AlignCenter)
        name_label.setFont(QFont("微软雅黑", 16, QFont.Bold))
        layout.addWidget(name_label)

        desc_label = QLabel("自动检测桌面新增文件，并按科目快速归类。")
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(desc_label)

        info_label = QLabel(f"版本 {APP_VERSION}    ·    {APP_RELEASE_DATE}")
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setFont(QFont("微软雅黑", 9))
        info_label.setStyleSheet("color: #8a8f98;")
        layout.addWidget(info_label)

        layout.addStretch(1)


class AdminPasswordDialog(QDialog):
    """设置 / 修改管理员密码：从无到有无需验证，修改需验证原密码。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config = load_config()
        self.password_set = password_enabled(self.config)

        self.setWindowTitle("修改管理员密码" if self.password_set else "设置管理员密码")
        self.setFixedSize(400, 260 if self.password_set else 210)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "password.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "password.ico")))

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

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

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

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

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
    """在程序内部编辑 ignore.txt，避免置顶窗口挡住记事本。"""

    def __init__(self, parent=None, on_saved=None):
        super().__init__(parent)
        self.on_saved = on_saved
        self.setWindowTitle("设置忽略文件")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(780, screen.width() - 20), min(640, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

        layout = QVBoxLayout()

        info_label = QLabel(
            "文档中一行一个文件（夹），逐一排除（软件不会要求移动它们到学科文件夹）。\n"
            "注意：需要忽略的文件夹名称末尾需要加上“\\”，否则会被识别为文件。\n"
            "如桌面上需要保留“视频”文件夹，文档中应该写“视频\\”。\n"
            "注意：默认情况下，所有快捷方式和系统文件、系统文件夹、系统图标均会被忽略。"
        )
        info_label.setWordWrap(True)
        info_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(info_label)

        self.editor = QPlainTextEdit()
        self.editor.setFont(QFont("Consolas", 11))
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.editor.setPlaceholderText("一行一个文件（夹）")
        self.editor.setPlainText("\n".join(read_ignore_data_lines()))
        layout.addWidget(self.editor, 1)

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

    def save(self):
        try:
            save_ignore_data_lines(self.editor.toPlainText().splitlines())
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

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

        self.config = load_config()
        self.path_rows = []
        self.subject_rows = []
        self.icon_rows = {}
        self._updating = False
        self._refresh_pending = False
        self._keepone_warned = False
        self._icon_timer = QTimer(self)
        self._icon_timer.setSingleShot(True)
        self._icon_timer.setInterval(250)
        self._icon_timer.timeout.connect(self.apply_folder_icons)

        # 只给标签页加样式，其他控件保持系统原生外观
        self.setStyleSheet(TABS_STYLE)
        self.initUI()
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

    def _app_icon_row_value(self, subject):
        """软件内图标输入框显示什么：配置文件里记的图标路径。

        被“清空”过（想要默认图标）时不显示路径，输入框留空 + 灰色“未设置”。
        """
        if subject_icon_disabled(self.config, subject):
            return ""
        override = subject_override_path(self.config, subject)
        if override:
            return override
        found = find_subject_icon_file(subject, self.config)
        return str(found) if found is not None else ""

    def _folder_icon_row_value(self, subject):
        """文件夹图标输入框显示什么：优先读 desktop.ini，其次配置文件里的单科指定。

        资源管理器只认 desktop.ini：没有 ini 也没有单科指定时就是没有图标，
        这里就显示空（灰色“未设置”），不会再骗人显示一个“好像设了”的路径。
        """
        ini_icon = read_desktop_ini_icon(subject_path_for(self.config, subject))
        if ini_icon:
            return ini_icon
        if subject_folder_icon_disabled(self.config, subject):
            return ""
        return subject_folder_icon_override(self.config, subject)

    def _icon_row_tooltip(self, subject, prefer="ico"):
        """输入框提示：这个科目当前用什么图标。"""
        try:
            found = (find_subject_ico_file(subject, self.config) if prefer == "ico"
                     else find_subject_icon_file(subject, self.config))
        except Exception:
            found = None
        if found is not None:
            return f"当前使用的图标：\n{found}"
        if prefer == "ico":
            return "当前没有设置文件夹图标（资源管理器显示系统默认文件夹图标）"
        return "当前使用默认图标；点“浏览”单独指定，或点“快速设置”选图标目录"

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

    def _save_icon_path(self, key, text, prefer=None):
        value = normalize_path(text)
        self.config["icon_settings"][key] = value
        if self.icon_rows.get(key) is not None and self.icon_rows[key].text() != value:
            self._updating = True
            self.icon_rows[key].setText(value)
            self._updating = False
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
        missing = [name for name in names
                   if (find_subject_ico_file(name, self.config) if prefer == "ico"
                       else find_subject_icon_file(name, self.config)) is None]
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

        self.subject_table = QTableWidget(0, 5)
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
            f"已启用 {active_count} / 共 {len(self.subjects())} 个（最多 {MAX_SUBJECTS} 个）"
        )
        self.add_subject_btn.setEnabled(len(self.subjects()) < MAX_SUBJECTS)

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
        subjects = self.subjects()
        if len(subjects) >= MAX_SUBJECTS:
            QMessageBox.information(self, "数量已达上限", f"最多只能有 {MAX_SUBJECTS} 个科目。")
            restore_window_soon(self)
            return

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
        existing = set(all_subject_names(self.config))
        for index in range(1, MAX_SUBJECTS + 2):
            candidate = f"新科目{index}"
            if candidate not in existing:
                return candidate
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
        old_path = normalize_path(self.config["subject_paths"].get(old_name, f"D:\\{old_name}"))
        old_icon = subject_icon_display_path(old_name, self.config)
        old_folder_icon = folder_icon_display_path(old_name, self.config)
        # 之前被“清空”过的科目，改名后继续保持“不要图标”
        app_disabled = subject_icon_disabled(self.config, old_name)
        folder_disabled = subject_folder_icon_disabled(self.config, old_name)

        for item in self.subjects():
            if item["name"] == old_name:
                item["name"] = new_name
                break
        self.config["subject_paths"].pop(old_name, None)
        self.config["subject_paths"][new_name] = old_path
        if old_icon and os.path.isfile(old_icon):
            set_subject_override(self.config, new_name, old_icon)
        # 资源管理器文件夹图标同样固定下来，改完名字不会丢图标
        if old_folder_icon and os.path.isfile(old_folder_icon):
            set_subject_folder_icon_override(self.config, new_name, old_folder_icon)
        if app_disabled:
            set_subject_icon_disabled(self.config, new_name, True)
        if folder_disabled:
            set_subject_folder_icon_disabled(self.config, new_name, True)
        for key in ("overrides", "ico_overrides", "icon_disabled", "ico_disabled"):
            self.config["icon_settings"].get(key, {}).pop(old_name, None)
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

    def build_other_tab(self):
        content, layout = self._content_layout()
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

    def reset_all_settings(self):
        """恢复默认设置：重写 config.json（科目、路径、图标、密码等全部回默认值）。"""
        confirmed = confirm_box(
            self,
            "确认恢复默认设置",
            "将把以下内容全部恢复为默认值并重写 config.json：\n"
            "    科目列表（语文、数学……其他，全部启用）\n"
            "    各科文件夹位置（D:\\科目名）\n"
            "    图标目录（程序目录下的 foldericons）\n"
            "    管理员密码（关闭）、开机自启动等\n\n"
            "磁盘上的文件不会被删除。确定要恢复吗？",
        )
        restore_window_soon(self)
        if not confirmed:
            return

        # 重建一份默认配置：科目、路径、图标目录都会回到默认值
        self.config = load_config()
        for key in ("subjects", "subject_paths", "icon_settings"):
            self.config.pop(key, None)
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
        self.refresh_subject_views()
        self.notify_subjects_changed(defer=True)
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
            self.desktop_paths = list(DESKTOP_PATHS)
            self.subject_paths = active_subject_paths(self.config)

        self.valid_desktop_paths = []
        self.known_files = {}
        self.ignore_files = set()
        self.ignore_folders = set()
        self.load_ignore_list()

        for path in self.desktop_paths:
            if os.path.isdir(path):
                self.valid_desktop_paths.append(path)
                self.known_files[path] = set()

        if not self.valid_desktop_paths:
            self.show_error("错误", "未找到桌面目录，程序将退出。")
            sys.exit(1)

        for desktop_path in self.valid_desktop_paths:
            self.update_known_files(desktop_path)

        self.background_window = BackgroundWindow()
        self.waiting_hint = CopyWaitHint()

        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(250)
        self.scan_timer.timeout.connect(self.scan_once)

        self.stability_timer = QTimer(self)
        self.stability_timer.setInterval(250)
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
        self.last_snapshot = None
        self.copy_seen = False
        self.window_seen = False
        self.stable_count = 0
        self.missing_count = 0

    def start(self):
        self.scan_timer.start()
        self.focus_watchdog.start()

    def load_ignore_list(self):
        self.ignore_files, self.ignore_folders = parse_ignore_entries()

    def update_known_files_for_all(self):
        """忽略列表变化后，把已被忽略的条目补进已知文件，避免它们再次弹出提示。"""
        for desktop_path in self.valid_desktop_paths:
            self.update_known_files(desktop_path)

    def _test_subject_paths(self):
        """--test 模式：用配置里的科目名，但目标目录放在临时目录旁边。"""
        return {name: str(self.test_dest_root / name) for name in active_subjects(self.config)}

    def refresh_subject_paths(self):
        """设置里改过科目或路径后，立即同步监控使用的目标目录。"""
        self.config = load_config()
        if self.test_dir:
            self.subject_paths = self._test_subject_paths()
            return
        self.subject_paths = active_subject_paths(self.config)

    def is_ignored(self, item_path):
        """按 ignore.txt 规则判断：条目末尾带反斜杠才是文件夹，否则只匹配文件。"""
        name = os.path.basename(item_path)
        try:
            if os.path.isdir(item_path):
                return name in self.ignore_folders
        except OSError:
            pass
        return name in self.ignore_files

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

    def scan_once(self):
        try:
            for desktop_path in self.valid_desktop_paths:
                new_files = self.scan_desktop(desktop_path)
                if new_files:
                    for file_path in new_files:
                        if file_path not in self.pending_set and file_path != self.current_path:
                            self.pending_paths.append(file_path)
                            self.pending_set.add(file_path)
        except Exception:
            pass
        self.handle_next_pending()

    def handle_next_pending(self):
        if self.busy or not self.pending_paths:
            return
        path = self.pending_paths.pop(0)
        self.pending_set.discard(path)
        self.busy = True
        self.current_path = path
        self.current_desktop = self._desktop_of(path)
        self.last_snapshot = None
        self.copy_seen = False
        self.window_seen = False
        self.stable_count = 0
        self.missing_count = 0
        self.background_window.show_full()
        self.waiting_hint.show_hint("正在检测文件状态，请稍等...")
        self.stability_timer.start()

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

        snapshot, newest_files = inspect_item(path)
        detected, percent = copy_window_status()
        in_use = files_in_use(newest_files)
        if snapshot is not None:
            changed = self.last_snapshot is not None and snapshot != self.last_snapshot
            self.last_snapshot = snapshot
        else:
            changed = True

        if detected:
            self.window_seen = True

        if changed or detected or in_use:
            self.copy_seen = True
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
        self.last_snapshot = None
        self.copy_seen = False
        self.window_seen = False
        self.stable_count = 0
        self.missing_count = 0
        self.busy = False
        self.handle_next_pending()

    def show_error(self, title, message):
        msg_box = QMessageBox()
        msg_box.setWindowTitle(title)
        msg_box.setText(message)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.exec_()


# ---------------- 托盘 ----------------

class TrayController(QObject):
    def __init__(self, monitor):
        super().__init__()
        self.monitor = monitor
        self.settings_dialog = None
        icon_path = APP_DIR / "icon.ico"
        icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(f"{APP_NAME} {APP_VERSION}")

        menu = QMenu()
        settings_action = menu.addAction("打开设置")
        settings_action.triggered.connect(self.open_settings)
        menu.addSeparator()
        exit_action = menu.addAction("退出程序")
        exit_action.triggered.connect(self.exit_program)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_activated)
        self.tray.show()

    def on_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.open_settings()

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

    def exit_program(self):
        if not ask_admin_password(None, scope="exit"):
            self.restore_selector_if_open()
            return
        QApplication.quit()


# ---------------- 入口 ----------------

def should_check_autostart(config):
    """是否需要启动时检测并提示开机自启动。"""
    return bool(config.get("check_autostart_on_start", True)) and not is_autostart_enabled()


def show_autostart_prompt():
    """启动时询问是否开启开机自启动：使用程序图标，并提供“不再提醒”。"""
    box = QMessageBox()
    box.setWindowTitle("开机自启动")

    icon_path = APP_DIR / "icon.ico"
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


def main():
    args = sys.argv[1:]
    test_dir = None
    if "--test" in args:
        index = args.index("--test")
        if index + 1 >= len(args):
            print("用法: python V1.5.py --test <临时目录>")
            sys.exit(2)
        test_dir = args[index + 1]

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    config = load_config()
    if not CONFIG_PATH.exists():
        save_config(config)
    else:
        # 历史配置里可能存着正斜杠路径，启动时自动修正为反斜杠
        migrate_config_paths()

    if not test_dir:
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
