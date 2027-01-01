# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Märklin CS2-CAN-Protokoll (Gleisbox 60113/60116, MS2, CS2/CS3).

Aufbau der 29-Bit-CAN-ID:
    Bit 28..25  Priorität (4 Bit)
    Bit 24..17  Befehl   (8 Bit)
    Bit 16      Antwort-Bit
    Bit 15..0   Hash (Kollisionsauflösung, aus der UID des Absenders)

Für can2lan wird ein Frame als 13 Byte übertragen:
    4 Byte CAN-ID (Big Endian), 1 Byte DLC, 8 Byte Daten.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

# --- Befehle ---------------------------------------------------------------
CMD_SYSTEM = 0x00
CMD_LOCO_DISCOVERY = 0x01
CMD_LOCO_SPEED = 0x04
CMD_LOCO_DIRECTION = 0x05
CMD_LOCO_FUNCTION = 0x06
CMD_ACCESSORY = 0x0B
CMD_S88_EVENT = 0x11      # Rückmelde-Event (z. B. Link S88)
CMD_PING = 0x18
CMD_BOOTLOADER = 0x1B   # CAN-Bootloader-Dienst; 0x11 startet die Gleisbox-Software
BOOT_START = 0x11

# --- System-Unterbefehle (Datenbyte 4) -----------------------------------
SYS_STOP = 0x00
SYS_GO = 0x01
SYS_HALT = 0x02
SYS_LOCO_EMERGENCY_STOP = 0x03
SYS_LOCO_CYCLE_END = 0x04
SYS_OVERLOAD = 0x0A

# --- Richtung ---------------------------------------------------------------
DIR_KEEP = 0
DIR_FORWARD = 1
DIR_REVERSE = 2
DIR_TOGGLE = 3

# --- Lok-UID-Bereiche ---------------------------------------------------------
UID_BASE_MM = 0x0000      # Märklin-Motorola (MM1/MM2, also auch Delta)
UID_BASE_MFX = 0x4000
UID_BASE_DCC = 0xC000

# Gerätekennungen in der Ping-Antwort (Datenbyte 6..7)
DEVICE_NAMES = {
    0x0000: "Gleisbox",
    0x0010: "Gleisbox",
    0x0011: "Gleisbox",
    0x0020: "Connect 6021",
    0x0030: "MS2",
    0x0032: "MS2",
    0x0033: "MS2",
    0x0040: "Link S88",
    0xFFE0: "Wireless Devices",
    0xFFFF: "CS2/CS3",
}

SPEED_MAX = 1000
CAN_EFF_FLAG = 0x80000000
CAN_EFF_MASK = 0x1FFFFFFF


def compute_hash(uid: int) -> int:
    """Hash nach Märklin-Spezifikation aus einer 32-Bit-UID."""
    h = ((uid >> 16) ^ uid) & 0xFFFF
    return ((h << 3) & 0xFF00) | 0x0300 | (h & 0x7F)


def loco_uid(address: int, protocol: str = "mm") -> int:
    protocol = protocol.lower()
    if protocol in ("mm", "mm1", "mm2", "delta"):
        if not 1 <= address <= 255:
            raise ValueError(f"MM-Adresse {address} außerhalb 1..255")
        return UID_BASE_MM + address
    if protocol == "dcc":
        if not 1 <= address <= 10239:
            raise ValueError(f"DCC-Adresse {address} außerhalb 1..10239")
        return UID_BASE_DCC + address
    raise ValueError(f"Unbekanntes Protokoll: {protocol}")


@dataclass
class Frame:
    command: int
    data: bytes = b""
    response: bool = False
    hash: int = 0x0300
    prio: int = 0

    # -- CAN-ID ---------------------------------------------------------------
    @property
    def can_id(self) -> int:
        return ((self.prio & 0xF) << 25) | ((self.command & 0xFF) << 17) | \
               (int(self.response) << 16) | (self.hash & 0xFFFF)

    @classmethod
    def from_can_id(cls, can_id: int, data: bytes) -> "Frame":
        can_id &= CAN_EFF_MASK
        return cls(command=(can_id >> 17) & 0xFF,
                   data=bytes(data),
                   response=bool((can_id >> 16) & 1),
                   hash=can_id & 0xFFFF,
                   prio=(can_id >> 25) & 0xF)

    # -- can2lan (13 Byte) ----------------------------------------------------
    def to_lan(self) -> bytes:
        return struct.pack(">IB8s", self.can_id, len(self.data), self.data.ljust(8, b"\0"))

    @classmethod
    def from_lan(cls, raw: bytes) -> "Frame":
        if len(raw) != 13:
            raise ValueError("can2lan-Frame muss 13 Byte lang sein")
        can_id, dlc, data = struct.unpack(">IB8s", raw)
        return cls.from_can_id(can_id, data[:min(dlc, 8)])

    # -- SocketCAN (struct can_frame) ------------------------------------------
    def to_socketcan(self) -> bytes:
        return struct.pack("=IB3x8s", self.can_id | CAN_EFF_FLAG, len(self.data),
                           self.data.ljust(8, b"\0"))

    @classmethod
    def from_socketcan(cls, raw: bytes) -> "Frame":
        can_id, dlc, data = struct.unpack("=IB3x8s", raw[:16])
        return cls.from_can_id(can_id, data[:min(dlc, 8)])

    # -- Hilfen -------------------------------------------------------------------
    @property
    def uid(self) -> int | None:
        if len(self.data) >= 4:
            return struct.unpack(">I", self.data[:4])[0]
        return None

    def __str__(self) -> str:
        r = "R" if self.response else " "
        return f"CAN 0x{self.can_id:08X} {r} cmd=0x{self.command:02X} [{len(self.data)}] {self.data.hex(' ')}"


@dataclass
class Builder:
    """Erzeugt Befehle mit dem Hash der eigenen UID."""
    uid: int = 0x54495241  # "TIRA"
    hash: int = field(init=False)

    def __post_init__(self):
        self.hash = compute_hash(self.uid)

    def _f(self, cmd: int, data: bytes) -> Frame:
        return Frame(command=cmd, data=data, hash=self.hash)

    # System
    def system_go(self) -> Frame:
        return self._f(CMD_SYSTEM, struct.pack(">IB", 0, SYS_GO))

    def system_stop(self) -> Frame:
        return self._f(CMD_SYSTEM, struct.pack(">IB", 0, SYS_STOP))

    def system_halt(self) -> Frame:
        return self._f(CMD_SYSTEM, struct.pack(">IB", 0, SYS_HALT))

    def loco_emergency_stop(self, uid: int) -> Frame:
        return self._f(CMD_SYSTEM, struct.pack(">IB", uid, SYS_LOCO_EMERGENCY_STOP))

    # Lok
    def loco_speed(self, uid: int, speed: int) -> Frame:
        speed = max(0, min(SPEED_MAX, int(speed)))
        return self._f(CMD_LOCO_SPEED, struct.pack(">IH", uid, speed))

    def loco_direction(self, uid: int, direction: int) -> Frame:
        return self._f(CMD_LOCO_DIRECTION, struct.pack(">IB", uid, direction))

    def loco_function(self, uid: int, fn: int, value: int) -> Frame:
        return self._f(CMD_LOCO_FUNCTION, struct.pack(">IBB", uid, fn, value))

    # Geräte
    def ping(self) -> Frame:
        return self._f(CMD_PING, b"")

    def bootloader_query(self) -> Frame:
        """Bootloader-Abfrage (DLC 0), wie sie die MS2 nach dem Einschalten sendet."""
        return self._f(CMD_BOOTLOADER, b"")

    def bootloader_start(self, uid: int = 0) -> Frame:
        """Startet die Software der Gleisbox (uid 0 = alle). Ohne MS2 bleibt eine
        frisch eingeschaltete Gleisbox sonst im Bootloader: Sie bestätigt CAN-Rahmen,
        reagiert aber weder auf Ping noch auf Go."""
        return self._f(CMD_BOOTLOADER, struct.pack(">IB", uid, BOOT_START))


def describe(frame: Frame) -> dict:
    """Wertet einen Frame aus, soweit er für den Zustand relevant ist."""
    d = frame.data
    c = frame.command
    out: dict = {"cmd": c, "response": frame.response}
    if c == CMD_SYSTEM and len(d) >= 5:
        out.update(kind="system", uid=frame.uid, sub=d[4])
    elif c == CMD_LOCO_SPEED and len(d) >= 6:
        out.update(kind="speed", uid=frame.uid, speed=struct.unpack(">H", d[4:6])[0])
    elif c == CMD_LOCO_DIRECTION and len(d) >= 5:
        out.update(kind="direction", uid=frame.uid, direction=d[4])
    elif c == CMD_LOCO_FUNCTION and len(d) >= 6:
        out.update(kind="function", uid=frame.uid, fn=d[4], value=d[5])
    elif c == CMD_S88_EVENT and len(d) >= 6:
        dev, contact = struct.unpack(">HH", d[:4])
        out.update(kind="s88", device=dev, contact=contact, old=d[4], new=d[5])
    elif c == CMD_ACCESSORY and len(d) >= 5:
        out.update(kind="accessory", uid=frame.uid, position=d[4],
                   power=d[5] if len(d) >= 6 else 1)
    elif c == CMD_PING and frame.response and len(d) >= 8:
        uid, ver, dev = struct.unpack(">IHH", d[:8])
        out.update(kind="ping", uid=uid, version=f"{ver >> 8}.{ver & 0xFF}",
                   device=dev, device_name=DEVICE_NAMES.get(dev, f"Gerät 0x{dev:04X}"))
    else:
        out["kind"] = "other"
    return out
