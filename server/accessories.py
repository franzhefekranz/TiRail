# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Zubehör mit Antrieb: Funktionsmodelle aus dem Repository TiH0 (Laserschnitt-Modelle in H0).

Alle Geräte stehen in config.json unter "accessories" (Liste). Das Feld "type" wählt die Art:

  stepper_axis   Schrittmotor-Achse 28BYJ-48 an ULN2003 mit Hall-Referenz
                 (Schiebebühne, Klappbrücke, Kranfahrwerke, Laufkatze)
  servo          ein oder mehrere Servos, die zwischen benannten Stellungen fahren
                 (Lokschuppentore, Schranken, Drehwerk des Krans)
  motor          Dauerläufer: 360°-Servo (FS90R, MG996R 360) oder Gleichstrommotor am DRV8833
                 (Förderband, Karussell, Riesenrad, Seilwinde, Seilbahn)
  sequence       Ablauf aus Schritten (Ampel, Fahrbetrieb eines Karussells, Ladespiel eines Krans)
  level_crossing Bahnübergang: Lichtzeichen und Schranken, ausgelöst von TiRail-Meldern
  beacon         Leuchtturm-Kennung mit WS2812-Ring
  esp32          Gerät im WLAN mit eigener HTTP-Schnittstelle
                 (Schaufelradbagger, Containerbrücke, Car-System-Zentrale)

Jedes Gerät meldet seinen Zustand und die passenden Bedienelemente ("controls") an die Oberflächen,
damit Browser und Qt-Programm es ohne eigenen Code anzeigen können. Märklin-Magnetartikel
(Märklin-App, MS2, CS3 über can2lan) schalten es über "addresses": {"243": ["goto:zu", "goto:auf"]},
also Adresse -> [Aktion bei rot, Aktion bei grün]. Eine Aktion ist ein Text "aktion" oder
"aktion:wert" oder ein Objekt {"action": "...", ...}.

Beispiele für alle TiH0-Modelle: examples/tih0_zubehoer.json, Beschreibung: docs/zubehoer.md
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

from .hardware import Hardware
from .turntable import HALF_STEPS

log = logging.getLogger("tirail.acc")


def parse_action(entry) -> tuple[str, dict] | None:
    """'goto:zu' -> ('goto', {'value': 'zu'}); {'action': 'http', 'path': ...} -> ('http', {...})."""
    if entry in (None, "", False):
        return None
    if isinstance(entry, dict):
        args = {k: v for k, v in entry.items() if k != "action"}
        return str(entry.get("action", "")), args
    name, sep, value = str(entry).partition(":")
    if not sep:
        return name, {}
    try:
        v: Any = float(value) if any(c in value for c in ".eE") else int(value)
    except ValueError:
        v = value
    return name, {"value": v}


def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _inner_cancelled() -> bool:
    """True, wenn nur eine innere Bewegung abgebrochen wurde (neuer Befehl), nicht die aufrufende Aufgabe."""
    t = asyncio.current_task()
    c = getattr(t, "cancelling", None)
    return not (c() if c else False)


def ctl_button(label: str, action: str, value=None, active: bool = False, **kw) -> dict:
    c = {"kind": "button", "label": label, "action": action, "active": bool(active)}
    if value is not None:
        c["value"] = value
    c.update(kw)
    return c


def ctl_hold(label: str, action: str, args: dict | None = None, release: dict | None = None, **kw) -> dict:
    """Wird wiederholt gesendet, solange die Taste gedrückt ist (alle 0,3 s)."""
    c = {"kind": "hold", "label": label, "action": action, "args": args or {}}
    if release:
        c["release"] = release
    c.update(kw)
    return c


def ctl_slider(label: str, action: str, vmin: float, vmax: float, current: float, unit: str = "", **kw) -> dict:
    c = {"kind": "slider", "label": label, "action": action, "min": vmin, "max": vmax,
         "current": current, "unit": unit}
    c.update(kw)
    return c


# ==========================================================================
# Grundklasse
# ==========================================================================
class Accessory:
    TYPE = ""

    def __init__(self, cfg: dict, hw: Hardware, ctl):
        self.cfg = cfg
        self.hw = hw
        self.ctl = ctl
        self.id = str(cfg["id"])
        self.name = cfg.get("name", self.id)
        self.busy = False
        self.status = ""
        self.sim = bool(getattr(hw, "simulate", False))
        self._task: asyncio.Task | None = None
        self.addresses: dict[int, list] = {}
        for k, v in (cfg.get("addresses") or {}).items():
            pair = list(v) if isinstance(v, (list, tuple)) else [None, v]
            self.addresses[int(k)] = (pair + [None, None])[:2]

    # ----------------------------------------------------------- Zeit
    @property
    def speedup(self) -> float:
        """Im Simulationsbetrieb laufen Wartezeiten schneller (wie bei der Drehscheibe)."""
        return float(self.cfg.get("sim_speed", 20)) if self.sim else 1.0

    async def sleep(self, s: float):
        await asyncio.sleep(max(0.0, s) / self.speedup)

    # ---------------------------------------------------------- Zustand
    def changed(self):
        if self.ctl is not None:
            self.ctl.accessory_changed(self)

    def controls(self) -> list[dict]:
        return []

    def live(self) -> dict:
        return {}

    def public(self) -> dict:
        return {**self.cfg, "type": self.TYPE, "status": self.status, "busy": self.busy,
                "controls": self.controls(), "live": self.live()}

    def resources(self) -> dict[str, list[str]]:
        """Belegte Ausgänge/Eingänge/PWM-Kanäle – für die Konfliktprüfung."""
        return {"outputs": [], "inputs": [], "pwm": []}

    # ---------------------------------------------------------- Ablauf
    async def start(self):
        pass

    def shutdown(self):
        if self._task and not self._task.done():
            self._task.cancel()

    async def perform(self, action: str, args: dict | None = None):
        """Aktion ausführen und auf das Ende warten (für Abläufe)."""
        args = dict(args or {})
        fn = getattr(self, f"do_{action}", None)
        if fn is None:
            raise ValueError(f"{self.name}: unbekannte Aktion '{action}'")
        return await fn(**args)

    def request(self, action: str, args: dict | None = None):
        """Aktion im Hintergrund starten (Oberfläche, Magnetartikel). Fehler gehen an alle Oberflächen."""
        if not hasattr(self, f"do_{action}"):
            raise ValueError(f"{self.name}: unbekannte Aktion '{action}'")
        self.check(action, args or {})

        async def run():
            try:
                await self.perform(action, args)
            except asyncio.CancelledError:
                pass
            except Exception as e:
                log.error("%s: %s", self.name, e)
                if self.ctl is not None:
                    self.ctl.broadcast({"type": "error", "message": f"{self.name}: {e}"})
                self.changed()
        return asyncio.ensure_future(run())

    def check(self, action: str, args: dict):
        """Prüft vor dem Start, ob die Aktion jetzt möglich ist (wirft ValueError)."""

    def for_address(self, address: int, position: int) -> tuple[str, dict] | None:
        pair = self.addresses.get(address)
        if pair is None:
            return None
        return parse_action(pair[1 if position else 0])


# ==========================================================================
# Schrittmotor-Achse
# ==========================================================================
class StepperAxis(Accessory):
    """Linear- oder Schwenkachse mit 28BYJ-48 an ULN2003 und Hall-Sensor am unteren Ende.

    coils            4 Ausgänge IN1..IN4, z. B. ["mcp2:A0", "mcp2:A1", "mcp2:A2", "mcp2:A3"]
    hall             Eingang des A3144 (fehlt er: Referenz = aktuelle Lage beim Start)
    unit             "mm" oder "°"
    units_per_rev    Weg je Motorumdrehung: GT2 20 Z. = 40 mm; Ritzel 12 auf 40 Z. = 108°
    motor_halfsteps  4076 (28BYJ-48 im Halbschritt)
    zero             Wert am Hall-Sensor; min/max: Software-Endlagen
    positions        benannte Ziele {"1": 0, "2": 77.5} oder {"zu": 0, "auf": 78}
    backlash         Spiel: Ziele werden immer von unten angefahren
    release_output   {"output": "mcp2:B5", "at": "zu"} – Ausgang nur an, wenn die Achse dort steht
                     (Fahrstrom-Relais der Klappbrücke)
    address_mode     "7686": Belegung wie die Märklin-Drehscheibe ab "address" (Gleise = positions "1", "2" …)
    """
    TYPE = "stepper_axis"

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        self.coils = list(cfg["coils"])
        if len(self.coils) != 4:
            raise ValueError(f"{self.name}: 'coils' braucht 4 Ausgänge (IN1..IN4)")
        self.hall = cfg.get("hall")
        self.hall_active_low = bool(cfg.get("hall_active_low", True))
        self.unit = cfg.get("unit", "mm")
        self.spu = float(cfg.get("motor_halfsteps", 4076)) / float(cfg.get("units_per_rev", 40.0))
        self.direction = -1 if cfg.get("reverse", False) else 1
        self.step_ms = float(cfg.get("step_ms", 2.5))
        self.start_ms = float(cfg.get("start_ms", 6.0))
        self.ramp = max(1, int(cfg.get("ramp_steps", 300)))
        self.backlash = float(cfg.get("backlash", 0.5))
        self.zero = float(cfg.get("zero", 0.0))
        self.vmin = float(cfg.get("min", self.zero))
        self.vmax = float(cfg["max"])
        self.tol = float(cfg.get("tolerance", 0.5))
        self.jog = float(cfg.get("jog", 5.0))
        self.rel = cfg.get("release_output") or None
        self.sim = self.sim or hw.is_sim(self.coils[0])
        self.pos: int | None = None
        self.phase = 0
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._jogging = False
        self._jog_dir = 0
        self._jog_until = 0.0
        if self.hall:
            hw.setup_input(self.hall, pull_up=True)
        self._set_release(False)
        self._update_status()

    # ------------------------------------------------------------ Lage
    @property
    def positions(self) -> dict[str, float]:
        return {str(k): float(v) for k, v in (self.cfg.get("positions") or {}).items()}

    @property
    def value(self) -> float | None:
        return None if self.pos is None else self.zero + self.pos / self.spu

    def at(self) -> str | None:
        v = self.value
        if v is None:
            return None
        best = min(self.positions.items(), key=lambda kv: abs(kv[1] - v), default=None)
        return best[0] if best and abs(best[1] - v) <= self.tol else None

    def live(self) -> dict:
        v = self.value
        return {"value": None if v is None else round(v, 2), "at": self.at(), "homed": self.pos is not None}

    def _update_status(self):
        v = self.value
        if v is None:
            lage = "nicht referenziert"
        else:
            a = self.at()
            lage = (f"{a} · " if a else "") + f"{v:.1f} {self.unit}"
        self.status = ("fährt … " if self.busy else "") + lage

    def controls(self):
        a = self.at()
        c = [ctl_button(n, "goto", n, active=(n == a)) for n, _ in
             sorted(self.positions.items(), key=lambda kv: kv[1])]
        if len(self.positions) > 2:
            c += [ctl_button("◀", "prev"), ctl_button("▶", "next")]
        stop = {"action": "stop", "args": {}}
        c += [ctl_hold("−", "jog", {"value": -1}, stop), ctl_hold("+", "jog", {"value": 1}, stop)]
        c.append(ctl_button("Halt", "stop") if self.busy else ctl_button("Referenz", "home"))
        return c

    def resources(self):
        out = list(self.coils) + ([self.rel["output"]] if self.rel else [])
        return {"outputs": out, "inputs": [self.hall] if self.hall else [], "pwm": []}

    # -------------------------------------------------------- Hardware
    def _coils(self, pattern):
        self.hw.set_outputs({spec: bool(v) for spec, v in zip(self.coils, pattern)})

    def _release_coils(self):
        if not self.cfg.get("hold", False):
            self._coils((0, 0, 0, 0))

    def _set_release(self, on: bool):
        if self.rel:
            lvl = bool(on) != bool(self.rel.get("active_low", False))
            try:
                self.hw.set_output(self.rel["output"], lvl)
            except Exception as e:
                log.error("%s: Freigabe-Ausgang: %s", self.name, e)

    def _sensor(self) -> bool:
        if self.sim or not self.hall:
            return self.pos is not None and self.pos <= 0
        level, captured = self.hw.read_inputs([self.hall])[self.hall]
        active = (not level) if self.hall_active_low else level
        return active or (captured is not None and captured == (not self.hall_active_low))

    def _move(self, steps: int, slow: bool = False, until_sensor: bool = False) -> int:
        n, r = abs(int(steps)), (1 if steps > 0 else -1)
        t1, t0 = self.step_ms / 1000, self.start_ms / 1000
        if self.sim:
            t1, t0 = t1 / 50, t0 / 50
        done = 0
        for i in range(n):
            if self._stop.is_set() or (until_sensor and self._sensor()):
                break
            self.phase = (self.phase + r * self.direction) % 8
            self._coils(HALF_STEPS[self.phase])
            if self.pos is not None:
                self.pos += r
            f = min(1.0, i / self.ramp, (n - i) / self.ramp)
            time.sleep(t0 if slow else t0 + (t1 - t0) * f)
            done += r
        return done

    # -------------------------------------------------------- Abläufe (Thread)
    def _home(self):
        if self.sim or not self.hall:
            self.pos = 0
            return
        u = self.spu
        if self._sensor():
            self._move(int(3 * u), slow=True)                     # vom Magneten weg
        self.pos = None
        self._move(-int((self.vmax - self.vmin + 10) * 1.2 * u), slow=True, until_sensor=True)
        if not self._sensor():
            raise RuntimeError("Hall-Sensor nicht gefunden")
        self._move(int(1.5 * u), slow=True)
        self._move(-int(3 * u), slow=True, until_sensor=True)    # immer von derselben Seite
        self.pos = 0

    def _goto(self, v: float):
        if self.pos is None:
            self._home()
        v = max(self.vmin, min(self.vmax, v))
        target = round((v - self.zero) * self.spu)
        low = max(target - round(self.backlash * self.spu), round((self.vmin - self.zero) * self.spu))
        if target < self.pos and low < target:           # Spiel: von unten anfahren, nie unter min
            self._move(low - self.pos)
            self._move(target - self.pos, slow=True)
        else:
            self._move(target - self.pos)

    async def _run(self, fn, *args):
        if self.busy:
            raise ValueError(f"{self.name} fährt noch")
        self._stop.clear()
        self.busy = True
        self._set_release(False)
        self._update_status()
        self.changed()
        try:
            def work():
                with self._lock:
                    try:
                        fn(*args)
                    finally:
                        self._release_coils()
            await asyncio.to_thread(work)
        finally:
            self.busy = False
            rel_at = self.rel.get("at") if self.rel else None
            self._set_release(rel_at is not None and self.at() == rel_at and not self._stop.is_set())
            self._update_status()
            self.changed()

    def check(self, action, args):
        if action == "jog" and self._jogging and math.copysign(1, _num(args.get("value"), 1)) == self._jog_dir:
            return
        if self.busy and action != "stop":
            raise ValueError(f"{self.name} fährt noch")

    def _jog_loop(self):
        if self.pos is None:
            self._home()
        chunk = max(1, round(0.5 * self.spu))
        try:
            while time.monotonic() < self._jog_until and not self._stop.is_set():
                v = self.value
                if (self._jog_dir > 0 and v >= self.vmax) or (self._jog_dir < 0 and v <= self.vmin):
                    break
                lim = (self.vmax - v) if self._jog_dir > 0 else (v - self.vmin)
                n = min(chunk, max(1, int(lim * self.spu)))
                self._move(int(self._jog_dir * n), slow=True)
        finally:
            self._jogging = False

    async def do_jog(self, value=1):
        """Tippen: fährt, solange alle 0,3 s ein neuer jog-Befehl kommt (Taste gehalten)."""
        d = 1 if _num(value, 1) > 0 else -1
        self._jog_until = time.monotonic() + 0.6
        if self._jogging and d == self._jog_dir:
            return
        self._jog_dir = d
        self._jogging = True
        try:
            await self._run(self._jog_loop)
        finally:
            self._jogging = False

    async def start(self):
        if self.cfg.get("home_on_start", True):
            self.request("home")

    def shutdown(self):
        self._stop.set()

    # ---------------------------------------------------------- Aktionen
    def _target(self, value) -> float:
        if str(value) in self.positions:
            return self.positions[str(value)]
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{self.name}: Stellung '{value}' ist nicht eingemessen") from None

    async def do_home(self):
        await self._run(self._home)

    async def do_goto(self, value=None):
        await self._run(self._goto, self._target(value))

    async def do_move(self, value=0):
        base = self.value if self.value is not None else self.zero
        await self._run(self._goto, base + _num(value))

    async def _neighbour(self, d: int):
        v = self.value if self.value is not None else self.zero
        vals = sorted(self.positions.values())
        cand = [x for x in vals if (x > v + self.tol if d > 0 else x < v - self.tol)]
        if not cand:
            raise ValueError(f"{self.name}: Ende erreicht")
        await self._run(self._goto, cand[0] if d > 0 else cand[-1])

    async def do_next(self):
        await self._neighbour(1)

    async def do_prev(self):
        await self._neighbour(-1)

    async def do_stop(self):
        self._stop.set()

    async def do_teach(self, value=None):
        """Aktuelle Lage als Stellung speichern (config.json)."""
        if self.value is None:
            raise ValueError(f"{self.name} ist noch nicht referenziert")
        name = str(value or "").strip()
        if not name:
            raise ValueError("Name der Stellung fehlt")
        self.cfg.setdefault("positions", {})[name] = round(self.value, 2)
        if self.ctl is not None:
            self.ctl.save_config()
        self._update_status()
        self.changed()

    def for_address(self, address, position):
        if self.cfg.get("address_mode") == "7686" and self.cfg.get("address"):
            off = address - int(self.cfg["address"])
            if not 0 <= off <= 15:
                return super().for_address(address, position)
            table = {0: ("stop", None), 1: ("home", None), 2: ("prev", "next")}
            if off in table:
                a = table[off][1 if position else 0]
                return (a, {}) if a else None
            if off >= 4:
                return "goto", {"value": str((off - 4) * 2 + 1 + (1 if position else 0))}
            return None
        return super().for_address(address, position)


# ==========================================================================
# Servos
# ==========================================================================
class ServoGroup(Accessory):
    """Servos (SG90, MG90S) am PCA9685, die gemeinsam zwischen Stellungen fahren.

    board, channels  z. B. "pwm1", [4, 5]  (oder "servos": [{"board": "pwm1", "channel": 4}, …])
    poses            {"zu": [1000, 2000], "auf": [1800, 1200]} Impuls in µs je Servo (eine Zahl = alle)
    move_ms          Dauer einer Bewegung; stagger_ms: Versatz je weiterem Servo (Torflügel)
    bounce           leichtes Nachwippen am Ende (Anteil des Wegs, z. B. 0.05 für Schranken)
    range, jog_us    erlaubter Bereich und Schrittweite für +/– (Drehwerk eines Krans)
    detach           Impuls nach der Bewegung abschalten (kein Brummen, Standard)
    """
    TYPE = "servo"
    TICK = 0.02

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        if cfg.get("servos"):
            self.servos = [(s.get("board", "pwm1"), int(s["channel"])) for s in cfg["servos"]]
        else:
            chans = cfg.get("channels", [cfg.get("channel", 0)])
            self.servos = [(cfg.get("board", "pwm1"), int(c)) for c in chans]
        self.boards = [hw.pwm_board(b) for b, _ in self.servos]
        self.sim = self.sim or any(hw.is_sim(f"{b}:{c}") for b, c in self.servos)
        self.poses: dict[str, list[float]] = {}
        for name, v in (cfg.get("poses") or {}).items():
            vals = v if isinstance(v, (list, tuple)) else [v] * len(self.servos)
            if len(vals) != len(self.servos):
                raise ValueError(f"{self.name}: Stellung '{name}' braucht {len(self.servos)} Werte")
            self.poses[str(name)] = [float(x) for x in vals]
        rng = cfg.get("range") or [500, 2500]
        self.rmin, self.rmax = float(rng[0]), float(rng[1])
        self.pos_us: list[float] | None = None
        self.pose: str | None = None
        self._update_status()

    def _update_status(self):
        if self.pose:
            self.status = ("fährt nach " if self.busy else "") + self.pose
        elif self.pos_us:
            self.status = ("fährt … " if self.busy else "") + " / ".join(f"{u:.0f} µs" for u in self.pos_us)
        else:
            self.status = "unbekannt"

    def live(self):
        return {"pose": self.pose, "us": [round(u) for u in self.pos_us] if self.pos_us else None}

    def controls(self):
        c = [ctl_button(n, "pose", n, active=(n == self.pose and not self.busy)) for n in self.poses]
        if self.cfg.get("range"):
            j = float(self.cfg.get("jog_us", 100))
            c += [ctl_hold("◀", "jog", {"value": -j}), ctl_hold("▶", "jog", {"value": j})]
        return c

    def resources(self):
        return {"outputs": [], "inputs": [], "pwm": [f"{b}:{c}" for b, c in self.servos]}

    def _write(self, us: list[float]):
        for (b, (_, ch)), u in zip(zip(self.boards, self.servos), us):
            b.set_pulse_us(ch, max(self.rmin, min(self.rmax, u)))
        self.pos_us = list(us)

    def _detach(self):
        for b, (_, ch) in zip(self.boards, self.servos):
            b.off(ch)

    async def start(self):
        default = self.cfg.get("default") or next(iter(self.poses), None)
        if default:
            self._write(self.poses[default])
            self.pose = default
            if self.cfg.get("detach", True):
                await asyncio.sleep(0.4)
                self._detach()
        self._update_status()

    async def _glide(self, target: list[float], ms: float, reverse: bool = False):
        start = list(self.pos_us) if self.pos_us else list(target)
        n = len(target)
        st = float(self.cfg.get("stagger_ms", 0)) / 1000
        delays = [(n - 1 - i if reverse else i) * st for i in range(n)]
        dur = max(0.001, ms / 1000)
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        while True:
            t = (loop.time() - t0) * self.speedup
            done = True
            cur = []
            for i in range(n):
                f = min(1.0, max(0.0, (t - delays[i]) / dur))
                done &= f >= 1.0
                f = f * f * (3 - 2 * f)
                cur.append(start[i] + (target[i] - start[i]) * f)
            self._write(cur)
            if done:
                break
            await asyncio.sleep(self.TICK)
        b = float(self.cfg.get("bounce", 0))
        if b:
            for k in (b, -b * 0.5, 0):
                self._write([t + k * (t - s) for s, t in zip(start, target)])
                await asyncio.sleep(0.12 / self.speedup)
        if self.cfg.get("detach", True):
            await asyncio.sleep(0.3 / self.speedup)
            self._detach()

    async def _go(self, target: list[float], ms: float, reverse: bool = False):
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self.busy = True
        self._update_status()
        self.changed()
        self._task = asyncio.ensure_future(self._glide(target, ms, reverse))
        try:
            await self._task
        except asyncio.CancelledError:
            if not _inner_cancelled():
                raise
        finally:
            if self._task is None or self._task.done():
                self.busy = False
                self._update_status()
                self.changed()

    async def do_pose(self, value=None, ms=None):
        name = str(value)
        if name not in self.poses:
            raise ValueError(f"{self.name}: unbekannte Stellung '{value}'")
        first = next(iter(self.poses))
        self.pose = name
        await self._go(self.poses[name], _num(ms, self.cfg.get("move_ms", 1000)), reverse=(name == first))

    async def do_toggle(self):
        names = list(self.poses)
        i = names.index(self.pose) if self.pose in names else -1
        await self.do_pose(names[(i + 1) % len(names)])

    async def do_jog(self, value=0):
        base = self.pos_us or [(self.rmin + self.rmax) / 2] * len(self.servos)
        self.pose = None
        await self._go([max(self.rmin, min(self.rmax, u + _num(value))) for u in base],
                       float(self.cfg.get("jog_ms", 250)))

    async def do_us(self, value=1500):
        """Kalibrierung: alle Servos direkt auf einen Impuls fahren."""
        self.pose = None
        await self._go([_num(value, 1500)] * len(self.servos), 300)

    async def do_stop(self):
        if self._task and not self._task.done():
            self._task.cancel()


# ==========================================================================
# Dauerläufer
# ==========================================================================
class Motor(Accessory):
    """360°-Servo oder Gleichstrommotor mit sanftem An- und Auslaufen.

    drive "servo360": board, channel, neutral_us (1500), span_us (500), trim_us
    drive "pwm":      outputs ["pwm3:0", "pwm3:1"] am DRV8833/L9110S (vorwärts = 1. Ausgang PWM)
                      oder output "pi:12" (nur eine Richtung, MOSFET)
    ramp_s            Zeit für 0 -> 100 %;  on_speed: Tempo für "Ein" in %
    max_on_s          schaltet nach dieser Zeit ab (Sicherheit, 0 = aus)
    reverse           Drehrichtung umkehren
    controls          "slider" (Standard), "onoff" oder "hold" (Seilwinde: ▲/▼ halten)
    light             true: dimmbare Beleuchtung (Anzeige "an 70 %" statt "läuft")
    """
    TYPE = "motor"
    TICK = 0.05

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        self.drive = cfg.get("drive", "servo360")
        if self.drive == "servo360":
            self.board_name = cfg.get("board", "pwm1")
            self.channel = int(cfg.get("channel", 0))
            self.board = hw.pwm_board(self.board_name)
            self.sim = self.sim or hw.is_sim(f"{self.board_name}:{self.channel}")
        elif self.drive == "pwm":
            self.outs = list(cfg.get("outputs") or [cfg["output"]])
            self.sim = self.sim or hw.is_sim(self.outs[0])
        else:
            raise ValueError(f"{self.name}: drive muss 'servo360' oder 'pwm' sein")
        self.speed = 0.0         # -1..1
        self.target = 0.0
        self._ramp_task: asyncio.Task | None = None
        self._off_handle: asyncio.TimerHandle | None = None
        self._apply(0.0)
        self._update_status()

    def _update_status(self):
        s = self.speed
        if self.cfg.get("light"):            # dimmbare Beleuchtung an einem MOSFET
            self.status = "aus" if abs(s) < 0.005 else f"an {abs(s) * 100:.0f} %"
            return
        self.status = "steht" if abs(s) < 0.005 else \
            ("rückwärts " if s < 0 else "läuft ") + f"{abs(s) * 100:.0f} %"

    def live(self):
        return {"speed": round(self.speed * 100), "target": round(self.target * 100)}

    def controls(self):
        mode = self.cfg.get("controls", "slider")
        on = float(self.cfg.get("on_speed", 60))
        if mode == "hold":
            up, dn = self.cfg.get("hold_labels", ["▲", "▼"])
            t = float(self.cfg.get("hold_speed", on))
            return [ctl_hold(up, "run", {"value": 0.4, "speed": t}),
                    ctl_hold(dn, "run", {"value": 0.4, "speed": -t})]
        if mode == "onoff":
            return [ctl_button("Ein", "on", active=self.target > 0),
                    ctl_button("Aus", "off", active=self.target == 0)]
        lo = -100 if self.cfg.get("bidirectional", False) else 0
        return [ctl_slider("Tempo", "speed", lo, 100, round(self.target * 100), "%"),
                ctl_button("Aus", "off", active=self.target == 0)]

    def resources(self):
        if self.drive == "servo360":
            return {"outputs": [], "inputs": [], "pwm": [f"{self.board_name}:{self.channel}"]}
        pw = [o for o in self.outs if o.partition(":")[0] in self.hw.pwm]
        return {"outputs": [o for o in self.outs if o not in pw], "inputs": [], "pwm": pw}

    def _apply(self, v: float):
        v = max(-1.0, min(1.0, v)) * (-1 if self.cfg.get("reverse") else 1)
        if self.drive == "servo360":
            if abs(v) < 0.005 and self.cfg.get("detach", True):
                self.board.off(self.channel)          # kein Kriechen im Stand
            else:
                us = float(self.cfg.get("neutral_us", 1500)) + float(self.cfg.get("trim_us", 0)) \
                    + v * float(self.cfg.get("span_us", 500))
                self.board.set_pulse_us(self.channel, us)
        else:
            if len(self.outs) >= 2:
                self.hw.set_pwm(self.outs[0], max(0.0, v))
                self.hw.set_pwm(self.outs[1], max(0.0, -v))
            else:
                self.hw.set_pwm(self.outs[0], max(0.0, v))

    async def _ramp(self, target: float):
        ramp = float(self.cfg.get("ramp_s", 2.0))
        while abs(self.speed - target) > 1e-4:
            step = self.TICK * self.speedup / ramp if ramp > 0 else 2.0
            d = target - self.speed
            self.speed = target if abs(d) <= step else self.speed + math.copysign(step, d)
            self._apply(self.speed)
            await asyncio.sleep(self.TICK)
        self.speed = target
        self._apply(target)
        self._update_status()

    async def _set(self, target: float, ramp: bool = True):
        target = max(-1.0, min(1.0, target))
        if target < 0 and not self.cfg.get("bidirectional", False) and self.drive == "pwm" and len(self.outs) < 2:
            target = 0.0
        self.target = target
        if self._ramp_task and not self._ramp_task.done():
            self._ramp_task.cancel()
        if self._off_handle:
            self._off_handle.cancel()
            self._off_handle = None
        mx = float(self.cfg.get("max_on_s", 0))
        if mx and target != 0:
            self._off_handle = asyncio.get_running_loop().call_later(
                mx / self.speedup, lambda: self.request("off"))
        self.busy = target != 0
        self.changed()
        if ramp:
            self._ramp_task = asyncio.ensure_future(self._ramp(target))
            try:
                await self._ramp_task
            except asyncio.CancelledError:
                if not _inner_cancelled():
                    raise
                return
        else:
            self.speed = target
            self._apply(target)
            self._update_status()
        self.busy = self.target != 0
        self.changed()

    async def do_speed(self, value=0):
        await self._set(_num(value) / 100)

    async def do_on(self, value=None):
        await self._set(_num(value, self.cfg.get("on_speed", 60)) / 100)

    async def do_off(self):
        await self._set(0.0)

    async def do_toggle(self):
        await (self.do_off() if self.target else self.do_on())

    async def do_run(self, value=1.0, speed=None):
        """value Sekunden mit speed % laufen, dann anhalten (Seilwinde, Takt)."""
        sp = _num(speed, self.cfg.get("on_speed", 60)) / 100
        self._run_until = time.monotonic() + _num(value, 1.0) / self.speedup
        if abs(self.target - sp) > 1e-3:
            await self._set(sp, ramp=float(self.cfg.get("ramp_s", 2.0)) > 0.5)
        while time.monotonic() < self._run_until:       # neue run-Befehle verlängern die Fahrt
            await asyncio.sleep(0.05)
            if abs(self.target - sp) > 1e-3:
                return                                   # inzwischen anders gestellt
        await self._set(0.0, ramp=float(self.cfg.get("ramp_s", 2.0)) > 0.5)

    async def do_stop(self):
        await self._set(0.0, ramp=False)

    def shutdown(self):
        super().shutdown()
        if self._ramp_task and not self._ramp_task.done():
            self._ramp_task.cancel()
        try:
            self._apply(0.0)
        except Exception:
            pass


# ==========================================================================
# Abläufe
# ==========================================================================
def _hm(s: str) -> int:
    h, _, m = str(s).partition(":")
    return int(h) * 60 + int(m or 0)


class Sequence(Accessory):
    """Folge von Schritten, einmal oder in Schleife ("loop": true).

    Schritte (jeweils ein Objekt):
      {"set": {"mcp4:B0": 1, "mcp4:B1": 0}}               Ausgänge schalten
      {"wait": 3}                                         Sekunden warten
      {"accessory": "KK", "action": "speed", "value": 90} anderes Zubehör, wartet auf das Ende
                                                          ("wait": false: nur anstoßen)
      {"cmd": {"cmd": "turnout", "id": "W1", "state": "turn"}}  beliebiger TiRail-Befehl (API.md)
      {"wait_sensor": "B7", "occupied": true, "timeout": 30}    auf einen Melder warten (Liste: einer davon)
      {"repeat": 3, "steps": [ … ]}                       Teilfolge wiederholen
      {"status": "Fahrt"}                                 Text in der Oberfläche
    autostart       beim Start von TiRail loslaufen
    hours           ["05:00", "23:00"]: läuft nur in dieser Zeit, sonst "otherwise" (andere Folge)
    on_stop         Schritte beim Anhalten (z. B. alles aus)
    """
    TYPE = "sequence"

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        self.running = False
        self.step_index = -1
        self.sim = self.sim or any(hw.is_sim(spec) for spec in self._outputs())
        self.status = "aus"
        self._watch: asyncio.Task | None = None

    def _outputs(self, steps=None) -> list[str]:
        out = []
        for st in (steps if steps is not None else self.cfg.get("steps", []) + self.cfg.get("on_stop", [])):
            out += list((st.get("set") or {}).keys())
            if "steps" in st:
                out += self._outputs(st["steps"])
        return out

    def resources(self):
        return {"outputs": sorted(set(self._outputs())), "inputs": [], "pwm": []}

    def live(self):
        return {"running": self.running, "step": self.step_index}

    def controls(self):
        return [ctl_button("Start", "start", active=self.running),
                ctl_button("Stopp", "stop", active=not self.running)]

    async def start(self):
        if self.cfg.get("hours"):
            self._watch = asyncio.ensure_future(self._schedule())
        elif self.cfg.get("autostart"):
            self.request("start")

    def in_hours(self, now: time.struct_time | None = None) -> bool:
        a, b = (_hm(x) for x in self.cfg["hours"])
        t = now or time.localtime()
        m = t.tm_hour * 60 + t.tm_min
        return a <= m < b if a <= b else (m >= a or m < b)

    async def _schedule(self):
        other_id = self.cfg.get("otherwise")
        while True:
            inside = self.in_hours()
            other = self.ctl.accessories.get(other_id) if other_id and self.ctl else None
            if inside and not self.running:
                if isinstance(other, Sequence) and other.running:
                    await other.do_stop()
                if self.cfg.get("autostart", True):
                    self.request("start")
            elif not inside:
                if self.running:
                    await self.do_stop()
                if isinstance(other, Sequence) and not other.running:
                    other.request("start")
            await asyncio.sleep(20)

    def shutdown(self):
        super().shutdown()
        if self._watch:
            self._watch.cancel()

    async def _exec(self, st: dict):
        if "status" in st:
            self.status = str(st["status"])
            self.changed()
        if "set" in st:
            self.hw.set_outputs({k: bool(v) for k, v in st["set"].items()})
        if "pwm" in st:
            for k, v in st["pwm"].items():
                self.hw.set_pwm(k, float(v))
        if "accessory" in st:
            acc = self.ctl.accessories.get(st["accessory"]) if self.ctl else None
            if acc is None:
                raise ValueError(f"Zubehör '{st['accessory']}' unbekannt")
            args = {k: v for k, v in st.items() if k not in ("accessory", "action", "wait", "status")}
            if st.get("wait", True):
                await acc.perform(st.get("action", "start"), args)
            else:
                acc.request(st.get("action", "start"), args)
        elif "wait" in st:
            await self.sleep(float(st["wait"]))
        if "cmd" in st:
            await self.ctl.handle(dict(st["cmd"]))
        if "wait_sensor" in st:
            ids = st["wait_sensor"] if isinstance(st["wait_sensor"], list) else [st["wait_sensor"]]
            sens = [self.ctl.sensors.get(i) for i in ids]
            if None in sens:
                raise ValueError(f"Melder '{ids[sens.index(None)]}' unbekannt")
            want = bool(st.get("occupied", True))
            limit = float(st.get("timeout", 0))
            loop = asyncio.get_running_loop()
            t0 = loop.time()
            while not any(s.occupied == want for s in sens):     # einer der Melder genügt
                if limit and (loop.time() - t0) * self.speedup > limit:
                    if st.get("on_timeout", "stop") == "stop":
                        raise TimeoutError(f"Melder {', '.join(ids)} kam nicht in {limit:g} s")
                    break
                await asyncio.sleep(0.05)
        if "repeat" in st:
            for _ in range(int(st["repeat"])):
                for sub in st.get("steps", []):
                    await self._exec(sub)

    async def _body(self):
        try:
            while True:
                for i, st in enumerate(self.cfg.get("steps", [])):
                    self.step_index = i
                    await self._exec(st)
                if not self.cfg.get("loop", False):
                    break
        finally:
            self.running = False
            self.busy = False
            self.step_index = -1
            for st in self.cfg.get("on_stop", []):
                try:
                    if "set" in st:
                        self.hw.set_outputs({k: bool(v) for k, v in st["set"].items()})
                    elif "accessory" in st and self.ctl and st["accessory"] in self.ctl.accessories:
                        acc = self.ctl.accessories[st["accessory"]]
                        acc.request(st.get("action", "stop"),
                                    {k: v for k, v in st.items() if k not in ("accessory", "action", "wait")})
                except Exception as e:
                    log.error("%s: Abschluss: %s", self.name, e)
            self.status = "aus"
            self.changed()

    async def do_start(self):
        if self.running:
            return
        self.running = self.busy = True
        self.status = "läuft"
        self.changed()
        self._task = asyncio.ensure_future(self._body())
        try:
            await self._task
        except asyncio.CancelledError:
            pass

    async def do_stop(self):
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass

    async def do_toggle(self):
        await (self.do_stop() if self.running else self.do_start())


# ==========================================================================
# Bahnübergang
# ==========================================================================
class LevelCrossing(Accessory):
    """Bahnübergang mit Halbschranken und Lichtzeichen, gesteuert von TiRail-Meldern.

    approach      Einschaltkontakte (Melder-IDs, je Fahrrichtung einer)
    island        Ausschaltkontakt am Bahnübergang: Kontakt (Reed) oder Gleisbesetztmelder
    lights        {"yellow": "mcp4:A5", "red": "mcp4:A6"} (red auch als Liste)
    barrier       ID eines servo-Zubehörs mit den Stellungen open_pose/closed_pose
    yellow_s 3, prewarn_s 4 (rot, bevor die Schranken sinken), close_ms 6000, open_ms 5000,
    clear_s 4 (Räumzeit), lock_s 8 (Sperrzeit für die Einschaltkontakte nach dem Öffnen),
    max_closed_s 180 (öffnet spätestens dann, 0 = nie)
    monitor       {"signal": "S9", "closed": "Bü1", "open": "Bü0"} – Überwachungssignal
    """
    TYPE = "level_crossing"

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        self.approach = [str(x) for x in cfg.get("approach", [])]
        self.island = cfg.get("island")
        lights = cfg.get("lights") or {}
        self.yellow = lights.get("yellow")
        red = lights.get("red") or []
        self.red = red if isinstance(red, list) else [red]
        self.sim = self.sim or any(hw.is_sim(x) for x in [self.yellow, *self.red] if x)
        self.state = "offen"
        self.manual = False
        self.t_close = 0.0
        self.island_occ = False
        self.last_island = 0.0
        self.locked_until = 0.0
        self.status = "offen"
        self._lights(False, False)

    def resources(self):
        return {"outputs": [x for x in [self.yellow, *self.red] if x], "inputs": [], "pwm": []}

    def live(self):
        return {"state": self.state, "manual": self.manual}

    def controls(self):
        return [ctl_button("Schließen", "close", active=self.state in ("gelb", "rot", "senkt", "zu")),
                ctl_button("Öffnen", "open", active=self.state == "offen")]

    def _now(self) -> float:
        return time.monotonic() * self.speedup

    def _lights(self, yellow: bool, red: bool):
        vals = {}
        if self.yellow:
            vals[self.yellow] = yellow
        for r in self.red:
            vals[r] = red
        if vals:
            self.hw.set_outputs(vals)

    def _set_state(self, st: str):
        self.state = st
        self.status = st + (" (Hand)" if self.manual and st != "offen" else "")
        self.busy = st not in ("offen", "zu")
        mon = self.cfg.get("monitor")
        if mon and self.ctl and mon.get("signal") in self.ctl.signals:
            asp = mon.get("closed" if st == "zu" else "open")
            if asp:
                asyncio.ensure_future(self.ctl.handle({"cmd": "signal", "id": mon["signal"], "aspect": asp}))
        self.changed()

    def _barrier(self):
        b = self.ctl.accessories.get(self.cfg.get("barrier")) if self.ctl else None
        return b if isinstance(b, ServoGroup) else None

    async def start(self):
        b = self._barrier()
        if self.cfg.get("barrier") and b is None:
            msg = f"{self.name}: Schranken-Zubehör '{self.cfg.get('barrier')}' fehlt (type servo)"
            log.error(msg)
            self.hw.errors.append(msg)

    def on_sensor(self, sensor):
        """Vom Controller bei jeder Melderänderung aufgerufen."""
        if sensor.id == self.island:
            self.island_occ = bool(sensor.occupied)
            self.last_island = self._now()
            if sensor.occupied and self.state == "offen" and self._now() >= self.locked_until:
                self.trigger()
        elif sensor.id in self.approach and sensor.occupied:
            if self.state == "offen" and self._now() >= self.locked_until:
                self.trigger()

    def trigger(self, manual: bool = False):
        if self.state in ("offen", "hebt"):
            self.manual = manual
            if self._task and not self._task.done():
                self._task.cancel()
            self.t_close = self._now()
            self._task = asyncio.ensure_future(self._close_cycle())
        elif manual:
            self.manual = True

    async def _close_cycle(self):
        try:
            self._set_state("gelb")
            self._lights(True, False)
            await self.sleep(float(self.cfg.get("yellow_s", 3)))
            self._lights(False, True)
            self._set_state("rot")
            await self.sleep(float(self.cfg.get("prewarn_s", 4)))
            self._set_state("senkt")
            b = self._barrier()
            if b:
                await b.perform("pose", {"value": self.cfg.get("closed_pose", "zu"),
                                         "ms": self.cfg.get("close_ms", 6000)})
            self._set_state("zu")
            await self._supervise()
            await self._open()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.error("%s: %s", self.name, e)
            self.ctl.broadcast({"type": "error", "message": f"{self.name}: {e}"})

    async def _supervise(self):
        clear = float(self.cfg.get("clear_s", 4))
        mx = float(self.cfg.get("max_closed_s", 180))
        sensor = self.ctl.sensors.get(self.island) if self.ctl and self.island else None
        occupancy = sensor is not None and sensor.kind != "contact"
        while True:
            await asyncio.sleep(0.05)
            now = self._now()
            if self.manual:
                continue
            if mx and now - self.t_close > mx:
                log.warning("%s: öffnet nach %g s ohne Ausschaltkontakt", self.name, mx)
                return
            if sensor is None:
                if now - self.t_close > clear + 10:      # nur Einschaltkontakte: feste Zeit
                    return
            elif occupancy:
                if not self.island_occ and self.last_island > self.t_close and now - self.last_island > clear:
                    return
            elif self.last_island > self.t_close and now - self.last_island > clear:
                return

    async def _open(self):
        self._set_state("hebt")
        b = self._barrier()
        if b:
            await b.perform("pose", {"value": self.cfg.get("open_pose", "offen"),
                                     "ms": self.cfg.get("open_ms", 5000)})
        self._lights(False, False)
        self.manual = False
        self.locked_until = self._now() + float(self.cfg.get("lock_s", 8))
        self._set_state("offen")

    async def do_close(self):
        self.trigger(manual=True)

    async def do_open(self):
        if self.state == "offen":
            return
        if self._task and not self._task.done():
            self._task.cancel()
        self.manual = False
        await self._open()

    async def do_auto(self):
        """Handbetrieb beenden – öffnet nach der Räumzeit wie bei einer Zugfahrt."""
        self.manual = False
        self.last_island = self._now()


# ==========================================================================
# Leuchtturm
# ==========================================================================
class Beacon(Accessory):
    """WS2812B-Ring in der Laterne. mode: "dreh" (Drehfeuer), "blz" (Blitz), "fl2" (Gruppenblitz), "fest".

    pin 18 (PWM-fähig), leds 8, period 6 s, color [255, 190, 90], width 0.9, glow 0.03, brightness 0.8
    Pakete: sudo pip install rpi_ws281x adafruit-circuitpython-neopixel --break-system-packages
    (TiRail muss dafür als root laufen)
    """
    TYPE = "beacon"
    MODES = {"dreh": "Drehfeuer", "blz": "Blitz", "fl2": "Gruppenblitz", "fest": "Festfeuer"}

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        self.n = int(cfg.get("leds", 8))
        self.mode = cfg.get("mode", "dreh")
        self.on = False
        self.ring = None
        self.frame = [0.0] * self.n
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        if not self.sim:
            try:
                import board  # type: ignore
                import neopixel  # type: ignore
                self.ring = neopixel.NeoPixel(getattr(board, f"D{int(cfg.get('pin', 18))}"), self.n,
                                              brightness=float(cfg.get("brightness", 0.8)), auto_write=False)
            except Exception as e:
                msg = f"{self.name}: WS2812 nicht verfügbar ({e}) – wird simuliert"
                log.error(msg)
                hw.errors.append(msg)
                self.sim = True
        self.status = "aus"

    def resources(self):
        return {"outputs": [f"pi:{int(self.cfg.get('pin', 18))}"], "inputs": [], "pwm": []}

    def live(self):
        return {"on": self.on, "mode": self.mode}

    def controls(self):
        c = [ctl_button("Ein", "on", active=self.on), ctl_button("Aus", "off", active=not self.on)]
        c += [ctl_button(t, "mode", m, active=(m == self.mode)) for m, t in self.MODES.items()]
        return c

    def values(self, t: float) -> list[float]:
        per = float(self.cfg.get("period", 6.0))
        glow = float(self.cfg.get("glow", 0.03))
        if self.mode == "dreh":
            w = float(self.cfg.get("width", 0.9))
            head = (t / per) % 1.0 * self.n
            out = []
            for i in range(self.n):
                d = min(abs(i - head), self.n - abs(i - head))
                out.append(max(glow, math.exp(-(d / w) ** 2)))
            return out
        if self.mode == "fest":
            return [1.0] * self.n
        ph = t % per
        if self.mode == "blz":
            v = 1.0 if ph < 0.25 else glow
        else:                                             # fl2
            v = 1.0 if ph < 0.25 or 0.75 <= ph < 1.0 else glow
        return [v] * self.n

    def _loop(self):
        color = self.cfg.get("color", [255, 190, 90])
        t0 = time.monotonic()
        while not self._stop.is_set():
            self.frame = self.values(time.monotonic() - t0)
            if self.ring is not None:
                for i, v in enumerate(self.frame):
                    self.ring[i] = tuple(int(c * v) for c in color)
                self.ring.show()
            time.sleep(1 / 30)
        if self.ring is not None:
            self.ring.fill((0, 0, 0))
            self.ring.show()

    async def start(self):
        if self.cfg.get("autostart", True):
            await self.do_on()

    async def do_on(self):
        if self.on:
            return
        self.on = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name=f"beacon-{self.id}")
        self._thread.start()
        self.status = self.MODES.get(self.mode, self.mode)
        self.changed()

    async def do_off(self):
        self.on = False
        self._stop.set()
        self.status = "aus"
        self.changed()

    async def do_toggle(self):
        await (self.do_off() if self.on else self.do_on())

    async def do_mode(self, value="dreh"):
        if value not in self.MODES:
            raise ValueError(f"{self.name}: Kennung '{value}' gibt es nicht ({', '.join(self.MODES)})")
        self.mode = value
        if self.on:
            self.status = self.MODES[value]
        self.changed()

    def shutdown(self):
        self._stop.set()


# ==========================================================================
# ESP32-Geräte im WLAN
# ==========================================================================
CS_ZUSTAND = {0: "fährt", 1: "hält", 2: "wartet", 3: "lädt", 4: "voll", 5: "Akku leer"}


class Esp32Device(Accessory):
    """Gerät mit HTTP-Schnittstelle im selben WLAN wie der Pi (Sketches im Repository TiH0).

    profile   "bagger" (Schaufelradbagger), "containerbruecke", "carsystem" (Zentrale) oder "generic"
    host      Name oder IP, z. B. "bagger.local" oder "192.168.1.60";  port 80
    poll_s    Abfrage von /status (Standard 2 s)
    buttons   nur "generic": [{"label": "…", "path": "/…", "args": {…}}]
    transfers nur "containerbruecke": Umschlag-Tasten, z. B. [[1, 2], [2, 1]]
    """
    TYPE = "esp32"

    def __init__(self, cfg, hw, ctl):
        super().__init__(cfg, hw, ctl)
        self.profile = cfg.get("profile", "generic")
        self.host = str(cfg["host"])
        self.port = int(cfg.get("port", 80))
        self.online = False
        self.data: dict = {}
        self.sim = bool(cfg.get("simulate", self.sim))
        self._poll: asyncio.Task | None = None
        self.status = "noch nicht abgefragt"
        if self.sim:
            self.data = self._sim_status()
            self.online = True
            self.status = "simuliert"

    # ------------------------------------------------------------ HTTP
    def _get(self, path: str, args: dict | None = None) -> str:
        q = ("?" + urllib.parse.urlencode({k: v for k, v in (args or {}).items() if v is not None})) if args else ""
        url = f"http://{self.host}:{self.port}{path}{q}"
        with urllib.request.urlopen(url, timeout=float(self.cfg.get("timeout", 2.0))) as r:
            return r.read(65536).decode("utf-8", errors="replace")

    async def http(self, path: str, args: dict | None = None) -> str:
        args = {k: v for k, v in (args or {}).items() if v is not None}
        if self.sim:
            self._sim_apply(path, args or {})
            self.changed()
            return "ok"
        try:
            return await asyncio.to_thread(self._get, path, args)
        except Exception as e:
            if self.online:
                self.online = False
                self.status = "nicht erreichbar"
                self.changed()
            raise ConnectionError(f"{self.host} antwortet nicht ({e})") from None

    def _sim_status(self) -> dict:
        return {"bagger": {"akku": 7600, "fahr": 0, "lenk": 0, "rad": 0, "band": 0, "dreh": 0},
                "containerbruecke": {"portal": 0, "katze": 0, "hub": 0, "magnet": 0},
                "carsystem": {"ladeplatz": 0, "fz": [
                    {"id": 1, "akku": 3900, "z": 0, "noetig": 0, "laden": 0, "bus": 1, "tempo": 60},
                    {"id": 2, "akku": 3500, "z": 1, "noetig": 1, "laden": 1, "bus": 0, "tempo": 50},
                    {"id": 15, "akku": 3800, "z": 1, "noetig": 0, "laden": 0, "bus": 0, "tempo": 50,
                     "art": 1, "magnet": 0, "hoehe": 100}]},
                }.get(self.profile, {})

    def _sim_apply(self, path: str, args: dict):
        if self.profile == "bagger" and path == "/cmd":
            for k, v in args.items():
                if k in self.data:
                    self.data[k] = int(v)
            if "dreh" in args:
                self.data["dreh"] = int(args["dreh"])
        elif self.profile == "containerbruecke":
            if path == "/magnet":
                self.data["magnet"] = int(args.get("an", 0))
            elif path == "/referenz":
                self.data.update(portal=0, katze=0, hub=0)
        elif self.profile == "carsystem":
            for f in self.data.get("fz", []):
                if path == "/alle" or int(args.get("id", 0)) == f["id"]:
                    b = int(args.get("b", 0))
                    if b == 1:
                        f["z"] = 0
                    elif b == 2:
                        f["z"] = 1
                    elif b == 6 and f.get("art") == 1:
                        f["hoehe"] = int(args.get("wert", 0))
                    elif b == 7 and f.get("art") == 1:
                        f["magnet"] = int(args.get("wert", 0))
                    if "laden" in args:
                        f["laden"] = int(args["laden"])

    async def _poll_loop(self):
        while True:
            try:
                txt = await asyncio.to_thread(self._get, "/status")
                data = json.loads(txt)
                if data != self.data or not self.online:
                    self.data, self.online = data, True
                    self._update_status()
                    self.changed()
            except Exception:
                if self.online or self.status != "nicht erreichbar":
                    self.online = False
                    self.status = "nicht erreichbar"
                    self.changed()
            await asyncio.sleep(float(self.cfg.get("poll_s", 2.0)))

    def _update_status(self):
        d = self.data
        if self.profile == "bagger":
            self.status = f"Akku {d.get('akku', 0) / 1000:.2f} V · Rad {d.get('rad', 0)} % · Band {d.get('band', 0)} %"
        elif self.profile == "containerbruecke":
            self.status = (f"Portal {d.get('portal', 0)} mm · Katze {d.get('katze', 0)} mm · "
                           f"Hub {d.get('hub', 0)} mm · Magnet {'an' if d.get('magnet') else 'aus'}")
        elif self.profile == "carsystem":
            n = len(d.get("fz", []))
            self.status = f"{n} Fahrzeug{'e' if n != 1 else ''} · Ladeplatz {'belegt' if d.get('ladeplatz') else 'frei'}"
        else:
            self.status = "online"

    async def start(self):
        if self.sim:
            self._update_status()
            self.status += " (simuliert)"
        else:
            self._poll = asyncio.ensure_future(self._poll_loop())

    def shutdown(self):
        super().shutdown()
        if self._poll:
            self._poll.cancel()

    def live(self):
        return {"online": self.online, "data": self.data}

    # -------------------------------------------------------- Bedienung
    def controls(self):
        d = self.data
        p = self.profile
        if p == "bagger":
            f, l = int(self.cfg.get("drive_speed", 60)), int(self.cfg.get("steer_speed", 70))
            stop = {"action": "drive", "args": {"fahr": 0, "lenk": 0}}
            return [
                ctl_hold("▲ vor", "drive", {"fahr": f, "lenk": 0}, stop, row="Fahren"),
                ctl_hold("▼ zurück", "drive", {"fahr": -f, "lenk": 0}, stop, row="Fahren"),
                ctl_hold("◀ links", "drive", {"fahr": 0, "lenk": -l}, stop, row="Fahren"),
                ctl_hold("▶ rechts", "drive", {"fahr": 0, "lenk": l}, stop, row="Fahren"),
                ctl_slider("Schaufelrad", "set", 0, 100, d.get("rad", 0), "%", args={"arg": "rad"}),
                ctl_slider("Förderband", "set", 0, 100, d.get("band", 0), "%", args={"arg": "band"}),
                ctl_slider("Oberbau drehen", "set", -90, 90, d.get("dreh", 0), "°", args={"arg": "dreh"}),
                ctl_button("Licht", "set", 0 if d.get("licht") else 1, active=bool(d.get("licht")), args={"arg": "licht"}),
                ctl_button("Alles aus", "stop"),
            ]
        if p == "containerbruecke":
            stop = None
            c = [ctl_button("Referenz", "home"),
                 ctl_button("Magnet an", "magnet", 1, active=bool(d.get("magnet"))),
                 ctl_button("Magnet aus", "magnet", 0, active=not d.get("magnet"))]
            for a, (name, m, pl) in enumerate((("Portal", "◀", "▶"), ("Katze", "◀", "▶"), ("Hub", "▼", "▲"))):
                c += [ctl_hold(f"{name} {m}", "tipp", {"a": a, "r": -1}, stop, row="Tippen"),
                      ctl_hold(f"{name} {pl}", "tipp", {"a": a, "r": 1}, stop, row="Tippen")]
            c += [ctl_button(f"P{i}", "goto", i, row="Position anfahren") for i in range(1, 7)]
            for v, n in self.cfg.get("transfers", [[1, 2], [2, 1]]):
                c.append(ctl_button(f"{v} → {n}", "transfer", None, row="Umschlag", args={"von": v, "nach": n}))
            return c
        if p == "carsystem":
            c = [ctl_button("Alle weiter", "all", 1), ctl_button("Alle halt", "all", 2)]
            for f in d.get("fz", []):
                row = (f"{'Bus' if f.get('bus') else 'Fz'} {f['id']} · {f.get('akku', 0) / 1000:.2f} V · "
                       f"{CS_ZUSTAND.get(f.get('z'), '?')}")
                c += [ctl_button("Weiter", "vehicle", None, row=row, args={"id": f["id"], "b": 1},
                                 active=f.get("z") == 0),
                      ctl_button("Halt", "vehicle", None, row=row, args={"id": f["id"], "b": 2},
                                 active=f.get("z") == 1),
                      ctl_button("Laden", "vehicle", None, row=row,
                                 args={"id": f["id"], "laden": 0 if f.get("laden") else 1},
                                 active=bool(f.get("laden")))]
                if f.get("art") == 1:                      # Portalhubwagen (TiH0): Spreader und Haftmagnet
                    krow = f"Portalhubwagen {f['id']} · Spreader {f.get('hoehe', 0)} % · Magnet {'an' if f.get('magnet') else 'aus'}"
                    c += [ctl_button("Heben", "vehicle", None, row=krow, args={"id": f["id"], "b": 6, "wert": 100},
                                     active=f.get("hoehe", 0) >= 95),
                          ctl_button("Senken", "vehicle", None, row=krow, args={"id": f["id"], "b": 6, "wert": 0},
                                     active=f.get("hoehe", 100) <= 5),
                          ctl_button("Magnet an", "vehicle", None, row=krow, args={"id": f["id"], "b": 7, "wert": 1},
                                     active=bool(f.get("magnet"))),
                          ctl_button("Magnet aus", "vehicle", None, row=krow, args={"id": f["id"], "b": 7, "wert": 0},
                                     active=not f.get("magnet"))]
            return c
        return [ctl_button(b.get("label", b.get("path", "?")), "http", None,
                           args={"path": b.get("path", "/"), "args": b.get("args", {})})
                for b in self.cfg.get("buttons", [])]

    # --------------------------------------------------------- Aktionen
    async def do_http(self, path="/", args=None, value=None):
        await self.http(str(path), dict(args or {}))

    async def do_drive(self, fahr=0, lenk=0):
        await self.http("/cmd", {"fahr": int(_num(fahr)), "lenk": int(_num(lenk))})

    async def do_set(self, value=0, arg="rad"):
        if arg not in ("rad", "band", "dreh", "licht"):
            raise ValueError(f"unbekannter Wert '{arg}'")
        await self.http("/cmd", {arg: int(_num(value))})
        self.data[arg] = int(_num(value))
        self._update_status()
        self.changed()

    async def do_stop(self):
        if self.profile == "bagger":
            await self.http("/cmd", {"fahr": 0, "lenk": 0, "rad": 0, "band": 0})
        elif self.profile == "carsystem":
            await self.http("/alle", {"b": 2})

    async def do_home(self):
        await self.http("/referenz")

    async def do_magnet(self, value=0):
        await self.http("/magnet", {"an": 1 if _num(value) else 0})

    async def do_tipp(self, a=0, r=1):
        await self.http("/tipp", {"a": int(_num(a)), "r": int(_num(r))})

    async def do_goto(self, value=1):
        await self.http("/geh", {"p": int(_num(value, 1))})

    async def do_transfer(self, von=1, nach=2):
        await self.http("/umschlag", {"von": int(_num(von, 1)), "nach": int(_num(nach, 2))})

    async def do_all(self, value=1):
        await self.http("/alle", {"b": int(_num(value, 1))})

    async def do_vehicle(self, id=1, b=None, laden=None, tempo=None, wert=None):
        await self.http("/cmd", {"id": int(_num(id, 1)), "b": b, "laden": laden, "tempo": tempo, "wert": wert})


# ==========================================================================
# Fabrik und Konfliktprüfung
# ==========================================================================
TYPES: dict[str, type[Accessory]] = {c.TYPE: c for c in
                                     (StepperAxis, ServoGroup, Motor, Sequence, LevelCrossing, Beacon, Esp32Device)}

# Reihenfolge beim Start: Servos vor dem Bahnübergang, Abläufe zuletzt
START_ORDER = ["servo", "motor", "stepper_axis", "beacon", "esp32", "level_crossing", "sequence"]


def create(cfg: dict, hw: Hardware, ctl) -> Accessory:
    t = cfg.get("type")
    if t not in TYPES:
        raise ValueError(f"unbekannte Art '{t}' (möglich: {', '.join(TYPES)})")
    return TYPES[t](cfg, hw, ctl)


def _norm(spec: str) -> str:
    """Pin-Angaben vergleichbar machen: mcp1:A0 == mcp1:0, mcp1:B0 == mcp1:8."""
    board, _, pin = str(spec).partition(":")
    p = pin.strip().upper()
    if p[:1] in "AB" and p[1:].isdigit():
        return f"{board}:{(0 if p[0] == 'A' else 8) + int(p[1:])}"
    return f"{board}:{p.lstrip('P')}"


def check_conflicts(cfg: dict, accessories: dict[str, Accessory] | None = None) -> list[str]:
    """Doppelt belegte Pins, PWM-Kanäle und Märklin-Adressen über die ganze Konfiguration."""
    pins: dict[str, list[str]] = {}
    pwm: dict[str, list[str]] = {}
    adr: dict[int, list[str]] = {}

    def use(table, key, who):
        lst = table.setdefault(key, [])
        if who not in lst:
            lst.append(who)

    for t in cfg.get("turnouts", []):
        use(pwm, f"{t.get('board', 'pwm1')}:{t.get('channel', 0)}", f"Weiche {t['id']}")
        if t.get("feedback_output"):
            use(pins, _norm(t["feedback_output"]), f"Weiche {t['id']}")
    for s in cfg.get("signals", []):
        for outs in (s.get("aspects") or {}).values():
            for o in outs:
                use(pins, _norm(o), f"Signal {s['id']}")
    for w in cfg.get("switches", []):
        use(pins, _norm(w["output"]), f"Schalter {w['id']}")
    for s in cfg.get("sensors", []):
        if s.get("input") and not str(s["input"]).lower().startswith("s88"):
            use(pins, _norm(s["input"]), f"Melder {s['id']}")
    for d in cfg.get("turntables", []):
        for o in d.get("coils", []):
            use(pins, _norm(o), f"Drehscheibe {d['id']}")
        if d.get("hall"):
            use(pins, _norm(d["hall"]), f"Drehscheibe {d['id']}")
        if d.get("address"):
            for a in range(int(d["address"]), int(d["address"]) + 16):
                use(adr, a, f"Drehscheibe {d['id']}")
    for a in cfg.get("accessories", []):
        who = str(a.get("group") or a.get("name") or a.get("id"))
        obj = (accessories or {}).get(a.get("id"))
        if obj is not None:
            res = obj.resources()
        else:
            res = _static_resources(a)
        for o in res["outputs"] + res["inputs"]:
            use(pins, _norm(o), who)
        for o in res["pwm"]:
            use(pwm, o, who)
        for k in (a.get("addresses") or {}):
            use(adr, int(k), who)
        if a.get("address_mode") == "7686" and a.get("address"):
            for k in range(int(a["address"]), int(a["address"]) + 16):
                use(adr, k, who)
    out = []
    for k, v in sorted(pins.items()):
        if len(v) > 1:
            out.append(f"Pin {k} mehrfach belegt: {', '.join(v)}")
    for k, v in sorted(pwm.items()):
        if len(v) > 1:
            out.append(f"PWM-Kanal {k} mehrfach belegt: {', '.join(v)}")
    for k, v in sorted(adr.items()):
        if len(v) > 1:
            out.append(f"Magnetartikel-Adresse {k} mehrfach belegt: {', '.join(v)}")
    # I2C: gleiche Adresse am selben Bus und Switch-Kanal
    i2c: dict[str, list[str]] = {}
    for name, b in (cfg.get("boards") or {}).items():
        if b.get("type") in ("pca9685", "mcp23017", "pcf8574"):
            try:
                a_ = int(str(b.get("address", "0")), 0)
            except ValueError:
                continue
            ch = b.get("mux_channel")
            key = f"Bus {b.get('bus', 1)}" + (f" Kanal {ch}" if ch is not None else "") + f" 0x{a_:02X}"
            use(i2c, key, name)
    for k, v in sorted(i2c.items()):
        if len(v) > 1:
            out.append(f"I2C-Adresse {k} mehrfach belegt: {', '.join(v)}")
    return out


def _static_resources(a: dict) -> dict[str, list[str]]:
    """Belegung aus der Konfiguration lesen, ohne Hardware anzulegen."""
    t = a.get("type")
    res = {"outputs": [], "inputs": [], "pwm": []}
    if t == "stepper_axis":
        res["outputs"] = list(a.get("coils", [])) + ([a["release_output"]["output"]] if a.get("release_output") else [])
        res["inputs"] = [a["hall"]] if a.get("hall") else []
    elif t == "servo":
        if a.get("servos"):
            res["pwm"] = [f"{s.get('board', 'pwm1')}:{s['channel']}" for s in a["servos"]]
        else:
            res["pwm"] = [f"{a.get('board', 'pwm1')}:{c}" for c in a.get("channels", [a.get("channel", 0)])]
    elif t == "motor":
        if a.get("drive", "servo360") == "servo360":
            res["pwm"] = [f"{a.get('board', 'pwm1')}:{a.get('channel', 0)}"]
        else:
            outs = list(a.get("outputs") or [a.get("output")])
            res["pwm"] = [o for o in outs if o.startswith("pwm")]
            res["outputs"] = [o for o in outs if not o.startswith("pwm")]
    elif t == "level_crossing":
        l = a.get("lights") or {}
        red = l.get("red") or []
        res["outputs"] = [x for x in [l.get("yellow"), *(red if isinstance(red, list) else [red])] if x]
    elif t == "beacon":
        res["outputs"] = [f"pi:{int(a.get('pin', 18))}"]
    elif t == "sequence":
        def walk(steps):
            for st in steps:
                res["outputs"].extend((st.get("set") or {}).keys())
                walk(st.get("steps", []))
        walk(a.get("steps", []) + a.get("on_stop", []))
        res["outputs"] = sorted(set(res["outputs"]))
    return res
