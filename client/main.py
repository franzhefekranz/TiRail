# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""PyQt6-Oberfläche: Fahrpult, Gleisbild-Stellpult und Verwaltung."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PyQt6.QtCore import QSettings, Qt, QTimer
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QComboBox, QDockWidget, QGridLayout, QGroupBox,
                             QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
                             QPushButton, QScrollArea, QSizePolicy, QSlider, QToolBar,
                             QVBoxLayout, QWidget)

from .accessories import AccessoriesDialog, AccessoryDock
from .api import Api
from .dialogs import ItemsDialog
from .panel import PanelEditor

APP = "TiRail"
STYLE = """
QWidget { background: #15181c; color: #e6e9ec; font-size: 14px; }
QGroupBox { border: 1px solid #2e353d; border-radius: 8px; margin-top: 14px; padding: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; font-weight: bold; }
QPushButton { background: #2e353d; border: 0; border-radius: 6px; padding: 7px 12px; }
QPushButton:hover { background: #3a424b; }
QPushButton:checked { background: #3d8bfd; }
QPushButton[role="power-on"] { background: #2ea043; }
QPushButton[role="power-off"] { background: #da3633; }
QPushButton[fn="on"] { background: #d29922; color: black; }
QLineEdit, QSpinBox, QComboBox, QTableWidget { background: #1f242a; border: 1px solid #2e353d;
    border-radius: 4px; padding: 3px; }
QHeaderView::section { background: #1f242a; border: 0; padding: 4px; }
QListWidget { background: #1f242a; border: 1px solid #2e353d; }
QSlider::groove:horizontal { height: 8px; background: #2e353d; border-radius: 4px; }
QSlider::sub-page:horizontal { background: #3d8bfd; border-radius: 4px; }
QSlider::handle:horizontal { background: #e6e9ec; width: 22px; margin: -8px 0; border-radius: 11px; }
QToolBar { border: 0; spacing: 6px; padding: 4px; }
QDockWidget::title { padding: 6px; background: #1f242a; }
"""


def restyle(w: QWidget, prop: str, value: str):
    w.setProperty(prop, value)
    w.style().unpolish(w)
    w.style().polish(w)


# ----------------------------------------------------------------- Fahrregler
class Throttle(QGroupBox):
    def __init__(self, api: Api, loco_id: str):
        super().__init__()
        self.api = api
        self.id = loco_id
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setSingleStep(10)
        self.slider.setPageStep(100)
        self.lbl = QLabel("0 %")
        self.lbl.setFixedWidth(48)
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.btnRev = QPushButton("◀")
        self.btnStop = QPushButton("Halt")
        self.btnFwd = QPushButton("▶")
        for b in (self.btnRev, self.btnFwd):
            b.setCheckable(True)
        self.fnRow = QHBoxLayout()

        top = QHBoxLayout()
        top.addWidget(self.slider, 1)
        top.addWidget(self.lbl)
        dirs = QHBoxLayout()
        dirs.addWidget(self.btnRev)
        dirs.addWidget(self.btnStop)
        dirs.addWidget(self.btnFwd)
        lay = QVBoxLayout(self)
        self.sub = QLabel()
        self.sub.setStyleSheet("color: #8b949e; font-size: 12px; border: 0;")
        lay.addWidget(self.sub)
        lay.addLayout(top)
        lay.addLayout(dirs)
        lay.addLayout(self.fnRow)

        self._pending: int | None = None
        self.sendTimer = QTimer(self, singleShot=True, interval=80)
        self.sendTimer.timeout.connect(self._flush)
        self.slider.valueChanged.connect(self._slider_moved)
        self.slider.sliderReleased.connect(self._flush)
        self.btnStop.clicked.connect(lambda: self.api.send({"cmd": "loco_speed", "id": self.id, "speed": 0}))
        self.btnRev.clicked.connect(lambda: self._dir("rev"))
        self.btnFwd.clicked.connect(lambda: self._dir("fwd"))
        self.fn_buttons: dict[int, QPushButton] = {}
        self.rebuild()

    def rebuild(self):
        l = self.api.locos[self.id]
        self.setTitle(l.get("name", self.id))
        self.sub.setText(f"Adresse {l.get('address')} · {str(l.get('protocol', 'mm')).upper()}")
        self.slider.setMaximum(int(l.get("vmax", 1000)))
        while self.fnRow.count():
            w = self.fnRow.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.fn_buttons = {}
        for f in l.get("functions", []):
            fn = int(f["fn"])
            b = QPushButton(f.get("name") or f"F{fn}")
            if f.get("momentary"):
                b.pressed.connect(lambda fn=fn: self._fn(fn, True))
                b.released.connect(lambda fn=fn: self._fn(fn, False))
            else:
                b.clicked.connect(lambda _=False, fn=fn: self._fn(
                    fn, not self.api.locos[self.id].get("functions_on", {}).get(str(fn), False)))
            self.fnRow.addWidget(b)
            self.fn_buttons[fn] = b
        self.refresh()

    def refresh(self):
        l = self.api.locos.get(self.id)
        if not l:
            return
        if not self.slider.isSliderDown() and not self.sendTimer.isActive():
            self.slider.blockSignals(True)
            self.slider.setValue(int(l.get("speed", 0)))
            self.slider.blockSignals(False)
        self._label()
        self.btnFwd.setChecked(l.get("direction") == "fwd")
        self.btnRev.setChecked(l.get("direction") == "rev")
        on = l.get("functions_on", {})
        for fn, b in self.fn_buttons.items():
            restyle(b, "fn", "on" if on.get(str(fn)) else "off")

    def _label(self):
        self.lbl.setText(f"{round(100 * self.slider.value() / max(1, self.slider.maximum()))} %")

    def _slider_moved(self, v: int):
        self._pending = v
        self._label()
        if not self.sendTimer.isActive():
            self.sendTimer.start()

    def _flush(self):
        if self._pending is not None:
            self.api.send({"cmd": "loco_speed", "id": self.id, "speed": self._pending})
            self._pending = None

    def _dir(self, d: str):
        self.api.send({"cmd": "loco_direction", "id": self.id, "direction": d})
        self.refresh()

    def _fn(self, fn: int, on: bool):
        self.api.send({"cmd": "loco_function", "id": self.id, "fn": fn, "on": on})


class DrivePanel(QWidget):
    def __init__(self, api: Api):
        super().__init__()
        self.api = api
        self.box = QVBoxLayout()
        self.box.addStretch(1)
        inner = QWidget()
        inner.setLayout(self.box)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll)
        self.throttles: dict[str, Throttle] = {}
        api.stateChanged.connect(self.rebuild)
        api.locoChanged.connect(lambda lid: self.throttles.get(lid) and self.throttles[lid].refresh())

    def rebuild(self):
        for t in self.throttles.values():
            t.deleteLater()
        self.throttles = {}
        for lid in self.api.locos:
            t = Throttle(self.api, lid)
            self.box.insertWidget(self.box.count() - 1, t)
            self.throttles[lid] = t


# ----------------------------------------------------------------- Zubehör
class AccessoryPanel(QWidget):
    def __init__(self, api: Api):
        super().__init__()
        self.api = api
        self.grid = QGridLayout()
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.addLayout(self.grid)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll)
        self.widgets: list = []
        api.stateChanged.connect(self.rebuild)
        api.itemsChanged.connect(self.refresh)

    def _clear(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()

    def rebuild(self):
        self._clear()
        self.widgets = []
        r = 0

        def header(text):
            nonlocal r
            lbl = QLabel(text)
            lbl.setStyleSheet("color: #8b949e; font-weight: bold; padding-top: 8px;")
            self.grid.addWidget(lbl, r, 0, 1, 3)
            r += 1

        if self.api.turnouts:
            header("Weichen")
        for tid, t in self.api.turnouts.items():
            bS, bT = QPushButton("Gerade"), QPushButton("Abzweig")
            bS.setCheckable(True)
            bT.setCheckable(True)
            bS.clicked.connect(lambda _=False, i=tid: self.api.send({"cmd": "turnout", "id": i, "state": "straight"}))
            bT.clicked.connect(lambda _=False, i=tid: self.api.send({"cmd": "turnout", "id": i, "state": "turn"}))
            self.grid.addWidget(QLabel(t.get("name", tid)), r, 0)
            self.grid.addWidget(bS, r, 1)
            self.grid.addWidget(bT, r, 2)
            self.widgets.append(("turnout", tid, bS, bT))
            r += 1
        if self.api.signals:
            header("Signale")
        for sid, s in self.api.signals.items():
            cb = QComboBox()
            cb.addItems(list(s.get("aspects", {})))
            cb.activated.connect(lambda _i, i=sid, c=cb: self.api.send(
                {"cmd": "signal", "id": i, "aspect": c.currentText()}))
            self.grid.addWidget(QLabel(s.get("name", sid)), r, 0)
            self.grid.addWidget(cb, r, 1, 1, 2)
            self.widgets.append(("signal", sid, cb))
            r += 1
        if self.api.switches:
            header("Schalter")
        for wid, w in self.api.switches.items():
            pulse = int(w.get("pulse_ms") or 0) > 0
            b = QPushButton(f"Impuls {w['pulse_ms']} ms" if pulse else "Ein/Aus")
            b.setCheckable(True)
            b.clicked.connect(lambda on, i=wid: self.api.send({"cmd": "switch", "id": i, "on": on}))
            self.grid.addWidget(QLabel(w.get("name", wid)), r, 0)
            self.grid.addWidget(b, r, 1, 1, 2)
            self.widgets.append(("switch", wid, b))
            r += 1
        if self.api.sensors:
            header("Melder")
        for sid, sn in self.api.sensors.items():
            lamp = QLabel()
            lamp.setFixedSize(16, 16)
            self.grid.addWidget(QLabel(sn.get("name", sid)), r, 0)
            self.grid.addWidget(lamp, r, 1)
            if sn.get("kind") == "block":
                state = QPushButton()
                state.clicked.connect(lambda _=False, i=sid: self.api.send({"cmd": "sensor_set", "id": i}))
            else:
                state = QLabel()
            self.grid.addWidget(state, r, 2)
            self.widgets.append(("sensor", sid, lamp, state))
            r += 1
        self.refresh()

    def refresh(self):
        for entry in self.widgets:
            kind, iid = entry[0], entry[1]
            if kind == "turnout":
                st = self.api.turnouts.get(iid, {}).get("state")
                entry[2].setChecked(st == "straight")
                entry[3].setChecked(st == "turn")
            elif kind == "signal":
                entry[2].setCurrentText(self.api.signals.get(iid, {}).get("aspect", ""))
            elif kind == "switch":
                entry[2].setChecked(bool(self.api.switches.get(iid, {}).get("on")))
            elif kind == "sensor":
                sn = self.api.sensors.get(iid, {})
                occ = bool(sn.get("occupied"))
                if sn.get("kind") == "contact":
                    color, text = ("#d29922", "ausgelöst") if occ else ("#8b949e", "bereit")
                elif sn.get("kind") == "block":
                    color, text = ("#f85149", "Freigeben") if occ else ("#2ea043", "Besetzen")
                else:
                    color, text = ("#f85149", "besetzt") if occ else ("#2ea043", "frei")
                entry[2].setStyleSheet(f"background: {color}; border-radius: 8px;")
                entry[3].setText(text)


# ----------------------------------------------------------------- Hauptfenster
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("Taxis Instruments", APP)
        self.api = Api(self)
        self.setWindowTitle("TiRail – Märklin-Steuerung")
        self.resize(1400, 820)

        tb = QToolBar("Steuerung")
        tb.setMovable(False)
        self.addToolBar(tb)
        self.edHost = QLineEdit(self.settings.value("host", "localhost:8080"))
        self.edHost.setFixedWidth(200)
        self.edHost.setPlaceholderText("raspberrypi.local:8080")
        btnConn = QPushButton("Verbinden")
        self.lblConn = QLabel("  getrennt  ")
        self.btnPower = QPushButton("Gleis ?")
        self.btnPower.setMinimumWidth(110)
        btnStopAll = QPushButton("Alle Loks halt")
        tb.addWidget(QLabel(" Server "))
        tb.addWidget(self.edHost)
        tb.addWidget(btnConn)
        tb.addWidget(self.lblConn)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)
        tb.addWidget(btnStopAll)
        tb.addWidget(self.btnPower)

        self.panel = PanelEditor(self.api)
        self.setCentralWidget(self.panel)

        dDrive = QDockWidget("Fahrpult", self)
        dDrive.setWidget(DrivePanel(self.api))
        dDrive.setMinimumWidth(320)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dDrive)
        dAcc = QDockWidget("Weichen, Signale, Schalter", self)
        dAcc.setWidget(AccessoryPanel(self.api))
        dAcc.setMinimumWidth(300)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dAcc)
        dDev = QDockWidget("Zubehör", self)
        dDev.setObjectName("dockZubehoer")
        dDev.setWidget(AccessoryDock(self.api))
        dDev.setMinimumWidth(320)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dDev)
        self.tabifyDockWidget(dAcc, dDev)
        dAcc.raise_()

        m = self.menuBar().addMenu("&Verwaltung")
        for kind, title in (("locos", "Loks …"), ("turnouts", "Weichen / Servos …"),
                            ("signals", "Signale …"), ("switches", "Schalter / Relais …"),
                            ("sensors", "Melder …")):
            a = QAction(title, self)
            a.triggered.connect(lambda _=False, k=kind: self._manage(k))
            m.addAction(a)
        a = QAction("Zubehör (TiH0-Modelle) …", self)
        a.triggered.connect(lambda: self._manage("accessories"))
        m.addAction(a)
        v = self.menuBar().addMenu("&Ansicht")
        v.addAction(dDrive.toggleViewAction())
        v.addAction(dAcc.toggleViewAction())
        v.addAction(dDev.toggleViewAction())

        self.lblStatus = QLabel()
        self.statusBar().addPermanentWidget(self.lblStatus)

        btnConn.clicked.connect(self._connect)
        self.edHost.returnPressed.connect(self._connect)
        self.btnPower.clicked.connect(lambda: self.api.send({"cmd": "power", "on": self.api.power is not True}))
        btnStopAll.clicked.connect(lambda: self.api.send({"cmd": "stop_all"}))
        QShortcut(QKeySequence("F12"), self,
                  activated=lambda: self.api.send({"cmd": "power", "on": False}))

        self.api.connectedChanged.connect(self._conn_changed)
        self.api.powerChanged.connect(self._power_changed)
        self.api.stateChanged.connect(self._state_changed)
        self.api.devicesChanged.connect(self._status)
        self.api.error.connect(lambda msg: self.statusBar().showMessage("⚠ " + msg, 6000))

        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        st = self.settings.value("windowState")
        if st:
            self.restoreState(st)
        self._connect()

    def _connect(self):
        self.settings.setValue("host", self.edHost.text())
        self.api.connect_to(self.edHost.text())

    def _conn_changed(self, ok: bool):
        self.lblConn.setText("  verbunden  " if ok else "  getrennt  ")
        self.lblConn.setStyleSheet(f"background: {'#1b4721' if ok else '#5a1e1e'}; border-radius: 8px;")
        if not ok:
            self.api.power = None
            self._power_changed(None)

    def _power_changed(self, on):
        self.btnPower.setText("Gleis EIN" if on is True else "Gleis AUS" if on is False else "Gleis ?")
        restyle(self.btnPower, "role", "power-on" if on is True else "power-off" if on is False else "")

    def _state_changed(self):
        self._power_changed(self.api.power)
        self._status()
        for e in self.api.hardware_errors:
            self.statusBar().showMessage("⚠ " + e, 10000)

    def _status(self):
        can = self.api.can
        devs = ", ".join(f"{d['name']} (SW {d['version']})" for d in self.api.devices) or "keine Gleisbox"
        self.lblStatus.setText(f"CAN {can.get('interface', '?')}: "
                               f"{'ok' if can.get('connected') else 'nicht verbunden'} · {devs}  ")

    def _manage(self, kind: str):
        if not self.api.is_connected:
            QMessageBox.information(self, APP, "Bitte zuerst mit dem Server verbinden.")
            return
        if kind == "accessories":
            AccessoriesDialog(self.api, self).exec()
            return
        ItemsDialog(self.api, kind, self).exec()

    def closeEvent(self, ev):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        super().closeEvent(ev)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setOrganizationName("Taxis Instruments")
    app.setStyleSheet(STYLE)
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    icon = base / "assets" / "tirail.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    w = MainWindow()
    w.show()
    if os.environ.get("TIRAIL_SELFTEST"):      # Build-Test: Fenster öffnen und gleich beenden
        QTimer.singleShot(2500, lambda: _selftest(app, w))
    sys.exit(app.exec())


def _selftest(app: QApplication, w: "MainWindow"):
    """Wird von den Build-Workflows benutzt. Mit TIRAIL_SELFTEST=connect muss ein Server
    erreichbar sein; dann werden zusätzlich alle Dialoge und der Gleisbild-Editor geöffnet."""
    mode = os.environ.get("TIRAIL_SELFTEST")
    if mode == "connect":
        if not w.api.is_connected or not w.api.locos:
            print("SELFTEST: keine Verbindung zum Server", file=sys.stderr)
            app.exit(2)
            return
        for kind in ("locos", "turnouts", "signals", "switches", "sensors"):
            d = ItemsDialog(w.api, kind, w)
            d.show()
            d.close()
        d = AccessoriesDialog(w.api, w)
        d.show()
        d.close()
        w.panel.btnEdit.setChecked(True)
        w.panel.view.selected = (5, 3)
        w.panel._show_props()
        w.panel.dirty = False
        w.panel.btnEdit.setChecked(False)
        lid = next(iter(w.api.locos))
        w.api.send({"cmd": "loco_speed", "id": lid, "speed": 300})
        print(f"SELFTEST: ok ({len(w.api.locos)} Loks, {len(w.api.layout.get('tiles', []))} Kacheln)")
    app.exit(0)


if __name__ == "__main__":
    main()
