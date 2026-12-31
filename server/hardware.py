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
Eingänge (Melder) genauso, MCP23017/PCF8574/GPIO können beides.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time

log = logging.getLogger("tirail.hw")

I2C_SLAVE = 0x0703


# --------------------------------------------------------------------------
# I2C
# --------------------------------------------------------------------------
SYS_I2C = "/sys/class/i2c-adapter"


def resolve_bus(bus, mux_channel=None, sysfs: str = SYS_I2C) -> int:
    """Busnummer für /dev/i2c-N bestimmen.

    Ohne mux_channel ist das einfach `bus`. Mit I2C-Switch (TCA9548A/PCA9548A über
    dtoverlay=i2c-mux) legt Linux je Kanal einen eigenen Bus an, dessen Nummer nicht
    fest ist. Er heißt in sysfs „i2c-<bus>-mux (chan_id <kanal>)“ – danach wird gesucht."""
    bus = int(bus)
    if mux_channel is None:
        return bus
    want = f"i2c-{bus}-mux (chan_id {int(mux_channel)})"
    try:
        entries = os.listdir(sysfs)
    except OSError:
        entries = []
    for e in sorted(entries):
        try:
            with open(os.path.join(sysfs, e, "name")) as f:
                if f.read().strip() == want:
                    return int(e.split("-")[1])
        except (OSError, ValueError, IndexError):
            continue
    raise OSError(f"I2C-Switch Kanal {mux_channel} an Bus {bus} nicht gefunden "
                  f"(dtoverlay=i2c-mux,pca9548,addr=… in /boot/firmware/config.txt?)")


class I2CDevice:
    def __init__(self, bus: int, address: int):
        self.bus = bus
        self.address = address
        import fcntl  # nur unter Linux vorhanden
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

    def set_duty(self, channel: int, duty: float):
        """Tastgrad 0..1 (Gleichstrommotor am Motortreiber, LED-Helligkeit)."""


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

    def set_duty(self, channel: int, duty: float):
        d = max(0.0, min(1.0, duty))
        if d >= 1.0:          # Full-On-Bit
            self.dev.write_reg(self.LED0_ON_L + 4 * channel, 0, 0x10, 0, 0)
        elif d <= 0.0:
            self.off(channel)
        else:
            t = round(d * 4095)
            self.dev.write_reg(self.LED0_ON_L + 4 * channel, 0, 0, t & 0xFF, t >> 8)

    def off(self, channel: int):
        # Full-Off-Bit: Servo bekommt keinen Impuls mehr (kein Brummen im Stand)
        self.dev.write_reg(self.LED0_ON_L + 4 * channel, 0, 0, 0, 0x10)


class SimPwm(PwmBoard):
    def __init__(self, name: str):
        self.name = name
        self.duty: dict[int, float] = {}

    def set_pulse_us(self, channel: int, us: float):
        log.debug("[sim %s] PWM Kanal %d = %.0f µs", self.name, channel, us)

    def off(self, channel: int):
        self.duty[channel] = 0.0
        log.debug("[sim %s] PWM Kanal %d aus", self.name, channel)

    def set_duty(self, channel: int, duty: float):
        self.duty[channel] = max(0.0, min(1.0, duty))
        log.debug("[sim %s] PWM Kanal %d = %.0f %%", self.name, channel, 100 * duty)


# --------------------------------------------------------------------------
# Digitale Ausgänge
# --------------------------------------------------------------------------
class OutputBoard:
    def __init__(self, invert: bool = False):
        self.invert = invert

    def set(self, pin: int, value: bool):
        self._write(pin, bool(value) != self.invert)

    def _write(self, pin: int, level: bool): ...

    def set_many(self, values: dict[int, bool]):
        """Mehrere Ausgänge auf einmal (Schrittmotor-Spulen). Boards mit Port-Register
        schreiben alle Pins in einem Zugriff."""
        for pin, v in values.items():
            self.set(pin, v)

    def set_pwm(self, pin: int, duty: float):
        raise NotImplementedError(f"{type(self).__name__} kann kein PWM – PCA9685 oder GPIO nehmen")

    # Eingänge (Melder). Pegel = elektrischer Pegel, unabhängig von invert.
    def setup_input(self, pin: int, pull_up: bool = True, latch: bool = False):
        raise NotImplementedError(f"{type(self).__name__} hat keine Eingänge")

    def read_levels(self, pins: list[int]) -> dict[int, bool]:
        raise NotImplementedError

    def read_captured(self, pins: list[int]) -> dict[int, bool]:
        """Pegel, die seit dem letzten Lesen kurz anlagen (Reedkontakte).
        Nur Pins mit latch=True; Boards ohne Hardware-Unterstützung liefern {}."""
        return {}

    @staticmethod
    def parse_pin(pin: str) -> int:
        return int(pin)


class MCP23017(OutputBoard):
    IODIRA, IODIRB, GPINTENA, INTCONA, GPPUA = 0x00, 0x01, 0x04, 0x08, 0x0C
    INTFA, INTCAPA, GPIOA, OLATA, OLATB = 0x0E, 0x10, 0x12, 0x14, 0x15

    def __init__(self, bus: int = 1, address: int = 0x20, invert: bool = False):
        super().__init__(invert)
        self.dev = I2CDevice(bus, address)
        self.iodir = 0xFFFF   # alles Eingang, bis ein Pin benutzt wird
        self.gppu = 0x0000
        self.gpinten = 0x0000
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

    def set_many(self, values: dict[int, bool]):
        mask = 0
        for pin, v in values.items():
            mask |= 1 << pin
            if bool(v) != self.invert:
                self.olat |= 1 << pin
            else:
                self.olat &= ~(1 << pin)
        if self.iodir & mask:
            self.iodir &= ~mask
            self.dev.write_reg(self.IODIRA, self.iodir & 0xFF, self.iodir >> 8)
        self.dev.write_reg(self.OLATA, self.olat & 0xFF, self.olat >> 8)

    def setup_input(self, pin: int, pull_up: bool = True, latch: bool = False):
        self.iodir |= 1 << pin
        self.dev.write_reg(self.IODIRA, self.iodir & 0xFF, self.iodir >> 8)
        if pull_up:
            self.gppu |= 1 << pin
        else:
            self.gppu &= ~(1 << pin)
        self.dev.write_reg(self.GPPUA, self.gppu & 0xFF, self.gppu >> 8)
        if latch:
            # Interrupt-on-change: der Chip hält den Pegel beim ersten Wechsel in INTCAP fest,
            # bis er gelesen wird. So geht ein kurzer Reed-Impuls zwischen zwei Abfragen nicht verloren.
            self.gpinten |= 1 << pin
            self.dev.write_reg(self.INTCONA, 0x00, 0x00)          # Vergleich mit vorherigem Pegel
            self.dev.write_reg(self.GPINTENA, self.gpinten & 0xFF, self.gpinten >> 8)

    def read_captured(self, pins: list[int]) -> dict[int, bool]:
        if not self.gpinten:
            return {}
        f = self.dev.read_reg(self.INTFA, 2)
        intf = f[0] | (f[1] << 8)
        if not intf & self.gpinten:
            return {}
        c = self.dev.read_reg(self.INTCAPA, 2)                     # Lesen löscht den Interrupt
        cap = c[0] | (c[1] << 8)
        return {p: bool(cap & (1 << p)) for p in pins if intf & (1 << p)}

    def read_levels(self, pins: list[int]) -> dict[int, bool]:
        raw = self.dev.read_reg(self.GPIOA, 2)
        v = raw[0] | (raw[1] << 8)
        return {p: bool(v & (1 << p)) for p in pins}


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

    input_mask = 0

    def _write(self, pin: int, level: bool):
        if level:
            self.port |= 1 << pin
        else:
            self.port &= ~(1 << pin)
        self.dev.write(self.port | self.input_mask)   # Eingänge bleiben HIGH

    def set_many(self, values: dict[int, bool]):
        for pin, v in values.items():
            if bool(v) != self.invert:
                self.port |= 1 << pin
            else:
                self.port &= ~(1 << pin)
        self.dev.write(self.port | self.input_mask)

    def setup_input(self, pin: int, pull_up: bool = True, latch: bool = False):
        # latch wird nicht unterstützt: für Reedkontakte sensor_poll_ms klein halten (z. B. 5)
        # quasi-bidirektional: Pin auf HIGH lassen, dann kann ihn der Optokoppler nach LOW ziehen
        self.input_mask |= 1 << pin
        self.dev.write(self.port | self.input_mask)

    def read_levels(self, pins: list[int]) -> dict[int, bool]:
        v = os.read(self.dev.fd, 1)[0]
        return {p: bool(v & (1 << p)) for p in pins}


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
        self.pwm_devices: dict[int, object] = {}
        self.inputs: dict[int, tuple[object, bool]] = {}
        self._captured = {}

    def _write(self, pin: int, level: bool):
        dev = self.devices.get(pin)
        if dev is None:
            dev = self.devices[pin] = self._cls(pin)
        dev.value = 1 if level else 0

    def set_pwm(self, pin: int, duty: float):
        from gpiozero import PWMOutputDevice
        dev = self.pwm_devices.get(pin)
        if dev is None:
            dev = self.pwm_devices[pin] = PWMOutputDevice(pin, frequency=1000)
        d = max(0.0, min(1.0, duty))
        dev.value = (1 - d) if self.invert else d

    def setup_input(self, pin: int, pull_up: bool = True, latch: bool = False):
        from gpiozero import DigitalInputDevice
        dev = DigitalInputDevice(pin, pull_up=pull_up)
        self.inputs[pin] = (dev, pull_up)
        if latch:
            # Flanken-Interrupt: aktiver Pegel = LOW bei Pull-up
            def seen(p=pin, lvl=not pull_up):
                self._captured[p] = lvl
            dev.when_activated = seen


    def read_captured(self, pins: list[int]) -> dict[int, bool]:
        if not self._captured:
            return {}
        out = {p: self._captured.pop(p) for p in pins if p in self._captured}
        return out

    def read_levels(self, pins: list[int]) -> dict[int, bool]:
        out = {}
        for p in pins:
            dev, pull_up = self.inputs[p]
            # gpiozero: value=1 heißt "aktiv"; bei Pull-up ist aktiv = LOW
            out[p] = (not dev.value) if pull_up else bool(dev.value)
        return out


class SimOutputs(OutputBoard):
    def __init__(self, name: str, invert: bool = False, pin_parser=None):
        super().__init__(invert)
        self.name = name
        self.state: dict[int, bool] = {}
        self.levels: dict[int, bool] = {}     # simulierte Eingangspegel
        self.captured: dict[int, bool] = {}   # simulierte kurze Impulse
        if pin_parser:
            self.parse_pin = pin_parser

    def _write(self, pin: int, level: bool):
        self.state[pin] = level
        log.debug("[sim %s] Pin %d = %d", self.name, pin, level)

    def set_pwm(self, pin: int, duty: float):
        self.state[pin] = max(0.0, min(1.0, duty))

    def setup_input(self, pin: int, pull_up: bool = True, latch: bool = False):
        self.levels.setdefault(pin, pull_up)   # offen = Ruhepegel

    def read_levels(self, pins: list[int]) -> dict[int, bool]:
        return {p: self.levels.get(p, True) for p in pins}


    def read_captured(self, pins: list[int]) -> dict[int, bool]:
        return {p: self.captured.pop(p) for p in pins if p in self.captured}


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
        self.simulate = bool(simulate)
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
                    self.pwm[name] = PCA9685(resolve_bus(c.get("bus", 1), c.get("mux_channel")), _addr(c.get("address", 0x40)),
                                             float(c.get("freq", 50)))
                elif t == "mcp23017":
                    self.outputs[name] = MCP23017(resolve_bus(c.get("bus", 1), c.get("mux_channel")), _addr(c.get("address", 0x20)),
                                                  c.get("invert", False))
                elif t == "pcf8574":
                    self.outputs[name] = PCF8574(resolve_bus(c.get("bus", 1), c.get("mux_channel")), _addr(c.get("address", 0x20)),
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

    def _board_pin(self, spec: str) -> tuple[OutputBoard, int]:
        board_name, _, pin = spec.partition(":")
        board = self.outputs.get(board_name)
        if board is None:
            raise KeyError(f"Board '{board_name}' nicht definiert")
        return board, board.parse_pin(pin)

    def set_output(self, spec: str, value: bool):
        board, pin = self._board_pin(spec)
        board.set(pin, value)

    def set_outputs(self, values: dict[str, bool]):
        """Mehrere Ausgänge setzen, je Board in einem Zugriff."""
        groups: dict[str, dict[int, bool]] = {}
        for spec, v in values.items():
            board_name, _, pin = spec.partition(":")
            board = self.outputs.get(board_name)
            if board is None:
                raise KeyError(f"Board '{board_name}' nicht definiert")
            groups.setdefault(board_name, {})[board.parse_pin(pin)] = bool(v)
        for name, vals in groups.items():
            self.outputs[name].set_many(vals)

    def set_pwm(self, spec: str, duty: float):
        """PWM-Ausgang: "pwm1:3" (PCA9685-Kanal) oder "pi:12" (GPIO, 1 kHz)."""
        board_name, _, pin = spec.partition(":")
        if board_name in self.pwm:
            self.pwm[board_name].set_duty(int(pin), duty)
        else:
            board, p = self._board_pin(spec)
            board.set_pwm(p, duty)

    def is_sim(self, spec: str) -> bool:
        board_name = spec.partition(":")[0]
        b = self.pwm.get(board_name) or self.outputs.get(board_name)
        return b is None or isinstance(b, (SimOutputs, SimPwm))

    def setup_input(self, spec: str, pull_up: bool = True, latch: bool = False):
        board, pin = self._board_pin(spec)
        board.setup_input(pin, pull_up, latch)

    def read_inputs(self, specs: list[str]) -> dict[str, tuple[bool, bool | None]]:
        """Liest alle Eingänge, pro Board möglichst mit einem Zugriff.
        Ergebnis: spec -> (aktueller Pegel, kurz festgehaltener Pegel oder None)."""
        groups: dict[str, list[tuple[str, int]]] = {}
        for spec in specs:
            board_name, _, pin = spec.partition(":")
            board = self.outputs[board_name]
            groups.setdefault(board_name, []).append((spec, board.parse_pin(pin)))
        out: dict[str, tuple[bool, bool | None]] = {}
        for board_name, items in groups.items():
            board = self.outputs[board_name]
            pins = [p for _, p in items]
            captured = board.read_captured(pins)
            levels = board.read_levels(pins)
            for spec, p in items:
                out[spec] = (levels[p], captured.get(p))
        return out

    def sim_input(self, spec: str, level: bool, pulse: bool = False) -> bool:
        board, pin = self._board_pin(spec)
        if not isinstance(board, SimOutputs):
            return False
        if pulse:
            board.captured[pin] = bool(level)    # kurzer Impuls, Ruhepegel bleibt
        else:
            board.levels[pin] = bool(level)
        return True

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

    @property
    def pulse_ms(self) -> int:
        return int(self.cfg.get("pulse_ms") or 0)

    def set_aspect(self, aspect: str):
        if aspect not in self.aspects:
            raise ValueError(f"Signal {self.id}: unbekanntes Signalbild '{aspect}'")
        self.aspect = aspect
        for spec, val in self.aspects[aspect].items():
            self.hw.set_output(spec, bool(val))

    def release(self):
        """Nach einem Stellimpuls (Formsignal mit Spulen) alle Ausgänge abschalten."""
        for outs in self.aspects.values():
            for spec in outs:
                self.hw.set_output(spec, False)


class Switch:
    """Ein/Aus-Ausgang (Beleuchtung, Relais ...).
    pulse_ms > 0: nur kurzer Impuls (Entkupplungsgleis, Spulen).
    max_on_s > 0: schaltet nach dieser Zeit automatisch ab (Sicherheit)."""

    def __init__(self, cfg: dict, hw: Hardware):
        self.cfg = cfg
        self.hw = hw
        self.id = cfg["id"]
        self.on = False

    @property
    def pulse_ms(self) -> int:
        return int(self.cfg.get("pulse_ms") or 0)

    @property
    def max_on_s(self) -> float:
        return float(self.cfg.get("max_on_s") or 0)

    def set(self, on: bool):
        self.on = bool(on)
        self.hw.set_output(self.cfg["output"], self.on)


# --------------------------------------------------------------------------
# Melder (Gleisbesetzt, Taster, Kontakte)
# --------------------------------------------------------------------------
class Sensor:
    """Melder. Drei Arten ("kind"):

    occupancy  Dauer-Melder, z. B. Optokoppler am isolierten Gleisabschnitt (Standard).
    contact    Moment-Kontakt, z. B. Reedkontakt mit Magnet unter der Lok. Ein kurzer Impuls
               zählt als "ausgelöst" und bleibt hold_ms lang sichtbar. Der Eingang wird
               gelatcht (MCP23017-Interrupt-Capture, GPIO-Flanke), damit kein Impuls verloren geht.
    block      Abschnitt ohne eigenen Eingang: wird von Kontakten besetzt/frei gemeldet
               (set_by, clear_by, toggle_by = Listen von Kontakt-IDs).

    input:      "board:pin" (MCP23017, PCF8574, GPIO) oder "s88:<kontakt>" (Link S88 am CAN).
    active_low: true bei Optokoppler oder Reedkontakt gegen GND (Standard).
    on_ms:      so lange muss der Eingang aktiv sein, bevor "besetzt" gemeldet wird.
    off_ms:     so lange muss er inaktiv sein, bevor "frei" gemeldet wird.
    """

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.id = cfg["id"]
        self.input = str(cfg.get("input") or "")
        default_kind = "occupancy" if self.input else "block"
        self.kind = cfg.get("kind", default_kind)
        if self.kind not in ("occupancy", "contact", "block"):
            raise ValueError(f"Melder {self.id}: unbekannte Art '{self.kind}'")
        if self.kind != "block" and not self.input:
            raise ValueError(f"Melder {self.id}: 'input' fehlt")
        self.is_s88 = self.input.lower().startswith("s88:")
        self.active_low = bool(cfg.get("active_low", True))
        self.on_ms = float(cfg.get("on_ms", 0))
        if self.kind == "contact":
            self.off_ms = float(cfg.get("hold_ms", cfg.get("off_ms", 1000)))
        else:
            self.off_ms = float(cfg.get("off_ms", 600))
        self.set_by = list(cfg.get("set_by", []))
        self.clear_by = list(cfg.get("clear_by", []))
        self.toggle_by = list(cfg.get("toggle_by", []))
        self.occupied = False
        self._first_active: float | None = None
        self._last_active = 0.0

    @property
    def has_input(self) -> bool:
        return self.kind != "block"

    @property
    def s88_contact(self) -> int | None:
        if not self.is_s88:
            return None
        return int(self.input.split(":")[-1])

    def update_level(self, level: bool, now_ms: float, captured: bool | None = None) -> bool:
        """Neuen Pegel verarbeiten (captured = kurz festgehaltener Pegel seit der letzten Abfrage).
        Rückgabe True, wenn sich 'occupied' geändert hat."""
        active = level != self.active_low
        if captured is not None and captured != self.active_low:
            active = True
        return self.update_active(active, now_ms)

    def update_active(self, active: bool, now_ms: float) -> bool:
        if active:
            self._last_active = now_ms
            if self._first_active is None:
                self._first_active = now_ms
            if not self.occupied and now_ms - self._first_active >= self.on_ms:
                self.occupied = True
                return True
        else:
            self._first_active = None
            if self.occupied and now_ms - self._last_active >= self.off_ms:
                self.occupied = False
                return True
        return False

    def on_contact(self, contact_id: str) -> bool:
        """Für kind=block: ein Kontakt hat ausgelöst. Rückgabe True bei Änderung."""
        old = self.occupied
        if contact_id in self.toggle_by:
            self.occupied = not self.occupied
        elif contact_id in self.set_by:
            self.occupied = True
        elif contact_id in self.clear_by:
            self.occupied = False
        return old != self.occupied
