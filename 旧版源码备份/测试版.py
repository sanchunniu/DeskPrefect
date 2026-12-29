import os
import sys
import shutil
import time
from pathlib import Path
from PyQt5.QtWidgets import (QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QProgressBar, QMessageBox, QGridLayout, QScrollArea, QDialog, QDialogButtonBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QPixmap, QIcon, QFont

# ... 其他类保持不变 ...

class DesktopMonitor:
    def __init__(self):
        self.desktop_paths = [
            r'C:\Users\Administrator\Desktop',
            r'D:\Desktop'
        ]
        self.current_desktop = None
        self.known_files = set()
        
        # 添加系统文件和隐藏文件列表
        self.system_files = ['desktop.ini', 'thumbs.db', '$recycle.bin', 'system volume information']
        
        # 查找可用的桌面路径
        for path in self.desktop_paths:
            if os.path.exists(path):
                self.current_desktop = path
                break
        
        if not self.current_desktop:
            self.show_error("错误", "未找到桌面目录，程序将退出。")
            sys.exit(1)
        
        print(f"监控目录: {self.current_desktop}")
        
        # 初始化已知文件列表（系统文件和快捷方式）
        self.update_known_files()

    def update_known_files(self):
        if not self.current_desktop:
            return
            
        try:
            for item in os.listdir(self.current_desktop):
                item_path = os.path.join(self.current_desktop, item)
                
                # 忽略系统文件和快捷方式
                if (item.startswith('.') or 
                    item.lower() in ['desktop.ini', '回收站', '此电脑'] or
                    item.endswith('.lnk')):
                    self.known_files.add(item)
                    print(f"添加到已知文件: {item}")
        except Exception as e:
            print(f"更新已知文件列表时出错: {e}")

    def is_hidden_file(self, filepath):
        """检查文件是否为隐藏文件或系统文件"""
        try:
            # 检查文件名是否在系统文件列表中
            filename = os.path.basename(filepath).lower()
            if filename in [f.lower() for f in self.system_files]:
                print(f"跳过系统文件: {filename}")
                return True
                
            # 检查文件属性是否为隐藏或系统
            try:
                import win32api
                import win32con
                attributes = win32api.GetFileAttributes(filepath)
                is_hidden = attributes & (win32con.FILE_ATTRIBUTE_HIDDEN | win32con.FILE_ATTRIBUTE_SYSTEM)
                if is_hidden:
                    print(f"跳过隐藏/系统文件: {filename}")
                return bool(is_hidden)
            except ImportError:
                # 如果没有安装pywin32，使用备用方法
                print("警告: 未安装pywin32，使用备用方法检查隐藏文件")
                try:
                    # 使用os.stat检查隐藏属性
                    import stat
                    file_stat = os.stat(filepath)
                    is_hidden = bool(file_stat.st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
                    if is_hidden:
                        print(f"跳过隐藏/系统文件: {filename}")
                    return is_hidden
                except:
                    # 如果所有方法都失败，默认不跳过
                    return False
        except Exception as e:
            print(f"检查隐藏文件时出错 {filepath}: {e}")
            return False

    def scan_desktop(self):
        if not self.current_desktop:
            return None
            
        try:
            new_files = []
            for item in os.listdir(self.current_desktop):
                item_path = os.path.join(self.current_desktop, item)
                
                # 跳过已知文件和系统文件
                skip_reason = None
                if item in self.known_files:
                    skip_reason = "已知文件"
                elif item.startswith('.'):
                    skip_reason = "以点开头的文件"
                elif item.lower() in ['desktop.ini', '回收站', '此电脑']:
                    skip_reason = "系统文件"
                elif item.endswith('.lnk'):
                    skip_reason = "快捷方式"
                elif self.is_hidden_file(item_path):
                    skip_reason = "隐藏/系统文件"
                
                if skip_reason:
                    print(f"跳过 {item}: {skip_reason}")
                    continue
                
                print(f"发现新文件: {item}")
                new_files.append(item_path)
                
            return new_files
        except Exception as e:
            print(f"扫描桌面时出错: {e}")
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
            new_files = self.scan_desktop()
            
            if new_files:
                print(f"发现 {len(new_files)} 个新文件")
                for file_path in new_files:
                    # 显示选择学科的窗口
                    app = QApplication.instance() or QApplication(sys.argv)
                    selector = SubjectSelector(file_path)
                    selector.show()
                    app.exec_()
                    
                    # 将文件添加到已知文件列表，避免重复处理
                    self.known_files.add(os.path.basename(file_path))
                    print(f"已处理并添加到已知文件: {os.path.basename(file_path)}")
            else:
                print("未发现新文件")
            
            time.sleep(0.5)

def main():
    # 创建QApplication实例
    app = QApplication(sys.argv)
    
    # 创建监控器并运行
    monitor = DesktopMonitor()
    monitor.run()

if __name__ == '__main__':
    main()