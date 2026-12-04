# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Start:  python3 -m server --config config.json [--sim] [-v]"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import shutil
from pathlib import Path

from .can2lan import Can2Lan
from .canbus import CanHub, SimBus, make_bus
from .controller import Controller
from .hardware import Hardware
from .webserver import WebServer

ROOT = Path(__file__).resolve().parent.parent


async def main_async(cfg_path: Path, sim: bool):
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    bus = SimBus() if sim else make_bus(cfg.get("can", {}))
    hub = CanHub(bus)
    hw = Hardware(cfg.get("boards", {}), simulate=sim or cfg.get("simulate_hardware", False))
    ctrl = Controller(cfg, cfg_path, hub, hw)
    web = WebServer(ctrl, cfg.get("web", {}))

    bus_task = asyncio.ensure_future(hub.run())
    await asyncio.sleep(0.2)   # CAN-Socket öffnen lassen
    if cfg.get("can2lan", {}).get("enabled", True):
        await Can2Lan(hub, cfg.get("can2lan", {})).start()
    await web.start()
    await ctrl.start()
    await bus_task


def main():
    ap = argparse.ArgumentParser(description="TiRail-Server (Märklin Gleisbox + Pi-Hardware)")
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--sim", action="store_true", help="ohne Gleisbox und ohne Hardware testen")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    cfg_path = Path(a.config)
    if not cfg_path.exists():
        shutil.copy(ROOT / "config.example.json", cfg_path)
        logging.info("config.json aus config.example.json angelegt")
    try:
        asyncio.run(main_async(cfg_path, a.sim))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
