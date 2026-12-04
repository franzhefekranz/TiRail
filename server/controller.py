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
from .hardware import Hardware, ServoTurnout, Signal, Switch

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

ITEM_KINDS = ("locos", "turnouts", "signals", "switches")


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
            except Exception as e:
                log.error("Signal %s: %s", sid, e)
        for wid, w in self.switches.items():
            try:
                w.set(bool(saved.get("switches", {}).get(wid, False)))
            except Exception as e:
                log.error("Schalter %s: %s", wid, e)
        asyncio.ensure_future(self._ping_loop())
        if self.cfg.get("can", {}).get("power_on_start", False):
            await self.hub.send(self.builder.system_go(), self)

    async def _ping_loop(self):
        while True:
            try:
                await self.hub.send(self.builder.ping(), self)
            except Exception as e:  # pragma: no cover
                log.debug("Ping fehlgeschlagen: %s", e)
            await asyncio.sleep(10)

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
        })

    def _save_config(self):
        _atomic_write_json(self.cfg_path, self.cfg)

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
        self.broadcast({"type": "signal", "id": s.id, "aspect": aspect})
        self._schedule_state_save()

    async def cmd_switch(self, msg):
        w = self.switches.get(msg.get("id"))
        if not w:
            raise ValueError(f"Schalter '{msg.get('id')}' unbekannt")
        on = msg.get("on")
        w.set((not w.on) if on is None else bool(on))
        self.broadcast({"type": "switch", "id": w.id, "on": w.on})
        self._schedule_state_save()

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
            raise ValueError("kind muss locos/turnouts/signals/switches sein, items eine Liste")
        ids = [i.get("id") for i in items]
        if any(not i for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("Jedes Element braucht eine eindeutige id")
        clean = [{k: v for k, v in i.items()
                  if k not in ("state", "aspect", "on", "speed", "direction", "functions_on")}
                 for i in items]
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
