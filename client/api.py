# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""WebSocket-Verbindung zum TiRail-Server und lokaler Zustandsspiegel."""
from __future__ import annotations

import json

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtWebSockets import QWebSocket


class Api(QObject):
    connectedChanged = pyqtSignal(bool)
    stateChanged = pyqtSignal()            # kompletter Zustand neu
    locoChanged = pyqtSignal(str)          # Lok-ID
    itemsChanged = pyqtSignal()            # Weichen/Signale/Schalter
    layoutChanged = pyqtSignal()
    powerChanged = pyqtSignal(object)      # True/False/None
    devicesChanged = pyqtSignal()
    accessoryChanged = pyqtSignal(str)     # Zubehör-ID (TiH0-Funktionsmodelle)
    error = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.url = ""
        self.ws = QWebSocket()
        self.ws.connected.connect(self._on_connected)
        self.ws.disconnected.connect(self._on_disconnected)
        self.ws.textMessageReceived.connect(self._on_text)
        self.retry = QTimer(self, interval=2000, singleShot=True)
        self.retry.timeout.connect(self._open)
        self.is_connected = False
        self._req = 0
        self.clear()

    def clear(self):
        self.locos: dict[str, dict] = {}
        self.turnouts: dict[str, dict] = {}
        self.signals: dict[str, dict] = {}
        self.switches: dict[str, dict] = {}
        self.sensors: dict[str, dict] = {}
        self.accessories: dict[str, dict] = {}
        self.layout: dict = {"cols": 24, "rows": 10, "tiles": []}
        self.tile_defs: dict = {}
        self.directions: list[str] = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
        self.power = None
        self.devices: list[dict] = []
        self.can: dict = {}
        self.hardware_errors: list[str] = []

    # ---------------------------------------------------------- Verbindung
    def connect_to(self, host: str):
        host = host.strip()
        if "://" not in host:
            host = f"ws://{host}"
        if not host.rstrip("/").endswith("/ws"):
            host = host.rstrip("/") + "/ws"
        self.url = host
        self.ws.abort()
        self._open()

    def _open(self):
        if self.url:
            self.ws.open(QUrl(self.url))

    def _on_connected(self):
        self.is_connected = True
        self.connectedChanged.emit(True)

    def _on_disconnected(self):
        was = self.is_connected
        self.is_connected = False
        if was:
            self.connectedChanged.emit(False)
        self.retry.start()

    def send(self, msg: dict) -> int:
        self._req += 1
        msg = {**msg, "req": self._req}
        if self.is_connected:
            self.ws.sendTextMessage(json.dumps(msg))
        else:
            self.error.emit("Nicht mit dem Server verbunden")
        return self._req

    # ---------------------------------------------------------- Empfang
    @staticmethod
    def _by_id(items):
        return {i["id"]: i for i in items}

    def _on_text(self, text: str):
        try:
            m = json.loads(text)
        except ValueError:
            return
        t = m.get("type")
        if t == "state":
            self.locos = self._by_id(m["locos"])
            self.turnouts = self._by_id(m["turnouts"])
            self.signals = self._by_id(m["signals"])
            self.switches = self._by_id(m["switches"])
            self.sensors = self._by_id(m.get("sensors", []))
            self.accessories = self._by_id(m.get("accessories", []))
            self.layout = m["layout"]
            self.tile_defs = m["tile_defs"]
            self.directions = m["directions"]
            self.power = m["power"]
            self.devices = m["devices"]
            self.can = m.get("can", {})
            self.hardware_errors = m.get("hardware_errors", [])
            self.stateChanged.emit()
        elif t == "power":
            self.power = m["on"]
            self.powerChanged.emit(self.power)
            if m.get("overload"):
                self.error.emit("Überlast / Kurzschluss – Gleis ausgeschaltet")
        elif t == "loco":
            self.locos[m["loco"]["id"]] = m["loco"]
            self.locoChanged.emit(m["loco"]["id"])
        elif t == "turnout" and m["id"] in self.turnouts:
            self.turnouts[m["id"]]["state"] = m["state"]
            self.itemsChanged.emit()
        elif t == "signal" and m["id"] in self.signals:
            self.signals[m["id"]]["aspect"] = m["aspect"]
            self.itemsChanged.emit()
        elif t == "switch" and m["id"] in self.switches:
            self.switches[m["id"]]["on"] = m["on"]
            self.itemsChanged.emit()
        elif t == "sensor" and m["id"] in self.sensors:
            self.sensors[m["id"]]["occupied"] = m["occupied"]
            self.itemsChanged.emit()
        elif t == "accessory":
            a = m["accessory"]
            self.accessories[a["id"]] = a
            self.accessoryChanged.emit(a["id"])
        elif t == "layout":
            self.layout = m["layout"]
            self.layoutChanged.emit()
        elif t == "devices":
            self.devices = m["devices"]
            self.devicesChanged.emit()
        elif t == "error":
            self.error.emit(m.get("message", "Fehler"))
