import time
import subprocess
from typing import Optional, TYPE_CHECKING

from PyQt6.QtCore import Qt, QRectF, QEventLoop, QPropertyAnimation, QEasingCurve, QPointF
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QLinearGradient,
    QPainterPath, QImage, QIcon, QPixmap,
)
from PyQt6.QtWidgets import (
    QWidget, QPushButton, QLabel, QVBoxLayout, QHBoxLayout,
    QSizePolicy, QMenu, QGraphicsDropShadowEffect, QGridLayout,
    QToolButton, QLineEdit,
)

# PIL conversions used by GlassEffectWidget
from PIL import Image, ImageFilter  # keep parity with originals

# from shared.ui.windows import Window
from shared.helper.config import EDITION
from shared.helper.ui_helpers import (
    multiline_elide_with_firstline, is_dark_theme,
    rounded_rect_points, draw_highlight_with_fade,
)

if TYPE_CHECKING:
    from shared.ui.launchpad import LaunchpadWindow
    from shared.helper.types import App, Group


# ===== Simple buttons used across windows =====
class WhiteButton(QPushButton):
    def __init__(self, text):
        super().__init__(text)
        self.setFixedHeight(30)
        self.setStyleSheet("""
        QPushButton {
            background-color: white;
            color: #444;
            border: none;
            border-radius: 15px;
            font-size: 13px;
            padding: 5px 20px;
        }
        QPushButton:hover {
            background-color: #f5f5f5;
        }
        """)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setXOffset(0)
        shadow.setYOffset(0)
        shadow.setColor(QColor(0, 0, 0, 40))
        self.setGraphicsEffect(shadow)


class MacWindowButton(QPushButton):
    def __init__(self, color, symbol, parent=None):
        super().__init__(parent)
        self.setFixedSize(16, 16)
        self.base_color = QColor(color)
        self.symbol = symbol
        self.hovered = False
        self.setStyleSheet("border: none; background: transparent;")

    def enterEvent(self, event):
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # Draw circle
        painter.setBrush(self.base_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(0, 0, self.width(), self.height())
        # Draw symbol if hovered
        if self.hovered:
            pen = QPen(QColor("black"))
            pen.setWidth(2)
            painter.setPen(pen)
            margin = 5
            if self.symbol == "x":
                painter.drawLine(margin, margin, self.width() - margin, self.height() - margin)
                painter.drawLine(self.width() - margin, margin, margin, self.height() - margin)
            elif self.symbol == "-":
                painter.drawLine(margin, self.height() // 2, self.width() - margin, self.height() // 2)
            elif self.symbol == "+":
                painter.drawLine(self.width() // 2, margin, self.width() // 2, self.height() - margin)
                painter.drawLine(margin, self.height() // 2, self.width() - margin, self.height() // 2)


# ===== Message boxes (frameless, acrylic-style) =====
class CustomMessageBox(QWidget):
    def __init__(self, text, parent=None, icon=None, buttons=("OK",), default=0):
        super().__init__(parent)
        self.radius = 16
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(400, 200)
        self.result = None

        self.drag_pos = None

        self.close_button = MacWindowButton("#FF605C", "x", self)
        self.close_button.move(10, 10)
        self.close_button.clicked.connect(self.close)

        layout = QVBoxLayout()
        layout.setContentsMargins(32, 40, 32, 32)
        layout.setSpacing(16)

        if icon:
            icon_label = QLabel()
            icon_label.setPixmap(icon.pixmap(48, 48))
            icon_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(icon_label)

        label = QLabel(text)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        label.setStyleSheet(
            """
            font-size: 16px;
            background-color: rgba(255,255,255,0);
            border-radius: 8px;
            padding: 8px;
            """
        )
        layout.addWidget(label, stretch=1)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self.btns = []
        for i, btn_text in enumerate(buttons):
            btn = WhiteButton(btn_text)
            btn.setFixedWidth(150)
            btn.clicked.connect(lambda checked, idx=i: self._on_btn(idx))
            btn_layout.addWidget(btn)
            self.btns.append(btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.setLayout(layout)
        if self.btns:
            self.btns[default].setFocus()

    def _on_btn(self, idx):
        self.result = idx
        self.accept()

    def accept(self):
        self.close()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)
        painter.setClipPath(path)
        if is_dark_theme(self):
            col = 30
        else:
            col = 255
        painter.fillPath(path, QColor(col, col, col, 245))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def exec(self):
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.show()
        loop = QEventLoop()
        self.destroyed.connect(loop.quit)
        loop.exec()
        return self.result


class RestartMessageBox(QWidget):
    def __init__(self, text, parent=None, icon=None, buttons=("OK",), default=0):
        super().__init__(parent)
        self.radius = 16
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(400, 200)
        self.result = None

        self.drag_pos = None

        self.close_button = MacWindowButton("#FF605C", "x", self)
        self.close_button.move(10, 10)
        self.close_button.clicked.connect(self.close)

        layout = QVBoxLayout()
        layout.setContentsMargins(32, 40, 32, 32)
        layout.setSpacing(16)

        if icon:
            icon_label = QLabel()
            icon_label.setPixmap(icon.pixmap(48, 48))
            icon_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(icon_label)

        label = QLabel(text)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        label.setStyleSheet(
            """
            font-size: 16px;
            background-color: rgba(255,255,255,0);
            border-radius: 8px;
            padding: 8px;
            """
        )
        layout.addWidget(label, stretch=1)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self.btns = []
        for i, btn_text in enumerate(buttons):
            btn = WhiteButton(btn_text)
            btn.setFixedWidth(150)
            btn.clicked.connect(lambda checked, idx=i: self._on_btn(idx))
            btn_layout.addWidget(btn)
            self.btns.append(btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.setLayout(layout)
        if self.btns:
            self.btns[default].setFocus()

    def _on_btn(self, idx):
        if idx == 0:
            # Keep original behavior: attempt an AppleScript-based restart
            time.sleep(3)
            applescript = """
                if application "Raspberry" is running then
                    try
                        tell application "Raspberry"
                            quit
                            delay 1
                            activate
                        end tell
                    on error number -128
                        quit application "Raspberry"
                        delay 1
                        activate application "Raspberry"
                    end try
                end if
                """
            subprocess.Popen(['osascript', '-e', applescript])
        self.result = idx
        self.accept()

    def accept(self):
        self.close()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)
        painter.setClipPath(path)
        if is_dark_theme(self):
            col = 30
        else:
            col = 255
        painter.fillPath(path, QColor(col, col, col, 245))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def exec(self):
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.show()
        loop = QEventLoop()
        self.destroyed.connect(loop.quit)
        loop.exec()
        return self.result


# ===== Glass effect widgets =====
class GlassEffectWidget(QWidget):
    def __init__(self, radius=36, bg_color=(255, 255, 255, 20), highlight_color=(255, 255, 255, 80), parent=None):
        super().__init__(parent)
        self.radius = radius
        self.bg_color = QColor(*bg_color)
        self.highlight_color = QColor(*highlight_color)
        self.blur_bg = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height()).adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)
        center_y = rect.center().y()

        painter.setBrush(QBrush(self.bg_color))
        painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
        painter.drawPath(path)

        if self.blur_bg is None or self.blur_bg.size() != self.size():
            tmp_img = QImage(self.size(), QImage.Format.Format_ARGB32)
            tmp_img.fill(Qt.GlobalColor.transparent)
            tmp_painter = QPainter(tmp_img)
            tmp_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            tmp_painter.setBrush(QBrush(QColor(255, 255, 255, 20)))
            tmp_painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
            tmp_painter.drawPath(path)
            tmp_painter.end()
            pil_img = Image.fromqimage(tmp_img)
            pil_img = pil_img.filter(ImageFilter.GaussianBlur(radius=2))
            self.blur_bg = QImage(
                pil_img.tobytes("raw", "RGBA"),
                pil_img.width,
                pil_img.height,
                QImage.Format.Format_ARGB32
            )
        painter.drawImage(0, 0, self.blur_bg)

        path = QPainterPath()
        path.moveTo(rect.left() + self.radius, rect.bottom())
        path.lineTo(rect.right() - self.radius, rect.bottom())
        path.arcTo(
            rect.right() - 2 * self.radius,
            rect.bottom() - 2 * self.radius,
            2 * self.radius,
            2 * self.radius,
            270,
            90,
        )
        path.lineTo(rect.right(), center_y)
        path.lineTo(rect.left(), center_y)
        path.arcTo(
            rect.left(),
            rect.bottom() - 2 * self.radius,
            2 * self.radius,
            2 * self.radius,
            180,
            90,
        )
        path.closeSubpath()
        gradient = QLinearGradient(rect.left(), rect.bottom(), rect.left(), center_y)
        gradient.setColorAt(0, self.highlight_color)
        gradient.setColorAt(1, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(gradient), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


class GlassButton(QPushButton):
    def __init__(self, text="Glass Button", parent=None, on_double_click=None):
        super().__init__(text, parent)
        self.on_double_click = on_double_click
        self.setStyleSheet("""
            background-color: transparent;
            border: none;
            color: white;
            font-size: 16px;
            padding: 8px 24px;
        """)

    def mouseDoubleClickEvent(self, event):
        if self.on_double_click:
            self.on_double_click()
        else:
            print("GlassButton was double-clicked!")
        super().mouseDoubleClickEvent(event)


class GlassButtonWidget(QWidget):
    def __init__(self, text, radius=36, bg_color=(255, 255, 255, 20), highlight_color=(255, 255, 255, 80), on_double_click=None):
        super().__init__()
        self.effect = GlassEffectWidget(radius, bg_color, highlight_color)
        self.button = GlassButton(text, on_double_click=on_double_click)
        self.button.setParent(self)
        self.effect.setParent(self)
        self.effect.lower()
        self.button.raise_()
        self.resize(200, 48)

    def resizeEvent(self, event):
        self.effect.resize(self.size())
        self.button.resize(self.size())


# ===== App & Group buttons (moved here from each edition) =====
class AppButton(QPushButton):
    def __init__(self, app_info: "App", parent=None, parent_group=None, main_window:Optional["LaunchpadWindow"]=None):
        super().__init__(parent)
        self.app_info: "App" = app_info
        self.parent_group = parent_group
        self.main_window = main_window
        self.setStyleSheet("background: transparent; border: none;")
        self.setFixedSize(140, 140)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        self.icon_label.setFixedSize(100, 100)
        pix = app_info.icon.pixmap(100, 100)
        self.icon_label.setPixmap(pix)
        layout.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.text_label = QLabel()
        name = app_info.name
        font = self.text_label.font()
        max_width = 130
        max_lines = 2
        display_text = multiline_elide_with_firstline(name, font, max_width, max_lines)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setText(display_text)
        self.text_label.setWordWrap(False)
        self.text_label.setMaximumWidth(max_width)
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.text_label.setStyleSheet("font-size: 13px;")
        layout.addWidget(self.text_label, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.setLayout(layout)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            subprocess.Popen(['open', self.app_info.path])
            if self.main_window:
                self.main_window.close_main_window()
        else:
            super().mousePressEvent(event)

    def show_context_menu(self, pos):
        menu = QMenu(self)
        light_menu_style = """
            QMenu {
                background-color: #FFFFFF;
                color: #222222;
                border: 1px solid #CCCCCC;
                border-radius: 12px;
                padding: 4px;
            }
            QMenu::item {
                padding: 8px 32px 8px 24px;
                min-height: 15px;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #0085FF;
                color: #FFFFFF;
            }
        """

        dark_menu_style = """
            QMenu {
                background-color: #232323;
                color: #EEEEEE;
                border: 1px solid #444444;
                border-radius: 12px;
                padding: 4px;
            }
            QMenu::item {
                padding: 8px 32px 8px 24px;
                min-height: 15px;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #0085FF;
                color: #FFFFFF;
            }
        """
        menu.setStyleSheet(dark_menu_style if is_dark_theme(self) else light_menu_style)

        if self.main_window:
            if self.parent_group:
                move_text = "Move to another group"
                move_action_text = "Put it back to the main interface"
                if EDITION == "pro":
                    move_text = self.tr(move_text)
                    move_action_text = self.tr(move_action_text)
                move_menu = QMenu(move_text, self)
                move_menu.setStyleSheet(dark_menu_style if is_dark_theme(self) else light_menu_style)
                for group in self.main_window.groups:
                    if self.parent_group and group is self.parent_group:
                        continue
                    if mw := self.main_window:
                        move_menu.addAction(group.name, lambda g=group: mw.move_app_to_group(self, g))
                menu.addMenu(move_menu)
                menu.addAction(move_action_text, self.move_out_of_group)
            if not self.parent_group:
                group_text = "Combine into a group"
                group_action_text = "🆕 New group"
                if EDITION == "pro":
                    group_text = self.tr(group_text)
                    group_action_text = self.tr(group_action_text)
                group_menu = QMenu(group_text, self)
                if mw := self.main_window:
                    for group in mw.groups:
                        group_menu.addAction(group.name, lambda g=group: mw.combine_app_to_group(self, g))
                    group_menu.addAction(group_action_text, lambda: mw.combine_app_to_group(self, None))
                group_menu.setStyleSheet(dark_menu_style if is_dark_theme(self) else light_menu_style)
                menu.addMenu(group_menu)
        trash_text = "Move to the trash can"
        if EDITION == "pro":
            trash_text = self.tr(trash_text)
        menu.addAction(trash_text, self.move_to_trash)
        menu.exec(self.mapToGlobal(pos))

    def move_out_of_group(self):
        if (mw := self.main_window) and self.parent_group:
            mw.move_app_out_of_group(self.app_info, self.parent_group)

    def move_to_trash(self):
        subprocess.Popen(['osascript', '-e', f'tell app "Finder" to move POSIX file "{self.app_info.path}" to trash'])
        if mw := self.main_window:
            mw.remove_app(self.app_info)


class GroupButton(QPushButton):
    def __init__(self, group: "Group", parent=None, main_window:Optional["LaunchpadWindow"]=None):
        super().__init__(parent)
        self.grp = group
        self.main_window = main_window
        self.setFixedSize(140, 140)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("background: transparent; border: none;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        self.icon_label.setFixedSize(100, 100)
        pix = group.icon.pixmap(80, 80)
        self.icon_label.setPixmap(pix)
        layout.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.text_label = QLabel()
        name = group.name
        font = self.text_label.font()
        max_width = 130
        max_lines = 2
        display_text = multiline_elide_with_firstline(name, font, max_width, max_lines)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setText(display_text)
        self.text_label.setWordWrap(False)
        self.text_label.setMaximumWidth(max_width)
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.text_label.setStyleSheet("font-size: 13px;")
        layout.addWidget(self.text_label, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.setLayout(layout)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and (mw := self.main_window):
            mw.show_group_widget(self.grp, group_btn=self)
        else:
            super().mousePressEvent(event)

    def show_context_menu(self, pos):
        menu = QMenu(self)
        light_menu_style = """
            QMenu {
                background-color: #FFFFFF;
                color: #222222;
                border: 1px solid #CCCCCC;
                border-radius: 12px;
                padding: 4px;
            }
            QMenu::item {
                padding: 8px 32px 8px 24px;
                min-height: 15px;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #0085FF;
                color: #FFFFFF;
            }
        """

        dark_menu_style = """
            QMenu {
                background-color: #232323;
                color: #EEEEEE;
                border: 1px solid #444444;
                border-radius: 12px;
                padding: 4px;
            }
            QMenu::item {
                padding: 8px 32px 8px 24px;
                min-height: 15px;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #0085FF;
                color: #FFFFFF;
            }
        """
        menu.setStyleSheet(dark_menu_style if is_dark_theme(self) else light_menu_style)
        rename_text = "Rename"
        disband_text = "Dissolve this group"
        if EDITION == "pro":
            rename_text = self.tr(rename_text)
            disband_text = self.tr(disband_text)
        menu.addAction(rename_text, self.rename_group)
        menu.addAction(disband_text, self.disband_group)
        menu.exec(self.mapToGlobal(pos))

    def rename_group(self):
        if mw := self.main_window:
            mw.rename_group(self.grp)

    def disband_group(self):
        if mw := self.main_window:
            mw.disband_group(self.grp)


class EmptyButton(QPushButton):
    def __init__(self, main_window:Optional["LaunchpadWindow"]=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setFixedSize(135, 128)
        self.setFlat(True)
        self.setEnabled(True)
        self.setStyleSheet("background: transparent; border: none;")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.main_window:
            if hasattr(self.main_window, "traditional_mode") and self.main_window.traditional_mode:
                self.main_window.close_main_window()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.main_window:
            self.main_window.close_main_window()


class SearchLineEdit(QLineEdit):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._base_width = 500
        self._expanded_width = int(self._base_width * 1.5)
        self.setFixedWidth(self._base_width)
        self._anim = QPropertyAnimation(self, b"minimumWidth")
        self._anim.setDuration(250)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setStyleSheet("""
            QLineEdit {
                border-radius: 18px;
                padding-left: 20px;
                font-size: 16px;
                background: rgba(255,255,255,0.35);
                height: 36px;
            }
            QLineEdit:focus {
                border: 1.5px solid #0085FF;
                background: rgba(255,255,255,0.35);
            }
        """)

        self.clear_btn = QToolButton(self)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setStyleSheet("""
                    QToolButton {
                        border: none;
                        background: transparent;
                    }
                """)
        self.clear_btn.setIcon(self._make_x_icon())
        self.clear_btn.setFixedSize(24, 24)
        self.clear_btn.hide()
        self.clear_btn.clicked.connect(self.clear)
        self.textChanged.connect(self._update_clear_btn)

    def _make_x_icon(self):
        pix = QPixmap(24, 24)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(220, 220, 220, 180))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(0, 0, 24, 24)
        pen = QPen(QColor(80, 80, 80), 2)
        painter.setPen(pen)
        painter.drawLine(7, 7, 17, 17)
        painter.drawLine(17, 7, 7, 17)
        painter.end()
        return QIcon(pix)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_clear_btn_pos()

    def _update_clear_btn_pos(self):
        margin = 8
        x = self.width() - self.clear_btn.width() - margin
        y = (self.height() - self.clear_btn.height()) // 2
        self.clear_btn.move(x, y)

    def _update_clear_btn(self):
        if self.hasFocus() and self.text():
            self.clear_btn.show()
        else:
            self.clear_btn.hide()

    def focusEvent(self, event, in_out=True):
        self._anim.stop()
        self._anim.setStartValue(self.width())

        if in_out:
            width = self._expanded_width
        else:
            width = self._base_width
        self._anim.setEndValue(width)
        self._anim.start()
        if in_out:
            super().focusInEvent(event)
        else:
            super().focusOutEvent(event)
        self._update_clear_btn()
        self.update()

    def focusInEvent(self, event):
        self.focusEvent(event)

    def focusOutEvent(self, event):
        self.focusEvent(event, False)

    def setMinimumWidth(self, w):
        self.setFixedWidth(w)
        self._update_clear_btn()
        self.update()

    def minimumWidth(self):
        return self.width()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = self.rect().adjusted(1, 1, 0, 0)
        radius = rect.height() // 2

        points = rounded_rect_points(rect, radius, num_points=240)
        total = len(points)
        draw_highlight_with_fade(
            painter, points, int(0.02*total), int(0.22*total),
            fade_len=15, base_width=1, reverse=False
        )
        draw_highlight_with_fade(
            painter, points, int(0.55*total), int(0.87*total),
            fade_len=15, base_width=1, reverse=True
        )


class MainContentWidget(QWidget):
    def __init__(self, parent, apps, groups, main_window):
        from shared.ui.windows import Window
        super().__init__(parent)
        search_text = "Search..."
        if EDITION == "pro":
            search_text = self.tr(search_text)
        self.setGeometry(parent.geometry())
        self.setAutoFillBackground(True)
        self.search_bar = SearchLineEdit()
        self.search_bar.setPlaceholderText(search_text)
        self.search_bar.setFixedWidth(500)

        search_layout = QHBoxLayout()
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.setSpacing(0)
        search_layout.addStretch()
        search_layout.addWidget(self.search_bar)
        search_layout.addStretch()
        self.search_widget = QWidget()
        self.search_widget.setStyleSheet("""background-color: transparent;""")
        self.search_widget.setLayout(search_layout)
        self.search_widget.setFixedHeight(40)

        self.grid_widget = QWidget()
        self.grid_layout = QGridLayout(self.grid_widget)

        self.page_indicator = QHBoxLayout()
        self.page_indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.page_indicator_widget = QWidget()
        self.page_indicator_widget.setLayout(self.page_indicator)
        self.page_indicator_widget.setMaximumWidth(800)
        self.page_indicator_widget.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )

        w3 = Window()
        blay3 = QVBoxLayout()
        blay3.setContentsMargins(80, 60, 80, 60)
        blay3.addWidget(self.search_widget)
        blay3.addWidget(self.grid_widget)
        blay3.addWidget(
            self.page_indicator_widget, alignment=Qt.AlignmentFlag.AlignHCenter
        )
        w3.setLayout(blay3)

        blayend = QHBoxLayout()
        blayend.setContentsMargins(0, 0, 0, 0)
        blayend.addWidget(w3)
        self.setLayout(blayend)

        self.apps = apps
        self.groups = groups
        self.main_window = main_window
        self.search_bar.textChanged.connect(self.main_window.filter_apps)


__all__ = [
    "WhiteButton",
    "MacWindowButton",
    "CustomMessageBox",
    "RestartMessageBox",
    "GlassEffectWidget",
    "GlassButton",
    "GlassButtonWidget",
    "AppButton",
    "GroupButton",
    "EmptyButton",
    "SearchLineEdit",
    "MainContentWidget",
]