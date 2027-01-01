# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Zentrale Logik: Zustand von Loks, Weichen, Signalen, Schaltern und Gleisbild.

Clients (Browser, Qt) sprechen JSON über WebSocket, siehe API.md.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Callable

from . import protocol as P
from .canbus import CanHub
from .hardware import Hardware, Sensor, ServoTurnout, Signal, Switch
from .turntable import Turntable
from . import accessories as A

log = logging.getLogger("tirail.ctrl")

DIRECTIONS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]

# Gleisbild-Kacheln (Grundstellung rot=0). Ein Pfad verbindet zwei Richtungen
# über die Kachelmitte; "C" = Mitte. rot dreht in 45°-Schritten im Uhrzeigersinn.
TILE_DEFS: dict[str, dict] = {
    "straight":      {"label": "Gerade",          "base": [["W", "E"]]},
    "diagonal":      {"label": "Diagonale",       "base": [["SW", "NE"]]},
    "curve":         {"label": "Bogen 45°",       "base": [["W", "NE"]]},
    "curve90":       {"label": "Bogen 90°",       "base": [["W", "N"]]},
    "buffer":        {"label": "Prellbock",       "base": [["W", "C"]], "end": True},
    "crossing":      {"label": "Kreuzung",        "base": [["W", "E"], ["SW", "NE"]]},
    "crossing90":    {"label": "Kreuzung 90°",    "base": [["W", "E"], ["N", "S"]]},
    "turnout_left":  {"label": "Weiche links",    "base": [], "ref": "turnout",
                      "straight": [["W", "E"]], "turn": [["W", "NE"]]},
    "turnout_right": {"label": "Weiche rechts",   "base": [], "ref": "turnout",
                      "straight": [["W", "E"]], "turn": [["W", "SE"]]},
    "signal":        {"label": "Signal",          "base": [["W", "E"]], "ref": "signal"},
    "switch":        {"label": "Schalter",        "base": [], "ref": "switch"},
    "label":         {"label": "Text",            "base": [], "text": True},
}

ITEM_KINDS = ("locos", "turnouts", "signals", "switches", "sensors", "turntables", "accessories")
RUNTIME_KEYS = ("state", "aspect", "on", "occupied", "speed", "direction", "functions_on", "angle", "track",
                "busy", "homed", "status", "controls", "live")
MM_ACCESSORY_BASE = 0x3000     # UID eines Motorola-Magnetartikels = 0x3000 + Adresse - 1


def _atomic_write_json(path: Path, data: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


class Controller:
    def __init__(self, cfg: dict, cfg_path: Path, hub: CanHub, hw: Hardware):
        self.cfg = cfg
        self.cfg_path = cfg_path
        self.data_dir = (cfg_path.parent / cfg.get("data_dir", "data")).resolve()
        self.hub = hub
        self.hw = hw
        self.builder = P.Builder(int(str(cfg.get("can", {}).get("uid", "0x54495241")), 0))
        self.broadcast: Callable[[dict], None] = lambda msg: None
        self.power: bool | None = None
        self.devices: dict[int, dict] = {}
        self.locos: dict[str, dict] = {}
        self.uid_to_loco: dict[int, str] = {}
        self.turnouts: dict[str, ServoTurnout] = {}
        self.signals: dict[str, Signal] = {}
        self.switches: dict[str, Switch] = {}
        self.sensors: dict[str, Sensor] = {}
        self.turntables: dict[str, Turntable] = {}
        self.accessories: dict[str, A.Accessory] = {}
        self._started = False
        self._s88_raw: dict[int, bool] = {}
        self._s88_pulse: set[int] = set()
        self._timers: dict[str, asyncio.TimerHandle] = {}
        self._input_error_logged = 0.0
        self.layout: dict = {"cols": 32, "rows": 16, "tiles": []}
        self._save_handle: asyncio.TimerHandle | None = None
        hub.add_listener(self._on_frame)

    # ------------------------------------------------------------------ Aufbau
    def build_items(self):
        old_locos = self.locos
        self.locos, self.uid_to_loco = {}, {}
        for c in self.cfg.get("locos", []):
            uid = P.loco_uid(int(c["address"]), c.get("protocol", "mm"))
            prev = old_locos.get(c["id"], {})
            self.locos[c["id"]] = {"cfg": c, "uid": uid,
                                   "speed": prev.get("speed", 0),
                                   "direction": prev.get("direction", "fwd"),
                                   "functions": prev.get("functions", {})}
            self.uid_to_loco[uid] = c["id"]

        old_t = {k: v.state for k, v in self.turnouts.items()}
        self.turnouts = {c["id"]: ServoTurnout(c, self.hw) for c in self.cfg.get("turnouts", [])}
        for k, st in old_t.items():
            if k in self.turnouts:
                self.turnouts[k].state = st
        old_s = {k: v.aspect for k, v in self.signals.items()}
        self.signals = {c["id"]: Signal(c, self.hw) for c in self.cfg.get("signals", [])}
        for k, a in old_s.items():
            if k in self.signals and a in self.signals[k].aspects:
                self.signals[k].aspect = a
        old_sw = {k: v.on for k, v in self.switches.items()}
        self.switches = {c["id"]: Switch(c, self.hw) for c in self.cfg.get("switches", [])}
        for k, on in old_sw.items():
            if k in self.switches:
                self.switches[k].on = on
        old_occ = {k: v.occupied for k, v in self.sensors.items()}
        self.sensors = {}
        for c in self.cfg.get("sensors", []):
            try:
                s = Sensor(c)
            except ValueError as e:
                log.error("%s", e)
                self.hw.errors.append(str(e))
                continue
            s.occupied = old_occ.get(s.id, False)
            if s.has_input and not s.is_s88:
                try:
                    self.hw.setup_input(s.input, pull_up=bool(c.get("pull_up", True)),
                                        latch=s.kind == "contact")
                except Exception as e:
                    msg = f"Melder {s.id} ({s.input}): {e}"
                    log.error(msg)
                    self.hw.errors.append(msg)
                    continue
            self.sensors[s.id] = s

        old_tt = self.turntables
        self.turntables = {}
        for c in self.cfg.get("turntables", []):
            prev = old_tt.get(c.get("id"))
            if prev and prev.busy:
                prev.stop()
            try:
                tt = Turntable(c, self.hw)
            except Exception as e:
                msg = f"Drehscheibe {c.get('id')}: {e}"
                log.error(msg)
                self.hw.errors.append(msg)
                continue
            if prev and not prev.busy:             # Referenz und Lage behalten
                tt.pos, tt.phase, tt.track = prev.pos, prev.phase, prev.track
            self.turntables[tt.id] = tt

        self._build_accessories()
        for msg in A.check_conflicts(self.cfg, self.accessories):
            log.warning("%s", msg)
            if msg not in self.hw.errors:
                self.hw.errors.append(msg)

    def _build_accessories(self):
        old = self.accessories
        for a in old.values():
            a.shutdown()
        self.accessories = {}
        for c in self.cfg.get("accessories", []):            # Reihenfolge der Konfiguration = Anzeige
            try:
                acc = A.create(c, self.hw, self)
            except Exception as e:
                msg = f"Zubehör {c.get('id')}: {e}"
                log.error(msg)
                self.hw.errors.append(msg)
                continue
            prev = old.get(acc.id)
            if isinstance(acc, A.StepperAxis) and isinstance(prev, A.StepperAxis) and not prev.busy:
                acc.pos, acc.phase = prev.pos, prev.phase          # Referenz behalten
                acc._update_status()
            if isinstance(acc, A.ServoGroup) and isinstance(prev, A.ServoGroup):
                acc.pos_us, acc.pose = prev.pos_us, prev.pose
            self.accessories[acc.id] = acc
        if self._started:
            asyncio.ensure_future(self._start_accessories())

    async def _start_accessories(self):
        order = lambda a: A.START_ORDER.index(a.TYPE) if a.TYPE in A.START_ORDER else 99
        for acc in sorted(self.accessories.values(), key=order):     # Servos vor Bahnübergang und Abläufen
            try:
                await acc.start()
            except Exception as e:
                msg = f"Zubehör {acc.id}: {e}"
                log.error(msg)
                self.hw.errors.append(msg)

    async def start(self):
        self.build_items()
        lp = self.data_dir / "layout.json"
        example = Path(__file__).resolve().parent.parent / "layout.example.json"
        if lp.exists():
            self.layout = json.loads(lp.read_text(encoding="utf-8"))
        elif example.exists():
            self.layout = json.loads(example.read_text(encoding="utf-8"))
        sp = self.data_dir / "state.json"
        saved = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
        async def init_turnout(tid, t):
            try:
                await t.set_state(saved.get("turnouts", {}).get(tid, "straight"), instant=True)
            except Exception as e:
                log.error("Weiche %s: %s", tid, e)
        await asyncio.gather(*(init_turnout(k, t) for k, t in self.turnouts.items()))
        for sid, s in self.signals.items():
            a = saved.get("signals", {}).get(sid, s.aspect)
            try:
                s.set_aspect(a if a in s.aspects else s.aspect)
                self._after_signal(s)
            except Exception as e:
                log.error("Signal %s: %s", sid, e)
        for wid, w in self.switches.items():
            try:
                restore = not (w.pulse_ms or w.max_on_s)   # Impulse nie wiederherstellen
                w.set(restore and bool(saved.get("switches", {}).get(wid, False)))
            except Exception as e:
                log.error("Schalter %s: %s", wid, e)
        for bid, occ in saved.get("blocks", {}).items():
            if bid in self.sensors and self.sensors[bid].kind == "block":
                self.sensors[bid].occupied = bool(occ)
        for tt in self.turntables.values():
            if tt.cfg.get("home_on_start", True):
                self._turntable_run(tt, "home")
        self._started = True
        await self._start_accessories()
        await self._wake_gleisbox()
        asyncio.ensure_future(self._ping_loop())
        asyncio.ensure_future(self._sensor_loop())
        if self.cfg.get("can", {}).get("power_on_start", False):
            await self.hub.send(self.builder.system_go(), self)

    async def _wake_gleisbox(self):
        """Gleisbox aus dem Bootloader starten, so wie es sonst die MS2 tut."""
        if not self.cfg.get("can", {}).get("wake_gleisbox", True):
            return
        try:
            await self.hub.send(self.builder.bootloader_query(), self)
            await asyncio.sleep(0.25)
            await self.hub.send(self.builder.bootloader_start(0), self)
            await asyncio.sleep(0.5)          # die Gleisbox braucht ca. 350 ms zum Start
        except Exception as e:  # pragma: no cover
            log.debug("Gleisbox-Start fehlgeschlagen: %s", e)

    async def _ping_loop(self):
        first = True
        while True:
            try:
                if not self.devices and not first:
                    # noch niemand geantwortet: Gleisbox evtl. neu eingeschaltet → erneut starten
                    await self._wake_gleisbox()
                first = False
                await self.hub.send(self.builder.ping(), self)
            except Exception as e:  # pragma: no cover
                log.debug("Ping fehlgeschlagen: %s", e)
            await asyncio.sleep(10)

    async def _sensor_loop(self):
        loop = asyncio.get_running_loop()
        poll = max(5, int(self.cfg.get("sensor_poll_ms", 20))) / 1000
        while True:
            await asyncio.sleep(poll)
            if not self.sensors:
                continue
            now = loop.time() * 1000
            hw_specs = [s.input for s in self.sensors.values() if s.has_input and not s.is_s88]
            levels: dict[str, tuple[bool, bool | None]] = {}
            if hw_specs:
                try:
                    levels = self.hw.read_inputs(hw_specs)
                except Exception as e:
                    if now - self._input_error_logged > 60_000:
                        self._input_error_logged = now
                        log.error("Melder lesen fehlgeschlagen: %s", e)
                    continue
            for s in list(self.sensors.values()):
                if not s.has_input:
                    continue
                if s.is_s88:
                    raw = self._s88_raw.get(s.s88_contact, False)
                    if s.s88_contact in self._s88_pulse:   # kurzer Impuls zwischen zwei Abfragen
                        self._s88_pulse.discard(s.s88_contact)
                        raw = True
                    changed = s.update_active(raw, now)
                else:
                    level, captured = levels[s.input]
                    changed = s.update_level(level, now, captured)
                if changed:
                    self._sensor_changed(s)

    def _sensor_changed(self, s: Sensor):
        if s.kind == "contact":
            log.info("Kontakt %s %s", s.id, "ausgelöst" if s.occupied else "zurückgesetzt")
        else:
            log.info("Melder %s: %s", s.id, "besetzt" if s.occupied else "frei")
        self.broadcast({"type": "sensor", "id": s.id, "occupied": s.occupied})
        if s.kind == "block":
            self._schedule_state_save()
        for acc in self.accessories.values():
            if isinstance(acc, A.LevelCrossing):
                try:
                    acc.on_sensor(s)
                except Exception as e:
                    log.error("%s: %s", acc.name, e)
        if s.kind == "contact" and s.occupied:
            for b in self.sensors.values():
                if b.kind == "block" and b.on_contact(s.id):
                    self._sensor_changed(b)

    # ----------------------------------------------------------- CAN-Eingang
    def _on_frame(self, frame: P.Frame, origin):
        # Wertet Befehle aller Teilnehmer aus (eigene, MS2, can2lan-Programme),
        # damit alle Oberflächen denselben Stand zeigen.
        info = P.describe(frame)
        kind = info["kind"]
        if kind == "system":
            sub = info["sub"]
            if info["uid"] == 0 and sub in (P.SYS_STOP, P.SYS_GO, P.SYS_HALT):
                self.power = sub == P.SYS_GO
                self.broadcast({"type": "power", "on": self.power})
            elif sub == P.SYS_OVERLOAD:
                self.power = False
                self.broadcast({"type": "power", "on": False, "overload": True})
            elif sub == P.SYS_LOCO_EMERGENCY_STOP:
                self._update_loco(info["uid"], speed=0)
        elif kind == "speed":
            self._update_loco(info["uid"], speed=info["speed"])
        elif kind == "direction":
            d = info["direction"]
            if d in (P.DIR_FORWARD, P.DIR_REVERSE):
                # Richtungswechsel hält die Lok an (Verhalten der Märklin-Zentralen)
                self._update_loco(info["uid"], speed=0,
                                  direction="fwd" if d == P.DIR_FORWARD else "rev")
        elif kind == "function":
            lid = self.uid_to_loco.get(info["uid"])
            if lid:
                self.locos[lid]["functions"][str(info["fn"])] = bool(info["value"])
                self._broadcast_loco(lid)
        elif kind == "s88":
            self._s88_raw[info["contact"]] = bool(info["new"])
            if info["new"]:
                self._s88_pulse.add(info["contact"])
        elif kind == "accessory" and not frame.response and info["power"]:
            uid = info["uid"] or 0
            if MM_ACCESSORY_BASE <= uid < MM_ACCESSORY_BASE + 0x400:
                adr = uid - MM_ACCESSORY_BASE + 1
                for tt in self.turntables.values():
                    act = tt.action_for_accessory(adr, info["position"])
                    if act:
                        log.info("Drehscheibe %s: Magnetartikel %d %s -> %s", tt.id, adr,
                                 "grün" if info["position"] else "rot", act[0])
                        self._turntable_action(tt, *act)
                for acc in self.accessories.values():
                    act = acc.for_address(adr, info["position"])
                    if act and act[0]:
                        log.info("%s: Magnetartikel %d %s -> %s", acc.name, adr,
                                 "grün" if info["position"] else "rot", act[0])
                        try:
                            acc.request(*act)
                        except Exception as e:
                            log.warning("%s: %s", acc.name, e)
        elif kind == "ping":
            uid = info["uid"]
            if uid != self.builder.uid:
                new = uid not in self.devices
                self.devices[uid] = {"uid": f"0x{uid:08X}", "name": info["device_name"],
                                     "version": info["version"]}
                if new:
                    log.info("Gerät gefunden: %s (UID 0x%08X, SW %s)",
                             info["device_name"], uid, info["version"])
                    self.broadcast({"type": "devices", "devices": list(self.devices.values())})

    def _update_loco(self, uid: int | None, **kw):
        lid = self.uid_to_loco.get(uid) if uid is not None else None
        if not lid:
            return
        loco = self.locos[lid]
        changed = any(loco.get(k) != v for k, v in kw.items())
        loco.update(kw)
        if changed:
            self._broadcast_loco(lid)

    def _loco_public(self, lid: str) -> dict:
        l = self.locos[lid]
        return {**l["cfg"], "speed": l["speed"], "direction": l["direction"],
                "functions_on": l["functions"]}

    def _broadcast_loco(self, lid: str):
        self.broadcast({"type": "loco", "loco": self._loco_public(lid)})

    # ------------------------------------------------------------- Zustand
    def snapshot(self) -> dict:
        return {
            "type": "state",
            "power": self.power,
            "can": {"interface": self.hub.backend.name, "connected": self.hub.connected},
            "devices": list(self.devices.values()),
            "hardware_errors": self.hw.errors,
            "locos": [self._loco_public(l) for l in self.locos],
            "turnouts": [{**t.cfg, "state": t.state} for t in self.turnouts.values()],
            "signals": [{**s.cfg, "aspect": s.aspect} for s in self.signals.values()],
            "switches": [{**w.cfg, "on": w.on} for w in self.switches.values()],
            "sensors": [{**s.cfg, "occupied": s.occupied} for s in self.sensors.values()],
            "turntables": [t.public() for t in self.turntables.values()],
            "accessories": [a.public() for a in self.accessories.values()],
            "layout": self.layout,
            "tile_defs": TILE_DEFS,
            "directions": DIRECTIONS,
        }

    def _schedule_state_save(self):
        loop = asyncio.get_running_loop()
        if self._save_handle:
            self._save_handle.cancel()
        self._save_handle = loop.call_later(1.0, self._save_state)

    def _save_state(self):
        _atomic_write_json(self.data_dir / "state.json", {
            "turnouts": {k: t.state for k, t in self.turnouts.items()},
            "signals": {k: s.aspect for k, s in self.signals.items()},
            "switches": {k: w.on for k, w in self.switches.items()},
            "blocks": {k: s.occupied for k, s in self.sensors.items() if s.kind == "block"},
        })

    def _save_config(self):
        _atomic_write_json(self.cfg_path, self.cfg)

    def save_config(self):
        self._save_config()

    # ------------------------------------------------------------ Zubehör
    def accessory_changed(self, acc: A.Accessory):
        self.broadcast({"type": "accessory", "accessory": acc.public()})

    async def cmd_accessory(self, msg):
        """Zubehör bedienen: id, action, value (optional), args (optional), siehe docs/zubehoer.md"""
        acc = self.accessories.get(msg.get("id"))
        if not acc:
            raise ValueError(f"Zubehör '{msg.get('id')}' unbekannt")
        action = str(msg.get("action", ""))
        args = dict(msg.get("args") or {})
        if "value" in msg:
            args["value"] = msg["value"]
        if action == "teach":
            await acc.perform(action, args)
        else:
            acc.request(action, args)

    # ------------------------------------------------------------- Befehle
    async def handle(self, msg: dict) -> dict | None:
        cmd = msg.get("cmd")
        h = getattr(self, f"cmd_{cmd}", None)
        if h is None:
            raise ValueError(f"Unbekannter Befehl: {cmd}")
        return await h(msg)

    def _loco(self, msg) -> dict:
        lid = msg.get("id")
        if lid not in self.locos:
            raise ValueError(f"Lok '{lid}' unbekannt")
        return self.locos[lid]

    async def cmd_get_state(self, msg):
        return self.snapshot()

    async def cmd_power(self, msg):
        f = self.builder.system_go() if msg.get("on") else self.builder.system_stop()
        await self.hub.send(f, self)

    async def cmd_stop_all(self, msg):
        for lid, l in self.locos.items():
            await self.hub.send(self.builder.loco_speed(l["uid"], 0), self)
            self._update_loco(l["uid"], speed=0)

    async def cmd_loco_speed(self, msg):
        l = self._loco(msg)
        vmax = int(l["cfg"].get("vmax", P.SPEED_MAX))
        speed = max(0, min(vmax, int(msg.get("speed", 0))))
        await self.hub.send(self.builder.loco_speed(l["uid"], speed), self)
        self._update_loco(l["uid"], speed=speed)

    async def cmd_loco_direction(self, msg):
        l = self._loco(msg)
        d = msg.get("direction", "toggle")
        if d == "toggle":
            d = "rev" if l["direction"] == "fwd" else "fwd"
        code = P.DIR_FORWARD if d == "fwd" else P.DIR_REVERSE
        await self.hub.send(self.builder.loco_direction(l["uid"], code), self)
        self._update_loco(l["uid"], speed=0, direction=d)

    async def cmd_loco_function(self, msg):
        l = self._loco(msg)
        fn = int(msg.get("fn", 0))
        on = bool(msg.get("on", True))
        await self.hub.send(self.builder.loco_function(l["uid"], fn, 1 if on else 0), self)
        l["functions"][str(fn)] = on
        self._broadcast_loco(msg["id"])

    async def cmd_loco_emergency(self, msg):
        l = self._loco(msg)
        await self.hub.send(self.builder.loco_emergency_stop(l["uid"]), self)
        self._update_loco(l["uid"], speed=0)

    async def cmd_turnout(self, msg):
        t = self.turnouts.get(msg.get("id"))
        if not t:
            raise ValueError(f"Weiche '{msg.get('id')}' unbekannt")
        state = msg.get("state", "toggle")
        if state == "toggle":
            state = "turn" if t.state == "straight" else "straight"
        task = asyncio.ensure_future(t.set_state(state))
        task.add_done_callback(
            lambda tk: not tk.cancelled() and tk.exception() and log.error("Weiche %s: %s", t.id, tk.exception()))
        self.broadcast({"type": "turnout", "id": t.id, "state": state})
        self._schedule_state_save()

    async def cmd_turnout_pulse(self, msg):
        """Kalibrierung: Servo direkt auf einen Impuls (µs) fahren."""
        t = self.turnouts.get(msg.get("id"))
        if not t:
            raise ValueError(f"Weiche '{msg.get('id')}' unbekannt")
        us = max(400, min(2600, float(msg.get("us", 1500))))
        asyncio.ensure_future(t.move_to(us, instant=True))

    async def cmd_signal(self, msg):
        s = self.signals.get(msg.get("id"))
        if not s:
            raise ValueError(f"Signal '{msg.get('id')}' unbekannt")
        aspect = msg.get("aspect")
        if aspect in (None, "next"):
            names = list(s.aspects)
            aspect = names[(names.index(s.aspect) + 1) % len(names)] if names else ""
        s.set_aspect(aspect)
        self._after_signal(s)
        self.broadcast({"type": "signal", "id": s.id, "aspect": aspect})
        self._schedule_state_save()

    def _timer(self, key: str, delay_s: float | None, fn=None):
        """Benannten Timer setzen (delay_s) oder nur löschen (None)."""
        old = self._timers.pop(key, None)
        if old:
            old.cancel()
        if delay_s is not None and fn is not None:
            self._timers[key] = asyncio.get_running_loop().call_later(delay_s, fn)

    def _after_signal(self, s: Signal):
        if s.pulse_ms:
            self._timer(f"sig:{s.id}", s.pulse_ms / 1000, s.release)

    async def cmd_switch(self, msg):
        w = self.switches.get(msg.get("id"))
        if not w:
            raise ValueError(f"Schalter '{msg.get('id')}' unbekannt")
        on = msg.get("on")
        if w.pulse_ms:
            on = True               # Impuls-Ausgang: jeder Befehl = ein Impuls
        else:
            on = (not w.on) if on is None else bool(on)
        self._set_switch(w, on)

    def _set_switch(self, w: Switch, on: bool):
        w.set(on)
        self.broadcast({"type": "switch", "id": w.id, "on": w.on})
        key = f"sw:{w.id}"
        if on and (w.pulse_ms or w.max_on_s):
            delay = w.pulse_ms / 1000 if w.pulse_ms else w.max_on_s
            self._timer(key, delay, lambda: self._set_switch(w, False))
        else:
            self._timer(key, None)
        if not w.pulse_ms:
            self._schedule_state_save()

    async def cmd_sim_sensor(self, msg):
        """Nur Simulation: Melder aktiv/inaktiv setzen (zum Testen ohne Gleis)."""
        s = self.sensors.get(msg.get("id"))
        if not s:
            raise ValueError(f"Melder '{msg.get('id')}' unbekannt")
        active = bool(msg.get("active", True))
        pulse = bool(msg.get("pulse", False))       # kurzer Impuls, z. B. Magnet fährt über Reed
        if not s.has_input:
            raise ValueError("Block-Melder werden mit 'sensor_set' gesetzt")
        if s.is_s88:
            if pulse:
                self._s88_pulse.add(s.s88_contact)
            else:
                self._s88_raw[s.s88_contact] = active
        elif not self.hw.sim_input(s.input, active != s.active_low, pulse=pulse):
            raise ValueError("Melder lassen sich nur im Simulationsmodus setzen")

    async def cmd_sensor_set(self, msg):
        """Block-Melder von Hand korrigieren (z. B. nach dem Aufgleisen)."""
        s = self.sensors.get(msg.get("id"))
        if not s or s.kind != "block":
            raise ValueError(f"'{msg.get('id')}' ist kein Block-Melder")
        occ = msg.get("occupied")
        new = (not s.occupied) if occ is None else bool(occ)
        if new != s.occupied:
            s.occupied = new
            self._sensor_changed(s)

    # ----------------------------------------------------------- Drehscheibe
    def _turntable(self, msg) -> Turntable:
        tt = self.turntables.get(msg.get("id"))
        if not tt:
            raise ValueError(f"Drehscheibe '{msg.get('id')}' unbekannt")
        return tt

    def _broadcast_turntable(self, tt: Turntable):
        self.broadcast({"type": "turntable", "turntable": tt.public()})

    def _turntable_run(self, tt: Turntable, action: str, *args):
        """Fahrt im Hintergrund-Thread; Fortschritt und Ende gehen an alle Oberflächen."""
        async def run():
            fn = {"home": tt.home, "track": tt.goto_track, "turn": tt.turn, "step": tt.step,
                  "jog": tt.jog, "angle": tt.goto_angle}[action]
            task = asyncio.ensure_future(asyncio.to_thread(fn, *args))
            await asyncio.sleep(0.05)
            self._broadcast_turntable(tt)
            try:
                await task
            except Exception as e:
                log.error("Drehscheibe %s: %s", tt.id, e)
                self.broadcast({"type": "error", "message": f"Drehscheibe {tt.id}: {e}"})
            self._broadcast_turntable(tt)
        return asyncio.ensure_future(run())

    def _turntable_action(self, tt: Turntable, action: str, arg=None):
        if action == "stop":
            tt.stop()
        elif action == "input":
            pass                                   # Programmiermodus der 7686 – hier nicht nötig
        elif action in ("dir-", "dir+"):
            tt.clockwise = action == "dir+"
        elif tt.busy:
            log.warning("Drehscheibe %s fährt noch – %s verworfen", tt.id, action)
        elif action in ("step-", "step+"):
            self._turntable_run(tt, "step", 1 if action == "step+" else -1)
        elif action == "track":
            self._turntable_run(tt, "track", arg)
        else:
            self._turntable_run(tt, action)

    async def cmd_turntable(self, msg):
        """action: home | track (track) | turn | step (dir +1/-1) | jog (deg) | angle (deg) | stop"""
        tt = self._turntable(msg)
        action = msg.get("action", "")
        if action == "stop":
            tt.stop()
            return
        if action not in ("home", "track", "turn", "step", "jog", "angle"):
            raise ValueError(f"Unbekannte Drehscheiben-Aktion: {action}")
        if tt.busy:
            raise ValueError(f"Drehscheibe {tt.id} fährt noch")
        if action == "track":
            if str(msg.get("track")) not in tt.tracks:
                raise ValueError(f"Gleis {msg.get('track')} ist nicht eingemessen")
            self._turntable_run(tt, "track", str(msg["track"]))
        elif action == "step":
            self._turntable_run(tt, "step", int(msg.get("dir", 1)))
        elif action in ("jog", "angle"):
            self._turntable_run(tt, action, float(msg.get("deg", 0)))
        else:
            self._turntable_run(tt, action)

    async def cmd_turntable_teach(self, msg):
        """Aktuellen Bühnenwinkel als Gleis speichern (config.json)."""
        tt = self._turntable(msg)
        if tt.angle is None:
            raise ValueError(f"Drehscheibe {tt.id} ist noch nicht referenziert")
        track = str(msg.get("track", "")).strip()
        if not track:
            raise ValueError("Gleisnummer fehlt")
        tt.cfg.setdefault("tracks", {})[track] = round(tt.angle % 360, 2)
        tt.track = track
        self._save_config()
        self._broadcast_turntable(tt)

    async def cmd_save_layout(self, msg):
        layout = msg.get("layout")
        if not isinstance(layout, dict) or not isinstance(layout.get("tiles"), list):
            raise ValueError("Ungültiges Gleisbild")
        for t in layout["tiles"]:
            if t.get("type") not in TILE_DEFS:
                raise ValueError(f"Unbekannter Kacheltyp: {t.get('type')}")
        self.layout = layout
        _atomic_write_json(self.data_dir / "layout.json", layout)
        self.broadcast({"type": "layout", "layout": layout})

    async def cmd_save_items(self, msg):
        """Ersetzt eine komplette Liste (locos/turnouts/signals/switches) und speichert config.json."""
        kind = msg.get("kind")
        items = msg.get("items")
        if kind not in ITEM_KINDS or not isinstance(items, list):
            raise ValueError(f"kind muss eines von {', '.join(ITEM_KINDS)} sein, items eine Liste")
        ids = [i.get("id") for i in items]
        if any(not i for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("Jedes Element braucht eine eindeutige id")
        clean = [{k: v for k, v in i.items() if k not in RUNTIME_KEYS} for i in items]
        if kind == "accessories":
            for c in clean:
                if c.get("type") not in A.TYPES:
                    raise ValueError(f"Zubehör {c.get('id')}: unbekannte Art '{c.get('type')}'")
        if kind == "locos":
            for c in clean:
                P.loco_uid(int(c["address"]), c.get("protocol", "mm"))  # prüft Adresse
        old = self.cfg.get(kind, [])
        self.cfg[kind] = clean
        try:
            self.build_items()
        except Exception:
            self.cfg[kind] = old
            self.build_items()
            raise
        self._save_config()
        self.broadcast(self.snapshot())
