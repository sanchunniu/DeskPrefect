import os
import sys
import shutil
import time
from pathlib import Path
from PyQt5.QtWidgets import (QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QProgressBar, QMessageBox, QGridLayout, QScrollArea, QDialog, QDialogButtonBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QPixmap, QIcon, QFont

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
            
        except Exception as e:
            print(f"移动失败: {e}")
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
    def __init__(self, file_path):
        super().__init__()
        self.file_path = file_path
        self.file_name = os.path.basename(file_path)
        self.selected_subject = None
        self.initUI()

    def initUI(self):
        self.setWindowTitle('文件移动提示')
        self.setFixedSize(1030, 730)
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
        desc_label = QLabel('检测到您向桌面添加文件或文件夹，请选择学科并将文件移动到指定位置，以便整理桌面。')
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
        dest_dir = f'D:\\{self.selected_subject}'
        
        # 显示进度条
        self.progress_bar.setVisible(True)
        
        # 创建并启动文件移动线程
        self.mover_thread = FileMoverThread(self.file_path, dest_dir)
        self.mover_thread.progress_update.connect(self.progress_bar.setValue)
        self.mover_thread.finished.connect(self.on_move_finished)
        self.mover_thread.start()

    def on_move_finished(self, success, src_path, dest_path):
        if success:
            self.close()
            self.show_completion_dialog(dest_path)
        else:
            QMessageBox.critical(self, "错误", f"移动文件失败: {os.path.basename(src_path)}")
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
        
        # 查找可用的桌面路径
        for path in self.desktop_paths:
            if os.path.exists(path):
                self.valid_desktop_paths.append(path)
                self.known_files[path] = set()
                print(f"找到桌面路径: {path}")
        
        if not self.valid_desktop_paths:
            self.show_error("错误", "未找到桌面目录，程序将退出。")
            sys.exit(1)
        
        # 初始化已知文件列表（系统文件和快捷方式）
        for desktop_path in self.valid_desktop_paths:
            self.update_known_files(desktop_path)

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
                    self.is_hidden_file(item_path)):
                    self.known_files[desktop_path].add(item)
                    print(f"添加到已知文件 [{desktop_path}]: {item}")
        except Exception as e:
            print(f"更新已知文件列表时出错 [{desktop_path}]: {e}")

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
        except Exception as e:
            print(f"检查隐藏文件时出错 {filepath}: {e}")
            return False

    def scan_desktop(self, desktop_path):
        if not desktop_path:
            return None
            
        try:
            new_files = []
            for item in os.listdir(desktop_path):
                item_path = os.path.join(desktop_path, item)
                
                # 跳过已知文件和系统文件
                skip_reason = None
                if item in self.known_files[desktop_path]:
                    skip_reason = "已知文件"
                elif item.startswith('.'):
                    skip_reason = "以点开头的文件"
                elif item.lower() in ['desktop.ini', '回收站', '此电脑', 'recycle.bin', 'system volume information']:
                    skip_reason = "系统文件"
                elif item.endswith('.lnk'):
                    skip_reason = "快捷方式"
                elif item.endswith('.url'):
                    skip_reason = "链接"
                elif self.is_hidden_file(item_path):
                    skip_reason = "隐藏/系统文件"
                
                if skip_reason:
                    continue
                
                new_files.append(item_path)
                
            return new_files
        except Exception as e:
            print(f"扫描桌面时出错 [{desktop_path}]: {e}")
            return None

    def show_error(self, title, message):
        msg_box = QMessageBox()
        msg_box.setWindowTitle(title)
        msg_box.setText(message)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.exec_()

    def run(self):
        print("开始监控桌面文件...")
        while True:
            for desktop_path in self.valid_desktop_paths:
                new_files = self.scan_desktop(desktop_path)
                
                if new_files:
                    print(f"在 [{desktop_path}] 发现 {len(new_files)} 个新文件")
                    for file_path in new_files:
                        # 显示选择学科的窗口
                        app = QApplication.instance() or QApplication(sys.argv)
                        selector = SubjectSelector(file_path)
                        selector.show()
                        app.exec_()
                        
                        # （这两行代码暂时不运行，防止再次移动时不弹出。）将文件添加到已知文件列表，避免重复处理
                        #self.known_files[desktop_path].add(os.path.basename(file_path))
                        #print(f"已处理并添加到已知文件 [{desktop_path}]: {os.path.basename(file_path)}")
            
            time.sleep(0.5)

def main():
    # 创建QApplication实例
    app = QApplication(sys.argv)
    
    # 创建监控器并运行
    monitor = DesktopMonitor()
    monitor.run()

if __name__ == '__main__':
    main()
