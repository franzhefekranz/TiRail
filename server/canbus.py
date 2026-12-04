# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""CAN-Anbindung: SocketCAN (nur Standardbibliothek) und Simulation.

Der CanHub verteilt jeden Frame an alle Teilnehmer:
  - Frames vom Bus      -> Controller + can2lan-Clients
  - Frames vom Controller -> Bus + can2lan-Clients
  - Frames von can2lan  -> Bus + Controller + übrige can2lan-Clients
"""
from __future__ import annotations

import asyncio
import logging
import socket
import struct
from typing import Callable

from .protocol import (CMD_LOCO_DIRECTION, CMD_LOCO_FUNCTION, CMD_LOCO_SPEED,
                       CMD_PING, CMD_SYSTEM, Frame)

log = logging.getLogger("tirail.can")

Listener = Callable[[Frame, object], None]


class CanHub:
    def __init__(self, backend: "BaseBus"):
        self.backend = backend
        self.listeners: list[Listener] = []
        backend.on_receive = self._from_bus

    def add_listener(self, fn: Listener):
        self.listeners.append(fn)

    def _dispatch(self, frame: Frame, origin: object):
        for fn in list(self.listeners):
            try:
                fn(frame, origin)
            except Exception:  # pragma: no cover
                log.exception("Fehler im CAN-Listener")

    def _from_bus(self, frame: Frame):
        self._dispatch(frame, self.backend)

    async def send(self, frame: Frame, origin: object = None):
        log.debug("TX %s", frame)
        await self.backend.send(frame)
        self._dispatch(frame, origin)

    @property
    def connected(self) -> bool:
        return self.backend.connected

    async def run(self):
        await self.backend.run()


class BaseBus:
    on_receive: Callable[[Frame], None] = staticmethod(lambda f: None)
    connected = False
    name = "?"

    async def send(self, frame: Frame):
        raise NotImplementedError

    async def run(self):
        raise NotImplementedError


class SocketCanBus(BaseBus):
    """Raw-SocketCAN. Interface vorher einrichten, z. B.:
        sudo ip link set can0 up type can bitrate 250000
    """

    def __init__(self, interface: str = "can0", retry_s: float = 5.0):
        self.interface = interface
        self.name = interface
        self.retry_s = retry_s
        self.sock: socket.socket | None = None

    def _open(self) -> socket.socket:
        s = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        s.bind((self.interface,))
        s.setblocking(False)
        return s

    async def send(self, frame: Frame):
        if not self.sock:
            log.warning("CAN %s nicht verbunden – Frame verworfen: %s", self.interface, frame)
            return
        loop = asyncio.get_running_loop()
        try:
            await loop.sock_sendall(self.sock, frame.to_socketcan())
        except OSError as e:
            log.error("CAN-Sendefehler: %s", e)

    async def run(self):
        loop = asyncio.get_running_loop()
        while True:
            try:
                self.sock = self._open()
                self.connected = True
                log.info("CAN-Interface %s geöffnet", self.interface)
                while True:
                    raw = await loop.sock_recv(self.sock, 16)
                    if len(raw) < 16:
                        continue
                    can_id = struct.unpack("=I", raw[:4])[0]
                    if not can_id & 0x80000000:   # nur Extended Frames (Märklin)
                        continue
                    frame = Frame.from_socketcan(raw)
                    log.debug("RX %s", frame)
                    self.on_receive(frame)
            except asyncio.CancelledError:
                raise
            except OSError as e:
                log.error("CAN-Interface %s: %s – neuer Versuch in %.0f s",
                          self.interface, e, self.retry_s)
            finally:
                self.connected = False
                if self.sock:
                    self.sock.close()
                    self.sock = None
            await asyncio.sleep(self.retry_s)


class SimBus(BaseBus):
    """Simuliert eine Gleisbox: beantwortet Ping und bestätigt Befehle
    (Antwort-Bit gesetzt), wie es die echte Box tut."""

    GLEISBOX_UID = 0x47434A2F

    def __init__(self):
        self.name = "Simulation"
        self.connected = True
        self.sent: list[Frame] = []

    async def send(self, frame: Frame):
        self.sent.append(frame)
        if frame.response:
            return
        asyncio.get_running_loop().call_later(0.01, self._answer, frame)

    def _answer(self, f: Frame):
        gb_hash = 0x0300
        if f.command == CMD_PING:
            data = struct.pack(">IHH", self.GLEISBOX_UID, 0x0129, 0x0010)
            self.on_receive(Frame(CMD_PING, data, response=True, hash=gb_hash))
        elif f.command in (CMD_SYSTEM, CMD_LOCO_SPEED, CMD_LOCO_DIRECTION, CMD_LOCO_FUNCTION):
            self.on_receive(Frame(f.command, f.data, response=True, hash=gb_hash))

    async def run(self):
        log.info("CAN im Simulationsmodus (keine Gleisbox angeschlossen)")
        while True:
            await asyncio.sleep(3600)


def make_bus(cfg: dict) -> BaseBus:
    iface = cfg.get("interface", "can0")
    if iface == "sim":
        return SimBus()
    if not hasattr(socket, "AF_CAN"):
        log.warning("SocketCAN gibt es nur unter Linux – CAN läuft im Simulationsmodus")
        return SimBus()
    return SocketCanBus(iface)
