import os
import sys
from pathlib import Path
from PyQt6.QtGui import QSurfaceFormat

DEV = True

# --- App metadata ---
EDITION = os.environ.get("RASPBERRY_EDITION", "standard").lower()
NAME = f"Raspberry{' pro' if EDITION == 'pro' else ''}"
VERSION = "0.0.11"

# --- User data files (unchanged paths)
RASPBERRY_CONFIG = Path("~/.config/raspberry").expanduser()
RASPBERRY_CONFIG.mkdir(parents=True, exist_ok=True)
GROUPS_FILE      = RASPBERRY_CONFIG / "launchpad_groups.json"
APP_PATHS_FILE   = RASPBERRY_CONFIG / "launchpad_app_paths.json"
APP_ORDER_FILE   = RASPBERRY_CONFIG / "launchpad_app_order.json"
MAIN_ORDER_FILE  = RASPBERRY_CONFIG / "launchpad_main_order.json"
ICON_CACHE_DIR   = Path("~/.cache/raspberry_icon_cache").expanduser()
ICON_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# --- Qt defaults ---
os.environ["QT_QIUCK_BACKEND"] = "metal"

_fmt = QSurfaceFormat()
_fmt.setSamples(8)
QSurfaceFormat.setDefaultFormat(_fmt)

# --- App Support base ---
if DEV:
    base_dir = Path.cwd()
else:
    base_dir = Path.home() / "Library/Application Support" / 'com.ryanthehito.raspberry'
    base_dir.mkdir(parents=True, exist_ok=True)
resource_tarname = "Resources/"
base_path = base_dir / resource_tarname

# copy items from app to basepath
if DEV:
    if getattr(sys, 'frozen', False):
        source_dir = Path(sys.executable).parent.parent / "Resources"
    else:
        source_dir = Path.cwd() / "Resources"
    base_path.mkdir(parents=True, exist_ok=True)
    if source_dir != base_path:
        for item in source_dir.iterdir():
            target_item = base_path / item.name
            if EDITION == "pro" and item.is_dir() and item.name == "i18n" and target_item.exists():
                target_item.rmdir()
            if target_item.exists():
                continue
            if item.suffix != '.py':
                target_item.symlink_to(item, target_is_directory=item.is_dir())
