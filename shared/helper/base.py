import sys
import json
import plistlib
import subprocess
import hashlib
from pathlib import Path
from typing import Optional, Sequence, List, Iterable, Tuple, Any

import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed, as_completed

# from interpreters_backport.concurrent.futures import InterpreterPoolExecutor

if sys.version_info >= (3, 14):
    try:
        from concurrent.futures import InterpreterPoolExecutor
        _has_interpreter_pool = True
    except ImportError:
        _has_interpreter_pool = False
else:
    _has_interpreter_pool = False

from PyQt6.QtCore import QMutex, QThreadPool, QRunnable, QMutexLocker, pyqtSlot
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtWidgets import QApplication

from shared.helper.ui_helpers import get_finder_icon, ThemeObserver
from shared.helper.storage import (
    sync_app_paths, load_app_paths, save_app_paths,
    load_icon_from_cache, save_icon_to_cache,
    app_icon_cache_path,
)
from shared.helper.config import ICON_CACHE_DIR
from shared.helper.types import App


class IconWorker(QRunnable):
    def __init__(self, name: str, app_path: Path, icon_path: Path, idx: int, results: list):
        super().__init__()
        self.app_name = name
        self.app_path = app_path
        self.icon_path = icon_path
        self.idx = idx
        self.results = results
        self.setAutoDelete(True)

    @pyqtSlot()
    def run(self):
        try:
            # app_obj = get_app_icon(self.app_name, self.app_path)
            app_obj = get_app_qicon(self.app_name, self.app_path, self.icon_path)
            self.results.append(app_obj)
        except Exception as e:
            print(f"Worker failed for {self.app_path}: {e}")


def multiline_helper(lines: Sequence[str]) -> str:
    return '\n'.join(lines).lstrip()

def is_nested_in_app(path: Path, app_dirs: Iterable[Path]) -> bool:
    parent = path.parent
    while parent and not any(parent == d for d in app_dirs):
        if parent.suffix == '.app':
            return True
        parent = parent.parent
    return False

def find_top_level_apps(app_dirs: Iterable[Path]) -> List[Path]:
    app_paths: List[Path] = []
    for app_dir in app_dirs:
        for root, dirs, _ in app_dir.walk(top_down=True):
            if root.suffix == '.app':
                if not is_nested_in_app(root, app_dirs):
                    app_paths.append(root)
                dirs[:] = []
    return app_paths

def get_app_name_icon_path(app_path_and_cache_config: Tuple[Path, Path]) -> Tuple[str, Path, Path]:
    def get_app_name(app_path: Path, real_name: bool = False) -> str:
        if real_name:
            info_plist = app_path / "Contents" / "Info.plist"
            itunes_plist = app_path / "Wrapper" / "iTunesMetadata.plist"
            name = None
            plist = None

            if info_plist.exists():
                import json
                import plistlib
                import subprocess
                try:
                    try:
                        with open(info_plist, "rb") as f:
                            plist = plistlib.load(f)
                    except plistlib.InvalidFileException:
                        pread = subprocess.Popen(
                            f"plutil -convert json {info_plist} -o -",
                            stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,
                            shell=True,
                            text=True,
                        )
                        plist = json.loads(pread.communicate()[0])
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
        else:
            name = app_path.name.rsplit(".app", 1)[0]
        return name

    def get_apps_name_icon(app_path_and_cache_config: Tuple[Path, Path]) -> Tuple[str, Path, Path]:
        import hashlib
        from pathlib import Path
        try:
            from AppKit import NSWorkspace

            def get_app_icon_png_bytes(app_path: Path) -> bytes:
                from Appkit import NSWorkspace, NSBitmapImageRep, NSPNGFileType

                if nsimage := NSWorkspace.sharedWorkspace().iconForFile_(str(app_path)):
                    if tiff := nsimage.TIFFRepresentation():
                        if rep := NSBitmapImageRep.imageRepWithData_(tiff):
                            data = rep.representationUsingType_properties_(
                                NSPNGFileType, None
                            )
                            try:
                                return bytes(data) if data is not None else b""
                            except Exception:
                                return b""
                        else:
                            return b""
                    else:
                        return b""
                else:
                    return b""
        except ImportError:
            NSWorkspace = None

            def get_app_icon_applescript(app_path: Path) -> bytes:
                import subprocess, base64

                script = """
                use framework "AppKit"
                use scripting additions

                on resizeImage(sourceImg, newWidth, newHeight)
                	set scaledImg to current application's NSImage's alloc()'s initWithSize:(current application's NSMakeSize(newWidth, newHeight))
                	scaledImg's lockFocus()
                	sourceImg's setSize:(current application's NSMakeSize(newWidth, newHeight))
                	(current application's NSGraphicsContext's currentContext())'s setImageInterpolation:(current application's NSImageInterpolationHigh)
                	sourceImg's drawInRect:(current application's NSMakeRect(0.0, 0.0, newWidth, newHeight))
                	scaledImg's unlockFocus()
                	return scaledImg
                end resizeImage

                on run argv
                	set sharedWorkspace to current application's NSWorkspace's sharedWorkspace()
                	set appPath to item 1 of argv
                	set appPath to current application's NSString's stringWithString:appPath
                	set appIcon to sharedWorkspace's iconForFile:appPath
                	set resizedIcon to resizeImage(appIcon, 100, 100)
                	set tiffData to resizedIcon's TIFFRepresentation()
                	set rep to current application's NSBitmapImageRep's imageRepWithData:tiffData 
                	set pngData to rep's representationUsingType:(current application's NSPNGFileType) |properties|:(missing value) 
                	set b64 to pngData's base64EncodedStringWithOptions:0

                	set iconData to b64 as string
                	return iconData
                end run
                """

                proc = subprocess.run(
                    [
                        "osascript",
                        "-l",
                        "AppleScript",
                        "-",
                        str(app_path),
                    ],
                    input=script,
                    text=True,
                    capture_output=True,
                )
                b64 = proc.stdout.strip()
                png_bytes = b""
                if b64:
                    png_bytes = base64.b64decode(b64)
                return png_bytes

        app_path, cache_config = app_path_and_cache_config
        name = get_app_name(app_path)

        safe_name = name.replace("/", "_").replace(" ", "_")
        h = hashlib.md5(str(app_path).encode("utf-8")).hexdigest()[:6]

        if not (cache_png := cache_config / Path(f"{safe_name}_{h}.png")).exists():
            if NSWorkspace:
                png_data = get_app_icon_png_bytes(app_path)
            else:
                png_data = get_app_icon_applescript(app_path)
            if png_data:
                with open(cache_png, "wb") as f:
                    f.write(png_data)

        return name, app_path, cache_config / Path(f"{safe_name}_{h}.png")
    return get_apps_name_icon(app_path_and_cache_config)

def get_app_icon(name: str, app_path: Path) -> App:
    print("start get_app_icon", name)
    icon = load_icon_from_cache(app_path, name)
    print("end get_app_icon_cache", name)

    if not icon:
        try:
            print("start get_finder_icon", name)
            icon = get_finder_icon(app_path)
            print("end get_finder_icon", name)
            if not icon.isNull():
                print("start saving", name)
                save_icon_to_cache(icon, app_path, name)
                print("end saving", name)
        except Exception as e:
            print(f"Failed to load icon for {app_path}: {e}")
            icon = QIcon()

    return App(
        name=name,
        icon=icon,
        path=app_path,
    )

def get_app_qicon(name: str, app_path: Path, icon_path: Path) -> App:
    icon = QIcon(str(icon_path))
    return App(
        name=name,
        icon=icon,
        path=app_path,
    )

def get_app_names_icons(app_paths: Iterable[Path]) -> List[App]:
    if sys._is_gil_enabled and _has_interpreter_pool:
        executor = InterpreterPoolExecutor
    elif sys.version_info >= (3, 13):
        if sys._is_gil_enabled():
            executor = ProcessPoolExecutor
        else:
            executor = ThreadPoolExecutor
    else:
        executor = ProcessPoolExecutor

    app_paths_and_cache_config = [(app_path, ICON_CACHE_DIR) for app_path in app_paths]
    app_names: Iterable[Tuple[str, Path, Path]] = []
    with executor(max_workers=mp.cpu_count()) as ex:
        app_names = ex.map(get_app_name_icon_path, app_paths_and_cache_config)

    app_names = list(app_names)
    pool = QThreadPool()
    results = []

    for idx, (name, path, icon_path) in enumerate(app_names):
        worker = IconWorker(name, path, icon_path, idx, results)
        pool.start(worker)

    pool.waitForDone()

    return results

def get_app_name_icon(app_path: Path, real_name: bool = False) -> App:
    if real_name:
        info_plist = app_path / "Contents" / "Info.plist"
        itunes_plist = app_path / "Wrapper" / "iTunesMetadata.plist"
        name = None
        plist = None
        if info_plist.exists():
            try:
                try:
                    with open(info_plist, "rb") as f:
                        plist = plistlib.load(f)
                except plistlib.InvalidFileException:
                    pread = subprocess.Popen(
                        f'plutil -convert json {info_plist} -o -',
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        shell=True, text=True,
                    )
                    plist = json.loads(pread.communicate()[0])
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
    else:
        name = app_path.name.rsplit(".app", 1)[0]
    icon = load_icon_from_cache(app_path, name)
    if not icon:
        try:
            icon = get_finder_icon(app_path)
            if not icon.isNull():
                save_icon_to_cache(icon, app_path, name)
        except Exception as e:
            print(f"Failed to load icon for {app_path}: {e}")
            icon = QIcon()
    return App(
        name = name,
        icon = icon,
        path = app_path,
    )

def get_applications() -> List[App]:
    sync_app_paths()
    app_paths = list(load_app_paths())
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

    apps = get_app_names_icons(app_paths)
    return apps

def install_theme_observer(app):
    from Foundation import NSDistributedNotificationCenter, NSSelectorFromString
    observer = ThemeObserver.alloc().initWithApp_(app)
    center = NSDistributedNotificationCenter.defaultCenter()
    center.addObserver_selector_name_object_(
        observer,
        NSSelectorFromString("themeChanged:"),
        "AppleInterfaceThemeChangedNotification",
        None
    )
    return observer


__all__ = [
    "get_applications",
    "multiline_helper",
    "is_nested_in_app",
    "find_top_level_apps",
    "get_app_name_icon",
    "install_theme_observer",
]
