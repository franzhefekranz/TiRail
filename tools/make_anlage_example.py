#!/usr/bin/env python3
"""Erzeugt examples/anlage/config.json: Beispielanlage mit 3 × PCA9685, 3 × MCP23017,
3 × PCF8574 (Relais) – Weichen, Signale, Melder und alle TiH0-Funktionsmodelle.
Die TiH0-Einträge kommen aus examples/tih0_zubehoer.json und werden auf diese Belegung umgelegt."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tih0 = json.loads((ROOT / "examples/tih0_zubehoer.json").read_text(encoding="utf-8"))

# --- Umlegung der TiH0-Belegung --------------------------------------------
PIN_MAP = {
    # Bahnübergang: Lichter und Kontakte auf mcp1
    "mcp4:A5": "mcp1:B2", "mcp4:A6": "mcp1:B3",
    "mcp4:B6": "mcp1:B4", "mcp4:B7": "mcp1:B5", "mcp4:A7": "mcp1:B6",
    # Brückenkran-Katze auf mcp3
    "mcp4:A0": "mcp3:A5", "mcp4:A1": "mcp3:A6", "mcp4:A2": "mcp3:A7", "mcp4:A3": "mcp3:B5",
    "mcp4:A4": "mcp3:B6",
    # Ampel auf mcp2
    "mcp4:B0": "mcp2:A5", "mcp4:B1": "mcp2:A6", "mcp4:B2": "mcp2:A7",
    "mcp4:B3": "mcp2:B5", "mcp4:B4": "mcp2:B6", "mcp4:B5": "mcp2:B7",
    # Klappbrücke: Fahrstrom-Relais auf die Relaiskarte
    "mcp2:B5": "rel1:0",
}
CHANNEL_MAP = {  # id -> (board, channel(s))
    "BU-S": ("pwm1", [8, 9]), "LT1": ("pwm1", [10, 11]), "LT2": ("pwm1", [12, 13]),
    "DK-D": ("pwm1", 14), "DK-W": ("pwm1", 15),
    "KK-M": ("pwm2", 0), "RR-M": ("pwm2", 1), "PDK-D": ("pwm2", 2), "PDK-W": ("pwm2", 3),
    "BK-D": ("pwm2", 4), "BK-W": ("pwm2", 5), "SSB-M": ("pwm2", 6), "SB-M": ("pwm2", 7),
}


def remap(o):
    if isinstance(o, dict):
        return {(PIN_MAP.get(k, k)): remap(v) for k, v in o.items()}
    if isinstance(o, list):
        return [remap(v) for v in o]
    if isinstance(o, str):
        return PIN_MAP.get(o, o)
    return o


# Vorhanden: 2 × 28BYJ-48 + ULN2003 → Drehscheibe D1 (GPIO) und Schiebebühne SBU (mcp2).
# Die übrigen Schrittmotor-Achsen sind vorbereitet; ohne Motor bewegt sich dort einfach nichts.
NOT_FITTED = {"KB", "PDK-F", "BK-F", "BK-K"}

accessories = []
for a in tih0["accessories"]:
    a = remap(copy.deepcopy(a))
    if a["id"] in CHANNEL_MAP:
        board, ch = CHANNEL_MAP[a["id"]]
        a["board"] = board
        if isinstance(ch, list):
            a["channels"] = ch
            a.pop("channel", None)
        else:
            a["channel"] = ch
            a.pop("channels", None)
    if a["id"] in NOT_FITTED:
        a["name"] += " (Motor nachrüsten)"
    accessories.append(a)
tih0_sensors = remap(copy.deepcopy(tih0["sensors"]))

# --- Beleuchtung: LED-Gruppen dimmbar an pwm3 (1000 Hz) über Logic-Level-MOSFETs ---
LIGHT_GROUPS = [  # id, Name, Kanal, Helligkeit am Abend in %
    ("LI1", "Licht Bahnsteige", 2, 80),
    ("LI2", "Licht Straßenlaternen", 3, 70),
    ("LI3", "Licht Häuser Dorf", 4, 60),
    ("LI4", "Licht Bw und Lokschuppen", 5, 75),
    ("LI5", "Licht Industrie", 6, 65),
    ("LI6", "Licht Kirmes", 7, 90),
]
LIGHTS = [
    {"id": lid, "name": name, "group": "Beleuchtung", "type": "motor", "drive": "pwm",
     "output": f"pwm3:{ch}", "light": True, "ramp_s": 4.0, "on_speed": level,
     "controls": "slider"}
    for lid, name, ch, level in LIGHT_GROUPS
]
LIGHTS.append({
    "id": "LI-ABEND", "name": "Beleuchtung Abend", "group": "Beleuchtung", "type": "sequence",
    "loop": False,
    "steps": [{"status": "Dämmerung"}]
             + [step for lid, _n, _c, level in LIGHT_GROUPS
                for step in ({"accessory": lid, "action": "speed", "value": level, "wait": False},
                             {"wait": 3})]
             + [{"status": "Abend"}],
})
LIGHTS.append({
    "id": "LI-MORGEN", "name": "Beleuchtung Morgen", "group": "Beleuchtung", "type": "sequence",
    "loop": False,
    "steps": [{"status": "Morgengrauen"}]
             + [step for lid, _n, _c, _l in reversed(LIGHT_GROUPS)
                for step in ({"accessory": lid, "action": "off", "wait": False}, {"wait": 2})]
             + [{"status": "Tag"}],
})

# --- Anlage ----------------------------------------------------------------
cfg = {
    "data_dir": "/var/lib/tirail",
    "simulate_hardware": False,
    "sensor_poll_ms": 20,
    "can": {"interface": "can0", "uid": "0x54495241", "power_on_start": False},
    "can2lan": {"enabled": True, "udp_listen_port": 15731, "udp_dest_port": 15730,
                "tcp_port": 15731, "broadcast": "255.255.255.255"},
    "web": {"host": "0.0.0.0", "port": 8080},
    # I2C: Pi (3,3 V) → Pegelwandler → I2C-Switch TCA9548A 0x77 (5 V) → Kanal 0: PCA9685,
    # Kanal 1: MCP23017, Kanal 2: PCF8574. Overlay: dtoverlay=i2c-mux,pca9548,addr=0x77
    "boards": {
        "pwm1": {"type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x40", "freq": 50},
        "pwm2": {"type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x41", "freq": 50},
        "pwm3": {"type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x42", "freq": 1000},
        "mcp1": {"type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x20", "invert": False},
        "mcp2": {"type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x21", "invert": False},
        "mcp3": {"type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x22", "invert": False},
        "rel1": {"type": "pcf8574", "bus": 1, "mux_channel": 2, "address": "0x24", "invert": True},
        "rel2": {"type": "pcf8574", "bus": 1, "mux_channel": 2, "address": "0x25", "invert": True},
        "rel3": {"type": "pcf8574", "bus": 1, "mux_channel": 2, "address": "0x26", "invert": True},
        "pi": {"type": "gpio", "invert": False},
    },
    "locos": [
        {"id": "L1", "name": "Delta-Lok 1", "address": 78, "protocol": "mm", "vmax": 1000,
         "functions": [{"fn": 0, "name": "Licht"}]},
        {"id": "L2", "name": "Delta-Lok 2", "address": 72, "protocol": "mm", "vmax": 1000,
         "functions": [{"fn": 0, "name": "Licht"}]},
    ],
    "turnouts": [
        {"id": f"W{i + 1}", "name": f"Weiche {i + 1}", "board": "pwm1", "channel": i,
         "straight_us": 1300, "turn_us": 1700, "move_ms": 800, "detach": True}
        for i in range(8)
    ],
    "signals": [
        {"id": "S1", "name": "Einfahrsignal A", "default": "Hp0",
         "aspects": {"Hp0": {"mcp1:A0": 1, "mcp1:A1": 0, "mcp1:A2": 0},
                     "Hp1": {"mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 0},
                     "Hp2": {"mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 1}}},
        {"id": "S2", "name": "Einfahrsignal B", "default": "Hp0",
         "aspects": {"Hp0": {"mcp1:A3": 1, "mcp1:A4": 0, "mcp1:A5": 0},
                     "Hp1": {"mcp1:A3": 0, "mcp1:A4": 1, "mcp1:A5": 0},
                     "Hp2": {"mcp1:A3": 0, "mcp1:A4": 1, "mcp1:A5": 1}}},
        {"id": "S3", "name": "Ausfahrsignal Gleis 1", "default": "Hp0",
         "aspects": {"Hp0": {"mcp1:A6": 1, "mcp1:A7": 0},
                     "Hp1": {"mcp1:A6": 0, "mcp1:A7": 1}}},
        {"id": "S4", "name": "Ausfahrsignal Gleis 2", "default": "Hp0",
         "aspects": {"Hp0": {"mcp1:B0": 1, "mcp1:B1": 0},
                     "Hp1": {"mcp1:B0": 0, "mcp1:B1": 1}}},
    ],
    "switches": [
        # Fahrstrom: Relais trennt den Mittelleiter eines isolierten Abschnitts (Ruhekontakt NC)
        {"id": "SW1", "name": "Abstellgleis 1 stromlos", "output": "rel1:1"},
        {"id": "SW2", "name": "Abstellgleis 2 stromlos", "output": "rel1:2"},
        {"id": "SW3", "name": "Lokschuppen Gleis 1 stromlos", "output": "rel1:3"},
        {"id": "SW4", "name": "Lokschuppen Gleis 2 stromlos", "output": "rel1:4"},
        # Lichtausgang (gelb/braun) der beiden Märklin-Trafos, potentialfrei über Arbeitskontakt NO
        {"id": "SW5", "name": "Trafo 1 Lichtausgang", "output": "rel2:0"},
        {"id": "SW6", "name": "Trafo 2 Lichtausgang", "output": "rel2:1"},
    ],
    "sensors": [
        {"id": f"B{i + 1}", "name": name, "kind": "occupancy", "input": inp,
         "active_low": True, "on_ms": 0, "off_ms": 600}
        for i, (name, inp) in enumerate([
            ("Bahnhof Gleis 1", "pi:4"), ("Bahnhof Gleis 2", "pi:6"),
            ("Einfahrt A", "pi:16"), ("Einfahrt B", "pi:17"),
            ("Strecke Nord", "pi:22"), ("Strecke Süd", "pi:27"),
            ("Abstellgleis 1", "mcp1:B7"), ("Abstellgleis 2", "mcp3:B7")])
    ] + tih0_sensors,
    "turntables": [
        {"id": "D1", "name": "Drehscheibe Bw", "coils": ["pi:5", "pi:12", "pi:13", "pi:19"],
         "hall": "pi:26", "hall_active_low": True, "motor_halfsteps": 4076, "gear": [12, 40],
         "step_ms": 2.5, "start_ms": 6.0, "ramp_steps": 300, "backlash_deg": 1.5,
         "zero_deg": 0.0, "cable_min_deg": -90.0,
         "tracks": {"1": 90.0, "2": 75.0, "3": 105.0}, "address": 225, "home_on_start": True}
    ],
    "accessories": accessories + LIGHTS,
}
out = ROOT / "examples/anlage/config.json"
out.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("geschrieben:", out)

# ---------------------------------------------------------------------------
# Variante „drei Inseln“: jede Insel = 1 × PCA9685, 1 × MCP23017, 1 × PCF8574
# an einem eigenen Kanal des I2C-Switch. Alle Inseln mit denselben Werksadressen
# 0x40 / 0x20 / 0x27, Belegung der Pins und Kanäle bleibt wie oben.
ISLANDS = {1: 0, 2: 1, 3: 2}          # Insel -> Switch-Kanal
inseln = json.loads(json.dumps(cfg))
for n, ch in ISLANDS.items():
    inseln["boards"][f"pwm{n}"] = {"type": "pca9685", "bus": 1, "mux_channel": ch, "address": "0x40",
                                   "freq": 1000 if n == 3 else 50}
    inseln["boards"][f"mcp{n}"] = {"type": "mcp23017", "bus": 1, "mux_channel": ch, "address": "0x20",
                                   "invert": False}
    inseln["boards"][f"rel{n}"] = {"type": "pcf8574", "bus": 1, "mux_channel": ch, "address": "0x27",
                                   "invert": True}
out2 = ROOT / "examples/anlage-inseln/config.json"
out2.parent.mkdir(parents=True, exist_ok=True)
out2.write_text(json.dumps(inseln, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("geschrieben:", out2)
