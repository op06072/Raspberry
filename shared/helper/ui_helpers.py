import math
from pathlib import Path
from typing import List, Optional

from PyQt6.QtCore import QLocale, QTranslator, Qt, QPointF, QRectF, QLibraryInfo
from PyQt6.QtGui import (
    QImage, QLinearGradient, QColor,
    QPalette, QPen, QBrush, QPainterPath,
    QFontMetrics, QIcon, QPixmap, QPainter
)

import objc
from AppKit import NSWorkspace, NSBitmapImageRep, NSPNGFileType
from Foundation import NSUserDefaults, NSObject

from PIL import Image, ImageQt

from shared.helper.types import App
from shared.helper.config import base_path


def is_dark_theme(app):
    defaults = NSUserDefaults.standardUserDefaults()
    style = defaults.stringForKey_("AppleInterfaceStyle")
    return style == "Dark"

def multiline_elide_with_firstline(text, font, max_width, max_lines=2):
    metrics = QFontMetrics(font)
    if metrics.horizontalAdvance(text) <= max_width:
        return text
    if ' ' in text:
        first_word = text.split(' ')[0]
    else:
        first_word = text
    if metrics.horizontalAdvance(first_word) > max_width:
        return metrics.elidedText(text, Qt.TextElideMode.ElideRight, max_width)
    lines = []
    idx = 0
    length = len(text)
    while idx < length and len(lines) < max_lines:
        end = idx
        last_space = -1
        while end < length:
            substr = text[idx:end+1]
            if metrics.horizontalAdvance(substr) > max_width:
                break
            if text[end] == ' ':
                last_space = end
            end += 1
        if end == idx:
            end = idx + 1
        elif last_space >= idx:
            end = last_space + 1
        if len(lines) == max_lines - 1 and end < length:
            substr = metrics.elidedText(text[idx:], Qt.TextElideMode.ElideRight, max_width)
            lines.append(substr)
            break
        lines.append(text[idx:end].rstrip())
        idx = end
    return '\n'.join(lines)

def rounded_rect_points(rect, radius, num_points=100):
    points = []
    n = num_points // 4
    for i in [2, 3, 0, 1]:
        x = rect.right() if i % 3 == 0 else rect.left()
        y = rect.top() if i > 1 else rect.bottom()
        for j in range(n):
            angle = 90 * (j / n + i)
            x += radius * (math.cos(math.radians(angle)) + 1)
            y += radius * (math.sin(math.radians(angle)) + 1)
            points.append(QPointF(x, y))
    return points

def draw_highlight_with_fade(painter, points, start_idx, end_idx, fade_len=10, base_width=4, reverse=False):
    def draw_path(start: int, end: int, grad_val: int = 0, pad: int = 1):
        grad = QLinearGradient(points[start], points[end])
        grad.setColorAt(0, QColor(255, 255, 255, grad_val))
        grad.setColorAt(1, QColor(255, 255, 255, 255 - grad_val))
        pen = QPen(QBrush(grad), base_width, cap=Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        path = QPainterPath()
        path.moveTo(points[start])
        pts = points[start+1:end]
        if pad == 0:
            pts = reversed(points[end:start])
        elif pad == 2:
            pts = reversed(points[end+1:start+1])
        for pt in pts:
            path.lineTo(pt)
        painter.drawPath(path)

    if not reverse:
        draw_path(start_idx, end_idx)

        fade_start = end_idx
        fade_end = min(end_idx + fade_len, len(points)-1)
        draw_path(fade_start, fade_end, 255)
    else:
        draw_path(end_idx, start_idx, pad=2)

        fade_start = start_idx
        fade_end = max(start_idx - fade_len, 0)
        draw_path(fade_start, fade_end, 255, pad=0)

def get_finder_icon(app_path: Path):
    print("get finder icon from file", app_path)
    nsimage = NSWorkspace.sharedWorkspace().iconForFile_(str(app_path))
    print("get finder icon from file", app_path)
    if nsimage is None:
        return QIcon()
    image_data = nsimage.TIFFRepresentation()
    if image_data is None:
        return QIcon()
    qimage = QImage.fromData(bytes(image_data))
    pil_img = ImageQt.fromqimage(qimage).convert("RGBA")
    r, g, b, a = pil_img.split()
    pil_img = Image.merge("RGBA", (r, g, b, a))
    qimage2 = ImageQt.toqimage(pil_img)
    return QIcon(QPixmap.fromImage(qimage2))

def create_group_icon(apps: List[App],
                     highlight1_start=0.02, highlight1_len=0.22,
                     highlight2_start=0.55, highlight2_len=0.22) -> QIcon:
    size = 240
    radius = 56
    icon_size = 56
    spacing = 8
    grid = 3

    bg_img = QImage(size, size, QImage.Format.Format_ARGB32)
    bg_img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(bg_img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, size, size)
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    painter.setClipPath(path)
    painter.fillPath(path, QColor(255, 255, 255, 40))
    painter.end()
    from PIL import Image, ImageFilter
    pil_img = Image.fromqimage(bg_img)
    pil_img = pil_img.filter(ImageFilter.GaussianBlur(radius=2))
    bg_img_blur = QImage(
        pil_img.tobytes("raw", "RGBA"),
        pil_img.width, pil_img.height, QImage.Format.Format_ARGB32
    )

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(0, 0, bg_img_blur)

    points = rounded_rect_points(rect.adjusted(3, 3, -3, -3), radius-2, num_points=240)
    total = len(points)

    draw_highlight_with_fade(
        painter, points, start_idx=2, end_idx=int(0.22 * total),
        fade_len=10, base_width=4, reverse=False
    )

    draw_highlight_with_fade(
        painter,
        points,
        start_idx=int(0.55 * total),
        end_idx=int(0.87 * total),
        fade_len=13,
        base_width=4,
        reverse=True,
    )

    n = min(9, len(apps))
    total_icons = min(n, 9)
    start_x = start_y = (size - (icon_size * grid + spacing * (grid - 1))) // 2
    for i in range(total_icons):
        row, col = divmod(i, 3)
        icon = apps[i].icon
        icon_pix = icon.pixmap(icon_size, icon_size)
        x = start_x + col * (icon_size + spacing)
        y = start_y + row * (icon_size + spacing)
        painter.drawPixmap(x, y, icon_pix)

    painter.end()
    return QIcon(pixmap)

def theme_change(app):
    if is_dark_theme(app):
        colors = [30, 40, 50, 220, 0x2D2D2D, 0xFFFFFF]
    else:
        colors = [255, 255, 240, 0, 0xF3F2EE, 0x000000]
    color_roles = ["Window", "WindowText", "Base", "Text", "Button", "ButtonText"]
    palette_color = [0, 3, 1, 3, 2, 3]

    palette = QPalette()
    for role, colour in zip(color_roles, palette_color):
        color = colors[colour]
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color, color, color))
    app.setPalette(palette)
    sheet_conf = f"""{{
        border: 1px grey;
        border-radius:4px;
        padding: 1px 5px 1px 3px;
        background-clip: border;
        background-color: #{hex(colors[-2])[2:]};
        color: #{hex(colors[-1])[2:]};
        font: 14pt; 
    }}"""
    sheet = f"""
    QTextEdit{sheet_conf}
    QListWidget{sheet_conf}
    QLabel{{
        color: #{hex(colors[-1])[2:]}; 
    }}   
    """
    app.setStyleSheet(sheet)

def load_translation(app, lang: Optional[str] = None):
    if lang is None or lang == "system":
        lang = QLocale.system().name()

    qt_trans = QTranslator(app)
    qt_translations_path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if qt_trans.load("qt_" + lang, qt_translations_path):
        app.installTranslator(qt_trans)

    app_trans = QTranslator(app)
    search_paths = [
        base_path / "translations",
        Path.home() / "Library/Application Support/com.ryanthehito.raspberry/Resources/i18n",
    ]
    for p in search_paths:
        qm_file = p / f"{lang}.qm"
        if qm_file.exists() and app_trans.load(str(qm_file)):
            app.installTranslator(app_trans)
            break


class ThemeObserver(NSObject):
    def initWithApp_(self, app):
        self = objc.super(ThemeObserver, self).init()
        self.app = app
        return self

    def themeChanged_(self, notification):
        theme_change(self.app)


__all__ = [
    'is_dark_theme',
    'multiline_elide_with_firstline',
    'rounded_rect_points',
    'draw_highlight_with_fade',
    'get_finder_icon',
    'ThemeObserver',
]
