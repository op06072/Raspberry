import os
import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Iterable

from PyQt6.QtGui import QIcon, QPixmap

from shared.helper.ui_helpers import create_group_icon
from shared.helper.config import GROUPS_FILE, APP_PATHS_FILE, APP_ORDER_FILE, MAIN_ORDER_FILE, ICON_CACHE_DIR
from shared.helper.types import GroupSave, Group, App


group_type = Dict[str, str | List[str] | List[Dict[str, str]] | QIcon]

def _read_json(path: str | Path) -> Any:
    try:
        with open(path, 'r', encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def _write_json(path: str | Path, payload: Iterable[Any]):
    with open(path, 'w', encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

def save_main_order(order: Iterable[str | Path]):
    _write_json(MAIN_ORDER_FILE, list(map(str, order)))

def load_main_order() -> Iterable[str | Path]:
    raw_main_order = _read_json(MAIN_ORDER_FILE)
    return map(lambda order: Path(order) if Path(order).exists() else order, raw_main_order)

def save_app_order(app_paths: Iterable[Path]):
    _write_json(APP_ORDER_FILE, list(map(str, app_paths)))

def load_app_order() -> Iterable[Path]:
    return map(Path, _read_json(APP_ORDER_FILE))

def save_app_paths(app_paths: Iterable[Path]):
    _write_json(APP_PATHS_FILE, list(map(str, app_paths)))

def load_app_paths() -> Iterable[Path]:
    return map(Path, _read_json(APP_PATHS_FILE))

def sync_app_paths() -> List[Path]:
    app_paths = list(load_app_paths())
    valid_paths = [p for p in app_paths if os.path.exists(p)]
    if len(valid_paths) != len(app_paths):
        save_app_paths(valid_paths)
    return valid_paths

def write_icon_png_cache(app_path: Path, cache_path: Path) -> bool:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if png := get_app_icon_png_bytes(app_path):
        return False
    tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        f.write(png)
    tmp.replace(cache_path)
    return True

def app_icon_cache_path(app_path: Path, app_name: str) -> Path:
    safe_name = app_name.replace("/", "_").replace(" ", "_")
    h = hashlib.md5(str(app_path).encode("utf-8")).hexdigest()[:6]
    return ICON_CACHE_DIR / f"{safe_name}_{h}.png"

def save_icon_to_cache(icon: QIcon, app_path: Path, app_name: str):
    cache_path: Path = app_icon_cache_path(app_path, app_name)
    pix: QPixmap = icon.pixmap(100, 100)
    pix.save(str(cache_path), "PNG")

def load_icon_from_cache(app_path: Path, app_name: str) -> Optional[QIcon]:
    cache_path: Path = app_icon_cache_path(app_path, app_name)
    try:
        return QIcon(cache_path)
    except:
        return None

def save_groups(groups: Sequence[Group]) -> None:
    data: List[GroupSave] = [GroupSave(
        name = group.name,
        apps = [app.path for app in group.apps]
    ) for group in groups]
    _write_json(GROUPS_FILE, [d.to_save() for d in data])

def load_groups(apps: List[App]) -> List[Group]:
    data: Iterable[GroupSave] = map(GroupSave.from_save, _read_json(GROUPS_FILE))
    app_dict: Dict[Path, App] = {app.path: app for app in apps}
    groups: List[Group] = []
    for group in data:
        gapps: List[Path] = group.apps
        group_apps = [app_dict[path] for path in gapps if path in app_dict]
        if group_apps:
            groups.append(Group(
                name = group.name,
                apps = group_apps,
                icon = create_group_icon(group_apps),
            ))

    return groups


__all__ = [
    "save_groups",
    "load_groups",
    "save_app_order",
    "load_app_order",
    "save_main_order",
    "load_main_order",
    "save_app_paths",
    "load_app_paths",
    "sync_app_paths",
    "app_icon_cache_path",
    "save_icon_to_cache",
    "load_icon_from_cache",
]
