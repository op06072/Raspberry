import os
import time
import shutil
import plistlib
import subprocess
import webbrowser
from pathlib import Path
from typing import Optional, List, Tuple, Dict

from PyQt6.QtGui import QGuiApplication, QCursor, QMouseEvent, QAction
from PyQt6.QtCore import (
    Qt, QPropertyAnimation, QTimer, QParallelAnimationGroup,
    QPoint, QEasingCurve, QRect, QEvent, QPointF, QSize,
    QAbstractAnimation, QElapsedTimer,
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QFileDialog, QGraphicsOpacityEffect,
    QPushButton, QLayoutItem, QMenuBar,
)

from shared.ui.dialogs import WindowUpdate, PermissionInfoWidget
from shared.ui.widgets import (
    MainContentWidget, CustomMessageBox, RestartMessageBox,
    GroupButton, AppButton, EmptyButton,
)

from shared.helper.config import base_dir, base_path
from shared.helper.types import Group, App
from shared.helper.workers import AppScanWorker, ClearCacheWorker
from shared.helper.ui_helpers import get_finder_icon, is_dark_theme
from shared.helper.storage import (
    load_groups, load_main_order, load_app_order, save_groups,
    save_app_order, app_icon_cache_path, create_group_icon,
    save_icon_to_cache, save_main_order,
)
from shared.ui.group_widget import GroupWidget


class LaunchpadWindow(QWidget):
    def __init__(self, apps: List[App]):
        from shared.ui.windows import WindowAbout
        super().__init__()
        prime_screen = QGuiApplication.primaryScreen()
        if prime_screen:
            screen = prime_screen.geometry()
        else:
            screen = QRect()

        self.setGeometry(screen)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: rgba(255,255,255,1); border-radius: 0px;")
        self.setWindowOpacity(1)
        self._mouse_press_pos = None
        self._mouse_move_pos = None

        self.apps = apps
        self.groups = load_groups(self.apps)
        self.current_page = 0
        self.items_per_page = 35

        #main_order
        self.app_dict = {a.path: a for a in self.apps}
        self.group_dict = {g.name: g for g in self.groups}

        main_order = load_main_order()
        self.main_order: List[Tuple[str, Group | App]] = []
        for oid in main_order:
            if isinstance(oid, str) and oid in self.group_dict:
                self.main_order.append(('group', self.group_dict[oid]))
            elif oid in self.app_dict:
                self.main_order.append(('app', self.app_dict[oid]))
        for g in self.groups:
            if ('group', g) not in self.main_order:
                self.main_order.append(('group', g))
        for a in self.apps:
            if ('app', a) not in self.main_order and not any(a in g.apps for g in self.groups):
                self.main_order.append(('app', a))

        order = load_app_order()
        app_dict: Dict[Path, App] = {a.path: a for a in self.apps if not any(a in g.apps for g in self.groups)}
        ordered_apps: List[App] = [app_dict[p] for p in order if p in app_dict]
        unordered_apps = [a for p, a in app_dict.items() if p not in order]
        self.filtered_apps = ordered_apps + unordered_apps

        self.group_widget = None

        self.main_content = MainContentWidget(self, self.apps, self.groups, self)
        self.main_content.setGeometry(self.geometry())
        self.display_apps(self.filtered_apps, self.current_page)

        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self.start_background_scan)
        self.scan_timer.start(20000)
        self.scan_worker = None

        self.focus_index = -1
        self.focused_btn = None

        self.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.menu_bar = QMenuBar(self)
        self.menu_bar.setGeometry(0, 0, 300, 24)
        self.menu = self.menu_bar.addMenu("Actions")

        if self.menu:
            self.show_main_action = QAction("⭕️ Display the main interface", self)
            self.menu.addAction(self.show_main_action)
            self.show_main_action.triggered.connect(self.show_main_window)

            self.close_main_action = QAction("❌ Close the main interface", self)
            self.close_main_action.setShortcut("Ctrl+W")
            self.menu.addAction(self.close_main_action)
            self.close_main_action.triggered.connect(self.close_main_window)

            self.menu.addSeparator()

            traditional_mode_dir = base_dir / "RaspberryAppPath"
            traditional_mode_dir.mkdir(exist_ok=True)
            self.TRADITIONAL_MODE_FILE = traditional_mode_dir / "TraditionalMode.txt"

            self.traditional_mode = self.read_traditional_mode()
            self.traditional_mode_action = QAction(
                self.tr("🕹 Traditional Mode (Click blank to close)"), self
            )
            self.traditional_mode_action.setCheckable(True)
            self.traditional_mode_action.setChecked(self.traditional_mode)
            self.traditional_mode_action.triggered.connect(self.toggle_traditional_mode)
            self.menu.addAction(self.traditional_mode_action)

            self.menu.addSeparator()

            self.reset_all_action = QAction(self.tr("🗑 Reset All Data and Restart"), self)
            self.menu.addAction(self.reset_all_action)
            self.reset_all_action.triggered.connect(self.reset_all_data_and_restart)

            self.update_single_app_icon_action = QAction(
                "❇️ Update the specified app icon cache", self
            )
            self.menu.addAction(self.update_single_app_icon_action)
            self.update_single_app_icon_action.triggered.connect(
                self.update_single_app_icon
            )

            self.clear_cache_action = QAction(
                "🧹 Clear icon cache and refresh all apps", self
            )
            self.menu.addAction(self.clear_cache_action)
            self.clear_cache_action.triggered.connect(self.clear_icon_cache_and_refresh)

            self.menu.addSeparator()

            self.always_hide_dock_action = QAction("🌀 Always hide Dock", self)
            self.menu.addAction(self.always_hide_dock_action)
            self.always_hide_dock_action.setCheckable(True)
            self.always_hide_dock_action.triggered.connect(self.always_hide_dock)
            # login
            self.action10 = QAction("🛠️ Start on login")
            self.action10.setCheckable(True)
            self.menu.addAction(self.action10)
            plist_filename = "com.ryanthehito.raspberry.plist"
            launch_agents_dir = Path.home() / "Library" / "LaunchAgents"
            launch_agents_dir.mkdir(parents=True, exist_ok=True)
            destination = launch_agents_dir / plist_filename
            if destination.exists():
                self.action10.setChecked(True)
            else:
                self.action10.setChecked(False)
            self.action10.triggered.connect(self.login_start)
            # restart
            self.action8 = QAction("🔁 Click to restart")
            self.menu.addAction(self.action8)
            self.action8.triggered.connect(self.restart_app)

            self.menu.addSeparator()

            self.run_lporg_action = QAction(
                "▶️ Back up Launchpad groups to Raspberry (Paid feature)", self
            )
            self.menu.addAction(self.run_lporg_action)
            self.run_lporg_action.triggered.connect(self.run_lporg)

            self.backup_groups_action = QAction(
                "🗂️ Backup current groups (Paid feature)", self
            )
            self.menu.addAction(self.backup_groups_action)
            self.backup_groups_action.triggered.connect(self.backup_groups)

            self.restore_backup_action = QAction("🔄 Restore backups (Paid feature)", self)
            self.menu.addAction(self.restore_backup_action)
            self.restore_backup_action.triggered.connect(self.restore_backup)

            self.about_menu = self.menu_bar.addMenu("Info")
            if self.about_menu:
                self.about_action = QAction("🆕 Check for Updates", self)
                self.win_update = WindowUpdate()
                self.about_action.triggered.connect(self.win_update.activate)
                self.about_menu.addAction(self.about_action)

                self.help_action = QAction("ℹ️ About this app", self)
                self.win_about = WindowAbout()
                self.help_action.triggered.connect(self.win_about.activate)
                self.about_menu.addAction(self.help_action)

                self.website_action = QAction("🔤 Guide and Support", self)
                self.win_permission = PermissionInfoWidget()
                self.website_action.triggered.connect(self.win_permission.show_window)
                self.about_menu.addAction(self.website_action)

        self.clear_cache_worker = None

        self._always_hide_dock = False

        self._cooldown = False
        self._gesture_timer = QElapsedTimer()
        self._min_gesture_interval_ms = 300
        self._cooldown_duration_ms = 1000
        self._scroll_threshold = 20
        self._accumulated_scroll = 0
        self._reset_scroll_timer = QTimer()
        self._reset_scroll_timer.setSingleShot(True)
        self._reset_scroll_timer.timeout.connect(self._reset_scroll)

        self.setFocus()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.group_widget and self.group_widget.isVisible():
                if self.traditional_mode:
                    group_geo = self.group_widget.geometry()
                    if not group_geo.contains(event.position().toPoint()):
                        self.close_group_widget()
                        return
            else:
                if self.traditional_mode:
                    pos = event.position().toPoint()
                    widget = self.childAt(pos)
                    if widget == self.main_content.grid_widget:
                        local_pos = self.main_content.grid_widget.mapFromParent(pos)
                        child = self.main_content.grid_widget.childAt(local_pos)
                        if child is None:
                            self.close_main_window()
                            return
                    elif isinstance(widget, EmptyButton):
                        self.close_main_window()
                        return
                    elif widget is None:
                        self.close_main_window()
                        return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._mouse_press_pos is not None:
            self._mouse_move_pos = event.position()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.group_widget and self.group_widget.isVisible():
            self._mouse_press_pos = None
            self._mouse_move_pos = None
            super().mouseReleaseEvent(event)
            return

        if self._mouse_press_pos is not None and self._mouse_move_pos is not None:
            dx = self._mouse_move_pos.x() - self._mouse_press_pos.x()
            if abs(dx) > 80:
                if dx < 0:
                    self.goto_page(min(self.current_page + 1, self.total_pages() - 1))
                else:
                    self.goto_page(max(self.current_page - 1, 0))
        self._mouse_press_pos = None
        self._mouse_move_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.close_main_window()

    def total_pages(self):
        return max(1, (len(self.groups) + len(self.filtered_apps) + self.items_per_page - 1) // self.items_per_page)

    def display_apps(self, apps, page=0):
        grid_layout = self.main_content.grid_layout
        grid_item: Optional[QLayoutItem]
        grid_widget: Optional[QWidget]
        for i in reversed(range(grid_layout.count())):
            if (grid_item := grid_layout.itemAt(i)) and (grid_widget := grid_item.widget()):
                grid_widget.setParent(None)
        start = page * self.items_per_page
        end = start + self.items_per_page

        is_searching = bool(self.main_content.search_bar.text().strip())
        if is_searching:
            page_items = [('app', app) for app in apps[start:end]]
        else:
            page_items = self.main_order[start:end]

        for idx, (typ, obj) in enumerate(page_items):
            row, col = divmod(idx, 7)
            if row >= 5:
                break
            if typ == 'group':
                btn = GroupButton(obj, self.main_content.grid_widget, main_window=self)
            else:
                btn = AppButton(obj, self.main_content.grid_widget, main_window=self)
            grid_layout.addWidget(btn, row, col)

        total = len(page_items)
        for idx in range(total, 35):
            row, col = divmod(idx, 7)
            if row >= 5:
                break
            btn = EmptyButton(main_window=self, parent=self.main_content.grid_widget)
            grid_layout.addWidget(btn, row, col)

        if is_searching:
            self.update_page_indicator(len(apps))
        else:
            self.update_page_indicator(len(self.main_order))
        self.focus_index = -1
        self.focused_btn = None

    def update_page_indicator(self, total_items):
        page_indicator = self.main_content.page_indicator
        page_item: Optional[QLayoutItem]
        page_widget: Optional[QWidget]
        while page_indicator.count():
            if (page_item := page_indicator.takeAt(0)) and (page_widget := page_item.widget()):
                page_widget.deleteLater()
        total_pages = self.total_pages()
        for i in range(total_pages):
            dot = QPushButton("●" if i == self.current_page else "○")
            dot.setFixedSize(24, 24)
            if is_dark_theme(QApplication.instance()):
                dot_color = "#CCCCCC"
            else:
                dot_color = "#666666"
            dot.setStyleSheet(f"border:none; font-size:18px; color: {dot_color};")
            dot.clicked.connect(lambda checked, idx=i: self.goto_page(idx))
            page_indicator.addWidget(dot)

    def goto_page(self, page):
        total_pages = self.total_pages()
        if page < 0 or page >= total_pages or page == self.current_page:
            return
        direction = "left" if page > self.current_page else "right"
        self.current_page = page
        self.update_page_indicator(
            len(self.main_order) if not self.main_content.search_bar.text().strip() else len(self.filtered_apps))
        is_searching = bool(self.main_content.search_bar.text().strip())
        if is_searching:
            self.current_page = page
            self.display_apps(self.filtered_apps, self.current_page)
        else:
            page_items = self.main_order[page * self.items_per_page:(page + 1) * self.items_per_page]
            self.animate_page_transition(page_items, direction)

    def filter_apps(self, text):
        if not text.strip():
            self.reset_layout()
            return
        self.filtered_apps = [a for a in self.apps if text.lower() in a.name.lower()]
        self.current_page = 0
        self.display_apps(self.filtered_apps, self.current_page)

    def reset_layout(self):
        order = load_app_order()
        app_dict = {a.path: a for a in self.apps if not any(a in g.apps for g in self.groups)}
        ordered_apps = [app_dict[p] for p in order if p in app_dict]
        unordered_apps = [a for p, a in app_dict.items() if p not in order]
        self.filtered_apps = ordered_apps + unordered_apps
        self.current_page = 0
        self.display_apps(self.filtered_apps, self.current_page)

    def combine_app_to_group(self, app_btn, group):
        for g in self.groups:
            gapps = g.apps
            if (app_btn.app_info in gapps) and isinstance(gapps, list):
                if all(isinstance(gapp, str) for gapp in gapps):
                    gapps.remove(app_btn.app_info)
                g.icon = create_group_icon(g.apps)
        if group is None:
            group = Group(
                name = 'New Group',
                apps = app_btn.app_info,
                icon = create_group_icon(app_btn.app_info),
            )
            self.groups.append(group)
            last_group_idx = -1
            for idx, (typ, obj) in enumerate(self.main_order):
                if typ == 'group':
                    last_group_idx = idx
            insert_idx = last_group_idx + 1
            self.main_order.insert(insert_idx, ('group', group))
        else:
            if app_btn.app_info not in group['apps']:
                group['apps'].append(app_btn.app_info)
                group['icon'] = create_group_icon(group['apps'])
        if app_btn.app_info in self.filtered_apps:
            self.filtered_apps.remove(app_btn.app_info)
        for idx, (typ, obj) in enumerate(self.main_order):
            if typ == 'app' and obj == app_btn.app_info:
                del self.main_order[idx]
                break
        save_groups(self.groups)
        self.filtered_apps = [a for a in self.apps if not any(a in g.apps for g in self.groups)]
        self.display_apps(self.filtered_apps, self.current_page)
        self.save_current_order()
        is_searching = bool(self.main_content.search_bar.text().strip())
        if is_searching:
            self.main_content.search_bar.setText('')

    def move_app_to_group(self, app_btn, target_group):
        from_group = None
        for group in self.groups:
            if app_btn.app_info in group.apps:
                group.apps.remove(app_btn.app_info)
                group.icon = create_group_icon(group.apps)
                from_group = group
        if app_btn.app_info not in target_group['apps']:
            target_group['apps'].append(app_btn.app_info)
            target_group['icon'] = create_group_icon(target_group['apps'])
        save_groups(self.groups)
        self.filtered_apps = [a for a in self.apps if not any(a in g.apps for g in self.groups)]
        self.display_apps(self.filtered_apps, self.current_page)
        if self.group_widget and from_group and self.group_widget.group is from_group:
            self.group_widget.display_apps(from_group.apps, self.group_widget.current_page)

    def show_group_widget(self, group, group_btn=None):
        if self.group_widget:
            self.group_widget.hide()
        self.main_content.search_widget.hide()
        self.main_content.grid_widget.hide()
        self.main_content.page_indicator_widget.hide()
        for i in range(self.main_content.page_indicator.count()):
            item = self.main_content.page_indicator.itemAt(i)
            if item and (widget := item.widget()):
                widget.hide()
        self.group_widget = GroupWidget(group, self, main_window=self, close_group_widget=self.close_group_widget)
        self.group_widget.setParent(self)
        group_width = self.group_widget.width()
        group_height = self.group_widget.height()
        if group_btn is not None:
            btn_rect = group_btn.geometry()
            start_pos = btn_rect.topLeft()
            start_size = btn_rect.size()
            self._last_group_btn_rect = btn_rect
        else:
            start_pos = QPoint(self.width() // 2, self.height() // 2)
            start_size = QSize(10, 10)
            self._last_group_btn_rect = QRect(start_pos, start_size)
        end_pos = QPoint((self.width() - group_width) // 2, (self.height() - group_height) // 2)
        end_size = QSize(group_width, group_height)

        self.group_widget.setGeometry(QRect(start_pos, start_size))
        self.group_widget.setFixedSize(start_size)
        self.group_widget.hide()
        self.group_widget.repaint()

        pos_anim = QPropertyAnimation(self.group_widget, b"pos")
        pos_anim.setDuration(200)
        pos_anim.setStartValue(start_pos)
        pos_anim.setEndValue(end_pos)
        pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        size_anim = QPropertyAnimation(self.group_widget, b"dummy")
        size_anim.setDuration(250)
        size_anim.setStartValue(start_size)
        size_anim.setEndValue(end_size)
        size_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if gw := self.group_widget:
            anim_value_changed = size_anim.valueChanged
            anim_value_changed.connect(lambda value: gw.setFixedSize(value))

        group = QParallelAnimationGroup()
        group.addAnimation(pos_anim)
        group.addAnimation(size_anim)

        def on_anim_start():
            if self.group_widget:
                self.group_widget.show()

        group.stateChanged.connect(
            lambda new, old: on_anim_start() if new == QAbstractAnimation.State.Running else None)

        group.start()
        self.anim = group

    def close_group_widget(self):
        if self.group_widget:
            btn_rect = self._last_group_btn_rect
            end_pos = btn_rect.topLeft()
            end_size = QSize(0, 0)

            start_pos = self.group_widget.pos()
            start_size = self.group_widget.size()

            pos_anim = QPropertyAnimation(self.group_widget, b"pos")
            pos_anim.setDuration(150)
            pos_anim.setStartValue(start_pos)
            pos_anim.setEndValue(end_pos)
            pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

            size_anim = QPropertyAnimation(self.group_widget, b"dummy")
            size_anim.setDuration(150)
            size_anim.setStartValue(start_size)
            size_anim.setEndValue(end_size)
            size_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            if gw := self.group_widget:
                anim_value_changed = size_anim.valueChanged
                anim_value_changed.connect(lambda value: gw.setFixedSize(value))

            group = QParallelAnimationGroup()
            group.addAnimation(pos_anim)
            group.addAnimation(size_anim)
            group.finished.connect(self._close_group_widget)
            group.start()
            self.anim = group

    def _close_group_widget(self):
        if self.group_widget:
            self.group_widget.hide()
        self.group_widget = None
        self.main_content.search_widget.show()
        self.main_content.grid_widget.show()
        self.main_content.page_indicator_widget.show()
        for i in range(self.main_content.page_indicator.count()):
            item = self.main_content.page_indicator.itemAt(i)
            if item and (widget := item.widget()):
                widget.show()

    def rename_group(self, group):
        self.show_group_widget(group)
        if gw := self.group_widget:
            self.anim.finished.connect(lambda: gw.edit_name(None))

    def refresh_groups(self):
        for group in self.groups:
            group.icon = create_group_icon(group.apps)
        self.display_apps(self.filtered_apps, self.current_page)
        save_groups(self.groups)
        self.main_content.search_widget.hide()
        self.main_content.grid_widget.hide()
        for i in range(self.main_content.page_indicator.count()):
            item = self.main_content.page_indicator.itemAt(i)
            if item and (widget := item.widget()):
                widget.hide()

    def remove_app(self, app_info):
        if app_info in self.apps:
            self.apps.remove(app_info)
        if app_info in self.filtered_apps:
            self.filtered_apps.remove(app_info)
        for group in self.groups:
            if app_info in group.apps:
                group.apps.remove(app_info)
                group.icon = create_group_icon(group.apps)
        self.main_order = [
            (typ, obj) for (typ, obj) in self.main_order
            if not (typ == 'app' and obj == app_info)
        ]
        save_groups(self.groups)
        self.save_current_order()
        self.display_apps(self.filtered_apps, self.current_page)
        if self.group_widget:
            self.group_widget.display_apps(self.group_widget.group['apps'], self.group_widget.current_page)

    def disband_group(self, group):
        apps_to_add = []
        for app in group['apps']:
            in_other_group = any(app in g.apps for g in self.groups if g is not group)
            if not in_other_group:
                if app not in self.filtered_apps:
                    self.filtered_apps.append(app)
                apps_to_add.append(app)

        if group in self.groups:
            self.groups.remove(group)
        save_groups(self.groups)

        self.main_order = [(typ, obj) for (typ, obj) in self.main_order if not (typ == 'group' and obj == group)]

        for app in apps_to_add:
            self.main_order.append(('app', app))

        self.group_dict = {g.name: g for g in self.groups}

        self.filtered_apps = [a for a in self.apps if not any(a in g.apps for g in self.groups)]
        self.display_apps(self.filtered_apps, self.current_page)
        self.save_current_order()

    def start_background_scan(self):
        if self.scan_worker and self.scan_worker.isRunning():
            return
        self.scan_worker = AppScanWorker()
        self.scan_worker.apps_found.connect(self.on_new_apps_found)
        self.scan_worker.start()

    def dedup_apps(self, apps):
        seen = set()
        result = []
        for a in apps:
            if a['path'] not in seen:
                seen.add(a['path'])
                result.append(a)
        return result

    def on_new_apps_found(self, result):
        new_apps = result.get('new_apps', [])
        all_paths = set(result.get('all_paths', []))
        if not self.main_order:
            self.main_order = [('group', g) for g in self.groups]
            self.main_order += [('app', a) for a in self.apps if not any(a in g.apps for g in self.groups)]
        if new_apps:
            self.apps.extend(new_apps)
            self.apps = self.dedup_apps(self.apps)
            for a in new_apps:
                if not any(a in g.apps for g in self.groups):
                    already_in_main = any(
                        (typ == 'app' and isinstance(obj, App) and obj.path == a['path'])
                        for typ, obj in self.main_order
                    )
                    if not already_in_main:
                        self.main_order.append(('app', a))
                    already_in_filtered = any(a['path'] == fa.path for fa in self.filtered_apps)
                    if not already_in_filtered:
                        self.filtered_apps.append(a)
        current_paths = set(a.path for a in self.apps)
        removed_paths = current_paths - all_paths
        if removed_paths:
            self.apps = [a for a in self.apps if a.path not in removed_paths]
            self.filtered_apps = [a for a in self.filtered_apps if a.path not in removed_paths]
            for group in self.groups:
                group.apps = [a for a in group.apps if a.path not in removed_paths]
                group.icon = create_group_icon(group.apps)
            save_groups(self.groups)
            for path in removed_paths:
                app_name = None
                for a in new_apps:
                    if a['path'] == path:
                        app_name = a['name']
                        break
                if not app_name:
                    for a in self.apps:
                        if a.path == path:
                            app_name = a.name
                            break
                if app_name:
                    cache_path = app_icon_cache_path(path, app_name)
                    if cache_path.exists():
                        os.remove(cache_path)
            self.main_order = [
                (typ, obj) for (typ, obj) in self.main_order
                if not (typ == 'app' and isinstance(obj, App) and obj.path in removed_paths)
            ]
        save_app_order([a.path for a in self.filtered_apps])  # save again
        self.save_current_order()
        self.display_apps(self.filtered_apps, self.current_page)

    def focus_next_btn(self):
        grid_layout = self.main_content.grid_layout
        btns = []
        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (w := item.widget()) and isinstance(w, (AppButton, GroupButton)):
                btns.append(w)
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
        grid_layout = self.main_content.grid_layout
        btns = []
        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (w := item.widget()) and isinstance(w, (AppButton, GroupButton)):
                btns.append(w)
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
        grid_layout = self.main_content.grid_layout
        btns = []
        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (w := item.widget()) and isinstance(w, (AppButton, GroupButton)):
                btns.append(w)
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
        grid_layout = self.main_content.grid_layout
        btns = []
        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (w := item.widget()) and isinstance(w, (AppButton, GroupButton)):
                btns.append(w)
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
            if self.group_widget and self.group_widget.isVisible():
                return self.group_widget.eventFilter(self.group_widget, event)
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
            self.goto_page(min(self.current_page + 1, self.total_pages() - 1))
            return True
        elif event.key() == Qt.Key.Key_Space:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.focus_prev_btn()
            else:
                self.focus_next_btn()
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

    def move_app_out_of_group(self, app_info, group):
        if app_info in group['apps']:
            group['apps'].remove(app_info)
            group['icon'] = create_group_icon(group['apps'])
            save_groups(self.groups)
        in_other_group = any(
            app_info in g.apps for g in self.groups if g is not group
        )
        if not in_other_group and app_info not in self.filtered_apps:
            self.filtered_apps.append(app_info)
            self.main_order = [(typ, obj) for (typ, obj) in self.main_order if not (typ == 'app' and obj == app_info)]
            last_app_idx = -1
            for idx, (typ, obj) in enumerate(self.main_order):
                if typ == 'app':
                    last_app_idx = idx
            insert_idx = last_app_idx + 1
            self.main_order.insert(insert_idx, ('app', app_info))
            self.save_current_order()
        self.display_apps(self.filtered_apps, self.current_page)
        if self.group_widget and self.group_widget.group is group:
            self.group_widget.display_apps(group['apps'], self.group_widget.current_page)

    def clear_icon_cache_and_refresh(self):
        if self.clear_cache_worker and self.clear_cache_worker.isRunning():
            msg = CustomMessageBox("Clearing cache and refreshing the app, please do not repeat the operation.", parent=self, buttons=("OK",))
            msg.exec()
            return
        self.clear_cache_action.setEnabled(False)
        self.clear_cache_worker = ClearCacheWorker()
        self.clear_cache_worker.finished.connect(self.on_clear_cache_finished)
        self.clear_cache_worker.start()

    def on_clear_cache_finished(self, apps, groups, filtered_apps, error_msg):
        self.clear_cache_action.setEnabled(True)
        if error_msg:
            msg = CustomMessageBox(error_msg, parent=self, buttons=("OK",))
            msg.exec()
            return
        self.apps = apps
        self.groups = groups
        self.filtered_apps = filtered_apps
        self.current_page = 0
        self.display_apps(self.filtered_apps, self.current_page)
        msg = RestartMessageBox(
            "Icon cache cleared, app refreshed.\nRaspberry will restart.", parent=self, buttons=("OK", "Later")
        )
        msg.exec()

    def show_main_window(self):
        if not self.isVisible():
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def showEvent(self, event):
        super().showEvent(event)
        self.adapt_to_screen()
        self.prepare_icons_for_animation()
        self.hide_dock()
        QTimer.singleShot(10, self.animate_icons_in)
        QTimer.singleShot(2000, self.start_background_scan)

    def close_main_window(self):
        if not self.isVisible():
            return
        if hasattr(self, "_fade_anim") and self._fade_anim is not None and self._fade_anim.state() == QPropertyAnimation.State.Running:
            return
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(350)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self._after_fade_out)
        self._fade_anim.start()

    def _after_fade_out(self):
        self.hide()
        self.setWindowOpacity(1.0)
        self._fade_anim = None

    def hideEvent(self, event):
        if not self._always_hide_dock:
            self.show_dock()
        super().hideEvent(event)

    def update_single_app_icon(self):
        file_dialog = QFileDialog(self)
        file_dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        file_dialog.setNameFilter("App Files (*.app)")
        file_dialog.setViewMode(QFileDialog.ViewMode.Detail)
        if file_dialog.exec():
            selected_files = file_dialog.selectedFiles()
            if selected_files:
                app_path = Path(selected_files[0])
                info_plist = app_path / 'Contents' / 'Info.plist'
                itunes_plist = app_path / 'Wrapper' / 'iTunesMetadata.plist'
                name = None
                plist = None
                if info_plist.exists():
                    try:
                        with open(info_plist, 'rb') as f:
                            plist = plistlib.load(f)
                        name = plist.get('CFBundleDisplayName') or plist.get('CFBundleName') or app_path.name[:-4]
                    except Exception as e:
                        msg = CustomMessageBox(f"Failed to parse Info.plist: {e}", parent=self, buttons=("OK",))
                        msg.exec()
                        return
                elif itunes_plist.exists():
                    try:
                        with open(itunes_plist, 'rb') as f:
                            plist = plistlib.load(f)
                        name = plist.get('title') or plist.get('itemName') or app_path.name[:-4]
                    except Exception as e:
                        msg = CustomMessageBox(f"Failed to parse iTunesMetadata.plist: {e}", parent=self, buttons=("OK",))
                        msg.exec()
                        return
                if not name:
                    name = app_path.name[:-4]
                cache_path = app_icon_cache_path(app_path, name)
                if cache_path.exists():
                    os.remove(cache_path)
                icon = get_finder_icon(app_path)
                if not icon.isNull():
                    save_icon_to_cache(icon, app_path, name)
                else:
                    msg = CustomMessageBox("Unable to retrieve the icon for this app.", parent=self, buttons=("OK",))
                    msg.exec()
                    return
                updated = False
                for app in self.apps:
                    if app.path == app_path:
                        app.icon = icon
                        app.name = name
                        updated = True
                for group in self.groups:
                    for idx, app in enumerate(group.apps):
                        if app.path == app_path:
                            group.apps[idx].icon = icon
                            group.apps[idx].name = name
                            group.icon = create_group_icon(group.apps)
                if updated:
                    self.display_apps(self.filtered_apps, self.current_page)
                    msg = CustomMessageBox(f"The icon cache for {name} has been updated.", parent=self, buttons=("OK",))
                    msg.exec()
                else:
                    msg = CustomMessageBox(f"The icon of {name} has been cached, but the app is not in the main interface list.", parent=self, buttons=("OK",))
                    msg.exec()

    def always_hide_dock(self):
        if self.always_hide_dock_action.isChecked():
            self._always_hide_dock = True
        if not self.always_hide_dock_action.isChecked():
            self._always_hide_dock = False

    def hide_dock(self):
        try:
            toggle_dock_script = '''
                tell application "System Events" to set the autohide of dock preferences to true
                '''
            subprocess.run(["osascript", "-e", toggle_dock_script])
        except Exception as e:
            pass

    def show_dock(self):
        try:
            toggle_dock_script = '''
                tell application "System Events" to set the autohide of dock preferences to false
                '''
            subprocess.run(["osascript", "-e", toggle_dock_script])
        except Exception as e:
            pass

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
            self.goto_page(min(self.current_page + 1, self.total_pages() - 1))

    def _start_cooldown(self):
        self._cooldown = True
        QTimer.singleShot(self._cooldown_duration_ms, self._end_cooldown)

    def _end_cooldown(self):
        self._cooldown = False

    def _reset_scroll(self):
        self._accumulated_scroll = 0

    def prepare_icons_for_animation(self):
        grid_layout = self.main_content.grid_layout
        total = grid_layout.count()
        for i in range(total):
            item = grid_layout.itemAt(i)
            if item and (btn := item.widget()):
                if not isinstance(btn, (AppButton, GroupButton)):
                    continue
                effect = QGraphicsOpacityEffect(btn)
                btn.setGraphicsEffect(effect)
                effect.setOpacity(0.0)

    def animate_icons_in(self):
        grid_layout = self.main_content.grid_layout
        duration = 400
        anim_group = QParallelAnimationGroup(self)

        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (btn := item.widget()):
                if not isinstance(btn, (AppButton, GroupButton)):
                    continue

                final_pos = btn.pos()
                final_size = btn.size()
                scale_factor = 1.25

                scaled_width = int(final_size.width() * scale_factor)
                scaled_height = int(final_size.height() * scale_factor)
                start_pos = final_pos - QPoint((scaled_width - final_size.width()) // 2,
                                               (scaled_height - final_size.height()) // 2)

                btn.setGeometry(QRect(start_pos, QSize(scaled_width, scaled_height)))

                effect = QGraphicsOpacityEffect(btn)
                btn.setGraphicsEffect(effect)
                effect.setOpacity(0.0)

                opacity_anim = QPropertyAnimation(effect, b"opacity", self)
                opacity_anim.setDuration(duration*2)
                opacity_anim.setStartValue(0.0)
                opacity_anim.setEndValue(1.0)
                opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

                size_anim = QPropertyAnimation(btn, b"geometry", self)
                size_anim.setDuration(duration)
                size_anim.setStartValue(QRect(start_pos, QSize(scaled_width, scaled_height)))
                size_anim.setEndValue(QRect(final_pos, final_size))
                size_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

                anim_group.addAnimation(opacity_anim)
                anim_group.addAnimation(size_anim)

        anim_group.start()
        self.anim = anim_group

    def move_focused_btn_left(self):
        if not self.focused_btn:
            return
        for idx, (typ, obj) in enumerate(self.main_order):
            if (isinstance(self.focused_btn, AppButton) and typ == 'app' and obj == self.focused_btn.app_info) or \
                    (isinstance(self.focused_btn, GroupButton) and typ == 'group' and obj == self.focused_btn.group):
                break
        else:
            return
        if idx == 0:
            return
        self.main_order[idx], self.main_order[idx - 1] = self.main_order[idx - 1], self.main_order[idx]
        self.save_current_order()
        new_page = (idx - 1) // self.items_per_page
        self.current_page = new_page
        self.display_apps(self.filtered_apps, self.current_page)
        self.focus_index = (idx - 1) % self.items_per_page
        self.set_focus_by_global_index(idx - 1)

    def move_focused_btn_right(self):
        if not self.focused_btn:
            return
        for idx, (typ, obj) in enumerate(self.main_order):
            if (isinstance(self.focused_btn, AppButton) and typ == 'app' and obj == self.focused_btn.app_info) or \
                    (isinstance(self.focused_btn, GroupButton) and typ == 'group' and obj == self.focused_btn.group):
                break
        else:
            return
        if idx == len(self.main_order) - 1:
            return
        self.main_order[idx], self.main_order[idx + 1] = self.main_order[idx + 1], self.main_order[idx]
        self.save_current_order()
        new_page = (idx + 1) // self.items_per_page
        self.current_page = new_page
        self.display_apps(self.filtered_apps, self.current_page)
        self.focus_index = (idx + 1) % self.items_per_page
        self.set_focus_by_global_index(idx + 1)

    def set_focus_by_global_index(self, global_idx):
        grid_layout = self.main_content.grid_layout
        page_start = self.current_page * self.items_per_page
        rel_idx = global_idx - page_start
        btns = []
        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (w := item.widget()) and isinstance(w, (AppButton, GroupButton)):
                btns.append(w)
        if 0 <= rel_idx < len(btns):
            self.focused_btn = btns[rel_idx]
            self.focused_btn.icon_label.setStyleSheet(
                "border: 1.5px solid #0085FF; border-radius: 24px; padding: 0px;"
            )
            self.focus_index = rel_idx
            self.setFocus()

    def save_current_order(self):
        order_ids = []
        for typ, obj in self.main_order:
            if isinstance(obj, Group):
                order_ids.append(obj.name)
            else:
                order_ids.append(obj.path)
        save_main_order(order_ids)

    def login_start(self):
        plist_filename = 'com.ryanthehito.raspberry.plist'
        if self.action10.isChecked():
            try:
                launch_agents_dir = Path.home() / "Library" / "LaunchAgents"
                launch_agents_dir.mkdir(parents=True, exist_ok=True)
                plist_source_path = base_path / plist_filename
                destination = launch_agents_dir / plist_filename
                shutil.copy2(plist_source_path, destination)
                destination.chmod(0o644)
            except Exception as e:
                p = "程序发生异常: Autostart failed: " + str(e)
                with open(base_path / "Error.txt", 'a', encoding='utf-8') as f0:
                    f0.write(p)
        if not self.action10.isChecked():
            try:
                plist_path = Path.home() / "Library" / "LaunchAgents" / plist_filename
                if plist_path.exists():
                    os.remove(plist_path)
            except Exception as e:
                p = "程序发生异常: Removing autostart failed: " + str(e)
                with open(base_path / "Error.txt", 'a', encoding='utf-8') as f0:
                    f0.write(p)

    def restart_app(self):
        time.sleep(3)
        applescript = '''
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
    	'''
        subprocess.Popen(['osascript', '-e', applescript])

    def run_lporg(self):
        webbrowser.open('https://buymeacoffee.com/ryanthehito/e/451635')

    def animate_page_transition(self, next_page_items, direction="left"):
        grid_layout = self.main_content.grid_layout
        old_btns = []
        for i in range(grid_layout.count()):
            item = grid_layout.itemAt(i)
            if item and (btn := item.widget()) and isinstance(btn, (AppButton, GroupButton)):
                old_btns.append(btn)

        if not next_page_items:
            for btn in old_btns:
                btn.hide()
                btn.setParent(None)
                btn.deleteLater()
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
            self.display_apps(
                [obj for typ, obj in next_page_items if typ == 'app'],
                self.current_page
            )

        anim_group_out.finished.connect(cleanup_old_btns)
        anim_group_out.start()
        self.anim = anim_group_out

    def backup_groups(self):
        webbrowser.open('https://buymeacoffee.com/ryanthehito/e/451635')

    def restore_backup(self):
        webbrowser.open('https://buymeacoffee.com/ryanthehito/e/451635')

    def adapt_to_screen(self):
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen:
            geo: QRect = screen.geometry()

            if geo != self.geometry():
                self.setGeometry(geo)

                self.main_content.setGeometry(self.rect())

                if self.group_widget and self.group_widget.isVisible():
                    gw = self.group_widget
                    gw.move((self.width() - gw.width()) // 2,
                            (self.height() - gw.height()) // 2)

                self.display_apps(self.filtered_apps, self.current_page)

    def read_traditional_mode(self):
        if not os.path.exists(self.TRADITIONAL_MODE_FILE):
            with open(self.TRADITIONAL_MODE_FILE, "w", encoding="utf-8") as f:
                f.write("1")
            return True
        try:
            with open(self.TRADITIONAL_MODE_FILE, "r", encoding="utf-8") as f:
                val = f.read().strip()
                return val == "1"
        except Exception:
            return True

    def write_traditional_mode(self, enabled: bool):
        try:
            with open(self.TRADITIONAL_MODE_FILE, "w", encoding="utf-8") as f:
                f.write("1" if enabled else "0")
        except Exception:
            pass

    def toggle_traditional_mode(self):
        self.traditional_mode = self.traditional_mode_action.isChecked()
        self.write_traditional_mode(self.traditional_mode)

    def reset_all_data_and_restart(self):
        files_to_delete = [
            Path("~/.launchpad_main_order.json").expanduser(),
            Path("~/.launchpad_groups.json").expanduser(),
            Path("~/.launchpad_app_paths.json").expanduser(),
            Path("~/.launchpad_app_order.json").expanduser(),
        ]
        for f in files_to_delete:
            try:
                if f.exists():
                    os.remove(f)
            except Exception as e:
                print(f"Failed to delete {f}: {e}")
        self.restart_app()
