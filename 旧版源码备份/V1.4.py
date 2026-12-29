# -*- coding: utf-8 -*-
"""桌面文件整理助手 V1.4

功能：
- 监控桌面新增文件/文件夹，复制完成后弹出学科选择窗口
- 全屏背景遮罩置顶并抢焦点
- 5x2 学科网格（语文 数学 英语 物理 化学 / 生物 政治 历史 地理 其他）
- 设置中心（学科路径、开机自启动、修改密码、关于、退出）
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

from PyQt5.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "桌面文件整理助手"
APP_VERSION = "V1.4"
SUBJECTS = ["语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理", "其他"]
DEFAULT_PASSWORD = "2580"
DESKTOP_PATHS = [r"C:\Users\Administrator\Desktop", r"D:\Desktop"]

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


def normalize_path(path):
    """统一路径分隔符：Qt 文件对话框会返回正斜杠，这里统一成 Windows 反斜杠。"""
    path = (path or "").strip()
    if not path:
        return path
    return os.path.normpath(path)


def hash_password(password):
    return hashlib.sha256(("桌面文件整理助手:" + password).encode("utf-8")).hexdigest()


def load_config():
    config = {
        "subject_paths": default_subject_paths(),
        "password_hash": hash_password(DEFAULT_PASSWORD),
        "autostart_enabled": False,
        "tutorial_url": "",
        "check_autostart_on_start": True,
    }
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                if isinstance(data.get("subject_paths"), dict) and data["subject_paths"]:
                    merged = default_subject_paths()
                    for subject, path in data["subject_paths"].items():
                        merged[subject] = normalize_path(path)
                    config["subject_paths"] = merged
                if isinstance(data.get("password_hash"), str) and len(data["password_hash"]) == 64:
                    config["password_hash"] = data["password_hash"]
                if isinstance(data.get("autostart_enabled"), bool):
                    config["autostart_enabled"] = data["autostart_enabled"]
                if isinstance(data.get("tutorial_url"), str):
                    config["tutorial_url"] = data["tutorial_url"]
                if isinstance(data.get("check_autostart_on_start"), bool):
                    config["check_autostart_on_start"] = data["check_autostart_on_start"]
    except Exception:
        pass
    return config


def save_config(config):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def verify_password(password):
    return hash_password(password) == load_config().get("password_hash", hash_password(DEFAULT_PASSWORD))


def migrate_config_paths():
    """历史配置里若存着正斜杠路径，自动改写为反斜杠。"""
    if not CONFIG_PATH.exists():
        return
    try:
        raw_data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        raw_paths = raw_data.get("subject_paths") if isinstance(raw_data, dict) else None
        if isinstance(raw_paths, dict) and any(
            isinstance(value, str) and value != normalize_path(value)
            for value in raw_paths.values()
        ):
            save_config(load_config())
    except Exception:
        pass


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
    """模态子窗口关闭后，把置顶与焦点还给父窗口，避免界面卡死。"""
    try:
        if window is None:
            return
        if ensure_visible and not window.isVisible():
            window.show()
        if not window.isVisible():
            return
        window.raise_()
        window.activateWindow()
        hwnd = window.winId()
        _force_topmost(hwnd)
        _bring_to_front(hwnd)
        _force_foreground(hwnd)
    except Exception:
        pass


def restore_window_soon(window, ensure_visible=False):
    """立即恢复焦点，并在随后几个时间点重复确认，避免 Windows 延迟切换焦点。"""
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
    "keep": "请输入密码以保留文件在桌面:",
    "exit": "请输入密码以退出程序:",
    "change": "请输入当前密码:",
}


class PasswordDialog(QDialog):
    def __init__(self, purpose="keep", parent=None):
        super().__init__(parent)
        self.setWindowTitle("输入密码")
        self.setFixedSize(350, 220)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "password.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "password.ico")))

        layout = QVBoxLayout()

        title_label = QLabel("输入密码")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 14, QFont.Bold))
        layout.addWidget(title_label)

        info_label = QLabel(PURPOSE_TEXTS.get(purpose, PURPOSE_TEXTS["keep"]))
        info_label.setAlignment(Qt.AlignCenter)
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


class CompletionDialog(QDialog):
    def __init__(self, file_name, dest_path, parent=None):
        super().__init__(parent)
        self.file_name = file_name
        self.dest_path = dest_path
        self.setWindowTitle("移动完成")
        self.setFixedSize(500, 220)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "complete.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "complete.ico")))

        layout = QVBoxLayout()
        file_label = QLabel(f"已移动: {self.file_name}")
        file_label.setAlignment(Qt.AlignCenter)
        file_label.setFont(QFont("楷体", 13, QFont.Bold))
        layout.addWidget(file_label)

        dest_label = QLabel(f"到: {os.path.dirname(self.dest_path)}")
        dest_label.setAlignment(Qt.AlignCenter)
        dest_label.setFont(QFont("楷体", 10))
        layout.addWidget(dest_label)

        info_label = QLabel("移动完成，是否要打开文件或文件夹？")
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setFont(QFont("楷体", 13, QFont.Bold))
        layout.addWidget(info_label)

        button_box = QDialogButtonBox()
        open_file_btn = QPushButton("打开文件(夹)")
        open_file_btn.setFont(QFont("微软雅黑", 10))
        open_file_btn.clicked.connect(self.open_file)
        button_box.addButton(open_file_btn, QDialogButtonBox.ActionRole)

        open_dir_btn = QPushButton("打开目录")
        open_dir_btn.setFont(QFont("微软雅黑", 10))
        open_dir_btn.clicked.connect(self.open_directory)
        button_box.addButton(open_dir_btn, QDialogButtonBox.ActionRole)

        close_btn = QPushButton("关闭")
        close_btn.setFont(QFont("微软雅黑", 10))
        close_btn.clicked.connect(self.accept)
        button_box.addButton(close_btn, QDialogButtonBox.RejectRole)

        layout.addWidget(button_box)
        self.setLayout(layout)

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

def load_subject_pixmap(subject, size):
    candidates = [
        APP_DIR / f"{subject}.png",
        APP_DIR / "文件夹图标" / "PNG图标" / "必修一PNG图标" / f"{subject}.png",
    ]
    if subject == "其他":
        candidates.append(APP_DIR / "文件夹图标" / "ICO图标" / "文件夹图标" / "其他.ico")

    for path in candidates:
        try:
            if path.exists():
                pixmap = QPixmap(str(path))
                if not pixmap.isNull():
                    return pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except Exception:
            pass

    pixmap = QPixmap(size, size)
    pixmap.fill(QColor("#e8e8e8"))
    painter = QPainter(pixmap)
    painter.setPen(QColor("#555555"))
    painter.setFont(QFont("微软雅黑", 18, QFont.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, subject)
    painter.end()
    return pixmap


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
        self.subject_paths = subject_paths or load_config().get("subject_paths") or default_subject_paths()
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

        title_label = QLabel("文件移动提示")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 16, QFont.Bold))
        main_layout.addWidget(title_label)

        file_label = QLabel(f"检测到文件/文件夹: {self.file_name}")
        file_label.setAlignment(Qt.AlignCenter)
        file_label.setStyleSheet("color: blue; font-weight: bold;")
        file_label.setFont(QFont("楷体", 13))
        main_layout.addWidget(file_label)

        desc_label = QLabel("检测到您向桌面添加文件或文件夹，请选择学科并将文件移动到指定位置，以便整理桌面。")
        desc_label.setWordWrap(True)
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setFont(QFont("楷体", 13))
        main_layout.addWidget(desc_label)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QGridLayout(scroll_widget)
        scroll_layout.setSpacing(10)

        row, col = 0, 0
        for subject in SUBJECTS:
            subject_widget = self.create_subject_widget(subject)
            self.subject_widgets.append(subject_widget)
            scroll_layout.addWidget(subject_widget, row, col)
            col += 1
            if col >= 5:
                col = 0
                row += 1

        scroll_area.setWidget(scroll_widget)
        main_layout.addWidget(scroll_area)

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

    def create_subject_widget(self, subject):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(4)

        pixmap = load_subject_pixmap(subject, 180)
        image_label = QLabel()
        image_label.setPixmap(pixmap)
        image_label.setAlignment(Qt.AlignCenter)
        image_label.setFixedSize(180, 180)
        image_label.mousePressEvent = lambda event, s=subject: self.select_subject(s)
        image_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(image_label, alignment=Qt.AlignHCenter)

        text_label = QLabel(subject)
        text_label.setAlignment(Qt.AlignCenter)
        text_label.setFont(QFont("楷体", 13, QFont.Bold))
        text_label.mousePressEvent = lambda event, s=subject: self.select_subject(s)
        text_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(text_label)

        widget.setFixedWidth(196)
        return widget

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

        dest_dir = self.subject_paths.get(self.selected_subject, f"D:\\{self.selected_subject}")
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
        reply = QMessageBox.question(
            self,
            "确认删除",
            f'确定要删除 "{self.file_name}" 吗？此操作不可恢复！',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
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
            dialog = PasswordDialog(purpose="keep", parent=self)
            if dialog.exec_() == QDialog.Accepted:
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
        dialog = SettingsWindow(self)
        dialog.setWindowModality(Qt.ApplicationModal)
        dialog.finished.connect(self.on_settings_closed)
        self.settings_dialog = dialog
        dialog.show()
        restore_window_soon(dialog)

    def on_settings_closed(self, _result=0):
        # 延迟释放引用，避免在 finished 信号发射过程中销毁对话框
        QTimer.singleShot(0, self._clear_settings_dialog)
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
        dialog = CompletionDialog(self.file_name, dest_path)
        dialog.exec_()


# ---------------- 设置相关窗口 ----------------

class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于软件")
        self.setFixedSize(440, 300)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

        layout = QVBoxLayout()
        if (APP_DIR / "icon.ico").exists():
            icon_label = QLabel()
            icon_label.setPixmap(QPixmap(str(APP_DIR / "icon.ico")).scaled(64, 64, Qt.KeepAspectRatio))
            icon_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(icon_label)

        name_label = QLabel(f"{APP_NAME} {APP_VERSION}")
        name_label.setAlignment(Qt.AlignCenter)
        name_label.setFont(QFont("微软雅黑", 15, QFont.Bold))
        layout.addWidget(name_label)

        desc_label = QLabel("自动检测桌面新增文件，并按学科快速移动到对应文件夹。")
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(desc_label)

        version_label = QLabel("版本：V1.4（2026-08-30）")
        version_label.setAlignment(Qt.AlignCenter)
        version_label.setFont(QFont("微软雅黑", 9))
        layout.addWidget(version_label)

        ok_btn = QPushButton("确定")
        ok_btn.setFont(QFont("微软雅黑", 10))
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)
        self.setLayout(layout)


class ChangePasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("修改退出密码")
        self.setFixedSize(420, 300)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "password.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "password.ico")))

        layout = QVBoxLayout()
        title_label = QLabel("修改退出程序密码")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 13, QFont.Bold))
        layout.addWidget(title_label)

        self.current_edit = QLineEdit()
        self.current_edit.setEchoMode(QLineEdit.Password)
        self.current_edit.setPlaceholderText("当前密码")
        layout.addWidget(self.current_edit)

        self.new_edit = QLineEdit()
        self.new_edit.setEchoMode(QLineEdit.Password)
        self.new_edit.setPlaceholderText("新密码")
        layout.addWidget(self.new_edit)

        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.Password)
        self.confirm_edit.setPlaceholderText("再次输入新密码")
        layout.addWidget(self.confirm_edit)

        button_layout = QHBoxLayout()
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self.submit)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(ok_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def submit(self):
        if not verify_password(self.current_edit.text()):
            QMessageBox.warning(self, "密码错误", "当前密码错误。")
            return
        new_password = self.new_edit.text()
        if not new_password:
            QMessageBox.warning(self, "密码为空", "新密码不能为空。")
            return
        if new_password != self.confirm_edit.text():
            QMessageBox.warning(self, "密码不一致", "两次输入的新密码不一致。")
            return
        config = load_config()
        config["password_hash"] = hash_password(new_password)
        save_config(config)
        QMessageBox.information(self, "修改成功", "退出程序密码已修改。")
        self.accept()


class QuickSetDialog(QDialog):
    def __init__(self, current_path, parent=None):
        super().__init__(parent)
        self.result_paths = None
        self.setWindowTitle("快速修改")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(720, screen.width() - 20), min(340, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

        layout = QVBoxLayout()
        info_label = QLabel(
            "请输入或浏览选择名为“语文”的文件夹，我们会自动设置其他学科的文件夹，"
            "各科文件夹位置将与“语文”位于同一目录下。"
        )
        info_label.setWordWrap(True)
        info_label.setFont(QFont("微软雅黑", 11))
        layout.addWidget(info_label)

        row = QHBoxLayout()
        name_label = QLabel("语文：")
        name_label.setFont(QFont("微软雅黑", 11, QFont.Bold))
        self.path_edit = QLineEdit(normalize_path(current_path or default_subject_paths()["语文"]))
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
        selected = QFileDialog.getExistingDirectory(self, "选择名为“语文”的文件夹", start)
        if selected:
            self.path_edit.setText(normalize_path(selected))
        restore_window_soon(self)

    def save(self):
        path = normalize_path(self.path_edit.text().strip().rstrip("\\/"))
        if not path or not os.path.isabs(path) or os.path.basename(path) != "语文":
            QMessageBox.warning(
                self,
                "路径无效",
                "请选择或输入名为“语文”的文件夹，例如 D:\\语文。\n"
                "路径最后一级必须是“语文”，否则无法自动生成其他学科文件夹。",
            )
            restore_window_soon(self)
            return

        parent = os.path.dirname(path)
        paths = {subject: os.path.join(parent, subject) for subject in SUBJECTS}

        summary = "\n".join(f"{subject}：{paths[subject]}" for subject in SUBJECTS)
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


class IgnoreSettingsDialog(QDialog):
    """在程序内部编辑 ignore.txt，避免置顶窗口挡住记事本。"""

    def __init__(self, parent=None):
        super().__init__(parent)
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
        self.accept()


class SettingsWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(min(860, screen.width() - 20), min(820, screen.height() - 20))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)

        if (APP_DIR / "icon.ico").exists():
            self.setWindowIcon(QIcon(str(APP_DIR / "icon.ico")))

        self.path_edits = {}
        self.initUI()

    def initUI(self):
        main_layout = QVBoxLayout()

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        content = QWidget()
        form = QVBoxLayout(content)

        self.autostart_checkbox = QCheckBox("开机自启动")
        self.autostart_checkbox.setChecked(is_autostart_enabled())
        self.autostart_checkbox.setFont(QFont("微软雅黑", 11))
        form.addWidget(self.autostart_checkbox)

        self.autostart_check_checkbox = QCheckBox("启动时检测是否已设置自启动")
        self.autostart_check_checkbox.setChecked(bool(load_config().get("check_autostart_on_start", True)))
        self.autostart_check_checkbox.setFont(QFont("微软雅黑", 11))
        form.addWidget(self.autostart_check_checkbox)

        header = QLabel("学科文件夹位置（可分别设置）")
        header.setFont(QFont("微软雅黑", 12, QFont.Bold))
        form.addWidget(header)

        quick_btn = QPushButton("快速修改…（选择“语文”文件夹后自动设置其他学科）")
        quick_btn.setFont(QFont("微软雅黑", 10))
        quick_btn.clicked.connect(self.open_quick_set)
        form.addWidget(quick_btn)

        current_paths = load_config().get("subject_paths") or default_subject_paths()
        for subject in SUBJECTS:
            row = QHBoxLayout()
            name_label = QLabel(subject)
            name_label.setFixedWidth(48)
            name_label.setFont(QFont("微软雅黑", 10, QFont.Bold))

            edit = QLineEdit(normalize_path(current_paths.get(subject, f"D:\\{subject}")))
            edit.setFont(QFont("微软雅黑", 10))

            browse_btn = QPushButton("浏览…")
            browse_btn.clicked.connect(lambda _, s=subject, e=edit: self.browse_path(s, e))

            row.addWidget(name_label)
            row.addWidget(edit, 1)
            row.addWidget(browse_btn)
            form.addLayout(row)
            self.path_edits[subject] = edit

        scroll_area.setWidget(content)
        main_layout.addWidget(scroll_area, 1)

        func_label = QLabel("其他功能")
        func_label.setFont(QFont("微软雅黑", 12, QFont.Bold))
        main_layout.addWidget(func_label)

        func_layout = QGridLayout()
        tutorial_btn = QPushButton("文件夹图标替换教程视频")
        tutorial_btn.clicked.connect(self.open_tutorial)
        password_btn = QPushButton("修改退出密码")
        password_btn.clicked.connect(self.change_password)
        exit_btn = QPushButton("退出程序")
        exit_btn.clicked.connect(self.exit_program)
        about_btn = QPushButton("关于软件")
        about_btn.clicked.connect(self.show_about)
        ignore_btn = QPushButton("设置忽略文件")
        ignore_btn.clicked.connect(self.open_ignore_settings)

        func_layout.addWidget(tutorial_btn, 0, 0)
        func_layout.addWidget(password_btn, 0, 1)
        func_layout.addWidget(exit_btn, 1, 0)
        func_layout.addWidget(about_btn, 1, 1)
        func_layout.addWidget(ignore_btn, 2, 0, 1, 2)
        main_layout.addLayout(func_layout)

        bottom_layout = QHBoxLayout()
        save_btn = QPushButton("保存设置")
        save_btn.setFont(QFont("微软雅黑", 11))
        save_btn.clicked.connect(self.save_settings)
        close_btn = QPushButton("关闭")
        close_btn.setFont(QFont("微软雅黑", 11))
        close_btn.clicked.connect(self.reject)
        bottom_layout.addStretch(1)
        bottom_layout.addWidget(save_btn)
        bottom_layout.addWidget(close_btn)
        main_layout.addLayout(bottom_layout)

        self.setLayout(main_layout)

    def reload_path_edits(self):
        current_paths = load_config().get("subject_paths") or default_subject_paths()
        for subject, edit in self.path_edits.items():
            edit.setText(normalize_path(current_paths.get(subject, f"D:\\{subject}")))

    def browse_path(self, subject, edit):
        current = edit.text().strip()
        selected = QFileDialog.getExistingDirectory(self, f"选择{subject}文件夹", current)
        if selected:
            edit.setText(normalize_path(selected))
        restore_window_soon(self)

    def save_settings(self):
        paths = {}
        for subject, edit in self.path_edits.items():
            path = normalize_path(edit.text())
            if not path:
                QMessageBox.warning(self, "路径为空", f"请填写“{subject}”的文件夹路径。")
                restore_window_soon(self)
                return
            paths[subject] = path

        config = load_config()
        config["subject_paths"] = paths
        config["autostart_enabled"] = self.autostart_checkbox.isChecked()
        config["check_autostart_on_start"] = self.autostart_check_checkbox.isChecked()

        try:
            save_config(config)
            set_autostart(config["autostart_enabled"])
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", f"设置保存失败：{exc}")
            restore_window_soon(self)
            return

        # 保存成功：不弹提示，直接关闭设置窗口
        self.accept()

    def open_quick_set(self):
        current_edit = self.path_edits.get("语文")
        current_path = current_edit.text().strip() if current_edit else ""
        if not current_path:
            current_path = default_subject_paths()["语文"]
        # 父窗口设置为 None：设置窗口在快速修改期间会隐藏，隐藏父窗口会让子对话框难以激活
        dialog = QuickSetDialog(current_path, None)
        self.hide()
        try:
            dialog.exec_()
        finally:
            restore_window_soon(self, ensure_visible=True)

        if dialog.result() == QDialog.Accepted and dialog.result_paths:
            paths = dialog.result_paths
            config = load_config()
            config["subject_paths"] = paths
            try:
                save_config(config)
            except Exception as exc:
                QMessageBox.critical(self, "保存失败", f"设置保存失败：{exc}")
                restore_window_soon(self)
                return
            self.reload_path_edits()
            # 保存成功：不弹提示，回到设置主窗口
            restore_window_soon(self, ensure_visible=True)

    def open_tutorial(self):
        url = load_config().get("tutorial_url", "").strip()
        if not url:
            QMessageBox.information(
                self,
                "教程",
                "文件夹图标替换教程视频链接暂未配置。\n请将链接填入 config.json 的 tutorial_url 后重启程序。",
            )
            restore_window_soon(self)
        else:
            try:
                os.startfile(url)
            except Exception:
                QMessageBox.warning(self, "打开失败", "无法打开教程链接。")
                restore_window_soon(self)

    def open_ignore_settings(self):
        IgnoreSettingsDialog(self).exec_()
        restore_window_soon(self)

    def change_password(self):
        ChangePasswordDialog(self).exec_()
        restore_window_soon(self)

    def exit_program(self):
        dialog = PasswordDialog(purpose="exit", parent=self)
        if dialog.exec_() == QDialog.Accepted:
            QApplication.quit()

    def show_about(self):
        AboutDialog(self).exec_()
        restore_window_soon(self)


# ---------------- 桌面监控 ----------------

class DesktopMonitor(QObject):
    def __init__(self, test_dir=None):
        super().__init__()
        if test_dir:
            test_path = Path(test_dir).resolve()
            self.desktop_paths = [str(test_path)]
            dest_root = test_path.parent / (test_path.name + "_目标")
            self.subject_paths = {subject: str(dest_root / subject) for subject in SUBJECTS}
        else:
            self.desktop_paths = list(DESKTOP_PATHS)
            self.subject_paths = load_config().get("subject_paths") or default_subject_paths()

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
        self.finish_waiting()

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
        about_action = menu.addAction("关于软件")
        about_action.triggered.connect(self.open_about)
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
        dialog = SettingsWindow()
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

    def open_about(self):
        AboutDialog().exec_()
        self.restore_selector_if_open()

    def exit_program(self):
        dialog = PasswordDialog(purpose="exit")
        if dialog.exec_() == QDialog.Accepted:
            QApplication.quit()
        else:
            self.restore_selector_if_open()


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
            print("用法: python V1.4.py --test <临时目录>")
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
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
