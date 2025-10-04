import sys
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QColor
from PyQt6.QtCore import QTimer
from shared.helper.base import install_theme_observer
from shared.helper.config import EDITION, RASPBERRY_CONFIG
from shared.helper.ui_helpers import ThemeObserver, theme_change, load_translation
from shared.ui.dialogs import IndexingDialog, PermissionInfoWidget
from shared.ui.launchpad import LaunchpadWindow
from shared.helper.workers import AppIndexWorker
if sys.platform == "darwin":
    from Foundation import NSObject
    from AppKit import NSApp


style_sheet_ori = '''
	QTabWidget::pane {
		border: 1px solid #ECECEC;
		background: #ECECEC;
		border-radius: 9px;
}
	QTableWidget{
		border: 1px solid grey;
		border-radius:4px;
		background-clip: border;
		background-color: #FFFFFF;
		color: #000000;
		font: 14pt Helvetica;
}
	QWidget#Main {
		border: 1px solid #ECECEC;
		background: #ECECEC;
		border-radius: 9px;
}
	QPushButton{
		border: 1px outset grey;
		background-color: #FFFFFF;
		border-radius: 4px;
		padding: 1px;
		color: #000000
}
	QPushButton:pressed{
		border: 1px outset grey;
		background-color: #0085FF;
		border-radius: 4px;
		padding: 1px;
		color: #FFFFFF
}
	QPlainTextEdit{
		border: 1px solid grey;
		border-radius:4px;
		padding: 1px 5px 1px 3px;
		background-clip: border;
		background-color: #F3F2EE;
		color: #000000;
		font: 14pt Times New Roman;
}
	QPlainTextEdit#edit{
		border: 1px solid grey;
		border-radius:4px;
		padding: 1px 5px 1px 3px;
		background-clip: border;
		background-color: #FFFFFF;
		color: rgb(113, 113, 113);
		font: 14pt Helvetica;
}
	QTableWidget#small{
		border: 1px solid grey;
		border-radius:4px;
		background-clip: border;
		background-color: #F3F2EE;
		color: #000000;
		font: 14pt Times New Roman;
}
	QLineEdit{
		border-radius:4px;
		border: 1px solid gray;
		background-color: #FFFFFF;
}
	QTextEdit{
		border: 1px grey;
		border-radius:4px;
		padding: 1px 5px 1px 3px;
		background-clip: border;
		background-color: #F3F2EE;
		color: #000000;
		font: 14pt;
}
	QListWidget{
		border: 1px grey;
		border-radius:4px;
		padding: 1px 5px 1px 3px;
		background-clip: border;
		background-color: #F3F2EE;
		color: #000000;
		font: 14pt;
}
'''

app = QApplication(sys.argv)
theme_observer = ThemeObserver()
theme_observer.initWithApp_(app)
theme_change(app)

install_theme_observer(app)

if __name__ == "__main__":
    SINGLETON = "com.ryanthehito.raspberry.singleton"

    def other_instance_running():
        s = QLocalSocket()
        s.connectToServer(SINGLETON)
        ok = s.waitForConnected(100)
        s.close()
        return ok

    if other_instance_running():
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    lang_file = RASPBERRY_CONFIG / ".raspberry_lang"
    if EDITION == "pro":
        if lang_file.exists():
            lang = lang_file.read_text(encoding="utf-8").strip()
        else:
            lang = "system"
        load_translation(app, lang)


    win = None

    class _DockClickDelegate(NSObject):
        def applicationShouldHandleReopen_hasVisibleWindows_(self, app, flag):
            if win is not None:
                QTimer.singleShot(0, win.show_main_window)
            return False

    dock_delegate = _DockClickDelegate.alloc().init()
    NSApp.setDelegate_(dock_delegate)

    indexing_dialog = IndexingDialog()
    indexing_dialog.show()
    app.processEvents()

    def bring_main_window_to_front():
        pass

    _server = QLocalServer()
    QLocalServer.removeServer(SINGLETON)
    _server.listen(SINGLETON)
    _server.newConnection.connect(lambda: bring_main_window_to_front())

    def on_index_finished(apps):
        indexing_dialog.close()
        permission = PermissionInfoWidget()
        permission.first_show_window()
        global win
        win = LaunchpadWindow(apps)
        win.setAutoFillBackground(True)
        p = win.palette()
        p.setColor(win.backgroundRole(), QColor("#ECECEC"))
        win.setPalette(p)
        win.hide()
        app.setStyleSheet(style_sheet_ori)

    index_worker = AppIndexWorker()
    index_worker.finished.connect(on_index_finished)
    index_worker.start()

    sys.exit(app.exec())
