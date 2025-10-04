import os
import shutil
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QMutexLocker, QRunnable, QThread, pyqtSignal, QMutex, pyqtSlot

from shared.helper.config import ICON_CACHE_DIR, EDITION
from shared.helper.base import get_app_name_icon_path, get_applications, find_top_level_apps, get_app_name_icon
from shared.helper.storage import (
    load_app_paths, sync_app_paths, save_app_paths, load_groups
)
from shared.helper.types import App


class AppIndexWorker(QThread):
    finished = pyqtSignal(object)

    def run(self):
        apps = get_applications()
        self.finished.emit(apps)


class AppScanWorker(QThread):
    apps_found = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self._running = True

    def run(self):
        sync_app_paths()
        known_paths = set(load_app_paths())
        app_dirs = list(map(Path,
            ["/Applications", "/System/Applications", "/System/Volumes/Preboot/Cryptexes/App/System/Applications"]
        ))
        found_paths: set[Path] = set()
        new_apps = []
        all_app_paths = find_top_level_apps(app_dirs)
        for app_path in all_app_paths:
            if not self._running:
                return
            found_paths.add(app_path)
            if app_path not in known_paths:
                # new_apps.append(get_app_name_icon(app_path))
                name, app_path, icon_path = get_app_name_icon_path((app_path, ICON_CACHE_DIR))
                new_apps.append(App(
                    name = name,
                    icon = QIcon(icon_path),
                    path = app_path,
                ))
        if new_apps:
            all_paths = list(known_paths | found_paths)
            save_app_paths(all_paths)
        self.apps_found.emit({'new_apps': new_apps, 'all_paths': list(found_paths)})

    def stop(self):
        self._running = False


class ClearCacheWorker(QThread):
    finished = pyqtSignal(object, object, object, str)

    def run(self):
        try:
            shutil.rmtree(ICON_CACHE_DIR)
            os.makedirs(ICON_CACHE_DIR, exist_ok=True)
        except Exception as e:
            error_msg = f"Clear cache failed: %n"
            if EDITION == "pro":
                error_msg = self.tr(error_msg)
            self.finished.emit(None, None, None, error_msg.replace("%n", str(e)))
            return
        try:
            apps = get_applications()
            groups = load_groups(apps)
            filtered_apps = [a for a in apps if not any(a in g.apps for g in groups)]
            self.finished.emit(apps, groups, filtered_apps, "")
        except Exception as e:
            error_msg = f"Failed to refresh the application: %n"
            if EDITION == "pro":
                error_msg = self.tr(error_msg)
            self.finished.emit(None, None, None, error_msg.replace("%n", str(e)))


__all__ = [
    "AppIndexWorker",
    "AppScanWorker",
    "ClearCacheWorker",
]
