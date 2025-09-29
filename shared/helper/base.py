import plistlib
from pathlib import Path
from typing import Sequence, List, Iterable

from PyQt6.QtCore import QRunnable, QThreadPool
from PyQt6.QtGui import QIcon

from shared.helper.ui_helpers import get_finder_icon
from shared.helper.storage import (
    sync_app_paths, load_app_paths, save_app_paths, load_icon_from_cache, save_icon_to_cache
)
from shared.helper.types import App


def multiline_helper(lines: Sequence[str]) -> str:
    return '\n'.join(lines).lstrip()

def is_nested_in_app(path: Path, app_dirs: Iterable[Path]) -> bool:
    parent = path.parent
    while parent and not any(parent == d for d in app_dirs):
        if parent.suffix == '.app':
            return True
        parent = parent.parent
    return False

def find_top_level_apps(app_dirs: Iterable[Path]):
    app_paths: List[Path] = []
    for app_dir in app_dirs:
        for root, dirs, _ in app_dir.walk(top_down=True):
            if root.suffix == '.app':
                if not is_nested_in_app(root, app_dirs):
                    app_paths.append(root)
                dirs[:] = []
    return app_paths

def get_app_name_icon(app_path: Path, apps: List[App]):
    info_plist = app_path / "Contents" / "Info.plist"
    itunes_plist = app_path / "Wrapper" / "iTunesMetadata.plist"
    name = None
    plist = None
    if info_plist.exists():
        try:
            with open(info_plist, "rb") as f:
                plist = plistlib.load(f)
            name = (
                plist.get("CFBundleDisplayName")
                or plist.get("CFBundleName")
                or app_path.name[:-4]
            )
        except Exception as e:
            print(f"Failed to parse Info.plist for {app_path}: {e}")
    elif itunes_plist.exists():
        try:
            with open(itunes_plist, "rb") as f:
                plist = plistlib.load(f)
            name = plist.get("title") or plist.get("itemName") or app_path.name[:-4]
        except Exception as e:
            print(f"Failed to parse iTunesMetadata.plist for {app_path}: {e}")
    if not name:
        name = app_path.name[:-4]
    icon = load_icon_from_cache(app_path, name)
    if not icon:
        try:
            icon = get_finder_icon(app_path)
            if not icon.isNull():
                save_icon_to_cache(icon, app_path, name)
        except Exception as e:
            print(f"Failed to load icon for {app_path}: {e}")
            icon = QIcon()
    apps.append(App(
        name = name,
        icon = icon,
        path = app_path,
    ))

def get_applications() -> List[App]:
    sync_app_paths()
    app_paths = load_app_paths()
    if not app_paths:
        app_dirs = list(map(Path,
            [
                "/Applications",
                "/System/Applications",
                "/System/Volumes/Preboot/Cryptexes/App/System/Applications",
            ]
        ))
        app_paths = find_top_level_apps(app_dirs)
        save_app_paths(app_paths)
    apps: List[App] = []
    for app_path in app_paths:
        get_app_name_icon(app_path, apps)
    return apps


__all__ = [
    "get_applications",
    "multiline_helper",
    "is_nested_in_app",
    "find_top_level_apps",
    "get_app_name_icon",
]
