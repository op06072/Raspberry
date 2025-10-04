import os
import re
import webbrowser
import logging

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import (
    QPainter, QPainterPath, QPixmap, QPalette,
)
from PyQt6.QtWidgets import (
    QWidget, QDialog, QLabel, QVBoxLayout, QHBoxLayout,
    QTextEdit, QSizePolicy, QProgressBar
)

import requests
import urllib3
from bs4 import BeautifulSoup
import html2text

# Shared helpers & widgets
from shared.helper.config import VERSION, base_path, base_dir, EDITION  # type: ignore

from shared.ui.widgets import WhiteButton, MacWindowButton


# =============================== About dialogs ===============================
class CustomDialogTemplate(QDialog):
    def __init__(self, support_num:int):
        super().__init__()
        self.support_num = support_num
        self.initUI()

    def initUI(self):
        self.setUpMainWindow()
        thx = "Thank you for your support!"
        if EDITION == "pro":
            thx = self.tr(thx)
        self.setWindowTitle(thx)
        self.center()
        self.resize(440, 390)
        self.setFocus()
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint)

    def setUpMainWindow(self):
        widge_all = QWidget()
        l1 = QLabel(self)
        png = QPixmap(str(base_path / f"wechat{self.support_num}.png"))
        l1.setPixmap(png)
        l1.setMaximumSize(160, 240)
        l1.setScaledContents(True)
        l2 = QLabel(self)
        png = QPixmap(str(base_path / f"alipay{self.support_num}.png"))
        l2.setPixmap(png)
        l2.setMaximumSize(160, 240)
        l2.setScaledContents(True)
        bk = QHBoxLayout()
        bk.setContentsMargins(0, 0, 0, 0)
        bk.addWidget(l1)
        bk.addWidget(l2)
        widge_all.setLayout(bk)

        thx_long = "Thank you for your kind support! 😊"
        thx_short = "Thank you!"
        future_text = "I will write more interesting apps! 🥳"
        coffee = "Neither one above? Buy me a coffee~"
        if EDITION == "pro":
            thx_long = self.tr(thx_long)
            thx_short = self.tr(thx_short)
            future_text = self.tr(future_text)
            coffee = self.tr(coffee)
        m1 = QLabel(thx_long, self)
        m2 = QLabel(future_text, self)

        widg_c = QWidget()
        widg_c.setFixedHeight(50)
        bt1 = WhiteButton(thx_short)
        bt1.setMinimumWidth(100)
        bt1.clicked.connect(self.cancel)
        bt2 = WhiteButton(coffee)
        bt2.setMinimumWidth(260)
        bt2.clicked.connect(self.coffee)
        blay8 = QHBoxLayout()
        blay8.setContentsMargins(0, 0, 0, 0)
        blay8.addStretch()
        blay8.addWidget(bt1)
        blay8.addWidget(bt2)
        blay8.addStretch()
        widg_c.setLayout(blay8)

        self.mylayout = QVBoxLayout()
        self.mylayout.addWidget(widge_all)
        self.mylayout.addWidget(m1)
        self.mylayout.addWidget(m2)
        self.mylayout.addStretch()
        self.mylayout.addWidget(widg_c)
        self.mylayout.addStretch()
        self.setLayout(self.mylayout)

    def center(self):
        qr = self.frameGeometry()
        if sscr := self.screen():
            cp = sscr.availableGeometry().center()
            qr.moveCenter(cp)
        self.move(qr.topLeft())

    def coffee(self):
        webbrowser.open("https://www.buymeacoffee.com/ryanthehito")

    def cancel(self):
        self.close()

class CustomDialog(CustomDialogTemplate):  # (About1)
    def __init__(self):
        super().__init__(support_num=5)


class CustomDialog2(CustomDialogTemplate):  # (About2)
    def __init__(self):
        super().__init__(support_num=10)


class CustomDialog3(CustomDialogTemplate):  # (About3)
    def __init__(self):
        super().__init__(support_num=20)


class CustomDialog4(CustomDialogTemplate):  # (About4)
    def __init__(self):
        super().__init__(support_num=50)


class IndexingDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setModal(True)
        self.setFixedSize(340, 120)
        layout = QVBoxLayout()
        label = QLabel(self.tr("Raspberry is indexing applications, please wait and do not close this app. Raspberry will be ready after this window disappers."))
        label.setWordWrap(True)
        layout.addWidget(label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        layout.addWidget(self.progress)
        self.setLayout(layout)


# =============================== WindowUpdate ================================
class WindowUpdate(QWidget):  # （Check for Updates）
    def __init__(self):
        super().__init__()
        self.radius = 16

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Window |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        self.init_ui()

    def init_ui(self):
        self.setUpMainWindow()
        self.setFixedSize(280, 170)
        self.center()
        self.setFocus()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)

        painter.setClipPath(path)
        bg_color = self.palette().color(QPalette.ColorRole.Window)
        painter.fillPath(path, bg_color)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def setUpMainWindow(self):
        self.close_button = MacWindowButton("#FF605C", "x", self)
        self.close_button.move(10, 10)
        self.close_button.clicked.connect(self.close)

        last_ver = 'Latest version:'
        cur_ver = 'Current version: v%n'
        check_release = 'Check release:'
        if EDITION == "pro":
            last_ver = self.tr(last_ver)
            cur_ver = self.tr(cur_ver)
            check_release = self.tr(check_release)

        widg5 = QWidget()
        lbl1 = QLabel(last_ver, self)
        self.lbl2 = QLabel('', self)
        blay5 = QHBoxLayout()
        blay5.setContentsMargins(0, 0, 0, 0)
        blay5.addWidget(lbl1)
        blay5.addWidget(self.lbl2)
        blay5.addStretch()
        widg5.setLayout(blay5)

        widg3 = QWidget()
        self.lbl = QLabel(cur_ver.replace('%n', VERSION), self)
        blay3 = QHBoxLayout()
        blay3.setContentsMargins(0, 0, 0, 0)
        blay3.addWidget(self.lbl)
        blay3.addStretch()
        widg3.setLayout(blay3)

        widg4 = QWidget()
        widg4.setFixedHeight(50)
        lbl0 = QLabel(check_release, self)
        bt1 = WhiteButton('Github')
        bt1.clicked.connect(self.upd)
        blay4 = QHBoxLayout()
        blay4.setContentsMargins(0, 0, 0, 0)
        blay4.addWidget(lbl0)
        blay4.addWidget(bt1)
        blay4.addStretch()
        widg4.setLayout(blay4)

        main_h_box = QVBoxLayout()
        main_h_box.setContentsMargins(20, 40, 20, 20)
        main_h_box.addWidget(widg5)
        main_h_box.addSpacing(10)
        main_h_box.addWidget(widg3)
        main_h_box.addWidget(widg4)
        self.setLayout(main_h_box)

    def upd(self):
        webbrowser.open('https://github.com/Ryan-the-hito/Raspberry/releases')

    def center(self):
        qr = self.frameGeometry()
        if sscr := self.screen():
            cp = sscr.availableGeometry().center()
            qr.moveCenter(cp)
        self.move(qr.topLeft())

    def activate(self):
        self.show()
        self.checkupdate()

    def checkupdate(self):
        targetURL = 'https://github.com/Ryan-the-hito/Raspberry/releases'
        update = ' (up-to-date)'
        ready = ' is ready!'
        nonet = 'No Intrenet'
        if EDITION == "pro":
            update = self.tr(update)
            ready = self.tr(ready)
            nonet = self.tr(nonet)
        try:
            urllib3.disable_warnings()
            logging.captureWarnings(True)
            s = requests.session()
            # s.keep_alive = False
            response = s.get(targetURL, verify=False)
            response.encoding = 'utf-8'
            html_content = response.text
            soup = BeautifulSoup(html_content, "html.parser")
            for img in soup.find_all("img"):
                img.decompose()
            text_maker = html2text.HTML2Text()
            text_maker.ignore_links = True
            text_maker.ignore_images = True
            plain_text = text_maker.handle(str(soup))
            plain_text_utf8 = plain_text.encode(response.encoding).decode("utf-8")
            for _ in range(10):
                plain_text_utf8 = plain_text_utf8.replace('\n\n\n\n', '\n\n')
                plain_text_utf8 = plain_text_utf8.replace('\n\n\n', '\n\n')
                plain_text_utf8 = plain_text_utf8.replace('   ', ' ')
                plain_text_utf8 = plain_text_utf8.replace('  ', ' ')
            pattern2 = re.compile(r'(v\\d+\\.\\d+\\.\\d+)\\sLatest')
            result = ''.join(pattern2.findall(plain_text_utf8))
            if EDITION:
                nowversion = 'v' + VERSION
            else:
                nowversion = re.sub("Current [Vv]ersion", '', self.lbl.text())
            if result == nowversion:
                alertupdate = result + update
                self.lbl2.setText(alertupdate)
                self.lbl2.adjustSize()
            else:
                alertupdate = result + ready
                self.lbl2.setText(alertupdate)
                self.lbl2.adjustSize()
        except Exception:
            alertupdate = nonet
            self.lbl2.setText(alertupdate)
            self.lbl2.adjustSize()


# ============================ Permission window ==============================
class PermissionInfoWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.radius = 16

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Window |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        self.init_ui()

    def init_ui(self):
        self.setUpMainWindow()
        self.setFixedSize(400, 600)
        self.center()
        self.setFocus()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)

        painter.setClipPath(path)
        bg_color = self.palette().color(QPalette.ColorRole.Window)
        painter.fillPath(path, bg_color)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def setUpMainWindow(self):
        self.close_button = MacWindowButton("#FF605C", "x", self)
        self.close_button.move(10, 10)
        self.close_button.clicked.connect(self.close)

        layout = QVBoxLayout()

        permission = "<h2>Permissions Required</h2>"
        info_text = (
            "<b>This application requires the following macOS permissions:</b><br><br>"
            "<b>Accessibility</b> and <b>Automation / AppleEvents:</b><br>"
            "Used to<br>"
            "• communicate with <i>Finder</i> when sending apps to the Trash;<br>"
            "• toggle Dock auto-hide via <i>System Events</i>.<br>"
            "macOS will display a system dialog the first time these actions are triggered.  "
            "Please click “OK” to allow the app to control Finder and System Events.<br><br>"
            "This is necessary for the app to work as intended.<br><br>"
            "<hr>"
            "<b>How to grant Accessibility and Input Monitoring permissions:</b><br>"
            "1. Open <b>System Settings</b> (or <b>System Preferences</b> on older macOS).<br>"
            "2. Go to <b>Privacy & Security</b>.<br>"
            "3. Select <b>Accessibility</b> from the sidebar.<br>"
            "4. Click the <b>+</b> button and add this application.<br>"
            "5. Repeat for <b>Terminal</b> if necessary.<br>"
            "6. Restart the app if necessary.<br><br>"
            "For AppleEvents, macOS will prompt you automatically when needed.<br><br>"
            "<hr>"
            "<b>How to use this application:</b><br>"
            "1. On first launch, the app will request permission to control Finder and System Events. Please grant permission and restart the application.<br>"
            "2. When the app runs for the first time, it will index all available applications on your Mac. This process may take some time if you have many apps installed.<br>"
            "3. After indexing, if you notice that some app icons are not displayed correctly, please restart the app once more. Icons will then appear as expected.<br><br>"
            "From then on, Raspberry works similarly to Launchpad, with some improvements:<br>"
            "• Click any app icon to launch that application instantly.<br>"
            "• Right-click an app icon to create a group. You can enter a group by clicking its icon, and exit by double-clicking the blank area below the group. Likewise, double-clicking any blank space in the main interface will close it.<br>"
            "• To add more apps to a group, simply right-click other app icons in the main interface and select the desired group—no need to drag and drop repeatedly.<br>"
            "• Within a group, right-click an app to remove it or move it to another group.<br>"
            "• To rename a group, open it and double-click the group name at the top.<br>"
            "• To uninstall an app, right-click its icon and choose to move it to the Trash. For best results, use this feature together with dedicated uninstaller apps.<br>"
            "• When you install new apps, Raspberry will automatically index them and display them at the end of the main interface within about 30 seconds.<br>"
            "• To customize the order of apps and groups, use keyboard shortcuts: Press the spacebar to focus the first app or group (when not searching), spacebar to move focus right, Shift+space to move left, up/down arrows to move focus vertically.<br>"
            "• Press Return to open the focused app or group. In a group, press Tab to exit to the main interface.<br>"
            "• If you have multiple pages, use the left and right arrow keys to turn pages.<br>"
            "• To adjust the order of the focused app or group, use Shift+left/right arrow keys. Changes are saved automatically.<br>"
            "• If you previously had many Launchpad groups and want to transfer them efficiently, Raspberry offers a paid feature to back up and import your group information before upgrading to macOS 26. About 80–90% of apps can be grouped with a click. If you have many apps, this feature can save you significant time!<br><br>"
            "<b>Enjoy using Raspberry! 😊🎉</b>"
        )
        if EDITION == "pro":
            permission = self.tr(permission)
            info_text = self.tr(info_text)

        title = QLabel(permission)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        info_label = QTextEdit()
        info_label.setReadOnly(True)
        info_label.setHtml(info_text)
        info_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(info_label)

        self.setLayout(layout)

    def first_show_window(self):
        home_dir = base_dir
        tarname1 = "RaspberryAppPath"
        fulldir1 = os.path.join(home_dir, tarname1)
        if not os.path.exists(fulldir1):
            os.mkdir(fulldir1)
        tarname2 = "Permission.txt"
        self.fulldir4 = os.path.join(fulldir1, tarname2)
        if not os.path.exists(self.fulldir4):
            self.show()
            self.raise_()
            with open(self.fulldir4, 'a', encoding='utf-8') as f0:
                f0.write('shown')

    def show_window(self):
        self.show()
        self.raise_()

    def center(self):
        qr = self.frameGeometry()
        if sscr := self.screen():
            cp = sscr.availableGeometry().center()
            qr.moveCenter(cp)
        self.move(qr.topLeft())


__all__ = [
    "CustomDialog",
    "CustomDialog2",
    "CustomDialog3",
    "CustomDialog4",
    "IndexingDialog",
    "WindowUpdate",
    "PermissionInfoWidget",
]
