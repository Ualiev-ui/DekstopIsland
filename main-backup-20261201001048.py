import ctypes
import os
import sys
from datetime import datetime

from PySide6.QtCore import QProcess, QTimer, Qt, QUrl # type: ignore
from PySide6.QtGui import QAction, QDesktopServices # type: ignore
import PySide6.QtWidgets # type: ignore


def battery_text():
    if os.name != "nt":
        return "—"

    class PowerStatus(ctypes.Structure):
        _fields_ = [
            ("ac", ctypes.c_ubyte),
            ("flags", ctypes.c_ubyte),
            ("percent", ctypes.c_ubyte),
            ("reserved", ctypes.c_ubyte),
            ("remaining", ctypes.c_uint32),
            ("full", ctypes.c_uint32),
        ]

    status = PowerStatus()

    success = ctypes.windll.kernel32.GetSystemPowerStatus(
        ctypes.byref(status)
    )

    if not success:
        return "—"

    if status.flags != 255 and status.flags & 128:
        return "От сети"

    if status.percent == 255:
        return "—"

    charging = " ⚡" if status.ac == 1 else ""
    return f"{status.percent}%{charging}"


class Island(PySide6.QtWidgets.QWidget):
    def __init__(self):
        super().__init__()

        self.expanded = False

        self.setWindowTitle("Desktop Island")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        )

        self.setStyleSheet("""
            QWidget {
                color: #f4f4f7;
                font-family: "Segoe UI";
                font-size: 12px;
            }

            QWidget#card {
                background: #101014;
                border: 1px solid #34343e;
                border-radius: 20px;
            }

            QLabel {
                background: transparent;
                border: none;
            }

            QLabel#heading {
                color: #a2a2b3;
                font-size: 11px;
            }

            QPushButton {
                background: #25252e;
                border: none;
                border-radius: 10px;
                padding: 8px;
            }

            QPushButton:hover {
                background: #383844;
            }

            QPushButton:pressed {
                background: #514164;
            }

            QPushButton#header {
                background: transparent;
                padding: 0;
                font-weight: 600;
            }
        """)

        outer = PySide6.QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSizeConstraint(
            PySide6.QtWidgets.QLayout.SizeConstraint.SetNoConstraint
        )

        self.card = PySide6.QtWidgets.QWidget()
        self.card.setObjectName("card")
        outer.addWidget(self.card)

        self.card_layout = PySide6.QtWidgets.QVBoxLayout(self.card)
        self.card_layout.setContentsMargins(8, 6, 8, 6)
        self.card_layout.setSpacing(10)
        self.card_layout.setSizeConstraint(
            PySide6.QtWidgets.QLayout.SizeConstraint.SetNoConstraint
        )

        self.header = PySide6.QtWidgets.QPushButton()
        self.header.setObjectName("header")
        self.header.setFixedHeight(28)
        self.header.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.header.clicked.connect(self.toggle)

        self.card_layout.addWidget(self.header)

        self.content = PySide6.QtWidgets.QWidget()
        content_layout = PySide6.QtWidgets.QVBoxLayout(self.content)
        content_layout.setContentsMargins(4, 0, 4, 6)
        content_layout.setSpacing(9)

        music_label = PySide6.QtWidgets.QLabel("МУЗЫКА")
        music_label.setObjectName("heading")
        content_layout.addWidget(music_label)

        music_row = PySide6.QtWidgets.QHBoxLayout()
        music_row.setSpacing(6)

        self.add_button(
            music_row,
            "⏮",
            lambda: self.media_key(0xB1),
            "Предыдущий трек",
        )
        self.add_button(
            music_row,
            "⏯",
            lambda: self.media_key(0xB3),
            "Воспроизведение / пауза",
        )
        self.add_button(
            music_row,
            "⏭",
            lambda: self.media_key(0xB0),
            "Следующий трек",
        )

        content_layout.addLayout(music_row)

        apps_label = PySide6.QtWidgets.QLabel("ПРОГРАММЫ")
        apps_label.setObjectName("heading")
        content_layout.addWidget(apps_label)

        apps_row = PySide6.QtWidgets.QHBoxLayout()
        apps_row.setSpacing(6)

        self.add_button(
            apps_row,
            "Браузер",
            self.open_browser,
        )
        self.add_button(
            apps_row,
            "Блокнот",
            lambda: self.launch("notepad.exe"),
        )
        self.add_button(
            apps_row,
            "Файлы",
            lambda: self.launch("explorer.exe"),
        )

        content_layout.addLayout(apps_row)

        note = PySide6.QtWidgets.QLabel("Выход — через значок в трее")
        note.setObjectName("heading")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content_layout.addWidget(note)

        self.card_layout.addWidget(self.content)
        self.content.hide()

        self.setup_tray()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(15000)

        self.refresh()
        self.resize_panel()

        PySide6.QtWidgets.QApplication.instance().primaryScreenChanged.connect(
            lambda screen: self.place()
        )

    def add_button(self, row, text, callback, tooltip=""):
        button = PySide6.QtWidgets.QPushButton(text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)

        if tooltip:
            button.setToolTip(tooltip)

        button.clicked.connect(
            lambda checked=False: callback()
        )
        row.addWidget(button)

    def refresh(self):
        clock = datetime.now().strftime("%H:%M")
        arrow = "▴" if self.expanded else "▾"

        self.header.setText(
            f"{clock}    •    {battery_text()}    {arrow}"
        )
        self.header.setToolTip(
            datetime.now().strftime("%d.%m.%Y")
            + "\nНажмите для открытия меню"
        )

    def toggle(self):
        self.expanded = not self.expanded
        self.content.setVisible(self.expanded)

        self.refresh()
        self.resize_panel()

    def resize_panel(self):
        self.card_layout.invalidate()
        self.card_layout.activate()

        if self.expanded:
            width = max(
                360,
                self.card_layout.minimumSize().width(),
            )
            height = max(
                220,
                self.card_layout.sizeHint().height(),
            )
            self.setFixedSize(width, height)
        else:
            self.setFixedSize(246, 44)

        self.place()

    def place(self):
        screen = PySide6.QtWidgets.QApplication.primaryScreen()

        if screen is None:
            return

        area = screen.availableGeometry()

        self.move(
            area.x() + (area.width() - self.width()) // 2,
            area.y() + 8,
        )

    def reveal(self):
        self.place()
        self.show()
        self.raise_()

    def open_browser(self):
        QDesktopServices.openUrl(
            QUrl("https://www.google.com")
        )

    def launch(self, executable):
        started, _ = QProcess.startDetached(
            executable, []
        )

        if not started:
            PySide6.QtWidgets.QMessageBox.warning(
                self,
                "Desktop Island",
                "Не удалось открыть программу.",
            )

    def media_key(self, key):
        if os.name != "nt":
            return

        user32 = ctypes.windll.user32
        user32.keybd_event(key, 0, 0, 0)
        user32.keybd_event(key, 0, 2, 0)

    def setup_tray(self):
        self.tray = None

        if not PySide6.QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            return

        icon = self.style().standardIcon(
            PySide6.QtWidgets.QStyle.StandardPixmap.SP_ComputerIcon
        )

        self.tray = PySide6.QtWidgets.QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Desktop Island")

        menu = PySide6.QtWidgets.QMenu(self)

        show_action = QAction("Показать", self)
        show_action.triggered.connect(self.reveal)
        menu.addAction(show_action)

        hide_action = QAction("Скрыть", self)
        hide_action.triggered.connect(self.hide)
        menu.addAction(hide_action)

        menu.addSeparator()

        quit_action = QAction("Выход", self)
        quit_action.triggered.connect(
            PySide6.QtWidgets.QApplication.instance().quit
        )
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.tray_clicked)
        self.tray.show()

    def tray_clicked(self, reason):
        if reason == PySide6.QtWidgets.QSystemTrayIcon.ActivationReason.Trigger:
            self.reveal()

    def closeEvent(self, event):
        PySide6.QtWidgets.QApplication.instance().quit()
        event.accept()


if __name__ == "__main__":
    app = PySide6.QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    island = Island()
    island.show()

    sys.exit(app.exec())