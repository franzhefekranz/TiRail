# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Gleisbild-Stellpult mit Editor (gleiche Kacheldefinition wie die Weboberfläche)."""
from __future__ import annotations

import copy

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                             QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .api import Api

DIRVEC = {"N": (0, -.5), "NE": (.5, -.5), "E": (.5, 0), "SE": (.5, .5), "S": (0, .5),
          "SW": (-.5, .5), "W": (-.5, 0), "NW": (-.5, -.5), "C": (0, 0)}

TRACK = QColor("#c9d1d9")
DIM = QColor("#3b434c")
GREEN = QColor("#2ea043")
YELLOW = QColor("#d29922")
RED = QColor("#da3633")
OCC = QColor("#f85149")
BG = QColor("#0f1215")
GRID = QColor("#1a1f24")


def aspect_color(aspect: str | None) -> QColor:
    s = (aspect or "").lower()
    if any(k in s for k in ("hp0", "sh0", "rot", "halt", "stop")):
        return RED
    if any(k in s for k in ("hp2", "gelb", "vr2", "langsam")):
        return YELLOW
    if any(k in s for k in ("sh1", "weiß", "weiss", "rangier")):
        return QColor("#e6e9ec")
    if any(k in s for k in ("hp1", "grün", "gruen", "fahrt", "go")):
        return GREEN
    return QColor("#3d8bfd")


class Renderer:
    def __init__(self, api: Api):
        self.api = api

    def rot_dir(self, d: str, rot: int) -> str:
        if d == "C":
            return d
        dirs = self.api.directions
        return dirs[(dirs.index(d) + rot) % 8]

    def _path(self, p: QPainter, cx, cy, s, path, rot, color, width):
        a = DIRVEC[self.rot_dir(path[0], rot)]
        b = DIRVEC[self.rot_dir(path[1], rot)]
        pp = QPainterPath(QPointF(cx + a[0] * s, cy + a[1] * s))
        pp.quadTo(QPointF(cx, cy), QPointF(cx + b[0] * s, cy + b[1] * s))
        pen = QPen(color, width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(pp)

    def draw_tile(self, p: QPainter, rect: QRectF, tile: dict, show_ref: bool = False):
        d = self.api.tile_defs.get(tile.get("type"))
        if not d:
            return
        s = rect.width()
        cx, cy = rect.center().x(), rect.center().y()
        rot = int(tile.get("rot", 0))
        w = max(3.0, s / 9)
        occ = bool(tile.get("sensor")) and self.api.sensors.get(tile["sensor"], {}).get("occupied", False)
        for path in d.get("base", []):
            self._path(p, cx, cy, s, path, rot, OCC if occ else TRACK, w)
        if d.get("end"):
            ax, ay = DIRVEC[self.rot_dir("E", rot)]
            nx, ny = -ay, ax
            pen = QPen(RED, w)
            p.setPen(pen)
            p.drawLine(QPointF(cx + nx * s * .3, cy + ny * s * .3),
                       QPointF(cx - nx * s * .3, cy - ny * s * .3))
        ref = d.get("ref")
        if ref == "turnout":
            st = self.api.turnouts.get(tile.get("ref"), {}).get("state", "straight")
            other = "straight" if st == "turn" else "turn"
            for path in d.get(other, []):
                self._path(p, cx, cy, s, path, rot, DIM, w * .7)
            for path in d.get(st, []):
                self._path(p, cx, cy, s, path, rot,
                           OCC if occ else YELLOW if st == "turn" else GREEN, w)
        elif ref == "signal":
            sig = self.api.signals.get(tile.get("ref"), {})
            ax, ay = DIRVEC[self.rot_dir("N", rot)]
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(aspect_color(sig.get("aspect")))
            p.drawEllipse(QPointF(cx + ax * s * .55, cy + ay * s * .55), s * .16, s * .16)
        elif ref == "switch":
            on = self.api.switches.get(tile.get("ref"), {}).get("on")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(YELLOW if on else DIM)
            p.drawRoundedRect(QRectF(cx - s * .32, cy - s * .32, s * .64, s * .64), 5, 5)
        if d.get("text") and tile.get("text"):
            p.setPen(TRACK)
            f = QFont()
            f.setPixelSize(max(8, int(s * .38)))
            p.setFont(f)
            p.drawText(QRectF(rect.left() + 3, rect.top(), 2000, s),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, tile["text"])
        if show_ref and (tile.get("ref") or tile.get("sensor")):
            p.setPen(QColor("#8b949e"))
            f = QFont()
            f.setPixelSize(max(7, int(s * .24)))
            p.setFont(f)
            if tile.get("ref"):
                p.drawText(rect.adjusted(2, 1, -2, -1),
                           Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight, tile["ref"])
            if tile.get("sensor"):
                p.setPen(OCC)
                p.drawText(rect.adjusted(2, 1, -2, -1),
                           Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, tile["sensor"])

    def icon(self, tile_type: str, size: int = 40) -> QIcon:
        pm = QPixmap(size, size)
        pm.fill(BG)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tile = {"type": tile_type, "rot": 0, "text": "Abc" if tile_type == "label" else ""}
        self.draw_tile(p, QRectF(0, 0, size, size), tile)
        p.end()
        return QIcon(pm)


class PanelView(QWidget):
    selectionChanged = pyqtSignal()
    edited = pyqtSignal()

    def __init__(self, api: Api, parent=None):
        super().__init__(parent)
        self.api = api
        self.r = Renderer(api)
        self.tile_size = 40
        self.edit_mode = False
        self.tool: str | None = None
        self.draft: dict = {}
        self.selected: tuple[int, int] | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

    # --------------------------------------------------------- Daten
    @property
    def layout_data(self) -> dict:
        return self.draft if self.edit_mode else self.api.layout

    def start_edit(self):
        self.draft = copy.deepcopy(self.api.layout)
        self.edit_mode = True
        self.update_size()
        self.update()

    def stop_edit(self):
        self.edit_mode = False
        self.selected = None
        self.tool = None
        self.update_size()
        self.update()
        self.selectionChanged.emit()

    def tile_at(self, x: int, y: int) -> dict | None:
        for t in self.layout_data.get("tiles", []):
            if t["x"] == x and t["y"] == y:
                return t
        return None

    def selected_tile(self) -> dict | None:
        return self.tile_at(*self.selected) if self.selected else None

    def update_size(self):
        L = self.layout_data
        self.setFixedSize(QSize(L.get("cols", 24) * self.tile_size, L.get("rows", 10) * self.tile_size))

    # --------------------------------------------------------- Zeichnen
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        L = self.layout_data
        s = self.tile_size
        cols, rows = L.get("cols", 24), L.get("rows", 10)
        p.fillRect(self.rect(), BG)
        p.setPen(QPen(GRID if not self.edit_mode else QColor("#2a3138"), 1))
        for x in range(cols + 1):
            p.drawLine(x * s, 0, x * s, rows * s)
        for y in range(rows + 1):
            p.drawLine(0, y * s, cols * s, y * s)
        for t in L.get("tiles", []):
            self.r.draw_tile(p, QRectF(t["x"] * s, t["y"] * s, s, s), t, show_ref=self.edit_mode)
        if self.edit_mode and self.selected:
            p.setPen(QPen(QColor("#3d8bfd"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(self.selected[0] * s + 1, self.selected[1] * s + 1, s - 2, s - 2))

    # --------------------------------------------------------- Bedienung
    def _cell(self, pos) -> tuple[int, int]:
        return int(pos.x() // self.tile_size), int(pos.y() // self.tile_size)

    def mousePressEvent(self, ev):
        x, y = self._cell(ev.position())
        L = self.layout_data
        if not (0 <= x < L.get("cols", 24) and 0 <= y < L.get("rows", 10)):
            return
        t = self.tile_at(x, y)
        if not self.edit_mode:
            if t and t.get("ref"):
                ref = self.api.tile_defs.get(t["type"], {}).get("ref")
                if ref == "turnout":
                    self.api.send({"cmd": "turnout", "id": t["ref"], "state": "toggle"})
                elif ref == "signal":
                    self.api.send({"cmd": "signal", "id": t["ref"], "aspect": "next"})
                elif ref == "switch":
                    self.api.send({"cmd": "switch", "id": t["ref"]})
            return
        self.selected = (x, y)
        if ev.button() == Qt.MouseButton.RightButton:
            if t:
                t["rot"] = (int(t.get("rot", 0)) + 1) % 8
                self.edited.emit()
        elif self.tool:
            if t and t["type"] == self.tool:
                t["rot"] = (int(t.get("rot", 0)) + 1) % 8   # nochmal klicken = drehen
            else:
                if t:
                    L["tiles"].remove(t)
                L["tiles"].append({"x": x, "y": y, "type": self.tool,
                                   "rot": int(t.get("rot", 0)) if t else 0})
            self.edited.emit()
        self.selectionChanged.emit()
        self.update()

    def keyPressEvent(self, ev):
        if not self.edit_mode or not self.selected:
            return super().keyPressEvent(ev)
        t = self.selected_tile()
        if ev.key() == Qt.Key.Key_R and t:
            step = -1 if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            t["rot"] = (int(t.get("rot", 0)) + step) % 8
        elif ev.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and t:
            self.layout_data["tiles"].remove(t)
        elif ev.key() == Qt.Key.Key_Escape:
            self.tool = None
            self.selectionChanged.emit()
        else:
            return super().keyPressEvent(ev)
        self.edited.emit()
        self.selectionChanged.emit()
        self.update()

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = 4 if ev.angleDelta().y() > 0 else -4
            self.tile_size = max(20, min(96, self.tile_size + delta))
            self.update_size()
            self.update()
            ev.accept()
        else:
            super().wheelEvent(ev)


class PanelEditor(QWidget):
    """Gleisbild + Werkzeugleiste + Eigenschaften."""

    def __init__(self, api: Api, parent=None):
        super().__init__(parent)
        self.api = api
        self.view = PanelView(api)
        self.dirty = False

        self.btnEdit = QPushButton("Bearbeiten")
        self.btnEdit.setCheckable(True)
        self.btnSave = QPushButton("Speichern")
        self.btnCancel = QPushButton("Verwerfen")
        self.spCols = QSpinBox()
        self.spRows = QSpinBox()
        for sp in (self.spCols, self.spRows):
            sp.setRange(4, 200)
        self.lblHint = QLabel("Strg + Mausrad: Zoom")
        self.lblHint.setStyleSheet("color: gray")

        top = QHBoxLayout()
        top.addWidget(self.btnEdit)
        top.addWidget(self.btnSave)
        top.addWidget(self.btnCancel)
        top.addSpacing(12)
        top.addWidget(QLabel("Spalten"))
        top.addWidget(self.spCols)
        top.addWidget(QLabel("Zeilen"))
        top.addWidget(self.spRows)
        top.addStretch(1)
        top.addWidget(self.lblHint)

        self.palette = QListWidget()
        self.palette.setIconSize(QSize(36, 36))
        self.palette.setFixedWidth(170)

        self.props = QGroupBox("Kachel")
        form = QFormLayout(self.props)
        self.lblType = QLabel("–")
        self.cbRef = QComboBox()
        self.cbSensor = QComboBox()
        self.edText = QLineEdit()
        rotRow = QHBoxLayout()
        self.btnRotL = QPushButton("⟲ 45°")
        self.btnRotR = QPushButton("⟳ 45°")
        rotRow.addWidget(self.btnRotL)
        rotRow.addWidget(self.btnRotR)
        self.btnDel = QPushButton("Kachel löschen")
        form.addRow("Typ", self.lblType)
        form.addRow("Zuordnung", self.cbRef)
        form.addRow("Melder", self.cbSensor)
        form.addRow("Text", self.edText)
        form.addRow("Drehen", rotRow)
        form.addRow(self.btnDel)
        help_ = QLabel("Werkzeug wählen und ins Raster klicken.\n"
                       "Rechtsklick oder R: drehen\nEntf: löschen · Esc: Auswahlwerkzeug\n"
                       "Melder: Gleiskacheln eines Abschnitts demselben Melder zuordnen")
        help_.setStyleSheet("color: gray")
        help_.setWordWrap(True)

        side = QVBoxLayout()
        side.addWidget(QLabel("Werkzeuge"))
        side.addWidget(self.palette, 1)
        side.addWidget(self.props)
        side.addWidget(help_)
        self.sideBox = QWidget()
        self.sideBox.setLayout(side)

        scroll = QScrollArea()
        scroll.setWidget(self.view)
        scroll.setWidgetResizable(False)
        scroll.setStyleSheet("QScrollArea { background: #0f1215; }")

        body = QHBoxLayout()
        body.addWidget(scroll, 1)
        body.addWidget(self.sideBox)
        main = QVBoxLayout(self)
        main.addLayout(top)
        main.addLayout(body, 1)

        self.btnEdit.toggled.connect(self._toggle_edit)
        self.btnSave.clicked.connect(self._save)
        self.btnCancel.clicked.connect(self._cancel)
        self.palette.currentItemChanged.connect(self._tool_changed)
        self.spCols.valueChanged.connect(self._resize)
        self.spRows.valueChanged.connect(self._resize)
        self.view.selectionChanged.connect(self._show_props)
        self.view.edited.connect(self._mark_dirty)
        self.cbRef.activated.connect(self._ref_changed)
        self.cbSensor.activated.connect(self._sensor_changed)
        self.edText.editingFinished.connect(self._text_changed)
        self.btnRotL.clicked.connect(lambda: self._rotate(-1))
        self.btnRotR.clicked.connect(lambda: self._rotate(1))
        self.btnDel.clicked.connect(self._delete)

        api.stateChanged.connect(self._on_state)
        api.layoutChanged.connect(self._on_layout)
        api.itemsChanged.connect(self.view.update)
        self._set_edit_ui(False)

    # ----------------------------------------------------------- Server
    def _on_state(self):
        self.palette.clear()
        sel = QListWidgetItem("Auswählen")
        sel.setData(Qt.ItemDataRole.UserRole, None)
        self.palette.addItem(sel)
        for key, d in self.api.tile_defs.items():
            it = QListWidgetItem(self.view.r.icon(key), d.get("label", key))
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.palette.addItem(it)
        self._on_layout()

    def _on_layout(self):
        if not self.view.edit_mode:
            self._sync_size_boxes()
            self.view.update_size()
            self.view.update()

    def _sync_size_boxes(self):
        L = self.view.layout_data
        for sp, key in ((self.spCols, "cols"), (self.spRows, "rows")):
            sp.blockSignals(True)
            sp.setValue(int(L.get(key, 10)))
            sp.blockSignals(False)

    # ----------------------------------------------------------- Bearbeiten
    def _set_edit_ui(self, on: bool):
        self.sideBox.setVisible(on)
        for w in (self.btnSave, self.btnCancel, self.spCols, self.spRows):
            w.setEnabled(on)

    def _toggle_edit(self, on: bool):
        if on:
            self.view.start_edit()
            self.dirty = False
            self.palette.setCurrentRow(0)
        else:
            if self.dirty and QMessageBox.question(
                    self, "Gleisbild", "Änderungen speichern?") == QMessageBox.StandardButton.Yes:
                self._send_layout()
            self.view.stop_edit()
        self._sync_size_boxes()
        self._set_edit_ui(on)

    def _send_layout(self):
        self.api.send({"cmd": "save_layout", "layout": self.view.draft})
        self.dirty = False

    def _save(self):
        self._send_layout()
        self.btnEdit.setChecked(False)

    def _cancel(self):
        self.dirty = False
        self.btnEdit.setChecked(False)

    def _mark_dirty(self):
        self.dirty = True
        self._show_props()

    def _tool_changed(self, cur, _prev):
        self.view.tool = cur.data(Qt.ItemDataRole.UserRole) if cur else None

    def _resize(self):
        if self.view.edit_mode:
            self.view.draft["cols"] = self.spCols.value()
            self.view.draft["rows"] = self.spRows.value()
            self.view.draft["tiles"] = [t for t in self.view.draft["tiles"]
                                        if t["x"] < self.spCols.value() and t["y"] < self.spRows.value()]
            self.view.update_size()
            self.view.update()
            self.dirty = True

    def _show_props(self):
        t = self.view.selected_tile()
        self.props.setEnabled(t is not None)
        self.cbRef.clear()
        self.cbSensor.clear()
        self.edText.clear()
        if not t:
            self.lblType.setText("–")
            return
        d = self.api.tile_defs.get(t["type"], {})
        self.lblType.setText(d.get("label", t["type"]))
        ref = d.get("ref")
        items = {"turnout": self.api.turnouts, "signal": self.api.signals,
                 "switch": self.api.switches}.get(ref, {})
        self.cbRef.setEnabled(bool(ref))
        self.cbRef.addItem("(keine)", None)
        for iid, it in items.items():
            self.cbRef.addItem(f"{iid} – {it.get('name', '')}", iid)
        idx = self.cbRef.findData(t.get("ref"))
        self.cbRef.setCurrentIndex(max(0, idx))
        self.edText.setEnabled(bool(d.get("text")))
        self.edText.setText(t.get("text", ""))
        has_track = bool(d.get("base") or d.get("straight"))
        self.cbSensor.setEnabled(has_track)
        self.cbSensor.addItem("(keiner)", None)
        for sid, sn in self.api.sensors.items():
            self.cbSensor.addItem(f"{sid} – {sn.get('name', '')}", sid)
        self.cbSensor.setCurrentIndex(max(0, self.cbSensor.findData(t.get("sensor"))))

    def _ref_changed(self):
        t = self.view.selected_tile()
        if t:
            ref = self.cbRef.currentData()
            if ref:
                t["ref"] = ref
            else:
                t.pop("ref", None)
            self.dirty = True
            self.view.update()

    def _sensor_changed(self):
        t = self.view.selected_tile()
        if t:
            sid = self.cbSensor.currentData()
            if sid:
                t["sensor"] = sid
            else:
                t.pop("sensor", None)
            self.dirty = True
            self.view.update()

    def _text_changed(self):
        t = self.view.selected_tile()
        if t and self.edText.isEnabled():
            t["text"] = self.edText.text()
            self.dirty = True
            self.view.update()

    def _rotate(self, step: int):
        t = self.view.selected_tile()
        if t:
            t["rot"] = (int(t.get("rot", 0)) + step) % 8
            self.dirty = True
            self.view.update()

    def _delete(self):
        t = self.view.selected_tile()
        if t:
            self.view.draft["tiles"].remove(t)
            self.dirty = True
            self._show_props()
            self.view.update()
