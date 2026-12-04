# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Hardware am Raspberry Pi – ohne Fremdpakete (I2C über /dev/i2c-N).

Boards (in config.json unter "boards"):
  pca9685   16-Kanal-PWM über I2C, für Weichenservos (50 Hz)
  mcp23017  16 digitale Ausgänge über I2C, für Signale/Schalter
  pcf8574   8 digitale Ausgänge über I2C, z. B. Relaismodule (meist "invert": true)
  gpio     GPIO-Pins des Pi (BCM-Nummern), über gpiozero
  sim       nur Protokollausgabe, zum Testen ohne Hardware

Ausgänge werden als "board:pin" angegeben, z. B. "pi:17", "mcp1:A3", "mcp1:11".
"""
from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import time

log = logging.getLogger("tirail.hw")

I2C_SLAVE = 0x0703


# --------------------------------------------------------------------------
# I2C
# --------------------------------------------------------------------------
class I2CDevice:
    def __init__(self, bus: int, address: int):
        self.bus = bus
        self.address = address
        self.fd = os.open(f"/dev/i2c-{bus}", os.O_RDWR)
        fcntl.ioctl(self.fd, I2C_SLAVE, address)

    def write(self, *data: int):
        os.write(self.fd, bytes(data))

    def write_reg(self, reg: int, *values: int):
        self.write(reg, *values)

    def read_reg(self, reg: int, n: int = 1) -> bytes:
        os.write(self.fd, bytes([reg]))
        return os.read(self.fd, n)


# --------------------------------------------------------------------------
# PWM-Boards
# --------------------------------------------------------------------------
class PwmBoard:
    def set_pulse_us(self, channel: int, us: float): ...
    def off(self, channel: int): ...


class PCA9685(PwmBoard):
    MODE1, MODE2, PRESCALE, LED0_ON_L = 0x00, 0x01, 0xFE, 0x06
    OSC = 25_000_000

    def __init__(self, bus: int = 1, address: int = 0x40, freq: float = 50.0):
        self.dev = I2CDevice(bus, address)
        self.freq = freq
        prescale = round(self.OSC / (4096 * freq)) - 1
        self.period_us = 1_000_000 * (prescale + 1) * 4096 / self.OSC
        self.dev.write_reg(self.MODE1, 0x10)           # Sleep
        self.dev.write_reg(self.PRESCALE, prescale)
        self.dev.write_reg(self.MODE1, 0x20)           # Auto-Increment, Wake
        time.sleep(0.001)
        self.dev.write_reg(self.MODE1, 0xA0)           # Restart
        self.dev.write_reg(self.MODE2, 0x04)           # Totem-Pole-Ausgänge
        log.info("PCA9685 an I2C-%d/0x%02X, %.1f Hz", bus, address, freq)

    def set_pulse_us(self, channel: int, us: float):
        ticks = max(0, min(4095, round(us * 4096 / self.period_us)))
        self.dev.write_reg(self.LED0_ON_L + 4 * channel, 0, 0, ticks & 0xFF, ticks >> 8)

    def off(self, channel: int):
        # Full-Off-Bit: Servo bekommt keinen Impuls mehr (kein Brummen im Stand)
        self.dev.write_reg(self.LED0_ON_L + 4 * channel, 0, 0, 0, 0x10)


class SimPwm(PwmBoard):
    def __init__(self, name: str):
        self.name = name

    def set_pulse_us(self, channel: int, us: float):
        log.debug("[sim %s] PWM Kanal %d = %.0f µs", self.name, channel, us)

    def off(self, channel: int):
        log.debug("[sim %s] PWM Kanal %d aus", self.name, channel)


# --------------------------------------------------------------------------
# Digitale Ausgänge
# --------------------------------------------------------------------------
class OutputBoard:
    def __init__(self, invert: bool = False):
        self.invert = invert

    def set(self, pin: int, value: bool):
        self._write(pin, bool(value) != self.invert)

    def _write(self, pin: int, level: bool): ...

    @staticmethod
    def parse_pin(pin: str) -> int:
        return int(pin)


class MCP23017(OutputBoard):
    IODIRA, IODIRB, OLATA, OLATB = 0x00, 0x01, 0x14, 0x15

    def __init__(self, bus: int = 1, address: int = 0x20, invert: bool = False):
        super().__init__(invert)
        self.dev = I2CDevice(bus, address)
        self.iodir = 0xFFFF   # alles Eingang, bis ein Pin benutzt wird
        self.olat = 0x0000
        self.dev.write_reg(self.OLATA, 0x00, 0x00)
        log.info("MCP23017 an I2C-%d/0x%02X", bus, address)

    @staticmethod
    def parse_pin(pin: str) -> int:
        p = str(pin).upper()
        if p[0] in "AB":
            return (0 if p[0] == "A" else 8) + int(p[1:])
        return int(p)

    def _write(self, pin: int, level: bool):
        if self.iodir & (1 << pin):
            self.iodir &= ~(1 << pin)
            self.dev.write_reg(self.IODIRA, self.iodir & 0xFF, self.iodir >> 8)
        if level:
            self.olat |= 1 << pin
        else:
            self.olat &= ~(1 << pin)
        self.dev.write_reg(self.OLATA, self.olat & 0xFF, self.olat >> 8)


class PCF8574(OutputBoard):
    """8 Ausgänge über I2C (0x20–0x27, PCF8574A: 0x38–0x3F).
    Typische Relaismodule schalten bei LOW → "invert": true setzen."""

    def __init__(self, bus: int = 1, address: int = 0x20, invert: bool = False):
        super().__init__(invert)
        self.dev = I2CDevice(bus, address)
        self.port = 0xFF if invert else 0x00     # alle Ausgänge "aus"
        self.dev.write(self.port)
        log.info("PCF8574 an I2C-%d/0x%02X%s", bus, address, " (invertiert)" if invert else "")

    @staticmethod
    def parse_pin(pin: str) -> int:
        p = str(pin).upper().lstrip("P")
        n = int(p)
        if not 0 <= n <= 7:
            raise ValueError(f"PCF8574 hat nur Pins 0..7 (nicht {pin})")
        return n

    def _write(self, pin: int, level: bool):
        if level:
            self.port |= 1 << pin
        else:
            self.port &= ~(1 << pin)
        self.dev.write(self.port)


class GpioOutputs(OutputBoard):
    def __init__(self, invert: bool = False):
        super().__init__(invert)
        try:
            from gpiozero import DigitalOutputDevice  # auf Raspberry Pi OS vorinstalliert
        except ImportError as e:
            raise RuntimeError("Für GPIO-Ausgänge wird gpiozero benötigt "
                               "(sudo apt install python3-gpiozero)") from e
        self._cls = DigitalOutputDevice
        self.devices: dict[int, object] = {}

    def _write(self, pin: int, level: bool):
        dev = self.devices.get(pin)
        if dev is None:
            dev = self.devices[pin] = self._cls(pin)
        dev.value = 1 if level else 0


class SimOutputs(OutputBoard):
    def __init__(self, name: str, invert: bool = False, pin_parser=None):
        super().__init__(invert)
        self.name = name
        self.state: dict[int, bool] = {}
        if pin_parser:
            self.parse_pin = pin_parser

    def _write(self, pin: int, level: bool):
        self.state[pin] = level
        log.debug("[sim %s] Pin %d = %d", self.name, pin, level)


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
PIN_PARSERS = {"mcp23017": MCP23017.parse_pin, "pcf8574": PCF8574.parse_pin}


def _addr(v) -> int:
    return int(v, 0) if isinstance(v, str) else int(v)


class Hardware:
    def __init__(self, boards_cfg: dict, simulate: bool = False):
        self.pwm: dict[str, PwmBoard] = {}
        self.outputs: dict[str, OutputBoard] = {}
        self.errors: list[str] = []
        for name, c in boards_cfg.items():
            t = c.get("type")
            try:
                if simulate or t == "sim":
                    if t == "pca9685":
                        self.pwm[name] = SimPwm(name)
                    else:
                        self.outputs[name] = SimOutputs(name, c.get("invert", False),
                                                        PIN_PARSERS.get(t))
                elif t == "pca9685":
                    self.pwm[name] = PCA9685(c.get("bus", 1), _addr(c.get("address", 0x40)),
                                             float(c.get("freq", 50)))
                elif t == "mcp23017":
                    self.outputs[name] = MCP23017(c.get("bus", 1), _addr(c.get("address", 0x20)),
                                                  c.get("invert", False))
                elif t == "pcf8574":
                    self.outputs[name] = PCF8574(c.get("bus", 1), _addr(c.get("address", 0x20)),
                                                 c.get("invert", False))
                elif t == "gpio":
                    self.outputs[name] = GpioOutputs(c.get("invert", False))
                else:
                    raise ValueError(f"unbekannter Board-Typ '{t}'")
            except Exception as e:
                msg = f"Board '{name}' ({t}): {e} – wird simuliert"
                log.error(msg)
                self.errors.append(msg)
                if t == "pca9685":
                    self.pwm[name] = SimPwm(name)
                else:
                    self.outputs[name] = SimOutputs(name, c.get("invert", False),
                                                    PIN_PARSERS.get(t))

    def set_output(self, spec: str, value: bool):
        board_name, _, pin = spec.partition(":")
        board = self.outputs.get(board_name)
        if board is None:
            raise KeyError(f"Ausgabe-Board '{board_name}' nicht definiert")
        board.set(board.parse_pin(pin), value)

    def pwm_board(self, name: str) -> PwmBoard:
        if name not in self.pwm:
            raise KeyError(f"PWM-Board '{name}' nicht definiert")
        return self.pwm[name]


# --------------------------------------------------------------------------
# Weichen (Servo)
# --------------------------------------------------------------------------
class ServoTurnout:
    STEP_MS = 20

    def __init__(self, cfg: dict, hw: Hardware):
        self.cfg = cfg
        self.hw = hw
        self.id = cfg["id"]
        self.pwm = hw.pwm_board(cfg.get("board", "pwm1"))
        self.channel = int(cfg.get("channel", 0))
        self.state = "straight"
        self.position_us: float | None = None
        self._task: asyncio.Task | None = None

    def pulse_for(self, state: str) -> float:
        return float(self.cfg.get("turn_us" if state == "turn" else "straight_us", 1500))

    async def set_state(self, state: str, instant: bool = False):
        if state not in ("straight", "turn"):
            raise ValueError("Zustand muss 'straight' oder 'turn' sein")
        self.state = state
        fb = self.cfg.get("feedback_output")
        if fb:
            self.hw.set_output(fb, state == "turn")
        await self.move_to(self.pulse_for(state), instant)

    async def move_to(self, target: float, instant: bool = False):
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = asyncio.ensure_future(self._move(target, instant))
        try:
            await asyncio.shield(self._task)
        except asyncio.CancelledError:
            pass

    async def _move(self, target: float, instant: bool):
        move_ms = 0 if instant or self.position_us is None else int(self.cfg.get("move_ms", 800))
        start = self.position_us if self.position_us is not None else target
        steps = max(1, move_ms // self.STEP_MS)
        for i in range(1, steps + 1):
            pos = start + (target - start) * i / steps
            self.pwm.set_pulse_us(self.channel, pos)
            self.position_us = pos
            if i < steps:
                await asyncio.sleep(self.STEP_MS / 1000)
        if self.cfg.get("detach", True):
            await asyncio.sleep(0.3)
            self.pwm.off(self.channel)


# --------------------------------------------------------------------------
# Signale und Schalter
# --------------------------------------------------------------------------
class Signal:
    """aspects: {"Hp0": {"pi:17": 1, "pi:27": 0}, "Hp1": {...}}"""

    def __init__(self, cfg: dict, hw: Hardware):
        self.cfg = cfg
        self.hw = hw
        self.id = cfg["id"]
        self.aspects: dict[str, dict[str, int]] = cfg.get("aspects", {})
        self.aspect = cfg.get("default") or next(iter(self.aspects), "")

    def set_aspect(self, aspect: str):
        if aspect not in self.aspects:
            raise ValueError(f"Signal {self.id}: unbekanntes Signalbild '{aspect}'")
        self.aspect = aspect
        for spec, val in self.aspects[aspect].items():
            self.hw.set_output(spec, bool(val))


class Switch:
    """Einfacher Ein/Aus-Ausgang (Beleuchtung, Entkuppler, Relais ...)."""

    def __init__(self, cfg: dict, hw: Hardware):
        self.cfg = cfg
        self.hw = hw
        self.id = cfg["id"]
        self.on = False

    def set(self, on: bool):
        self.on = bool(on)
        self.hw.set_output(self.cfg["output"], self.on)
