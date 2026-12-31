import json
import os
import sys

from PySide6.QtCore import QIODevice, QLocale, QProcess, QSaveFile, QSettings, Qt, QTimer, QTranslator, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from displays import CAGE_DEFAULT, CAGE_FILE, automatic, choices, displays, normalize_resolution, saved_resolution
from backend import (
    CONFIG, HERE, KEYS, PROFILES, VULKAN, WAYDROID, external_gpu, gpu_devices, gpu_label,
    gpu_outputs, gpu_settings, gpu_plan, resolve_gpu, read_profile,
    set_language, tr,
)


REGISTRATION_URL = QUrl("https://www.google.com/android/uncertified/")
CUSTOM_PROFILE = "Custom properties"
CONTROL_RESULTS = {
    "restart-container": "Container service restarted",
    "session-start": "Session started",
    "session-stop": "Session stopped",
}


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.translatable = []
        self.settings = QSettings("Waydroid", "waydroid-settings")
        self.qt_translator = QTranslator(self)
        choice = self.settings.value("language", "auto")
        if choice not in ("en", "ru", "auto"):
            choice = "auto"
        self.load_language(choice)
        self.setWindowTitle(tr("Waydroid Settings"))
        self.setWindowIcon(QIcon(str(HERE / "waydroid-settings.png")))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(790, 560)
        self.process = None
        self.original = None

        tabs = QTabWidget()
        self.controls = self.control_page()
        tabs.addTab(self.controls, tr("Controls"))
        self.graphics = self.gpu_page()
        tabs.addTab(self.graphics, "GPU")
        tabs.addTab(self.gsf_page(), "GSF ID")
        tabs.addTab(self.profile_page(), tr("Device profile"))
        tabs.addTab(self.game_mode_page(), tr("Game Mode"))
        self.language = QComboBox()
        self.language.addItem(tr("System default"), "auto")
        self.language.addItem("English", "en")
        self.language.addItem("Русский", "ru")
        self.language.setCurrentIndex(self.language.findData(choice))
        self.language.setAccessibleName(tr("Language"))
        self.language.setToolTip(tr("Language"))
        self.language.currentIndexChanged.connect(self.change_language)
        tabs.setCornerWidget(self.language)
        self.setCentralWidget(tabs)
        self.statusBar().showMessage(tr("Ready"))
        self.reload_profile()
        tabs.currentChanged.connect(self.refresh_status)
        tabs.currentChanged.connect(lambda index: self.reload_displays() if index == 4 else None)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_status)
        self.timer.start(5000)
        self.refresh_status()

    def text_widget(self, widget_type, source):
        widget = widget_type(tr(source))
        self.translatable.append((widget, source))
        return widget

    def change_language(self):
        choice = self.language.currentData()
        self.settings.setValue("language", choice)
        self.settings.sync()
        self.load_language(choice)
        self.setWindowTitle(tr("Waydroid Settings"))
        self.language.setItemText(0, tr("System default"))
        self.language.setAccessibleName(tr("Language"))
        self.language.setToolTip(tr("Language"))
        tabs = self.centralWidget()
        tabs.setTabText(0, tr("Controls"))
        tabs.setTabText(3, tr("Device profile"))
        tabs.setTabText(4, tr("Game Mode"))
        for widget, source in self.translatable:
            widget.setText(tr(source))
        self.identifier.setPlaceholderText(tr("Click Get GSF ID"))
        self.properties.setHorizontalHeaderLabels([tr("Property"), tr("Value")])
        self.profile.setItemText(len(PROFILES), tr(CUSTOM_PROFILE))
        if self.original is None:
            self.active_profile.setText(tr("Waydroid configuration unavailable"))
        else:
            self.active_profile.setText(self.profile.itemText(self.profile_index(self.original)))
        self.reload_gpu()
        self.reload_displays()
        self.service.setText(tr("Container service · checking…"))
        self.session.setText(tr("Android session · checking…"))
        self.refresh_status()
        self.statusBar().showMessage(tr("Ready") if self.settings.status() == QSettings.Status.NoError
                                     else tr("Settings could not be saved."))

    def load_language(self, choice):
        if choice == "auto":
            languages = QLocale.system().uiLanguages()
            choice = "ru" if languages and languages[0].split("-")[0] == "ru" else "en"
        self.language_code = choice
        set_language(choice)
        app = QApplication.instance()
        app.removeTranslator(self.qt_translator)
        if choice == "ru" and self.qt_translator.load(str(HERE / "qtbase_ru.qm")):
            app.installTranslator(self.qt_translator)
        app.setApplicationDisplayName(tr("Waydroid Settings"))

    def game_mode_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.resolution = QComboBox()
        self.resolution.setEditable(True)
        self.resolution.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.resolution.setMinimumContentsLength(24)
        self.resolution.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        label = self.text_widget(QLabel, "Cage resolution")
        label.setBuddy(self.resolution)
        inputs = QHBoxLayout()
        inputs.addWidget(self.resolution, 1)
        refresh = self.text_widget(QPushButton, "Reload")
        refresh.clicked.connect(lambda: self.reload_displays())
        inputs.addWidget(refresh)
        form.addRow(label, inputs)
        layout.addLayout(form)
        hint = self.text_widget(QLabel,
            "Choose a display mode or enter width × height in pixels. Automatic uses the active display when "
            "you launch Waydroid in Game Mode. If several displays are active, external displays take priority."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.auto_preview = QLabel()
        self.auto_preview.setWordWrap(True)
        layout.addWidget(self.auto_preview)
        override = self.text_widget(QLabel, "WAYDROID_RES in Steam launch options overrides this setting.")
        override.setWordWrap(True)
        layout.addWidget(override)
        layout.addStretch()
        row = QHBoxLayout()
        reset = self.text_widget(QPushButton, "Default (1280×800)")
        reset.clicked.connect(lambda: self.select_resolution(CAGE_DEFAULT))
        row.addWidget(reset)
        row.addStretch()
        self.save_resolution = self.text_widget(QPushButton, "Save resolution")
        self.save_resolution.clicked.connect(self.save_game_mode)
        row.addWidget(self.save_resolution)
        layout.addLayout(row)
        self.saved_resolution = saved_resolution()
        self.resolution.currentTextChanged.connect(self.resolution_changed)
        self.fill_resolutions([], self.saved_resolution or CAGE_DEFAULT)
        return page

    def resolution_value(self):
        text = self.resolution.currentText()
        index = self.resolution.findText(text)
        if index >= 0:
            return self.resolution.itemData(index)
        return normalize_resolution(text)

    def select_resolution(self, mode):
        index = self.resolution.findData(mode)
        if index >= 0:
            self.resolution.setCurrentIndex(index)
            self.resolution.setEditText(self.resolution.itemText(index))
        else:
            self.resolution.setEditText(mode)

    def fill_resolutions(self, outputs, value):
        self.resolution.blockSignals(True)
        self.resolution.clear()
        self.resolution.addItem(tr("Automatic"), "auto")
        for mode, names in choices(outputs).items():
            text = mode
            if names:
                text += " · " + tr("Native for {0}").format(", ".join(names))
            self.resolution.addItem(text, mode)
        self.select_resolution(value)
        self.resolution.blockSignals(False)
        self.resolution_changed()
        self.auto_preview.setText(tr("Automatic now · {0}").format(automatic(outputs)))

    def reload_displays(self):
        value = self.resolution_value() or self.resolution.currentText()
        self.fill_resolutions(displays(), value)

    def resolution_changed(self):
        self.save_resolution.setEnabled(self.resolution_value() != self.saved_resolution
                                        or self.saved_resolution is None)

    def save_game_mode(self):
        mode = self.resolution_value()
        if not mode:
            self.error(tr("Enter a resolution from 320×240 to 7680×4320, for example 1920×1200."))
            return
        try:
            CAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
            file = QSaveFile(str(CAGE_FILE))
            data = (mode + "\n").encode()
            if (not file.open(QIODevice.OpenModeFlag.WriteOnly)
                    or file.write(data) != len(data) or not file.commit()):
                raise OSError(file.errorString())
        except OSError as error:
            self.error(tr("Settings could not be saved.") + " " + str(error))
            return
        self.saved_resolution = mode
        self.select_resolution(mode)
        self.resolution_changed()
        self.statusBar().showMessage(tr("Saved for the next Game Mode launch · {0}").format(self.resolution.currentText()), 6000)

    def control_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.service = QLabel(tr("Container service · checking…"))
        layout.addWidget(self.service)
        restart = self.text_widget(QPushButton, "Restart service")
        restart.clicked.connect(lambda: self.confirm_control("restart-container"))
        layout.addWidget(restart, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(16)
        self.session = QLabel(tr("Android session · checking…"))
        layout.addWidget(self.session)
        row = QHBoxLayout()
        self.start = self.text_widget(QPushButton, "Start session")
        self.start.clicked.connect(lambda: self.request("session-start"))
        self.stop = self.text_widget(QPushButton, "Stop session")
        self.stop.clicked.connect(lambda: self.confirm_control("session-stop"))
        for button in (self.start, self.stop):
            button.setEnabled(False)
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(self.text_widget(QLabel,
            "The session runs in the background and stays active when you close Settings."
        ))
        layout.addStretch()
        self.probe = QProcess(self)
        self.probe.finished.connect(self.show_status)
        return page

    def refresh_status(self):
        if (self.centralWidget().currentWidget() == self.controls and self.process is None
                and self.probe.state() == QProcess.ProcessState.NotRunning):
            self.probe.start(sys.executable, ["-I", str(HERE / "backend.py"), "status"])

    def show_status(self):
        try:
            data = json.loads(bytes(self.probe.readAllStandardOutput()))
        except ValueError:
            data = {}
        service = data.get("service")
        session = data.get("session")
        states = {"active": tr("active"), "inactive": tr("inactive"), "failed": tr("failed"),
                  "activating": tr("starting"), "deactivating": tr("stopping"),
                  "RUNNING": tr("running"), "STOPPED": tr("stopped")}
        self.service.setText(tr("Container service · ") + states.get(service, tr("unknown")))
        self.session.setText(tr("Android session · ") + states.get(session, tr("unknown")))
        self.start.setEnabled(session == "STOPPED")
        self.stop.setEnabled(session == "RUNNING")

    def confirm_control(self, action):
        title = tr("Restart the container service?") if action == "restart-container" else tr("Stop the session?")
        answer = QMessageBox.question(
            self, title, tr("Android apps will close. Save your changes before continuing."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.request(action)

    def gpu_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.gpu_current = QLabel()
        self.gpu_current.setWordWrap(True)
        self.gpu_current.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.text_widget(QLabel, "Configured"), self.gpu_current)
        self.gpu = QComboBox()
        form.addRow(self.text_widget(QLabel, "Android GPU"), self.gpu)
        layout.addLayout(form)
        self.gpu_info = QLabel()
        self.gpu_info.setWordWrap(True)
        layout.addWidget(self.gpu_info)
        note = self.text_widget(QLabel,
            "This setting applies to Desktop and Game Mode. Automatic selection uses the first available "
            "device when configuring Waydroid. After connecting or disconnecting an external GPU, reload "
            "the list and apply your selection again."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        row = QHBoxLayout()
        reload_gpu = self.text_widget(QPushButton, "Reload")
        reload_gpu.clicked.connect(self.reload_gpu)
        row.addWidget(reload_gpu)
        renderer = self.text_widget(QPushButton, "Check Android renderer")
        renderer.clicked.connect(lambda: self.request("renderer"))
        row.addWidget(renderer)
        usage = self.text_widget(QPushButton, "GPU usage")
        usage.clicked.connect(lambda: self.request("gpu-usage"))
        row.addWidget(usage)
        row.addStretch()
        self.gpu_apply = self.text_widget(QPushButton, "Apply GPU")
        self.gpu_apply.clicked.connect(self.apply_gpu)
        row.addWidget(self.gpu_apply)
        layout.addLayout(row)
        self.gpu.currentIndexChanged.connect(self.update_gpu)
        self.reload_gpu()
        return page

    def show_gpu_usage(self, rows):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("GPU usage"))
        dialog.resize(780, 410)
        layout = QVBoxLayout(dialog)
        devices = gpu_devices()
        labels = {device[1]: gpu_label(node, device) for node, device in devices.items()}
        for label in labels.values():
            layout.addWidget(QLabel(label))
        nodes = {device[1]: os.path.basename(node) for node, device in devices.items()}
        table = QTableWidget(len(rows), 6)
        table.setHorizontalHeaderLabels([tr("System"), tr("Process"), "PID", "GPU", "GFX %", "VRAM MiB"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for index, row in enumerate(rows):
            values = ("Android" if row["android"] else "SteamOS", row["name"], str(row["pid"]),
                      nodes.get(row["slot"], row["slot"]), f"{row['gfx']:.1f}",
                      "—" if row["vram"] is None else f"{row['vram'] / 1024:.1f}")
            for col, value in enumerate(values):
                table.setItem(index, col, QTableWidgetItem(value))
        layout.addWidget(table)
        if not any(row["android"] for row in rows):
            layout.addWidget(QLabel(tr("No Android graphics counters found.")))
        note = QLabel(tr("GFX shows graphics engine time over 3 seconds. Process counters may overlap."))
        note.setWordWrap(True)
        layout.addWidget(note)
        close = QPushButton(tr("Close"))
        close.clicked.connect(dialog.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.exec()

    def reload_gpu(self):
        self.devices = gpu_devices()
        self.gpu.clear()
        self.gpu.addItem(tr("Automatic"), "")
        for node, device in self.devices.items():
            self.gpu.addItem(gpu_label(node, device), node)
        try:
            cfg = CONFIG.read_text()
            self.saved_gpu = gpu_settings(cfg)
        except (OSError, ValueError) as error:
            self.gpu_current.setText(str(error))
            self.gpu.setEnabled(False)
            self.gpu_apply.setEnabled(False)
            return
        self.gpu.setEnabled(True)
        try:
            resolved = resolve_gpu(cfg, self.devices) if self.saved_gpu else ""
            index = self.gpu.findData(resolved)
            self.gpu_current.setText(self.gpu.itemText(index))
        except (OSError, ValueError) as error:
            # Render nodes can be reassigned.
            self.gpu_current.setText(str(error))
            self.gpu.addItem(tr("Select a GPU"), None)
            index = self.gpu.count() - 1
        self.gpu.setCurrentIndex(index)
        self.update_gpu()

    def update_gpu(self):
        if self.gpu.currentData() is None:
            self.gpu_apply.setEnabled(False)
            self.gpu_info.setText(tr("Select a GPU"))
            return
        node = self.gpu.currentData() or next(iter(self.devices), "")
        device = self.devices.get(node)
        self.gpu_apply.setEnabled(bool(device and device[0] in VULKAN))
        if not device:
            self.gpu_info.setText(tr("GPU unavailable. Check the connection and click Reload."))
        elif device[0] not in VULKAN:
            self.gpu_info.setText(tr("This SteamOS configuration does not support the {0} driver.").format(device[0]))
        else:
            info = tr("Selected device · {0} · {1} · Mesa / GBM").format(node, device[0])
            if external_gpu(node):
                info += "\n" + self.egpu_notice(node)
            self.gpu_info.setText(info)

    @staticmethod
    def egpu_notice(node):
        outputs = gpu_outputs(node)
        notice = tr("Stop Android before disconnecting the eGPU. Applying the selection does not start Android.")
        if outputs:
            notice += "\n" + tr("If the eGPU disconnects, these displays will lose their signal: {0}").format(
                ", ".join(outputs))
        return notice

    def apply_gpu(self):
        selection = self.gpu.currentData()
        node = selection or next(iter(self.devices))
        message = tr(
            "Android will use {0}. Changing settings restarts the container service. Save your work in "
            "Android apps. You can start the session again from the Controls tab."
        ).format(gpu_label(node, self.devices[node]))
        if external_gpu(node):
            message += "\n\n" + self.egpu_notice(node)
        answer = QMessageBox.question(
            self, tr("Apply GPU selection?"), message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.request("gpu", {
                "device": selection, "identity": self.devices[node], "expected": self.saved_gpu,
                "display": os.environ.get("WAYLAND_DISPLAY"),
            })

    def gsf_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        instructions = self.text_widget(QLabel,
            "Get the GSF ID from a running Waydroid session and paste it into the Google form."
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        self.identifier = QLineEdit()
        self.identifier.setReadOnly(True)
        self.identifier.setPlaceholderText(tr("Click Get GSF ID"))
        self.identifier.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        layout.addWidget(self.identifier)

        row = QHBoxLayout()
        self.retrieve = self.text_widget(QPushButton, "Get GSF ID")
        self.retrieve.clicked.connect(lambda: self.request("gsf"))
        row.addWidget(self.retrieve)
        self.copy = self.text_widget(QPushButton, "Copy ID")
        self.copy.setEnabled(False)
        self.copy.clicked.connect(self.copy_id)
        row.addWidget(self.copy)
        registration = self.text_widget(QPushButton, "Open registration page")
        registration.clicked.connect(self.open_registration)
        row.addWidget(registration)
        row.addStretch()
        layout.addLayout(row)
        self.clear_play = self.text_widget(QPushButton, "Clear Google Play data")
        self.clear_play.clicked.connect(self.confirm_clear_play_data)
        layout.addWidget(self.clear_play, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return page

    def profile_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.active_profile = QLabel()
        form.addRow(self.text_widget(QLabel, "Configured"), self.active_profile)
        self.profile = QComboBox()
        for profile in PROFILES:
            self.profile.addItem(profile["name"])
        self.profile.addItem(tr(CUSTOM_PROFILE))
        self.profile.currentIndexChanged.connect(self.choose_profile)
        form.addRow(self.text_widget(QLabel, "Profile"), self.profile)
        layout.addLayout(form)

        self.properties = QTableWidget(len(KEYS), 2)
        self.properties.setHorizontalHeaderLabels([tr("Property"), tr("Value")])
        self.properties.verticalHeader().hide()
        self.properties.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.properties.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.properties.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        for row, key in enumerate(KEYS):
            label = QTableWidgetItem(key)
            label.setFlags(label.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.properties.setItem(row, 0, label)
            value = QTableWidgetItem("")
            value.setFont(fixed_font)
            self.properties.setItem(row, 1, value)
        self.properties.itemChanged.connect(self.changed_property)
        layout.addWidget(self.properties, 1)

        note = self.text_widget(QLabel,
            "Leave a field blank to restore its system value. Applying changes requires restarting "
            "Waydroid."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        self.reload = self.text_widget(QPushButton, "Reload")
        self.reload.clicked.connect(self.reload_profile)
        row.addWidget(self.reload)
        row.addStretch()
        self.apply = self.text_widget(QPushButton, "Apply profile")
        self.apply.clicked.connect(self.apply_profile)
        row.addWidget(self.apply)
        layout.addLayout(row)
        return page

    @staticmethod
    def profile_index(values):
        for index, profile in enumerate(PROFILES):
            if profile["properties"] == values:
                return index
        return len(PROFILES)

    def set_properties(self, values):
        self.properties.blockSignals(True)
        for index, key in enumerate(KEYS):
            self.properties.item(index, 1).setText(values[key])
        self.properties.blockSignals(False)

    def reload_profile(self):
        try:
            self.original = read_profile()
        except OSError as error:
            self.active_profile.setText(tr("Waydroid configuration unavailable"))
            self.apply.setEnabled(False)
            self.statusBar().showMessage(str(error))
            return
        index = self.profile_index(self.original)
        self.active_profile.setText(self.profile.itemText(index))
        self.profile.blockSignals(True)
        self.profile.setCurrentIndex(index)
        self.profile.blockSignals(False)
        self.set_properties(self.original)
        self.apply.setEnabled(self.process is None)

    def choose_profile(self, index):
        if 0 <= index < len(PROFILES):
            self.set_properties(PROFILES[index]["properties"])

    def changed_property(self, _item):
        self.profile.blockSignals(True)
        self.profile.setCurrentIndex(len(PROFILES))
        self.profile.blockSignals(False)

    def copy_id(self):
        QApplication.clipboard().setText(self.identifier.text())
        self.statusBar().showMessage(tr("GSF ID copied"), 3000)

    def open_registration(self):
        if not QDesktopServices.openUrl(REGISTRATION_URL):
            self.error(tr("Could not open the browser. URL: ") + REGISTRATION_URL.toString())

    def confirm_clear_play_data(self):
        answer = QMessageBox.question(
            self, tr("Clear Google Play data?"),
            tr(
                "This clears Google Play services and Play Store data inside Waydroid. Local settings will be "
                "reset and you may need to sign in again."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.request("clear-play-data")

    def error(self, message):
        self.statusBar().showMessage(message.splitlines()[0])
        QMessageBox.warning(self, tr("Waydroid Settings"), message)

    def apply_profile(self):
        if self.original is None:
            return
        values = {key: self.properties.item(index, 1).text() for index, key in enumerate(KEYS)}
        answer = QMessageBox.question(
            self, tr("Apply device profile?"),
            tr("Waydroid will start or restart. Save your progress in Android apps."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.request("apply", {
                "properties": values, "expected": self.original, "display": os.environ.get("WAYLAND_DISPLAY"),
            })

    def gpu_prompt(self, game=False):
        while True:
            try:
                gpu_plan()
                return True
            except (OSError, RuntimeError, ValueError) as error:
                message = str(error)
            box = QMessageBox(self if self.isVisible() else None)
            box.setWindowTitle(tr("Waydroid GPU"))
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setText(message)
            if game:
                box.setInformativeText(tr("Check the GPU in Desktop Mode. Returning to Steam."))
                box.setStandardButtons(QMessageBox.StandardButton.Ok)
                QTimer.singleShot(8000, box.accept)
                box.exec()
                return False
            retry = box.addButton(tr("Retry"), QMessageBox.ButtonRole.AcceptRole)
            settings = box.addButton(tr("GPU Settings"), QMessageBox.ButtonRole.ActionRole)
            box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() == retry:
                continue
            if box.clickedButton() == settings:
                if self.isVisible():
                    self.reload_gpu()
                    self.centralWidget().setCurrentWidget(self.graphics)
                else:
                    QProcess.startDetached("waydroid-settings", ["--gpu"])
            return False

    def request(self, action, payload=None):
        if self.process is not None:
            return
        if action in ("session-start", "apply") and not self.gpu_prompt():
            return
        self.retrieve.setEnabled(False)
        self.clear_play.setEnabled(False)
        self.reload.setEnabled(False)
        self.apply.setEnabled(False)
        self.language.setEnabled(False)
        self.graphics.setEnabled(False)
        self.controls.setEnabled(False)
        if self.probe.state() != QProcess.ProcessState.NotRunning:
            self.probe.kill()
        user_session = action in ("session-start", "session-stop")
        self.statusBar().showMessage(tr("Changing session state…") if user_session else tr("Waiting for authorization…"))
        self.buffer = b""
        self.final_message = None

        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        if payload is not None:
            self.process.started.connect(lambda: self.send_payload(payload))
        command = [sys.executable, "-I", str(HERE / "backend.py"), action, self.language_code]
        if not user_session:
            command.insert(0, "/usr/bin/pkexec")
        self.process.start(command[0], command[1:])

    def send_payload(self, payload):
        self.process.write(json.dumps(payload).encode())
        self.process.closeWriteChannel()

    def read_output(self):
        if self.process is None:
            return
        self.buffer += bytes(self.process.readAllStandardOutput())
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            try:
                message = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if message.get("phase") == "start":
                self.handle_message(message)
            else:
                self.final_message = message

    def handle_message(self, message):
        if message.get("phase") == "start":
            self.statusBar().showMessage(tr("Starting Android and checking properties…"))
            started, _ = QProcess.startDetached(WAYDROID, ["show-full-ui"])
            if not started:
                self.statusBar().showMessage(tr("Could not open Android"))
        elif "error" in message:
            self.error(message["error"])
        elif message.get("result") in CONTROL_RESULTS:
            self.reload_gpu()
            self.statusBar().showMessage(tr(CONTROL_RESULTS[message["result"]]))
        elif message.get("result") == "renderer":
            self.statusBar().showMessage(tr("Ready"))
            QMessageBox.information(self, "SurfaceFlinger · OpenGL ES", message["renderer"])
        elif message.get("result") == "gpu-usage":
            self.statusBar().showMessage(tr("Ready"))
            self.show_gpu_usage(message["rows"])
        elif message.get("result") == "gpu":
            self.reload_gpu()
            if not message["changed"]:
                self.statusBar().showMessage(tr("This GPU is already configured. The service is still running."))
                return
            self.statusBar().showMessage(tr("GPU settings saved"))
            QMessageBox.information(self, tr("GPU selection"), tr("Service restarted."))
        elif message.get("result") == "gsf":
            self.identifier.setText(message["identifier"])
            self.copy.setEnabled(True)
            self.statusBar().showMessage(tr("GSF ID retrieved"))
        elif message.get("result") == "play-data":
            cleared = message["cleared"]
            failed = message["failed"]
            details = []
            if failed:
                details.extend([tr("Failed to clear data:"), *failed])
            if cleared:
                details.append(tr("Cleared data: ") + ", ".join(cleared))
            if failed:
                self.error("\n".join(details))
            else:
                self.statusBar().showMessage(tr("Google Play data cleared"))
                QMessageBox.information(self, tr("Google Play data cleanup"), "\n".join(details))
        elif message.get("result") == "applied":
            self.reload_profile()
            details = []
            if message.get("warning"):
                details.insert(0, message["warning"])
            if message.get("mismatched"):
                details.insert(0, tr("Android reports different values for: ") + ", ".join(message["mismatched"]))
            if message.get("model"):
                details.insert(0, tr("Android model: {0}").format(message['model']))
            self.statusBar().showMessage(tr("Profile saved"))
            if details:
                QMessageBox.information(self, tr("Device profile result"), "\n\n".join(details))

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.finish_request()
            self.error(tr("Could not start the Waydroid settings helper."))

    def finished(self, exit_code, _status):
        if self.process is None:
            return
        self.read_output()
        stderr = bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
        message = self.final_message
        self.finish_request()
        if message is not None:
            self.handle_message(message)
        else:
            self.error(tr("Authorization canceled.") if exit_code == 126 else
                       stderr or tr("The helper exited without returning a result."))

    def finish_request(self):
        process = self.process
        self.process = None
        process.deleteLater()
        self.language.setEnabled(True)
        self.graphics.setEnabled(True)
        self.controls.setEnabled(True)
        self.start.setEnabled(False)
        self.stop.setEnabled(False)
        self.refresh_status()
        self.retrieve.setEnabled(True)
        self.clear_play.setEnabled(True)
        self.reload.setEnabled(True)
        self.apply.setEnabled(self.original is not None)

    def closeEvent(self, event):
        if self.process is not None:
            event.ignore()
        else:
            self.timer.stop()
            if self.probe.state() != QProcess.ProcessState.NotRunning:
                self.probe.kill()
                self.probe.waitForFinished(1000)
            super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Waydroid Settings")
    app.setDesktopFileName("waydroid-settings")
    window = Window()
    if "--gpu-prompt" in sys.argv or "--gpu-game" in sys.argv:
        return 0 if window.gpu_prompt("--gpu-game" in sys.argv) else 1
    if "--gpu" in sys.argv:
        window.centralWidget().setCurrentWidget(window.graphics)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
