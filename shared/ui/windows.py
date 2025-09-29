from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QFont, QPainterPath, QRegion, QPainter, QColor, QPixmap, QScreen
from PyQt6.QtWidgets import QHBoxLayout, QWidget, QVBoxLayout, QLabel

import webbrowser
from typing import Optional, List, Tuple, Callable

try:
    from qframelesswindow import AcrylicWindow  # type: ignore
except Exception as e:  # pragma: no cover
    raise

# Shared helpers & widgets
try:
    from shared.helper.config import NAME, VERSION
except Exception:  # fallback if not yet centralized
    NAME, VERSION = "Raspberry", "0.0.0"

from shared.helper.config import base_path
from shared.ui.widgets import WhiteButton, MacWindowButton
from shared.ui.dialogs import CustomDialog, CustomDialog2, CustomDialog3, CustomDialog4


class Window(AcrylicWindow):
    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setWindowTitle("Acrylic Window")
        self.titleBar.raise_()

        # Acrylic effect
        self.windowEffect.setAcrylicEffect(self.winId(), "F2F2F299")

        # Hide default title buttons (editions manually add their own buttons)
        self.titleBar.minBtn.hide()
        self.titleBar.maxBtn.hide()
        self.titleBar.closeBtn.hide()

        self.setSystemTitleBarButtonVisible(True)

        # Initial rounded mask (radius 0 to match original; can be changed by caller)
        self.set_rounded_corners(0)

    def set_rounded_corners(self, radius):
        """Apply a rounded mask to the window frame (same approach as original)."""
        path = QPainterPath()
        rect = QRectF(0, 0, self.width(), self.height())
        path.addRoundedRect(rect, radius, radius)
        region = QRegion(path.toFillPolygon().toPolygon())
        self.setMask(region)

    def resizeEvent(self, event):
        # keep mask in sync with size
        self.set_rounded_corners(0)
        super().resizeEvent(event)


class WindowAbout(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._radius = 16
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(420, 220)

        # Close button (macOS-style)
        self.close_btn = MacWindowButton("#FF605C", "x", self)
        self.close_btn.move(12, 12)
        self.close_btn.clicked.connect(self.close)

        # Content
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(16)

        title = QLabel(f"<b>{NAME}</b>")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title.setStyleSheet("font-size: 20px;")
        root.addWidget(title)

        ver = QLabel(f"Version: {VERSION}")
        ver.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        ver.setStyleSheet("font-size: 14px; color: #666;")
        root.addWidget(ver)

        root.addStretch(1)

        ok = WhiteButton("OK")
        ok.clicked.connect(self.close)
        ok.setFixedWidth(120)
        root.addWidget(ok, alignment=Qt.AlignmentFlag.AlignRight)

        self.setLayout(root)

    # Rounded backdrop paint (light background; dark mode styling is handled globally)
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        painter.setClipPath(path)
        painter.fillPath(path, QColor(255, 255, 255, 245))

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

        def widget_set(
            label_str: Optional[str] = None,
            label_img: bool = False,
            label_font: bool = False,
            widget_height: int = 0,
            widget_label: bool = True,
            widget_buttons: List[Tuple[str, int, Callable, Optional[int]]] = [],
        ) -> QWidget:
            widget = QWidget()
            if widget_height > 0:
                widget.setFixedHeight(widget_height)
            widget_items: List[QWidget] = []
            if widget_label:
                if label_str:
                    label = QLabel(label_str, self)
                else:
                    label = QLabel(self)
                if label_img:
                    img = QPixmap(base_path / "Raspberry_menu.png")
                    label.setPixmap(img)
                    label.setMaximumHeight(100)
                    label.setMaximumWidth(100)
                    label.setScaledContents(True)
                elif label_font:
                    font = QFont()
                    font.setFamily("Arial")
                    font.setBold(True)
                    font.setPointSize(20)
                    label.setFont(font)
                widget_items.append(label)
            for button in widget_buttons:
                btn = WhiteButton(button[0])
                if button[3]:
                    btn.setMaximumHeight(button[3])
                    btn.setMinimumHeight(button[3])
                btn.setMinimumWidth(button[1])
                btn.clicked.connect(button[2])
                widget_items.append(btn)
            box_lay = QHBoxLayout()
            box_lay.setContentsMargins(0, 0, 0, 0)
            box_lay.addStretch()
            for item in widget_items:
                box_lay.addWidget(item)
            box_lay.addStretch()
            widget.setLayout(box_lay)

            return widget

        main_h_box = QVBoxLayout()
        main_h_box.setContentsMargins(20, 40, 20, 20)
        main_h_box.addSpacing(10)

        main_h_box.addWidget(widget_set(label_img=True))
        main_h_box.addWidget(widget_set(label_str=NAME, label_font=True))

        widgets = []
        label_strings = [
            f"Version {VERSION}",
            "Thanks for your love🤟.",
            "For more of my works, please visit the homepage🥰.",
            "Special thanks to ut.code(); of the University of Tokyo❤️.",
            "This app is under the protection of  GPL-3.0 license.",
        ]
        for lstr in label_strings:
            main_h_box.addSpacing(5)
            main_h_box.addWidget(widgets.append(widget_set(lstr)))
        main_h_box.addStretch()

        main_h_box.addWidget(widget_set(widget_height=50, widget_buttons=[
            ('The Author', 100, self.intro, None),
            ('Github Page', 100, self.homepage, None),
        ]))

        main_h_box.addWidget(
            widget_set(widget_height=50, widget_buttons=[('Buy me a cup of coffee☕', 215, self.coffee, None)])
        )

        main_h_box.addWidget(widget_set(widget_height=70, widget_buttons=[
            ('🍪\n¥5', 50, self.donate, 50),
            ('🥪\n¥10', 50, self.donate2, 50),
            ('🍜\n¥20', 50, self.donate3, 50),
            ('🍕\n¥50', 50, self.donate4, 50),
        ]))

        main_h_box.addWidget(widget_set('© 2025 Yixiang SHEN. All rights reserved.'))

        self.setLayout(main_h_box)

    def intro(self):
        webbrowser.open('https://github.com/Ryan-the-hito/Ryan-the-hito')

    def homepage(self):
        webbrowser.open('https://github.com/Ryan-the-hito/Raspberry')

    def coffee(self):
        webbrowser.open('https://www.buymeacoffee.com/ryanthehito')

    def donate(self):
        dlg = CustomDialog()
        dlg.exec()

    def donate2(self):
        dlg = CustomDialog2()
        dlg.exec()

    def donate3(self):
        dlg = CustomDialog3()
        dlg.exec()

    def donate4(self):
        dlg = CustomDialog4()
        dlg.exec()

    def center(self):
        qr = self.frameGeometry()
        scr = self.screen()
        if isinstance(scr, QScreen):
            cp = scr.availableGeometry().center()
            qr.moveCenter(cp)
        self.move(qr.topLeft())

    def activate(self):
        self.show()



__all__ = ["Window", "WindowAbout"]