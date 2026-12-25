# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Drehscheibe mit Schrittmotor (28BYJ-48 an ULN2003) und Hall-Sensor als Nullpunkt.

Die Bühne fährt eingemessene Gleiswinkel an, wendet um 180° und dreht nie über den
Kabelbereich hinaus (das Bühnengleis wird über eine Litze versorgt, kein Schleifer).
Befehle wie die Märklin-Drehscheibe 7686 über Magnetartikel-Adressen (siehe ACTIONS_7686).

Mechanik und Laserteile: Repository TiH0, Modell Drehscheibe_Ringlokschuppen.
"""
from __future__ import annotations

import logging
import threading
import time

from .hardware import Hardware, SimOutputs

log = logging.getLogger("tirail.turntable")

# Halbschrittfolge für unipolare Schrittmotoren
HALF_STEPS = [(1, 0, 0, 0), (1, 1, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0),
              (0, 0, 1, 0), (0, 0, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1)]

# Belegung der Magnetartikel ab der Basisadresse (wie Märklin 7686 / Rocrail):
# Versatz -> (Aktion bei rot, Aktion bei grün)
ACTIONS_7686 = {
    0: ("stop", "input"),        # End / Input
    1: ("home", "turn"),         # Clear / Turn
    2: ("step-", "step+"),       # Step links / rechts
    3: ("dir-", "dir+"),         # Drehrichtung links / rechts
}                                 # 4..15: Gleis 1/2 ... 23/24


class Turntable:
    def __init__(self, cfg: dict, hw: Hardware):
        self.cfg = cfg
        self.hw = hw
        self.id = cfg["id"]
        self.coils: list[str] = list(cfg["coils"])
        if len(self.coils) != 4:
            raise ValueError(f"Drehscheibe {self.id}: 'coils' braucht 4 Ausgänge (IN1..IN4)")
        self.hall: str | None = cfg.get("hall")
        self.hall_active_low = bool(cfg.get("hall_active_low", True))
        gear = cfg.get("gear", [12, 40])
        self.steps_per_rev = float(cfg.get("motor_halfsteps", 4076)) * gear[1] / gear[0]
        self.direction = -1 if cfg.get("reverse", False) else 1
        self.step_ms = float(cfg.get("step_ms", 2.5))
        self.start_ms = float(cfg.get("start_ms", 6.0))
        self.ramp = max(1, int(cfg.get("ramp_steps", 300)))
        self.backlash = float(cfg.get("backlash_deg", 1.5))
        self.zero_deg = float(cfg.get("zero_deg", 0.0))
        self.cable_min = float(cfg.get("cable_min_deg", -90.0))
        self.address = int(cfg["address"]) if cfg.get("address") else None
        self.pos: int | None = None          # Halbschritte ab Nullpunkt, None = nicht referenziert
        self.phase = 0
        self.track: str | None = None
        self.busy = False
        self.clockwise = True               # für "step" ohne Richtung
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.sim = self._is_sim()
        if self.hall:
            hw.setup_input(self.hall, pull_up=True)

    def _is_sim(self) -> bool:
        try:
            board, _ = self.hw._board_pin(self.coils[0])
            return isinstance(board, SimOutputs)
        except Exception:
            return True

    # -------------------------------------------------------------- Zustand
    @property
    def tracks(self) -> dict[str, float]:
        return {str(k): float(v) for k, v in self.cfg.get("tracks", {}).items()}

    @property
    def angle(self) -> float | None:
        return None if self.pos is None else self.zero_deg + self.pos * 360.0 / self.steps_per_rev

    def public(self) -> dict:
        a = self.angle
        return {**self.cfg, "angle": None if a is None else round(a, 2), "track": self.track,
                "busy": self.busy, "homed": self.pos is not None}

    # ---------------------------------------------------------- Hardware
    def _coils(self, pattern):
        for spec, v in zip(self.coils, pattern):
            self.hw.set_output(spec, bool(v))

    def release(self):
        """Motor stromlos – das 64:1-Getriebe hält die Bühne."""
        self._coils((0, 0, 0, 0))

    def _sensor(self) -> bool:
        if self.sim or not self.hall:
            return self.pos is None or self.pos % round(self.steps_per_rev) == 0
        level, captured = self.hw.read_inputs([self.hall])[self.hall]
        active = (not level) if self.hall_active_low else level
        return active or (captured is not None and captured == (not self.hall_active_low))

    def _move(self, steps: int, slow: bool = False, until_sensor: bool = False) -> int:
        n, r = abs(int(steps)), (1 if steps > 0 else -1)
        t1, t0 = self.step_ms / 1000, self.start_ms / 1000
        if self.sim:
            t1, t0 = t1 / 20, t0 / 20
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

    # ------------------------------------------------------------ Abläufe
    # Alle Abläufe blockieren und laufen im Controller per asyncio.to_thread.
    def home(self):
        with self._lock:
            self._stop.clear()
            self.busy = True
            try:
                if self.sim:
                    self.pos = 0
                    return
                deg = self.steps_per_rev / 360.0
                if self._sensor():
                    self._move(-int(20 * deg), slow=True)          # erst vom Magneten weg
                self.pos = None
                self._move(int(self.steps_per_rev * 1.1), slow=True, until_sensor=True)
                if not self._sensor():
                    raise RuntimeError(f"Drehscheibe {self.id}: Hall-Sensor nicht gefunden")
                self._move(-int(3 * deg), slow=True)                 # frei fahren
                self._move(int(6 * deg), slow=True, until_sensor=True)  # immer von derselben Seite
                self.pos = 0
                self.track = None
            finally:
                self.release()
                self.busy = False

    def _in_range(self, w: float) -> float:
        while w < self.cable_min:
            w += 360
        while w >= self.cable_min + 360:
            w -= 360
        return w

    def goto_angle(self, w: float):
        if self.pos is None:
            self.home()
        w = self._in_range(w)
        with self._lock:
            self._stop.clear()
            self.busy = True
            try:
                target = round((w - self.zero_deg) * self.steps_per_rev / 360.0)
                play = round(self.backlash * self.steps_per_rev / 360.0)
                if target < self.pos:                        # über das Ziel hinaus, dann von links
                    self._move(target - play - self.pos)
                    self._move(target - self.pos, slow=True)
                else:
                    self._move(target - self.pos)
            finally:
                self.release()
                self.busy = False

    def _alignments(self, track: str) -> list[float]:
        a = self.tracks[track]
        return [self._in_range(a), self._in_range(a + 180)]

    def goto_track(self, track):
        track = str(track)
        if track not in self.tracks:
            raise ValueError(f"Drehscheibe {self.id}: Gleis {track} ist nicht eingemessen")
        now = self.angle if self.angle is not None else 0.0
        self.goto_angle(min(self._alignments(track), key=lambda x: abs(x - now)))
        self.track = track

    def turn(self):
        w = self.angle if self.angle is not None else 0.0
        self.goto_angle(w + 180 if w + 180 < self.cable_min + 360 else w - 180)

    def step(self, direction: int | None = None):
        """Zum nächsten eingemessenen Gleis; +1 = rechts (im Uhrzeigersinn)."""
        if direction is None:
            direction = 1 if self.clockwise else -1
        w = self.angle if self.angle is not None else 0.0
        targets = sorted({round(x, 2): t for t in self.tracks for x in self._alignments(t)}.items())
        if direction > 0:
            cand = [(x, t) for x, t in targets if x < w - 0.3]
            pick = cand[-1] if cand else None
        else:
            cand = [(x, t) for x, t in targets if x > w + 0.3]
            pick = cand[0] if cand else None
        if pick is None:
            raise ValueError("Ende des Kabelbereichs erreicht")
        self.goto_angle(pick[0])
        self.track = pick[1]

    def jog(self, deg: float):
        if self.pos is None:
            self.home()
        self.goto_angle(self.angle + deg)
        self.track = None

    def stop(self):
        self._stop.set()

    # ------------------------------------------------- Magnetartikel (7686)
    def action_for_accessory(self, address: int, position: int) -> tuple[str, int | None] | None:
        """Adresse (1-basiert) + Stellung (0 = rot, 1 = grün) -> (Aktion, Gleis) oder None."""
        if self.address is None:
            return None
        off = address - self.address
        if not 0 <= off <= 15:
            return None
        if off in ACTIONS_7686:
            return ACTIONS_7686[off][1 if position else 0], None
        return "track", (off - 4) * 2 + 1 + (1 if position else 0)
