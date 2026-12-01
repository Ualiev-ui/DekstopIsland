import ctypes
import os
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import ( # type: ignore
    QEasingCurve,
    QPropertyAnimation,
    QRect,
    QStandardPaths,
    QTimer,
    Qt,
    QUrl,
)
from PySide6.QtGui import ( # type: ignore
    QAction,
    QColor,
    QDesktopServices,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import ( # type: ignore
    QApplication,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


def battery_text():
    if os.name != "nt":
        return "—"

    class Power(ctypes.Structure):
        _fields_ = [
            ("ac", ctypes.c_ubyte),
            ("flags", ctypes.c_ubyte),
            ("percent", ctypes.c_ubyte),
            ("reserved", ctypes.c_ubyte),
            ("remaining", ctypes.c_uint32),
            ("full", ctypes.c_uint32),
        ]

    power = Power()

    if not ctypes.windll.kernel32.GetSystemPowerStatus(
        ctypes.byref(power)
    ):
        return "—"

    if power.flags != 255 and power.flags & 128:
        return "От сети"

    if power.percent == 255:
        return "—"

    suffix = " ⚡" if power.ac == 1 else ""
    return f"{power.percent}%{suffix}"


class Island(QWidget):
    def __init__(self):
        super().__init__()

        self.expanded = False
        self.remaining = 25 * 60
        self.focus_running = False
        self.battery = battery_text()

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
                font-family: "Segoe UI";
                font-size: 12px;
                color: #f5f5f7;
            }

            QFrame#tile {
                background: #242429;
                border: 1px solid #2c2c32;
                border-radius: 21px;
            }

            QLabel {
                background: transparent;
                border: none;
            }

            QLabel#muted {
                color: #a0a0aa;
                font-size: 11px;
            }

            QLabel#large {
                font-size: 42px;
                font-weight: 600;
            }

            QLabel#title {
                font-size: 17px;
                font-weight: 600;
            }

            QPushButton {
                background: #34343c;
                border: none;
                border-radius: 13px;
                padding: 9px 12px;
            }

            QPushButton:hover {
                background: #494952;
            }

            QPushButton:pressed {
                background: #62626d;
            }

            QPushButton#header {
                background: transparent;
                font-size: 12px;
                font-weight: 600;
                padding: 0;
            }

            QPushButton#nav {
                background: transparent;
                color: #aaaab4;
                padding: 8px 12px;
            }

            QPushButton#nav:checked {
                background: #f1f1f4;
                color: #151518;
            }

            QPushButton#primary {
                background: #f4f4f6;
                color: #17171b;
                font-weight: 600;
            }

            QTextEdit {
                background: #303037;
                color: #f5f5f7;
                border: 1px solid #41414a;
                border-radius: 12px;
                padding: 10px;
                selection-background-color: #65518d;
            }
        """)

        self.header = QPushButton(self)
        self.header.setObjectName("header")
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.clicked.connect(self.toggle)

        self.body = QWidget(self)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(12)

        navigation = QHBoxLayout()
        navigation.setSpacing(5)

        self.stack = QStackedWidget()
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)

        tabs = [
            ("⌂  Главная", self.home_page),
            ("♫  Музыка", self.music_page),
            ("◷  Фокус", self.focus_page),
            ("✎  Заметки", self.notes_page),
        ]

        for index, (name, factory) in enumerate(tabs):
            button = QPushButton(name)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, i=index:
                self.stack.setCurrentIndex(i)
            )

            self.tab_group.addButton(button, index)
            navigation.addWidget(button)
            self.stack.addWidget(factory())

            if index == 0:
                button.setChecked(True)

        navigation.addStretch()
        body_layout.addLayout(navigation)
        body_layout.addWidget(self.stack, 1)

        self.body.hide()

        self.animation = QPropertyAnimation(self, b"geometry")
        self.animation.setDuration(260)
        self.animation.setEasingCurve(
            QEasingCurve.Type.OutCubic
        )
        self.animation.finished.connect(
            self.animation_finished
        )

        self.setup_tray()

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.tick)
        self.clock_timer.start(1000)

        self.battery_timer = QTimer(self)
        self.battery_timer.timeout.connect(self.refresh_battery)
        self.battery_timer.start(15000)

        self.focus_timer = QTimer(self)
        self.focus_timer.timeout.connect(self.focus_tick)
        self.focus_timer.start(1000)

        self.tick()
        self.setGeometry(self.target_rect())

        QApplication.instance().primaryScreenChanged.connect(
            lambda screen: self.reposition()
        )

    def label(self, text, style=""):
        label = QLabel(text)
        label.setWordWrap(True)
        if style:
            label.setObjectName(style)
        return label

    def button(self, text, callback, primary=False):
        button = QPushButton(text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)

        if primary:
            button.setObjectName("primary")

        button.clicked.connect(
            lambda checked=False: callback()
        )
        return button

    def tile(self, title):
        frame = QFrame()
        frame.setObjectName("tile")

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(self.label(title, "muted"))

        return frame, layout

    def home_page(self):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(12)

        clock_card, clock_layout = self.tile("СЕГОДНЯ")
        self.home_clock = self.label("", "large")
        self.home_date = self.label("", "muted")
        clock_layout.addWidget(self.home_clock)
        clock_layout.addWidget(self.home_date)
        clock_layout.addStretch()

        status_card, status_layout = self.tile("НОУТБУК")
        self.power_label = self.label("", "title")
        status_layout.addWidget(self.power_label)
        status_layout.addWidget(
            self.label("Windows · Desktop Island", "muted")
        )
        status_layout.addStretch()

        tools_card, tools_layout = self.tile("БЫСТРЫЕ ДЕЙСТВИЯ")
        row = QHBoxLayout()
        row.addWidget(self.button(
            "Wi-Fi",
            lambda: self.open_url("ms-settings:network-wifi"),
        ))
        row.addWidget(self.button(
            "Bluetooth",
            lambda: self.open_url("ms-settings:bluetooth"),
        ))
        row.addWidget(self.button(
            "Экран",
            lambda: self.open_url("ms-settings:display"),
        ))
        row.addWidget(self.button(
            "Звук",
            lambda: self.open_url("ms-settings:sound"),
        ))
        tools_layout.addLayout(row)

        grid.addWidget(clock_card, 0, 0)
        grid.addWidget(status_card, 0, 1)
        grid.addWidget(tools_card, 1, 0, 1, 2)

        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        return page

    def music_page(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        player, controls = self.tile("УПРАВЛЕНИЕ МУЗЫКОЙ")
        controls.addWidget(
            self.label("♫", "large"),
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        controls.addWidget(
            self.label("Откройте музыку в своём плеере", "title")
        )

        row = QHBoxLayout()
        row.addWidget(self.button(
            "⏮", lambda: self.media_key(0xB1)
        ))
        row.addWidget(self.button(
            "⏯", lambda: self.media_key(0xB3), True
        ))
        row.addWidget(self.button(
            "⏭", lambda: self.media_key(0xB0)
        ))
        controls.addLayout(row)

        volume = QHBoxLayout()
        volume.addWidget(self.button(
            "Тише", lambda: self.media_key(0xAE)
        ))
        volume.addWidget(self.button(
            "Без звука", lambda: self.media_key(0xAD)
        ))
        volume.addWidget(self.button(
            "Громче", lambda: self.media_key(0xAF)
        ))
        controls.addLayout(volume)

        info, info_layout = self.tile("О ПЛЕЕРЕ")
        info_layout.addWidget(self.label(
            "Кнопки работают как мультимедийные "
            "клавиши Windows."
        ))
        info_layout.addWidget(self.label(
            "Обложку, название трека и прогресс "
            "воспроизведения подключим отдельно.",
            "muted",
        ))
        info_layout.addStretch()

        layout.addWidget(player, 3)
        layout.addWidget(info, 2)

        return page

    def focus_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        card, content = self.tile("ФОКУС · 25 МИНУТ")

        self.focus_display = self.label("25:00", "large")
        self.focus_display.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        content.addWidget(self.focus_display)

        row = QHBoxLayout()
        self.focus_button = self.button(
            "Старт", self.toggle_focus, True
        )
        row.addWidget(self.focus_button)
        row.addWidget(self.button("Сброс", self.reset_focus))
        content.addLayout(row)

        content.addWidget(self.label(
            "Таймер приостанавливается, когда ноутбук спит.",
            "muted",
        ))
        layout.addWidget(card)

        return page

    def notes_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        card, content = self.tile("ЗАМЕТКИ")
        self.notes = QTextEdit()
        self.notes.setAcceptRichText(False)
        self.notes.setPlaceholderText("Напишите что-нибудь…")
        content.addWidget(self.notes)

        self.note_status = self.label(
            "Заметки сохраняются локально.", "muted"
        )
        content.addWidget(self.note_status)

        folder = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        ))
        self.notes_path = folder / "notes.txt"

        try:
            if self.notes_path.exists():
                self.notes.setPlainText(
                    self.notes_path.read_text(encoding="utf-8")
                )
        except OSError:
            self.note_status.setText("Не удалось прочитать заметки.")

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save_notes)
        self.notes.textChanged.connect(
            lambda: self.save_timer.start(600)
        )

        layout.addWidget(card)
        return page

    def save_notes(self):
        try:
            self.notes_path.parent.mkdir(
                parents=True, exist_ok=True
            )
            self.notes_path.write_text(
                self.notes.toPlainText(),
                encoding="utf-8",
            )
            self.note_status.setText("Сохранено на этом компьютере.")
        except OSError:
            self.note_status.setText("Не удалось сохранить заметки.")

    def tick(self):
        now = datetime.now()
        clock = now.strftime("%H:%M")
        arrow = "▴" if self.expanded else "▾"

        self.header.setText(
            f"◉    {clock}    •    {self.battery}    {arrow}"
        )
        self.home_clock.setText(clock)
        self.home_date.setText(now.strftime("%d.%m.%Y"))
        self.power_label.setText(f"Заряд: {self.battery}")

    def refresh_battery(self):
        self.battery = battery_text()
        self.tick()

    def toggle_focus(self):
        if self.remaining == 0:
            self.remaining = 25 * 60

        self.focus_running = not self.focus_running
        self.focus_button.setText(
            "Пауза" if self.focus_running else "Продолжить"
        )

    def reset_focus(self):
        self.focus_running = False
        self.remaining = 25 * 60
        self.focus_display.setText("25:00")
        self.focus_button.setText("Старт")

    def focus_tick(self):
        if not self.focus_running:
            return

        self.remaining = max(0, self.remaining - 1)
        minutes, seconds = divmod(self.remaining, 60)
        self.focus_display.setText(
            f"{minutes:02}:{seconds:02}"
        )

        if self.remaining == 0:
            self.focus_running = False
            self.focus_button.setText("Старт")

            if self.tray:
                self.tray.showMessage(
                    "Desktop Island",
                    "Время фокуса завершено. Можно отдохнуть.",
                )

    def target_rect(self):
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry()

        if self.expanded:
            width = min(680, area.width() - 24)
            height = 390
        else:
            width = 246
            height = 38

        return QRect(
            area.x() + (area.width() - width) // 2,
            area.y() + 8,
            width,
            height,
        )

    def toggle(self):
        self.animation.stop()
        self.expanded = not self.expanded
        self.body.hide()
        self.tick()

        self.animation.setStartValue(self.geometry())
        self.animation.setEndValue(self.target_rect())
        self.animation.start()

    def animation_finished(self):
        self.body.setVisible(self.expanded)

    def reposition(self):
        self.animation.stop()
        self.setGeometry(self.target_rect())
        self.body.setVisible(self.expanded)

    def resizeEvent(self, event):
        self.header.setGeometry(12, 4, self.width() - 24, 28)
        self.body.setGeometry(
            16, 48, self.width() - 32,
            max(0, self.height() - 64),
        )
        self.update()
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        progress = min(
            1.0,
            max(0.0, (self.height() - 38) / (390 - 38)),
        )
        radius = 19 + progress * 13

        painter.setBrush(QColor("#101013"))
        painter.setPen(QPen(QColor(255, 255, 255, 38), 1))
        painter.drawRoundedRect(
            self.rect().adjusted(1, 1, -1, -1),
            radius,
            radius,
        )

    def open_url(self, url):
        QDesktopServices.openUrl(QUrl(url))

    def media_key(self, key):
        if os.name == "nt":
            user32 = ctypes.windll.user32
            user32.keybd_event(key, 0, 0, 0)
            user32.keybd_event(key, 0, 2, 0)

    def reveal(self):
        self.reposition()
        self.show()
        self.raise_()

    def quit_app(self):
        self.save_notes()
        QApplication.instance().quit()

    def setup_tray(self):
        self.tray = None

        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        icon = self.style().standardIcon(
            QStyle.StandardPixmap.SP_ComputerIcon
        )
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Desktop Island")

        menu = QMenu(self)

        for text, callback in [
            ("Показать", self.reveal),
            ("Скрыть", self.hide),
            ("Выход", self.quit_app),
        ]:
            action = QAction(text, self)
            action.triggered.connect(callback)
            menu.addAction(action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.reveal()
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )
        self.tray.show()

    def closeEvent(self, event):
        self.quit_app()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setOrganizationName("Personal")
    app.setApplicationName("DesktopIsland")
    app.setQuitOnLastWindowClosed(False)

    island = Island()
    island.show()

    app.primaryScreenChanged.connect(
        lambda screen: island.reposition()
    )

    sys.exit(app.exec())