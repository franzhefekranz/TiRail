# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Zubehör-Bedienung (TiH0-Funktionsmodelle) und Bearbeiten der Zubehör-Liste.

Die Bedienelemente kommen vom Server ("controls" je Zubehör), siehe docs/zubehoer.md:
  button  einmal senden          hold    wiederholt senden, solange gedrückt (+ "release")
  slider  Wert beim Loslassen senden
"""
from __future__ import annotations

import json

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                             QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider,
                             QVBoxLayout, QWidget)

COLS = 4      # Tasten je Zeile

from .api import Api


def _msg(acc_id: str, c: dict, value=None) -> dict:
    m = {"cmd": "accessory", "id": acc_id, "action": c["action"]}
    if value is not None:
        m["value"] = value
    elif "value" in c:
        m["value"] = c["value"]
    if c.get("args"):
        m["args"] = c["args"]
    return m


class AccessoryBox(QGroupBox):
    def __init__(self, api: Api, acc_id: str):
        super().__init__()
        self.api = api
        self.id = acc_id
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(8, 6, 8, 8)
        self.lblStatus = QLabel()
        self.lblStatus.setStyleSheet("color: #8b949e;")
        self.lblStatus.setWordWrap(True)
        self.lay.addWidget(self.lblStatus)
        self.body = QWidget()
        self.bodyLay = QVBoxLayout(self.body)
        self.bodyLay.setContentsMargins(0, 0, 0, 0)
        self.lay.addWidget(self.body)
        self.holdTimer = QTimer(self, interval=300)
        self.holdTimer.timeout.connect(self._hold_tick)
        self._hold: dict | None = None
        self._dragging = False
        self._sig = None
        self.refresh()

    def refresh(self):
        a = self.api.accessories.get(self.id)
        if not a:
            return
        self.setTitle(a.get("name", self.id))
        live = a.get("live") or {}
        color = "#da3633" if live.get("online") is False else ("#d29922" if a.get("busy") else "#2ea043")
        self.lblStatus.setText(f"<span style='color:{color}'>●</span> {a.get('status', '')}")
        sig = json.dumps(a.get("controls", []), sort_keys=True)
        if sig == self._sig or self._hold or self._dragging:
            return                               # Tasten nicht unter dem Finger neu bauen
        self._sig = sig
        old = self.body
        self.body = QWidget()
        self.bodyLay = QVBoxLayout(self.body)
        self.bodyLay.setContentsMargins(0, 0, 0, 0)
        self.lay.replaceWidget(old, self.body)
        old.deleteLater()
        groups: dict[str, list[dict]] = {}
        for c in a.get("controls", []):
            groups.setdefault(c.get("row", ""), []).append(c)
        for key, ctls in groups.items():
            if key:
                lbl = QLabel(key)
                lbl.setStyleSheet("color: #8b949e; font-size: 12px; padding-top: 4px;")
                lbl.setWordWrap(True)
                self.bodyLay.addWidget(lbl)
            longest = max((len(c.get("label", "")) for c in ctls if c.get("kind") != "slider"), default=0)
            cols = COLS if longest <= 7 else 3 if longest <= 10 else 2
            g = QGridLayout()
            g.setHorizontalSpacing(6)
            g.setVerticalSpacing(6)
            self.bodyLay.addLayout(g)
            r = col = 0
            for c in ctls:
                w = self._control(c)
                if c.get("kind") == "slider":          # Schieberegler: ganze Zeile
                    if col:
                        r, col = r + 1, 0
                    g.addWidget(w, r, 0, 1, cols)
                    r += 1
                else:
                    g.addWidget(w, r, col)
                    col += 1
                    if col == cols:
                        r, col = r + 1, 0

    def _control(self, c: dict) -> QWidget:
        if c.get("kind") == "slider":
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(int(c["min"]), int(c["max"]))
            sl.setValue(int(c.get("current", 0)))
            val = QLabel(f"{sl.value()}{c.get('unit', '')}")
            val.setMinimumWidth(48)
            sl.valueChanged.connect(lambda v: val.setText(f"{v}{c.get('unit', '')}"))
            sl.sliderPressed.connect(lambda: setattr(self, "_dragging", True))
            sl.sliderReleased.connect(lambda: (setattr(self, "_dragging", False),
                                               self.api.send(_msg(self.id, c, sl.value()))))
            h.addWidget(QLabel(c.get("label", "")))
            h.addWidget(sl, 1)
            h.addWidget(val)
            return w
        b = QPushButton(c.get("label", "?"))
        b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        b.setMinimumWidth(40)
        b.setCheckable(True)
        b.setChecked(bool(c.get("active")))
        if c.get("kind") == "hold":
            b.setCheckable(False)
            b.setToolTip("gedrückt halten")
            b.pressed.connect(lambda: self._hold_start(c))
            b.released.connect(self._hold_end)
        else:
            b.clicked.connect(lambda _=False: self.api.send(_msg(self.id, c)))
        return b

    def _hold_start(self, c: dict):
        self._hold = c
        self.api.send(_msg(self.id, c))
        self.holdTimer.start()

    def _hold_tick(self):
        if self._hold:
            self.api.send(_msg(self.id, self._hold))

    def _hold_end(self):
        c, self._hold = self._hold, None
        self.holdTimer.stop()
        if c and c.get("release"):
            r = c["release"]
            self.api.send({"cmd": "accessory", "id": self.id, "action": r["action"], "args": r.get("args", {})})
        self.refresh()


class AccessoryDock(QWidget):
    """Alle Zubehör-Geräte untereinander."""

    def __init__(self, api: Api):
        super().__init__()
        self.api = api
        self.boxes: dict[str, AccessoryBox] = {}
        inner = QWidget()
        self.v = QVBoxLayout(inner)
        self.v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inner)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.hint = QLabel("Kein Zubehör eingerichtet (Verwaltung → Zubehör …)")
        self.hint.setStyleSheet("color: #8b949e; padding: 8px;")
        lay.addWidget(self.hint)
        lay.addWidget(scroll)
        api.stateChanged.connect(self.rebuild)
        api.accessoryChanged.connect(self._changed)

    def rebuild(self):
        for b in self.boxes.values():
            b.deleteLater()
        self.boxes = {}
        for aid in self.api.accessories:
            box = AccessoryBox(self.api, aid)
            self.v.insertWidget(self.v.count() - 1, box)
            self.boxes[aid] = box
        self.hint.setVisible(not self.boxes)

    def _changed(self, aid: str):
        if aid in self.boxes:
            self.boxes[aid].refresh()
        else:
            self.rebuild()


class AccessoriesDialog(QDialog):
    """Zubehör-Liste als JSON bearbeiten (Aufbau: docs/zubehoer.md, Beispiele: examples/tih0_zubehoer.json)."""

    RUNTIME = ("status", "busy", "controls", "live")

    def __init__(self, api: Api, parent=None):
        super().__init__(parent)
        self.api = api
        self.setWindowTitle("Zubehör (TiH0-Funktionsmodelle)")
        self.resize(760, 640)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Liste der Geräte als JSON – Arten: stepper_axis, servo, motor, sequence, "
                           "level_crossing, beacon, esp32. Beschreibung und Beispiele: docs/zubehoer.md"))
        self.ed = QPlainTextEdit()
        f = QFont("monospace")
        f.setStyleHint(QFont.StyleHint.Monospace)
        self.ed.setFont(f)
        items = [{k: v for k, v in a.items() if k not in self.RUNTIME} for a in api.accessories.values()]
        self.ed.setPlainText(json.dumps(items, indent=2, ensure_ascii=False))
        v.addWidget(self.ed, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _save(self):
        try:
            items = json.loads(self.ed.toPlainText() or "[]")
            if not isinstance(items, list):
                raise ValueError("Die oberste Ebene muss eine Liste [ … ] sein")
        except ValueError as e:
            QMessageBox.warning(self, "Zubehör", f"JSON fehlerhaft: {e}")
            return
        self.api.send({"cmd": "save_items", "kind": "accessories", "items": items})
        self.accept()
