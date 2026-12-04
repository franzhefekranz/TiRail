# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Verwaltungsdialoge für Loks, Weichen, Signale und Schalter."""
from __future__ import annotations

import copy

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout,
                             QHeaderView, QLabel, QMessageBox, QPushButton, QSpinBox,
                             QTableWidget, QTableWidgetItem, QVBoxLayout)

from .api import Api


# ----------------------------------------------------------- Konverter
def fmt_functions(v) -> str:
    return ", ".join(f"{f['fn']}:{f.get('name', '')}{'*' if f.get('momentary') else ''}"
                     for f in (v or []))


def parse_functions(s: str) -> list:
    out = []
    for part in filter(None, (p.strip() for p in s.split(","))):
        fn, _, name = part.partition(":")
        name = name.strip()
        mom = name.endswith("*")
        f = {"fn": int(fn), "name": name.rstrip("*").strip() or f"F{int(fn)}"}
        if mom:
            f["momentary"] = True
        out.append(f)
    return out


def fmt_aspects(v) -> str:
    return "; ".join(f"{a} = " + " ".join(f"{k}={int(bool(x))}" for k, x in outs.items())
                     for a, outs in (v or {}).items())


def parse_aspects(s: str) -> dict:
    out = {}
    for part in filter(None, (p.strip() for p in s.split(";"))):
        name, _, rest = part.partition("=")
        outs = {}
        for tok in rest.split():
            spec, _, val = tok.rpartition("=")
            if not spec:
                raise ValueError(f"Ausgang '{tok}' muss 'board:pin=0/1' sein")
            outs[spec] = int(val)
        out[name.strip()] = outs
    if not out:
        raise ValueError("Mindestens ein Signalbild nötig")
    return out


# Spalten: (Schlüssel, Überschrift, Typ, Standardwert)
COLUMNS = {
    "locos": [("id", "ID", "str", ""), ("name", "Name", "str", "Neue Lok"),
              ("address", "Adresse", "int", 1), ("protocol", "Protokoll (mm/dcc)", "str", "mm"),
              ("vmax", "Vmax (0–1000)", "int", 1000),
              ("functions", "Funktionen (fn:Name, * = Taster)", "functions", [{"fn": 0, "name": "Licht"}])],
    "turnouts": [("id", "ID", "str", ""), ("name", "Name", "str", "Neue Weiche"),
                 ("board", "PWM-Board", "str", "pwm1"), ("channel", "Kanal", "int", 0),
                 ("straight_us", "Gerade µs", "int", 1300), ("turn_us", "Abzweig µs", "int", 1700),
                 ("move_ms", "Stellzeit ms", "int", 800), ("detach", "Servo abschalten", "bool", True),
                 ("feedback_output", "Rückmelde-Ausgang", "str", "")],
    "signals": [("id", "ID", "str", ""), ("name", "Name", "str", "Neues Signal"),
                ("default", "Grundstellung", "str", "Hp0"),
                ("aspects", "Signalbilder (Hp0 = mcp1:A0=1 mcp1:A1=0; Hp1 = …)", "aspects",
                 {"Hp0": {}, "Hp1": {}}),
                ("pulse_ms", "Impuls ms (Spulen, leer = Dauer)", "optint", None)],
    "switches": [("id", "ID", "str", ""), ("name", "Name", "str", "Neuer Schalter"),
                 ("output", "Ausgang (board:pin)", "str", "rel1:0"),
                 ("pulse_ms", "Impuls ms (leer = Dauer)", "optint", None),
                 ("max_on_s", "Max. ein s (leer = unbegrenzt)", "optint", None)],
    "sensors": [("id", "ID", "str", ""), ("name", "Name", "str", "Neuer Melder"),
                ("kind", "Art (occupancy/contact/block)", "str", "occupancy"),
                ("input", "Eingang (board:pin oder s88:Kontakt)", "str", "mcp1:B4"),
                ("active_low", "Aktiv LOW", "bool", True),
                ("on_ms", "Ansprechen ms", "optint", None),
                ("off_ms", "Abfallen ms (occupancy)", "optint", None),
                ("hold_ms", "Anzeige ms (contact)", "optint", None),
                ("set_by", "Besetzt durch (block)", "list", []),
                ("clear_by", "Frei durch (block)", "list", []),
                ("toggle_by", "Umschalten durch (block)", "list", [])],
}
TITLES = {"locos": "Loks", "turnouts": "Weichen (Servos)", "signals": "Signale",
          "switches": "Schalter", "sensors": "Melder"}
PREFIX = {"locos": "L", "turnouts": "W", "signals": "S", "switches": "SW", "sensors": "B"}


class ItemsDialog(QDialog):
    def __init__(self, api: Api, kind: str, parent=None):
        super().__init__(parent)
        self.api = api
        self.kind = kind
        self.cols = COLUMNS[kind]
        self.setWindowTitle(f"{TITLES[kind]} verwalten")
        self.resize(1000, 420)
        src = {"locos": api.locos, "turnouts": api.turnouts, "signals": api.signals,
               "switches": api.switches, "sensors": api.sensors}[kind]
        self.items = [copy.deepcopy(v) for v in src.values()]

        self.table = QTableWidget(0, len(self.cols))
        self.table.setHorizontalHeaderLabels([c[1] for c in self.cols])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for it in self.items:
            self._add_row(it)
        self.table.resizeColumnsToContents()

        btnAdd = QPushButton("Hinzufügen")
        btnDel = QPushButton("Entfernen")
        btnAdd.clicked.connect(self._new)
        btnDel.clicked.connect(self._remove)
        row = QHBoxLayout()
        row.addWidget(btnAdd)
        row.addWidget(btnDel)
        row.addStretch(1)

        lay = QVBoxLayout(self)
        lay.addLayout(row)
        lay.addWidget(self.table, 1)

        if kind == "turnouts":
            lay.addLayout(self._calibration_row())
        if kind == "sensors":
            hint = QLabel("occupancy = Dauer-Melder (Optokoppler), contact = Reedkontakt (Impuls), "
                          "block = Abschnitt, der über Reedkontakte besetzt/frei wird (Eingang leer lassen, "
                          "Kontakt-IDs mit Komma trennen).")
            hint.setWordWrap(True)
            hint.setStyleSheet("color: gray")
            lay.addWidget(hint)
        if kind == "locos":
            hint = QLabel("Delta-Loks: Protokoll mm, Adresse laut Lok (Delta-Adressen z. B. 24, 60, 72, 78). "
                          "Delta-Decoder kennen meist nur die Funktion 0 (Licht).")
            hint.setWordWrap(True)
            hint.setStyleSheet("color: gray")
            lay.addWidget(hint)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    # ----------------------------------------------------------- Tabelle
    def _add_row(self, item: dict):
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, (key, _h, typ, default) in enumerate(self.cols):
            v = item.get(key, default)
            cell = QTableWidgetItem()
            if typ == "bool":
                cell.setFlags(cell.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                cell.setCheckState(Qt.CheckState.Checked if v else Qt.CheckState.Unchecked)
            elif typ == "functions":
                cell.setText(fmt_functions(v))
            elif typ == "aspects":
                cell.setText(fmt_aspects(v))
            elif typ == "list":
                cell.setText(", ".join(v or []))
            else:
                cell.setText("" if v is None else str(v))
            self.table.setItem(r, c, cell)

    def _new(self):
        ids = {self.table.item(r, 0).text() for r in range(self.table.rowCount())}
        n = 1
        while f"{PREFIX[self.kind]}{n}" in ids:
            n += 1
        item = {c[0]: copy.deepcopy(c[3]) for c in self.cols}
        item["id"] = f"{PREFIX[self.kind]}{n}"
        self._add_row(item)

    def _remove(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)

    def _row_dict(self, r: int) -> dict:
        orig = {}
        rid = self.table.item(r, 0).text().strip()
        for it in self.items:
            if it.get("id") == rid:
                orig = copy.deepcopy(it)
        out = orig
        for c, (key, head, typ, _d) in enumerate(self.cols):
            cell = self.table.item(r, c)
            text = cell.text().strip() if cell else ""
            try:
                if typ == "bool":
                    out[key] = cell.checkState() == Qt.CheckState.Checked
                elif typ == "int":
                    out[key] = int(text)
                elif typ == "list":
                    vals = [x.strip() for x in text.split(",") if x.strip()]
                    if vals:
                        out[key] = vals
                    else:
                        out.pop(key, None)
                elif typ == "optint":
                    if text:
                        out[key] = int(text)
                    else:
                        out.pop(key, None)
                elif typ == "functions":
                    out[key] = parse_functions(text)
                elif typ == "aspects":
                    out[key] = parse_aspects(text)
                elif text or key in ("id", "name"):
                    out[key] = text
                else:
                    out.pop(key, None)
            except ValueError as e:
                raise ValueError(f"Zeile {r + 1}, Spalte „{head}“: {e}") from e
        return out

    def _save(self):
        try:
            items = [self._row_dict(r) for r in range(self.table.rowCount())]
        except ValueError as e:
            QMessageBox.warning(self, "Eingabefehler", str(e))
            return
        self.api.send({"cmd": "save_items", "kind": self.kind, "items": items})
        self.accept()

    # ----------------------------------------------------------- Kalibrierung
    def _calibration_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel("Kalibrieren (gespeicherte Weiche, markierte Zeile):"))
        self.spPulse = QSpinBox()
        self.spPulse.setRange(400, 2600)
        self.spPulse.setSingleStep(10)
        self.spPulse.setValue(1500)
        self.spPulse.setSuffix(" µs")
        btnGo = QPushButton("Anfahren")
        btnS = QPushButton("Gerade testen")
        btnT = QPushButton("Abzweig testen")
        btnGo.clicked.connect(lambda: self._pulse(self.spPulse.value()))
        btnS.clicked.connect(lambda: self._pulse_col("straight_us"))
        btnT.clicked.connect(lambda: self._pulse_col("turn_us"))
        self.spPulse.valueChanged.connect(lambda v: self._pulse(v, silent=True))
        for w in (self.spPulse, btnGo, btnS, btnT):
            row.addWidget(w)
        row.addStretch(1)
        return row

    def _current_id(self, silent: bool = False) -> str | None:
        r = self.table.currentRow()
        tid = self.table.item(r, 0).text().strip() if r >= 0 else None
        if tid is None or tid not in self.api.turnouts:
            if not silent:
                QMessageBox.information(self, "Kalibrieren",
                                        "Bitte eine bereits gespeicherte Weiche markieren.")
            return None
        return tid

    def _pulse(self, us: int, silent: bool = False):
        tid = self._current_id(silent)
        if tid:
            self.api.send({"cmd": "turnout_pulse", "id": tid, "us": us})

    def _pulse_col(self, key: str):
        r = self.table.currentRow()
        col = [c[0] for c in self.cols].index(key)
        if r >= 0:
            try:
                us = int(self.table.item(r, col).text())
            except ValueError:
                return
            self.spPulse.blockSignals(True)
            self.spPulse.setValue(us)
            self.spPulse.blockSignals(False)
            self._pulse(us)
