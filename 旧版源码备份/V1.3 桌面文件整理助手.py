import os
import sys
import shutil
import time
from pathlib import Path
from PyQt5.QtWidgets import (QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QProgressBar, QMessageBox, QGridLayout, QScrollArea, 
                             QDialog, QDialogButtonBox, QLineEdit, QFrame)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QPixmap, QIcon, QFont

class PasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('输入密码')
        self.setFixedSize(350, 200)
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        
        # 设置窗口图标
        if os.path.exists('password.ico'):
            self.setWindowIcon(QIcon('password.ico'))
        
        layout = QVBoxLayout()
        
        # 添加标题
        title_label = QLabel("输入密码")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("微软雅黑", 14, QFont.Bold))
        layout.addWidget(title_label)
        
        # 添加说明文字
        info_label = QLabel("请输入密码以保留文件在桌面:")
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setFont(QFont("微软雅黑", 10))
        layout.addWidget(info_label)
        
        # 密码输入框
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("请输入密码")
        self.password_input.setFont(QFont("微软雅黑", 12))
        
        # 为输入框添加焦点事件，用于触屏键盘
        self.password_input.mousePressEvent = self.on_password_input_click
        
        layout.addWidget(self.password_input)
        
        # 按钮布局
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
    
    def on_password_input_click(self, event):
        """点击密码输入框时调用，用于触屏设备弹出键盘"""
        # 调用系统触摸键盘
        try:
            os.system('start tabtip.exe')
        except:
            pass
        
        # 调用父类方法确保正常行为
        QLineEdit.mousePressEvent(self.password_input, event)
    
    def verify_password(self):
        if self.password_input.text() == "2580":
            self.accept()
        else:
            QMessageBox.warning(self, "密码错误", "密码错误，请将文件移动到对应科目文件夹中，谢谢。")
            self.password_input.clear()
            self.password_input.setFocus()

class BackgroundWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()
        
    def initUI(self):
        # 设置全屏但不置顶
        self.setWindowState(Qt.WindowFullScreen)
        self.setWindowFlags(Qt.FramelessWindowHint)  # 移除 WindowStaysOnTopHint
        
        # 设置背景图片
        if os.path.exists('background.png'):
            pixmap = QPixmap('background.png')
            # 调整图片大小为屏幕大小
            screen_size = QApplication.primaryScreen().size()
            scaled_pixmap = pixmap.scaled(screen_size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            
            background_label = QLabel(self)
            background_label.setPixmap(scaled_pixmap)
            background_label.setAlignment(Qt.AlignCenter)
            background_label.setGeometry(0, 0, screen_size.width(), screen_size.height())
        
        # 设置半透明背景
        self.setStyleSheet("background-color: rgba(0, 0, 0, 100);")

class FileMoverThread(QThread):
    progress_update = pyqtSignal(int)
    finished = pyqtSignal(bool, str, str)  # success, src_path, dest_path

    def __init__(self, src_path, dest_dir):
        super().__init__()
        self.src_path = src_path
        self.dest_dir = dest_dir

    def run(self):
        try:
            # 确保目标目录存在
            os.makedirs(self.dest_dir, exist_ok=True)
            
            # 获取源文件大小
            total_size = 0
            if os.path.isfile(self.src_path):
                total_size = os.path.getsize(self.src_path)
            elif os.path.isdir(self.src_path):
                for dirpath, dirnames, filenames in os.walk(self.src_path):
                    for f in filenames:
                        fp = os.path.join(dirpath, f)
                        total_size += os.path.getsize(fp)
            
            # 移动文件/文件夹
            dest_path = os.path.join(self.dest_dir, os.path.basename(self.src_path))
            copied_size = 0
            
            if os.path.isfile(self.src_path):
                # 移动文件
                with open(self.src_path, 'rb') as src_file:
                    with open(dest_path, 'wb') as dest_file:
                        while True:
                            chunk = src_file.read(8192)
                            if not chunk:
                                break
                            dest_file.write(chunk)
                            copied_size += len(chunk)
                            progress = int((copied_size / total_size) * 100) if total_size > 0 else 0
                            self.progress_update.emit(progress)
                
                # 删除原文件
                os.remove(self.src_path)
            else:
                # 移动文件夹
                shutil.copytree(self.src_path, dest_path, copy_function=self.copy_with_progress)
                shutil.rmtree(self.src_path)
                
            self.progress_update.emit(100)
            self.finished.emit(True, self.src_path, dest_path)
            
        except Exception:
            self.finished.emit(False, self.src_path, "")

    def copy_with_progress(self, src, dst):
        # 自定义复制函数，用于更新进度
        total_size = os.path.getsize(src)
        copied_size = 0
        
        with open(src, 'rb') as src_file:
            with open(dst, 'wb') as dest_file:
                while True:
                    chunk = src_file.read(8192)
                    if not chunk:
                        break
                    dest_file.write(chunk)
                    copied_size += len(chunk)
                    
                    # 计算总体进度（这里简化处理）
                    progress = min(90, int((copied_size / total_size) * 90)) if total_size > 0 else 0
                    self.progress_update.emit(progress)
        
        shutil.copystat(src, dst)

class CompletionDialog(QDialog):
    def __init__(self, file_name, dest_path, parent=None):
        super().__init__(parent)
        self.file_name = file_name
        self.dest_path = dest_path
        self.initUI()
        
    def initUI(self):
        self.setWindowTitle('移动完成')
        self.setFixedSize(500, 200)
        
        # 设置窗口图标
        if os.path.exists('complete.ico'):
            self.setWindowIcon(QIcon('complete.ico'))
        
        layout = QVBoxLayout()
        
        # 显示文件名和移动信息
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
        
        # 按钮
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
        close_btn.clicked.connect(self.close)
        button_box.addButton(close_btn, QDialogButtonBox.RejectRole)
        
        layout.addWidget(button_box)
        self.setLayout(layout)
    
    def open_file(self):
        os.startfile(self.dest_path)
        self.accept()
    
    def open_directory(self):
        # 打开目录并选中文件
        try:
            import subprocess
            subprocess.Popen(f'explorer /select,"{self.dest_path}"')
        except:
            os.startfile(os.path.dirname(self.dest_path))
        self.accept()

class SubjectSelector(QWidget):
    def __init__(self, file_path, background_window, desktop_monitor):
        super().__init__()
        self.file_path = file_path
        self.file_name = os.path.basename(file_path)
        self.selected_subject = None
        self.background_window = background_window  # 保存背景窗口引用
        self.desktop_monitor = desktop_monitor  # 保存桌面监控器引用
        self.initUI()

    def initUI(self):
        self.setWindowTitle('桌面文件整理助手 V1.3（20250830） 高一（1）班 林泓佑')
        self.setFixedSize(1030, 800)
        # 禁用关闭按钮
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        
        # 设置窗口图标
        if os.path.exists('icon.ico'):
            self.setWindowIcon(QIcon('icon.ico'))
        
        # 创建主布局
        main_layout = QVBoxLayout()
        
        # 标题
        title_label = QLabel('文件移动提示')
        title_label.setAlignment(Qt.AlignCenter)
        title_font = QFont("微软雅黑", 16, QFont.Bold)
        title_label.setFont(title_font)
        main_layout.addWidget(title_label)
        
        # 显示文件名
        file_label = QLabel(f'检测到文件/文件夹: {self.file_name}')
        file_label.setAlignment(Qt.AlignCenter)
        file_label.setStyleSheet("color: blue; font-weight: bold;")
        file_label.setFont(QFont("楷体", 13))
        main_layout.addWidget(file_label)
        
        # 说明文字
        desc_label = QLabel('检测到您向桌面添加文件或文件夹，请选择学科并将文件移动到指定位置，以便整理桌面。（班会等文件请点击下方的“其他（班会等）”按钮）')
        desc_label.setWordWrap(True)
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setFont(QFont("楷体", 13))
        main_layout.addWidget(desc_label)
        
        # 创建滚动区域用于显示学科选择
        scroll_area = QScrollArea()
        scroll_widget = QWidget()
        scroll_layout = QGridLayout(scroll_widget)
        
        # 学科列表
        subjects = ['语文', '数学', '英语', '物理', '化学', '生物', '政治', '历史']
        
        # 添加学科图片和文字
        row, col = 0, 0
        for subject in subjects:
            subject_widget = self.create_subject_widget(subject)
            scroll_layout.addWidget(subject_widget, row, col)
            
            col += 1
            if col > 3:  # 每行4个
                col = 0
                row += 1
        
        scroll_area.setWidget(scroll_widget)
        main_layout.addWidget(scroll_area)
        
        # 添加三个功能按钮
        button_layout = QHBoxLayout()
        
        other_btn = QPushButton('其他（班会等）')
        other_btn.setFont(QFont("微软雅黑", 12))
        other_btn.clicked.connect(lambda: self.select_subject('其他'))
        button_layout.addWidget(other_btn)
        
        delete_btn = QPushButton('删除文件')
        delete_btn.setFont(QFont("微软雅黑", 12))
        delete_btn.clicked.connect(self.delete_file)
        button_layout.addWidget(delete_btn)
        
        keep_btn = QPushButton('保留在桌面')
        keep_btn.setFont(QFont("微软雅黑", 12))
        keep_btn.clicked.connect(self.keep_on_desktop)
        button_layout.addWidget(keep_btn)
        
        main_layout.addLayout(button_layout)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFormat("%p%")
        main_layout.addWidget(self.progress_bar)
        
        self.setLayout(main_layout)

    def create_subject_widget(self, subject):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # 图片
        image_path = f'{subject}.png'
        if os.path.exists(image_path):
            pixmap = QPixmap(image_path).scaled(200, 200, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        else:
            # 如果图片不存在，创建一个带有文字的空图片
            pixmap = QPixmap(200, 200)
            pixmap.fill(Qt.lightGray)
        
        image_label = QLabel()
        image_label.setPixmap(pixmap)
        image_label.setAlignment(Qt.AlignCenter)
        image_label.setFixedSize(200, 200)
        image_label.mousePressEvent = lambda event, s=subject: self.select_subject(s)
        image_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(image_label)
        
        # 文字
        text_label = QLabel(subject)
        text_label.setAlignment(Qt.AlignCenter)
        text_label.setFont(QFont("楷体", 13, QFont.Bold))
        text_label.mousePressEvent = lambda event, s=subject: self.select_subject(s)
        text_label.setCursor(Qt.PointingHandCursor)
        layout.addWidget(text_label)
        
        return widget

    def select_subject(self, subject):
        self.selected_subject = subject
        self.move_file()

    def move_file(self):
        if not self.selected_subject:
            return
            
        # 确定目标目录
        if self.selected_subject == '其他':
            dest_dir = 'D:\\其他'
        else:
            dest_dir = f'D:\\{self.selected_subject}'
        
        # 显示进度条
        self.progress_bar.setVisible(True)
        
        # 创建并启动文件移动线程
        self.mover_thread = FileMoverThread(self.file_path, dest_dir)
        self.mover_thread.progress_update.connect(self.progress_bar.setValue)
        self.mover_thread.finished.connect(self.on_move_finished)
        self.mover_thread.start()

    def delete_file(self):
        reply = QMessageBox.question(self, '确认删除', 
                                    f'确定要删除 "{self.file_name}" 吗？此操作不可恢复！',
                                    QMessageBox.Yes | QMessageBox.No, 
                                    QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            try:
                if os.path.isfile(self.file_path):
                    os.remove(self.file_path)
                else:
                    shutil.rmtree(self.file_path)
                # 关闭背景窗口
                self.background_window.hide()
                self.close()
            except Exception:
                QMessageBox.critical(self, "错误", "删除文件失败")

    def keep_on_desktop(self):
        dialog = PasswordDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            # 密码正确，将文件添加到忽略列表
            try:
                with open('忽略.txt', 'a', encoding='utf-8') as f:
                    f.write(self.file_name + '\n')
                # 同时更新内存中的忽略列表
                self.desktop_monitor.ignore_list.add(self.file_name)
                # 关闭背景窗口
                self.background_window.hide()
                self.close()
            except Exception:
                QMessageBox.critical(self, "错误", "保存忽略列表失败")

    def on_move_finished(self, success, src_path, dest_path):
        if success:
            # 关闭背景窗口
            self.background_window.hide()
            self.close()
            self.show_completion_dialog(dest_path)
        else:
            QMessageBox.critical(self, "错误", f"移动文件失败: {os.path.basename(src_path)}")
            # 关闭背景窗口
            self.background_window.hide()
            self.close()

    def show_completion_dialog(self, dest_path):
        dialog = CompletionDialog(self.file_name, dest_path, self)
        dialog.exec_()

class DesktopMonitor:
    def __init__(self):
        self.desktop_paths = [
            r'C:\Users\Administrator\Desktop',
            r'D:\Desktop'
        ]
        self.valid_desktop_paths = []
        self.known_files = {}  # 每个桌面路径对应的已知文件集合
        self.ignore_list = set()  # 忽略列表
        
        # 加载忽略列表
        self.load_ignore_list()
        
        # 查找可用的桌面路径
        for path in self.desktop_paths:
            if os.path.exists(path):
                self.valid_desktop_paths.append(path)
                self.known_files[path] = set()
        
        if not self.valid_desktop_paths:
            self.show_error("错误", "未找到桌面目录，程序将退出。")
            sys.exit(1)
        
        # 初始化已知文件列表（系统文件和快捷方式）
        for desktop_path in self.valid_desktop_paths:
            self.update_known_files(desktop_path)

    def load_ignore_list(self):
        """加载忽略列表"""
        try:
            if os.path.exists('忽略.txt'):
                with open('忽略.txt', 'r', encoding='utf-8') as f:
                    for line in f:
                        self.ignore_list.add(line.strip())
        except Exception:
            pass

    def update_known_files(self, desktop_path):
        if not desktop_path:
            return
            
        try:
            for item in os.listdir(desktop_path):
                item_path = os.path.join(desktop_path, item)
                
                # 忽略系统文件和快捷方式
                if (item.startswith('.') or 
                    item.lower() in ['desktop.ini', '回收站', '此电脑', 'recycle.bin', 'system volume information'] or
                    item.endswith('.lnk') or
                    item.endswith('.url') or
                    self.is_hidden_file(item_path) or
                    item in self.ignore_list):  # 添加忽略列表检查
                    self.known_files[desktop_path].add(item)
        except Exception:
            pass

    def is_hidden_file(self, filepath):
        """检查文件是否为隐藏文件或系统文件"""
        try:
            # 检查文件名是否在系统文件列表中
            filename = os.path.basename(filepath).lower()
            system_files = ['desktop.ini', 'thumbs.db', '$recycle.bin', 'system volume information']
            if filename in system_files:
                return True
                
            # 检查文件属性是否为隐藏或系统
            try:
                import win32api
                import win32con
                attributes = win32api.GetFileAttributes(filepath)
                is_hidden = attributes & (win32con.FILE_ATTRIBUTE_HIDDEN | win32con.FILE_ATTRIBUTE_SYSTEM)
                return bool(is_hidden)
            except ImportError:
                # 如果没有安装pywin32，使用备用方法
                try:
                    # 使用os.stat检查隐藏属性
                    import stat
                    file_stat = os.stat(filepath)
                    is_hidden = bool(file_stat.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
                    return is_hidden
                except:
                    # 如果所有方法都失败，默认不跳过
                    return False
        except Exception:
            return False

    def scan_desktop(self, desktop_path):
        if not desktop_path:
            return None
            
        try:
            new_files = []
            for item in os.listdir(desktop_path):
                item_path = os.path.join(desktop_path, item)
                
                # 跳过已知文件和系统文件
                if (item in self.known_files[desktop_path] or 
                    item.startswith('.') or 
                    item.lower() in ['desktop.ini', '回收站', '此电脑', 'recycle.bin', 'system volume information'] or
                    item.endswith('.lnk') or
                    item.endswith('.url') or
                    item in self.ignore_list or  # 添加忽略列表检查
                    self.is_hidden_file(item_path)):
                    continue
                
                new_files.append(item_path)
                
            return new_files
        except Exception:
            return None

    def show_error(self, title, message):
        msg_box = QMessageBox()
        msg_box.setWindowTitle(title)
        msg_box.setText(message)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.exec_()

    def run(self):
        while True:
            for desktop_path in self.valid_desktop_paths:
                new_files = self.scan_desktop(desktop_path)
                
                if new_files:
                    for file_path in new_files:
                        # 显示背景窗口
                        background_window = BackgroundWindow()
                        background_window.show()
                        
                        # 显示选择学科的窗口
                        app = QApplication.instance() or QApplication(sys.argv)
                        selector = SubjectSelector(file_path, background_window, self)
                        selector.show()
                        app.exec_()
            
            time.sleep(0.5)

def main():
    # 创建QApplication实例
    app = QApplication(sys.argv)
    
    # 创建监控器并运行
    monitor = DesktopMonitor()
    monitor.run()

if __name__ == '__main__':
    main()
