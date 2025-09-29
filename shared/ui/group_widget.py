from PyQt6.QtCore import (
    Qt, QElapsedTimer, QTimer, QPointF, QRect,
    QEvent, QParallelAnimationGroup, QPoint,
    QPropertyAnimation, QEasingCurve, pyqtSignal,
)
from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout,
    QHBoxLayout, QPushButton, QLineEdit,
    QApplication,
)
from PyQt6.QtGui import QGuiApplication, QFont, QMouseEvent

from shared.helper.ui_helpers import is_dark_theme
from shared.helper.storage import save_groups, create_group_icon
from shared.ui.widgets import GlassButtonWidget, AppButton


class GroupWidget(QWidget):
    closed = pyqtSignal()
    def __init__(self, group, parent=None, main_window=None, close_group_widget=None):
        super().__init__(parent)
        self.group = group
        self.main_window = main_window
        self.close_group_widget = close_group_widget
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        prime_screen = QGuiApplication.primaryScreen()
        if prime_screen:
            screen = prime_screen.geometry()
        else:
            screen = QRect()
        padding_lr = 60
        apps_per_row = 7
        btn_size = 120
        spacing = 32
        content_width = apps_per_row * btn_size + (apps_per_row - 1) * spacing
        group_width = content_width + 2 * padding_lr
        group_width = min(group_width, int(screen.width() * 0.95))
        apps_count = len(group['apps'])
        max_rows = 5
        row_height = 150
        rows = min((apps_count + apps_per_row - 1) // apps_per_row, max_rows)
        extra = 20
        group_height = 100 + rows * row_height + 60 + 60 + extra
        self.setFixedSize(group_width, group_height)
        self.grp_layout = QVBoxLayout(self)
        self.grp_layout.setContentsMargins(padding_lr-8, 40, padding_lr-8, 60)
        self.name_label = QLabel(group['name'])
        self.name_label.setFont(QFont("Arial", 20))
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_label.setFixedHeight(100)
        self.name_label.setStyleSheet('''
            background-color: transparent;
            border: 0px;
        ''')
        self.grp_layout.addWidget(self.name_label)
        self.name_label.mouseDoubleClickEvent = self.edit_name
        self.grid_widget = QWidget()
        self.grid_widget.setStyleSheet('''
            background-color: transparent;
            border: 0px;
        ''')
        self.grid_widget.setMinimumHeight(5 * 150)
        self.grid_widget.setMinimumWidth(content_width)
        self.grp_layout.addWidget(self.grid_widget)

        self.page_indicator = QHBoxLayout()
        self.page_indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_indicator.setSpacing(24)

        self.page_indicator_widget = QWidget()
        self.page_indicator_widget.setStyleSheet('''
            background-color: transparent;
            border: 0px;
        ''')
        self.page_indicator_widget.setLayout(self.page_indicator)
        self.page_indicator_widget.setMaximumWidth(content_width)
        self.page_indicator_widget.setFixedHeight(40)
        self.page_indicator_widget.setMinimumWidth(60)
        self.grp_layout.addWidget(self.page_indicator_widget, alignment=Qt.AlignmentFlag.AlignHCenter)

        w3 = GlassButtonWidget("", on_double_click=self.close_group_widget)
        w3.setLayout(self.grp_layout)
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(w3)
        self.setLayout(layout)

        self.current_page = 0
        self.items_per_page = 35
        self._mouse_press_pos = None
        self._mouse_move_pos = None
        self.display_apps(self.group['apps'], self.current_page)

        self.focus_index = -1
        self.focused_btn = None

        self.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._cooldown = False
        self._gesture_timer = QElapsedTimer()
        self._min_gesture_interval_ms = 300
        self._cooldown_duration_ms = 1000
        self._scroll_threshold = 20
        self._accumulated_scroll = 0
        self._reset_scroll_timer = QTimer()
        self._reset_scroll_timer.setSingleShot(True)
        self._reset_scroll_timer.timeout.connect(self._reset_scroll)

    def display_apps(self, apps, page=0):
        for w in self.grid_widget.findChildren(QWidget):
            w.setParent(None)
            w.deleteLater()
        apps_per_row = 7
        btn_size = 120
        row_height = 150
        margin_x = 0
        margin_y = 0
        spacing = 32
        start = page * self.items_per_page
        end = start + self.items_per_page
        page_items = apps[start:end]
        for idx, app in enumerate(page_items):
            row, col = divmod(idx, apps_per_row)
            row_count = min(apps_per_row, len(page_items) - row * apps_per_row)
            if row_count == apps_per_row:
                x0 = margin_x
            else:
                x0 = margin_x
            x = x0 + col * (btn_size + spacing)
            y = margin_y + row * row_height
            btn = AppButton(app, self, parent_group=self.group, main_window=self.main_window)
            btn.setParent(self.grid_widget)
            btn.move(x, y)
            btn.show()
        self.update_page_indicator(len(apps))

        self.focus_index = -1
        self.focused_btn = None

    def update_page_indicator(self, total_items):
        while self.page_indicator.count():
            item = self.page_indicator.takeAt(0)
            if item and (widget := item.widget()):
                widget.deleteLater()
        total_pages = max(1, (total_items + self.items_per_page - 1) // self.items_per_page)
        dot_width = 40
        spacing = self.page_indicator.spacing()
        total_width = total_pages * dot_width + (total_pages - 1) * spacing
        self.page_indicator_widget.setFixedWidth(min(total_width, self.width() - 120))
        for i in range(total_pages):
            dot = QPushButton("●" if i == self.current_page else "○")
            dot.setFixedSize(dot_width, dot_width)
            if is_dark_theme(QApplication.instance()):
                dot_color = "#CCCCCC"
            else:
                dot_color = "#666666"
            dot.setStyleSheet(f"border:none; font-size:18px; color: {dot_color};")
            # dot.setStyleSheet("border:none; font-size:18px; color: #666;")
            dot.clicked.connect(lambda checked, idx=i: self.goto_page(idx))
            self.page_indicator.addWidget(dot)

    # gotoanimation
    def goto_page(self, page):
        total_pages = max(1, (len(self.group['apps']) + self.items_per_page - 1) // self.items_per_page)
        if page < 0 or page >= total_pages or page == self.current_page:
            return
        direction = "left" if page > self.current_page else "right"
        self.animate_page_transition(page, direction)
        self.current_page = page

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._mouse_press_pos = event.position()
            self._mouse_move_pos = event.position()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._mouse_press_pos is not None:
            self._mouse_move_pos = event.position()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._mouse_press_pos is not None and self._mouse_move_pos is not None:
            dx = self._mouse_move_pos.x() - self._mouse_press_pos.x()
            if abs(dx) > 80:
                total_pages = max(1, (len(self.group['apps']) + self.items_per_page - 1) // self.items_per_page)
                if dx < 0:
                    self.goto_page(min(self.current_page + 1, total_pages - 1))
                else:
                    self.goto_page(max(self.current_page - 1, 0))
        self._mouse_press_pos = None
        self._mouse_move_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.close_group_widget:
            self.close_group_widget()

    # def edit_name(self, event):
    def edit_name(self, a0):
        parent = self.name_label.parentWidget()
        geo = self.name_label.geometry()
        self.name_edit = QLineEdit(self.group['name'], parent)
        self.name_edit.setFont(self.name_label.font())
        self.name_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_edit.setGeometry(geo)
        self.name_edit.setFixedHeight(self.name_label.height())
        self.name_edit.setStyleSheet("background: transparent; border: none;")
        self.name_edit.show()
        self.name_label.hide()
        self.grid_widget.hide()
        self.page_indicator_widget.hide()
        self.name_edit.returnPressed.connect(self.save_name)
        self.name_edit.setFocus()

    def save_name(self):
        new_name = self.name_edit.text()
        self.group['name'] = new_name
        self.name_label.setText(new_name)
        self.name_label.show()
        self.name_edit.deleteLater()
        self.grid_widget.show()
        self.page_indicator_widget.show()
        if self.main_window:
            self.main_window.refresh_groups()
            save_groups(self.main_window.groups)

    def focus_next_btn(self):
        btns = [w for w in self.grid_widget.findChildren(AppButton)]
        if not btns:
            return
        if self.focused_btn not in btns:
            self.focus_index = -1
            self.focused_btn = None
        if self.focused_btn:
            self.focused_btn.icon_label.setStyleSheet("")
        self.focus_index = (self.focus_index + 1) % len(btns)
        self.focused_btn = btns[self.focus_index]
        self.focused_btn.icon_label.setStyleSheet(
            "border: 1.5px solid #0085FF; border-radius: 24px; padding: 0px;"
        )
        self.setFocus()

    def focus_prev_btn(self):
        btns = [w for w in self.grid_widget.findChildren(AppButton)]
        if not btns:
            return
        if self.focused_btn not in btns:
            self.focus_index = -1
            self.focused_btn = None
        if self.focused_btn:
            self.focused_btn.icon_label.setStyleSheet("")
        self.focus_index = (self.focus_index - 1 + len(btns)) % len(btns)
        self.focused_btn = btns[self.focus_index]
        self.focused_btn.icon_label.setStyleSheet(
            "border: 1.5px solid #0085FF; border-radius: 24px; padding: 0px;"
        )
        self.setFocus()

    def focus_up_btn(self):
        btns = [w for w in self.grid_widget.findChildren(AppButton)]
        if not btns:
            return
        for btn in btns:
            btn.icon_label.setStyleSheet("")
        apps_per_row = 7
        if self.focus_index == -1:
            self.focus_index = 0
        else:
            self.focus_index = (self.focus_index - apps_per_row) % len(btns)
        self.focused_btn = btns[self.focus_index]
        self.focused_btn.icon_label.setStyleSheet(
            "border: 1.5px solid #0085FF; border-radius: 24px; padding: 0px;"
        )
        self.setFocus()

    def focus_down_btn(self):
        btns = [w for w in self.grid_widget.findChildren(AppButton)]
        if not btns:
            return
        for btn in btns:
            btn.icon_label.setStyleSheet("")
        apps_per_row = 7
        if self.focus_index == -1:
            self.focus_index = 0
        else:
            self.focus_index = (self.focus_index + apps_per_row) % len(btns)
        self.focused_btn = btns[self.focus_index]
        self.focused_btn.icon_label.setStyleSheet(
            "border: 1.5px solid #0085FF; border-radius: 24px; padding: 0px;"
        )
        self.setFocus()

    def eventFilter(self, obj, event):
        if event.type() == event.Type.KeyPress:
            return self.handle_key_event(event)
        return super().eventFilter(obj, event)

    def handle_key_event(self, event):
        if event.key() == Qt.Key.Key_Left:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.move_focused_btn_left()
                return True
            self.goto_page(max(self.current_page - 1, 0))
            return True
        elif event.key() == Qt.Key.Key_Right:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.move_focused_btn_right()
                return True
            total_pages = max(1, (len(self.group['apps']) + self.items_per_page - 1) // self.items_per_page)
            self.goto_page(min(self.current_page + 1, total_pages - 1))
            return True
        elif event.key() == Qt.Key.Key_Space:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.focus_prev_btn()
            else:
                self.focus_next_btn()
            return True
        elif event.key() == Qt.Key.Key_Tab:
            if self.close_group_widget:
                self.close_group_widget()
            return True
        elif event.key() == Qt.Key.Key_Up:
            self.focus_up_btn()
            return True
        elif event.key() == Qt.Key.Key_Down:
            self.focus_down_btn()
            return True
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.focused_btn is None:
                return False
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                pos = self.focused_btn.rect().center()
                self.focused_btn.show_context_menu(pos)
            else:
                local_pos = QPointF(self.focused_btn.rect().center())
                global_pos = QPointF(self.focused_btn.mapToGlobal(self.focused_btn.rect().center()))
                mouse_event = QMouseEvent(
                    QEvent.Type.MouseButtonPress,
                    local_pos,
                    global_pos,
                    Qt.MouseButton.LeftButton,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier
                )
                QApplication.sendEvent(self.focused_btn, mouse_event)
                mouse_event_release = QMouseEvent(
                    QEvent.Type.MouseButtonRelease,
                    local_pos,
                    global_pos,
                    Qt.MouseButton.LeftButton,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier
                )
                QApplication.sendEvent(self.focused_btn, mouse_event_release)
            return True
        return False

    def wheelEvent(self, event):
        delta_x = event.angleDelta().x()
        if delta_x == 0:
            return

        if self._cooldown:
            return

        if self._gesture_timer.isValid() and self._gesture_timer.elapsed() < self._min_gesture_interval_ms:
            return

        self._gesture_timer.start()
        self._accumulated_scroll += delta_x
        self._reset_scroll_timer.start(2000)

        if self._accumulated_scroll >= self._scroll_threshold:
            self._start_cooldown()
            self._reset_scroll()
            self.goto_page(max(self.current_page - 1, 0))
        elif self._accumulated_scroll <= -self._scroll_threshold:
            self._start_cooldown()
            self._reset_scroll()
            total_pages = max(1, (len(self.group['apps']) + self.items_per_page - 1) // self.items_per_page)
            self.goto_page(min(self.current_page + 1, total_pages - 1))

    def _start_cooldown(self):
        self._cooldown = True
        QTimer.singleShot(self._cooldown_duration_ms, self._end_cooldown)

    def _end_cooldown(self):
        self._cooldown = False

    def _reset_scroll(self):
        self._accumulated_scroll = 0

    def move_focused_btn_left(self):
        if not self.focused_btn:
            return
        for idx, app in enumerate(self.group['apps']):
            if self.focused_btn.app_info == app:
                break
        else:
            return
        if idx == 0:
            return
        self.group['apps'][idx], self.group['apps'][idx - 1] = self.group['apps'][idx - 1], self.group['apps'][idx]
        self.group['icon'] = create_group_icon(self.group['apps'])
        if self.main_window:
            save_groups(self.main_window.groups)
        new_page = (idx - 1) // self.items_per_page
        self.current_page = new_page
        self.display_apps(self.group['apps'], self.current_page)
        self.focus_index = (idx - 1) % self.items_per_page
        self.set_focus_by_global_index(idx - 1)

    def move_focused_btn_right(self):
        if not self.focused_btn:
            return
        for idx, app in enumerate(self.group['apps']):
            if self.focused_btn.app_info == app:
                break
        else:
            return
        if idx == len(self.group['apps']) - 1:
            return
        self.group['apps'][idx], self.group['apps'][idx + 1] = self.group['apps'][idx + 1], self.group['apps'][idx]
        self.group['icon'] = create_group_icon(self.group['apps'])
        save_groups(self.main_window.groups)
        new_page = (idx + 1) // self.items_per_page
        self.current_page = new_page
        self.display_apps(self.group['apps'], self.current_page)
        self.focus_index = (idx + 1) % self.items_per_page
        self.set_focus_by_global_index(idx + 1)

    def set_focus_by_global_index(self, global_idx):
        grid = self.grid_widget
        page_start = self.current_page * self.items_per_page
        rel_idx = global_idx - page_start
        btns = [w for w in grid.findChildren(AppButton)]
        if 0 <= rel_idx < len(btns):
            self.focused_btn = btns[rel_idx]
            self.focused_btn.icon_label.setStyleSheet(
                "border: 1.5px solid #0085FF; border-radius: 24px; padding: 0px;"
            )
            self.focus_index = rel_idx
            self.setFocus()

    def animate_page_transition(self, new_page, direction="left"):
        grid = self.grid_widget
        old_btns = [w for w in grid.findChildren(AppButton)]
        if not old_btns:
            self.display_apps(self.group['apps'], new_page)
            return

        screen_width = self.width()
        speed = 6000
        anim_group_out = QParallelAnimationGroup(self)
        for btn in old_btns:
            start_pos = btn.pos()
            if direction == "left":
                end_pos = QPoint(-btn.width(), start_pos.y())
                distance = start_pos.x() + btn.width()
            else:  # direction == "right"
                end_pos = QPoint(screen_width + btn.width(), start_pos.y())
                distance = screen_width - start_pos.x() + btn.width()
            duration = int(distance / speed * 1000)
            anim = QPropertyAnimation(btn, b"pos", self)
            anim.setDuration(duration)
            anim.setStartValue(start_pos)
            anim.setEndValue(end_pos)
            anim.setEasingCurve(QEasingCurve.Type.OutCurve)
            anim_group_out.addAnimation(anim)

        def cleanup_old_btns():
            for btn in old_btns:
                btn.hide()
                btn.setParent(None)
                btn.deleteLater()
            self.display_apps(self.group['apps'], new_page)

        anim_group_out.finished.connect(cleanup_old_btns)
        anim_group_out.start()
        self.anim = anim_group_out
