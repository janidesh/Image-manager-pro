# I'm Janith, a Computer Science student building these things with pure passion.

import sys
import os
import shutil
import subprocess
import ctypes
import string
import winreg
from pathlib import Path

from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                               QLabel, QPushButton, QFileDialog, QStackedWidget, 
                               QScrollArea, QGridLayout, QFrame, QMenu, 
                               QMessageBox, QGraphicsDropShadowEffect, QSizeGrip,
                               QComboBox, QSystemTrayIcon, QCheckBox)
from PySide6.QtGui import QPixmap, QAction, QDesktopServices, QColor, QFont, QImageReader, QImage, QIcon
from PySide6.QtCore import Qt, QThread, Signal, Slot, QUrl, QTimer, QPoint, QThreadPool, QRunnable, QObject, QSize, QSettings, QEvent

import PySide6

os.environ['QT_PLUGIN_PATH'] = os.path.join(os.path.dirname(PySide6.__file__), 'plugins')

class FileActions:
    @staticmethod
    def open_file(path): QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    @staticmethod
    def show_in_explorer(path): subprocess.run(['explorer', '/select,', os.path.normpath(path)])
    @staticmethod
    def delete_file(path, widget_to_hide):
        confirm = QMessageBox.question(None, "Confirm Delete", 
                                     f"Are you sure you want to delete {os.path.basename(path)}?", 
                                     QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            try:
                os.remove(path)
                widget_to_hide.hide()
            except Exception as e:
                QMessageBox.critical(None, "Error", f"Could not delete: {e}")
    @staticmethod
    def set_wallpaper(path): ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 0)
    @staticmethod
    def copy_to_clipboard(path): QApplication.clipboard().setText(path)

class WorkerSignals(QObject):
    result = Signal(QImage)

class ImageLoader(QRunnable):
    def __init__(self, path, size):
        super().__init__()
        self.path = path
        self.size = size
        self.signals = WorkerSignals()

    def run(self):
        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        orig_size = reader.size()
        
        if orig_size.isValid():
            scaled_size = orig_size.scaled(self.size, self.size, Qt.KeepAspectRatio)
            reader.setScaledSize(scaled_size)
            
        img = reader.read()
        self.signals.result.emit(img)

class Thumbnail(QLabel):
    def __init__(self, path, size=150):
        super().__init__()
        self.path = path
        self.setFixedSize(size, size)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)
        
        self.setStyleSheet("""
            QLabel { 
                border: 1px solid rgba(160, 80, 255, 30); background: rgba(40, 15, 70, 120); 
                border-radius: 12px; color: #a888cc; font-size: 11px;
            }
            QLabel:hover { background: rgba(80, 25, 140, 180); border: 2px solid #b829ff; }
        """)
        self.setCursor(Qt.PointingHandCursor)
        self.setText("⏳ Loading...")
        self.setAlignment(Qt.AlignCenter)

        loader = ImageLoader(path, size - 10)
        loader.signals.result.connect(self.set_image)
        QThreadPool.globalInstance().start(loader)

    @Slot(QImage)
    def set_image(self, img):
        if not img.isNull():
            self.setPixmap(QPixmap.fromImage(img))
        else:
            self.setText("❌ Error")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            FileActions.open_file(self.path)
        super().mouseReleaseEvent(event)

    def show_context_menu(self, pos):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: rgba(20, 5, 35, 240); color: #eeddff; border: 1px solid rgba(160, 80, 255, 40); padding: 5px; border-radius: 8px;}
            QMenu::item { padding: 8px 30px; border-radius: 4px;}
            QMenu::item:selected { background-color: rgba(184, 41, 255, 80); color: #fff; font-weight: bold; border: 1px solid #b829ff;}
            QMenu::separator { height: 1px; background: rgba(160, 80, 255, 30); margin: 5px 10px; }
        """)

        act_open = menu.addAction("👁 View Fullscreen")
        act_fold = menu.addAction("📂 Show in Folder")
        menu.addSeparator()
        act_copy_p = menu.addAction("🔗 Copy File Path")
        act_copy_i = menu.addAction("📋 Copy Image to Clipboard")
        menu.addSeparator()
        act_ren = menu.addAction("✏ Rename File")
        act_mov = menu.addAction("🚚 Move to Different Drive")
        act_dup = menu.addAction("👯 Make a Duplicate")
        menu.addSeparator()
        act_wall = menu.addAction("🖼 Set as Desktop Background")
        act_info = menu.addAction("ℹ Properties / Metadata")
        act_edit = menu.addAction("🎨 Open in External Editor")
        menu.addSeparator()
        act_del = menu.addAction("🗑 Permanent Delete")

        action = menu.exec(self.mapToGlobal(pos))

        if action == act_open: FileActions.open_file(self.path)
        elif action == act_fold: FileActions.show_in_explorer(self.path)
        elif action == act_del: FileActions.delete_file(self.path, self)
        elif action == act_wall: FileActions.set_wallpaper(self.path)
        elif action == act_copy_p: FileActions.copy_to_clipboard(self.path)
        elif action == act_info:
            s = os.stat(self.path)
            QMessageBox.information(self, "File Properties", f"Name: {os.path.basename(self.path)}\nSize: {s.st_size/1024:.1f} KB\nLocation: {self.path}")
        elif action == act_edit: os.startfile(self.path, 'edit')


class GlobalScanner(QThread):
    folder_found = Signal(str, list)
    scan_finished = Signal()

    def __init__(self, target_drive="ALL"):
        super().__init__()
        self.target_drive = target_drive
        self._is_running = True

    def stop(self):
        self._is_running = False

    def run(self):
        valid_exts = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}
        ignore = {'windows', 'program files', 'program files (x86)', 'appdata', 'programdata', '$recycle.bin', 'node_modules'}
        
        if self.target_drive == "ALL":
            drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
        else:
            drives = [self.target_drive]

        for drive in drives:
            if not self._is_running: break
            for root, dirs, files in os.walk(drive):
                if not self._is_running: break
                if any(x in root.lower() for x in ignore): continue
                imgs = []
                for f in files:
                    if any(f.lower().endswith(e) for e in valid_exts):
                        full_p = os.path.join(root, f)
                        try:
                            if os.path.getsize(full_p) > 65 * 1024: imgs.append(full_p)
                        except: continue
                if imgs: 
                    self.folder_found.emit(root, imgs)
        
        self.scan_finished.emit()


class CustomSplash(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(600, 400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20) 

        self.container = QFrame()
        self.container.setStyleSheet("""
            QFrame {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(30, 10, 50, 240), stop:1 rgba(10, 0, 20, 255));
                border: 1px solid rgba(160, 80, 255, 20);
                border-radius: 20px;
            }
        """)
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setColor(QColor(10, 0, 20, 220))
        shadow.setOffset(0, 10)
        self.container.setGraphicsEffect(shadow)

        container_layout = QVBoxLayout(self.container)
        container_layout.setAlignment(Qt.AlignCenter)

        self.logo_lbl = QLabel()
        logo_path = os.path.join(os.path.dirname(__file__), "Assets", "logo.png")
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(130, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.logo_lbl.setPixmap(pix)
        else:
            self.logo_lbl.setText("🖼")
            self.logo_lbl.setStyleSheet("font-size: 70px; background: transparent; border: none;")
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        container_layout.addWidget(self.logo_lbl)
        container_layout.addSpacing(10)

        self.brand_lbl = QLabel("JANITH RATHNAYAKE CREATIONS")
        font = QFont("Segoe UI", 16, QFont.Bold)
        self.brand_lbl.setFont(font)
        self.brand_lbl.setStyleSheet("color: #f4e8ff; background: transparent; border: none; letter-spacing: 2px;")
        self.brand_lbl.setAlignment(Qt.AlignCenter)

        neon_glow = QGraphicsDropShadowEffect(self)
        neon_glow.setBlurRadius(25)
        neon_glow.setColor(QColor("#b829ff")) 
        neon_glow.setOffset(0, 0)
        self.brand_lbl.setGraphicsEffect(neon_glow)
        
        container_layout.addWidget(self.brand_lbl)
        container_layout.addSpacing(20)

        self.loading_lbl = QLabel("INITIALIZING JDR Tech ENGINE...")
        self.loading_lbl.setStyleSheet("color: #a888cc; font-size: 11px; background: transparent; border: none; letter-spacing: 3px;")
        self.loading_lbl.setAlignment(Qt.AlignCenter)
        container_layout.addWidget(self.loading_lbl)

        layout.addWidget(self.container)

    def set_message(self, text):
        self.loading_lbl.setText(text)
        QApplication.processEvents()


class GalleryApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Janith Rathnayake Image Manager")
        self.resize(1000, 700) 
        
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.settings = QSettings("JDRCreations", "GalleryManager")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)

        self.container = QFrame(self)
        self.container.setStyleSheet("""
            QFrame {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(25, 8, 40, 230), stop:1 rgba(10, 2, 15, 240));
                border: none; border-radius: 18px;
            }
            QWidget { color: #eeddff; font-family: 'Segoe UI'; }
            QScrollArea { background-color: transparent; border: none; }
            QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
            QScrollBar::handle:vertical { background: rgba(160, 80, 255, 50); border-radius: 5px; min-height: 20px; }
            QScrollBar::handle:vertical:hover { background: #b829ff; }
        """)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(35)
        shadow.setColor(QColor(0, 0, 0, 220))
        shadow.setOffset(0, 8)
        self.container.setGraphicsEffect(shadow)
        main_layout.addWidget(self.container)

        app_layout = QHBoxLayout(self.container)
        app_layout.setContentsMargins(0, 0, 0, 0)
        app_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setFixedWidth(220)
        self.sidebar.setStyleSheet("background-color: rgba(15, 2, 25, 180); border-top-left-radius: 18px; border-bottom-left-radius: 18px; border-right: 1px solid rgba(160, 80, 255, 20);")
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(15, 15, 15, 15)

        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(8)
        self.btn_close = QPushButton()
        self.btn_min = QPushButton()
        self.btn_max = QPushButton()
        for color, btn in [("#ff5f56", self.btn_close), ("#ffbd2e", self.btn_min), ("#27c93f", self.btn_max)]:
            btn.setFixedSize(14, 14)
            btn.setStyleSheet(f"QPushButton {{ background-color: {color}; border-radius: 7px; border: none; }} QPushButton:hover {{ opacity: 0.8; }}")
        
        self.btn_close.clicked.connect(self.close_app)
        self.btn_min.clicked.connect(self.window().showMinimized)
        self.btn_max.clicked.connect(self.toggle_maximize)
        
        ctrl_layout.addWidget(self.btn_close)
        ctrl_layout.addWidget(self.btn_min)
        ctrl_layout.addWidget(self.btn_max)
        ctrl_layout.addStretch()
        side_layout.addLayout(ctrl_layout)
        side_layout.addSpacing(30)

        self.title_lbl = QLabel("Janith Rathnayake\nCreations")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setStyleSheet("color: #f4e8ff; font-weight: bold; font-size: 13px; background: transparent; border: none;")
        side_layout.addWidget(self.title_lbl)
        side_layout.addSpacing(30)

        btn_style = """
            QPushButton { background-color: transparent; text-align: left; padding: 12px; font-size: 14px; font-weight: bold; color: #a888cc; border-radius: 8px; border: none; }
            QPushButton:hover { background-color: rgba(160, 80, 255, 20); color: #eeddff; }
            QPushButton:checked { background-color: rgba(184, 41, 255, 30); color: #b829ff; border-left: 3px solid #b829ff; border-radius: 4px;}
        """
        self.nav_browser = QPushButton("📂 Media Browser")
        self.nav_manager = QPushButton("🚀 Global Manager")
        self.nav_settings = QPushButton("⚙ Settings")

        for btn in [self.nav_browser, self.nav_manager, self.nav_settings]:
            btn.setStyleSheet(btn_style)
            btn.setCheckable(True)
            side_layout.addWidget(btn)

        self.nav_browser.setChecked(True)

        self.nav_browser.clicked.connect(lambda: self.switch_page(0))
        self.nav_manager.clicked.connect(lambda: self.switch_page(1))
        self.nav_settings.clicked.connect(lambda: self.switch_page(2))
        
        side_layout.addStretch()

        brand_layout = QHBoxLayout()
        brand_layout.setAlignment(Qt.AlignCenter)
        
        self.bottom_logo = QLabel()
        logo_path = os.path.join(os.path.dirname(__file__), "Assets", "logo.png")
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.bottom_logo.setPixmap(pix)
        else:
            self.bottom_logo.setText("🌐")
            self.bottom_logo.setStyleSheet("font-size: 20px; background: transparent; border: none;")
            
        self.website_link = QLabel('<a href="http://jdr.kesug.com" style="color: #b829ff; text-decoration: none;">jdr.kesug.com</a>')
        self.website_link.setOpenExternalLinks(True)
        self.website_link.setStyleSheet("background: transparent; font-weight: bold; font-size: 13px; border: none;")
        self.website_link.setCursor(Qt.PointingHandCursor)
        
        brand_layout.addWidget(self.bottom_logo)
        brand_layout.addWidget(self.website_link)
        
        side_layout.addLayout(brand_layout)

        app_layout.addWidget(self.sidebar)

        content_wrapper = QFrame()
        content_wrapper.setStyleSheet("background: transparent; border: none;")
        content_layout = QVBoxLayout(content_wrapper)
        content_layout.setContentsMargins(20, 20, 10, 10) 

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent; border: none;")
        
        self.init_browser_page()
        self.init_manager_page()
        self.init_settings_page()
        
        content_layout.addWidget(self.stack)

        grip_layout = QHBoxLayout()
        grip_layout.addStretch()
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(15, 15)
        self.grip.setStyleSheet("background: transparent;") 
        grip_layout.addWidget(self.grip)
        content_layout.addLayout(grip_layout)

        app_layout.addWidget(content_wrapper)

        self.drag_pos = None
        self.scanner = None

        self.setup_system_tray()

    def close_app(self):
        if self.scanner and self.scanner.isRunning():
            self.scanner.stop()
            self.scanner.wait()
        QApplication.instance().quit()

    def setup_system_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        logo_path = os.path.join(os.path.dirname(__file__), "Assets", "logo.png")
        if os.path.exists(logo_path):
            self.tray_icon.setIcon(QIcon(logo_path))
        else:
            self.tray_icon.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))

        tray_menu = QMenu()
        restore_action = tray_menu.addAction("Restore Window")
        restore_action.triggered.connect(self.showNormal)
        quit_action = tray_menu.addAction("Quit Application")
        quit_action.triggered.connect(self.close_app)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_icon_activated)
        self.tray_icon.show()

    def tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()
            self.activateWindow()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized() and self.settings.value("minimize_to_tray", False, type=bool):
                self.hide()
                event.ignore()
                return
        super().changeEvent(event)

    def init_settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignTop)

        title = QLabel("⚙ Application Settings")
        title.setStyleSheet("color: #b829ff; font-weight: bold; font-size: 22px; margin-bottom: 20px;")
        layout.addWidget(title)

        self.chk_tray = QCheckBox("Minimize to System Tray")
        self.chk_tray.setStyleSheet("QCheckBox { font-size: 15px; color: #eeddff; } QCheckBox::indicator { width: 20px; height: 20px; }")
        self.chk_tray.setChecked(self.settings.value("minimize_to_tray", False, type=bool))
        self.chk_tray.toggled.connect(lambda checked: self.settings.setValue("minimize_to_tray", checked))
        layout.addWidget(self.chk_tray)

        layout.addSpacing(15)

        self.chk_startup = QCheckBox("Start App with Windows")
        self.chk_startup.setStyleSheet("QCheckBox { font-size: 15px; color: #eeddff; } QCheckBox::indicator { width: 20px; height: 20px; }")
        self.chk_startup.setChecked(self.check_registry_startup())
        self.chk_startup.toggled.connect(self.toggle_startup_registry)
        layout.addWidget(self.chk_startup)

        self.stack.addWidget(page)

    def check_registry_startup(self):
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ)
            winreg.QueryValueEx(key, "JDRGalleryApp")
            winreg.CloseKey(key)
            return True
        except FileNotFoundError:
            return False

    def toggle_startup_registry(self, checked):
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        app_name = "JDRGalleryApp"
        app_path = f'"{os.path.abspath(sys.argv[0])}"' 
        
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
            if checked:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, app_path)
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass 
            winreg.CloseKey(key)
        except Exception as e:
            QMessageBox.warning(self, "Registry Error", f"Could not modify startup settings:\n{e}")

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)
        self.nav_browser.setChecked(index == 0)
        self.nav_manager.setChecked(index == 1)
        self.nav_settings.setChecked(index == 2)

    def init_browser_page(self):
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(0,0,0,0)
        btn = QPushButton("📂 Select Folder to Browse")
        btn.setFixedSize(220, 45)
        btn.setStyleSheet("QPushButton { background: rgba(90, 30, 160, 150); border: 1px solid rgba(160, 80, 255, 50); color: #eeddff; border-radius: 8px; font-weight: bold; font-size: 14px; } QPushButton:hover { background: rgba(120, 40, 200, 200); border: 1px solid #b829ff; }")
        btn.clicked.connect(self.browse_folder)
        self.b_scroll = QScrollArea()
        self.b_scroll.setWidgetResizable(True)
        self.b_container = QWidget()
        self.b_grid = QGridLayout(self.b_container)
        self.b_scroll.setWidget(self.b_container)
        l.addWidget(btn)
        l.addSpacing(10)
        l.addWidget(self.b_scroll)
        self.stack.addWidget(page)

    def init_manager_page(self):
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(0,0,0,0)
        head_lay = QHBoxLayout()
        self.drive_combo = QComboBox()
        self.drive_combo.setFixedSize(150, 45)
        self.drive_combo.setStyleSheet("QComboBox { background: rgba(90, 30, 160, 150); border: 1px solid rgba(160, 80, 255, 50); color: #eeddff; border-radius: 8px; font-weight: bold; padding-left: 10px; } QComboBox:hover { border: 1px solid #b829ff; } QComboBox::drop-down { border: none; } QComboBox QAbstractItemView { background: rgba(30, 10, 50, 240); color: #eeddff; selection-background-color: rgba(184, 41, 255, 80); border: 1px solid #b829ff;}")
        self.drive_combo.addItem("All Drives")
        for d in string.ascii_uppercase:
            if os.path.exists(f"{d}:\\"): self.drive_combo.addItem(f"{d}:\\")
        
        self.btn_start = QPushButton("🚀 Start Scan")
        self.btn_start.setFixedSize(150, 45)
        self.btn_start.setStyleSheet("QPushButton { background: rgba(90, 30, 160, 150); border: 1px solid rgba(160, 80, 255, 50); color: #eeddff; border-radius: 8px; font-weight: bold; font-size: 14px; } QPushButton:hover { background: rgba(120, 40, 200, 200); border: 1px solid #b829ff; } QPushButton:disabled { color: #555; background: rgba(50, 20, 80, 100); border: 1px solid #555; }")
        self.btn_start.clicked.connect(self.start_scan)
        
        self.btn_stop = QPushButton("🛑 Stop")
        self.btn_stop.setFixedSize(100, 45)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setStyleSheet("QPushButton { background: rgba(200, 40, 60, 150); border: 1px solid rgba(255, 80, 80, 50); color: #eeddff; border-radius: 8px; font-weight: bold; font-size: 14px; } QPushButton:hover { background: rgba(220, 60, 80, 200); border: 1px solid #ff5555; } QPushButton:disabled { color: #555; background: rgba(80, 20, 30, 100); border: 1px solid #555; }")
        self.btn_stop.clicked.connect(self.stop_scan)
        
        self.stat = QLabel("Ready for scan...")
        self.stat.setStyleSheet("color: #a888cc;")
        
        head_lay.addWidget(self.drive_combo)
        head_lay.addWidget(self.btn_start)
        head_lay.addWidget(self.btn_stop)
        head_lay.addSpacing(15)
        head_lay.addWidget(self.stat)
        head_lay.addStretch()
        
        self.m_scroll = QScrollArea()
        self.m_scroll.setWidgetResizable(True)
        self.m_content = QWidget()
        self.m_layout = QVBoxLayout(self.m_content)
        self.m_layout.setAlignment(Qt.AlignTop)
        self.m_scroll.setWidget(self.m_content)
        
        l.addLayout(head_lay)
        l.addSpacing(10)
        l.addWidget(self.m_scroll)
        self.stack.addWidget(page)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton: self.drag_pos = event.globalPosition().toPoint()
    def mouseMoveEvent(self, event):
        if self.drag_pos:
            delta = event.globalPosition().toPoint() - self.drag_pos
            self.move(self.pos() + delta)
            self.drag_pos = event.globalPosition().toPoint()
    def mouseReleaseEvent(self, event): self.drag_pos = None

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
            self.container.setStyleSheet(self.container.styleSheet().replace("border-radius: 0px;", "border-radius: 18px;"))
        else:
            self.showMaximized()
            self.container.setStyleSheet(self.container.styleSheet().replace("border-radius: 18px;", "border-radius: 0px;"))

    def browse_folder(self):
        p = QFileDialog.getExistingDirectory(self, "Open Folder")
        if p:
            while self.b_grid.count():
                child = self.b_grid.takeAt(0)
                if child.widget(): child.widget().deleteLater()
            exts = {'.jpg', '.jpeg', '.png', '.bmp', '.webp'}
            files = [os.path.join(p, f) for f in os.listdir(p) if any(f.lower().endswith(e) for e in exts)]
            for i, f in enumerate(files):
                self.b_grid.addWidget(Thumbnail(f, 150), i // 4, i % 4)
                if i % 30 == 0: QApplication.processEvents()

    def start_scan(self):
        while self.m_layout.count():
            child = self.m_layout.takeAt(0)
            if child.widget(): child.widget().deleteLater()
        target = self.drive_combo.currentText()
        self.stat.setText(f"🔍 Scanning {target}...")
        self.btn_start.setEnabled(False)
        self.drive_combo.setEnabled(False)
        self.btn_stop.setEnabled(True)
        
        self.scanner = GlobalScanner(target_drive=target)
        self.scanner.folder_found.connect(self.add_section)
        self.scanner.scan_finished.connect(self.scan_completed)
        self.scanner.start()

    def stop_scan(self):
        if self.scanner and self.scanner.isRunning():
            self.stat.setText("🛑 Stopping scan gracefully...")
            self.btn_stop.setEnabled(False)
            self.scanner.stop()

    @Slot()
    def scan_completed(self):
        self.stat.setText("✅ Scan finished or stopped.")
        self.btn_start.setEnabled(True)
        self.drive_combo.setEnabled(True)
        self.btn_stop.setEnabled(False)

    @Slot(str, list)
    def add_section(self, folder, images):
        lbl = QLabel(f"📍 {folder}")
        lbl.setStyleSheet("color: #b829ff; font-weight: bold; font-size: 14px; margin-top: 15px;")
        self.m_layout.addWidget(lbl)
        g_w = QWidget()
        g = QGridLayout(g_w)
        for i, img in enumerate(images):
            g.addWidget(Thumbnail(img, 120), i // 5, i % 5)
            if i % 30 == 0: QApplication.processEvents()
        self.m_layout.addWidget(g_w)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    app.setQuitOnLastWindowClosed(False)
    
    splash = CustomSplash()
    splash.show()
    
    QTimer.singleShot(1000, lambda: splash.set_message("LOADING ASSETS & PLUGINS..."))
    
    window = GalleryApp()

    def start_app():
        splash.close()
        window.show()

    QTimer.singleShot(3000, start_app)
    sys.exit(app.exec())