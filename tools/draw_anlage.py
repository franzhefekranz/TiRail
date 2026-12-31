#!/usr/bin/env python3
# TiRail – Anschluss- und Schaltpläne der Beispielanlage (examples/anlage/config.json)
# Copyright (c) 2026 Taxis Instruments
"""3 × PCA9685, 3 × MCP23017, 3 × PCF8574-Relaiskarten, Netzteil 5 V/5 A,
Labornetzteil 0–48 V/10 A (auf 16 V eingestellt).  python3 tools/draw_anlage.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from draw_schematics import (ACCENT, BROWN, GREEN, INK, MUTED, ORANGE, RED, YELLOW,  # noqa: E402
                             Sheet)

V5 = RED
V16 = ORANGE
V6 = "#8250df"
V33 = "#1a7f37"
GND_C = INK


def device(s: Sheet, x, y, w, title, sub="", h=34, fill="#fff", stroke=INK):
    s.rect(x, y, w, h, fill=fill, stroke=stroke)
    s.text(x + 8, y + 14, title, size=11, weight="600")
    if sub:
        s.text(x + 8, y + 27, sub, size=9.5, color=MUTED)


def fanout(s: Sheet, pins: dict, rows: list, x_dev: int, w_dev: int = 250, color=INK, h=26, gap=4):
    """rows: (pin-name, Titel, Untertitel). Zeichnet je Pin eine Leitung zu einem Geräte-Kästchen."""
    for name, title, sub in rows:
        if not name or name not in pins:
            continue
        px, py = pins[name]
        s.wire((px, py), (x_dev, py), color=color)
        s.rect(x_dev, py - h / 2, w_dev, h, fill="#fff", stroke=INK, rx=4)
        s.text(x_dev + 8, py + 4, title, size=10.5, weight="600")
        if sub:
            s.text(x_dev + w_dev - 6, py + 4, sub, size=9.5, color=MUTED, anchor="end")


def fuse(s: Sheet, x, y, label):
    s.add(f'<rect x="{x}" y="{y-5}" width="22" height="10" rx="2" fill="#fff" stroke="{INK}" stroke-width="1.3"/>')
    s.wire((x + 4, y), (x + 18, y), width=1)
    s.text(x + 11, y - 9, label, size=9.5, anchor="middle")


# ======================================================================= Versorgung
def versorgung():
    s = Sheet(760, 620, "Spannungsversorgung der Beispielanlage",
              "Vier getrennte Netzteile, alle Minus-Leitungen an einem Sternpunkt. Die Gleisspannung bleibt getrennt.")
    device(s, 30, 80, 196, "Netzteil 5 V / 5 A", "kleine Servos, Schrittmotoren, Relais", 40)
    device(s, 30, 150, 196, "Labornetzteil 0–48 V / 10 A", "fest 16,0 V, Strombegrenzung 3 A", 40,
           fill="#fff8f0", stroke=V16)
    device(s, 30, 420, 196, "USB-C-Netzteil 5 V / 3 A", "nur Raspberry Pi 4", 40)
    device(s, 30, 490, 196, "Märklin-Schaltnetzteil", "nur Gleisbox 60116 (Gleis)", 40)
    # 5-V-Schiene
    y5 = 100
    s.wire((226, y5), (740, y5), color=V5, width=2.4)
    s.text(736, y5 - 6, "+5 V", size=11, color=V5, anchor="end", weight="600")
    drops5 = [(312, "F1 3 A", "pwm1 V+", "Weichen, Schranken,", "Tore, Drehkran"),
              (434, "F2 2 A", "ULN2003", "2 vorhanden (D1, SBU)", "ausbaubar auf 6"),
              (556, "F3 2 A", "Relaiskarten", "JD-VCC, 3 × 8", "je ca. 70 mA"),
              (678, "F4 1 A", "WS2812-Ring", "Leuchtturm", "8 LEDs")]
    for x, f, t, a, b in drops5:
        s.dot(x, y5, color=V5)
        s.wire((x, y5), (x, 116), color=V5)
        fuse(s, x - 11, 126, f)
        s.wire((x, 131), (x, 150), color=V5)
        s.rect(x - 56, 150, 112, 54, fill="#fff", rx=4)
        s.text(x, 166, t, size=10.5, weight="600", anchor="middle")
        s.text(x, 180, a, size=9.5, color=MUTED, anchor="middle")
        s.text(x, 194, b, size=9.5, color=MUTED, anchor="middle")
    # 16-V-Schiene
    y16 = 250
    s.wire((226, 170), (240, 170), (240, y16), (740, y16), color=V16, width=2.4)
    s.text(736, y16 - 6, "+16 V", size=11, color=V16, anchor="end", weight="600")
    drops16 = [(320, "F5 2 A", "Relaiskontakte", "Glühlampen, Entkuppler,", "Formsignal-Spulen"),
               (470, "F6 3 A", "LED-Gruppen", "MOSFETs an pwm3", "Kanal 2–7, dimmbar"),
               (620, "F7 3 A", "Step-down 16 → 6 V", "einstellbar, ≥ 5 A", "z. B. XL4016")]
    for x, f, t, a, b in drops16:
        s.dot(x, y16, color=V16)
        s.wire((x, y16), (x, 266), color=V16)
        fuse(s, x - 11, 276, f)
        s.wire((x, 281), (x, 300), color=V16)
        s.rect(x - 66, 300, 132, 54, fill="#fff", rx=4)
        s.text(x, 316, t, size=10.5, weight="600", anchor="middle")
        s.text(x, 330, a, size=9.5, color=MUTED, anchor="middle")
        s.text(x, 344, b, size=9.5, color=MUTED, anchor="middle")
    # 6-V-Schiene
    s.wire((620, 354), (620, 378), color=V6, width=2.4)
    s.wire((540, 378), (740, 378), color=V6, width=2.4)
    s.text(736, 372, "+6 V", size=11, color=V6, anchor="end", weight="600")
    for x, t, a in ((560, "pwm2 V+", "MG996R, FS90R, SG90"), (690, "DRV8833 VM", "Förderband N20")):
        s.dot(x, 378, color=V6)
        s.wire((x, 378), (x, 402), color=V6)
        s.rect(x - 58, 402, 116, 40, fill="#fff", rx=4)
        s.text(x, 418, t, size=10.5, weight="600", anchor="middle")
        s.text(x, 432, a, size=9, color=MUTED, anchor="middle")
    # Pi
    s.wire((226, 440), (260, 440))
    s.rect(260, 418, 180, 64, fill="#eef6ff", stroke=ACCENT)
    s.text(350, 436, "Raspberry Pi 4", size=11, weight="600", anchor="middle")
    s.text(350, 451, "3,3 V (Pin 1/17) → Logik", size=9.5, color=V33, anchor="middle")
    s.text(350, 465, "aller I2C-Platinen (VCC)", size=9.5, color=V33, anchor="middle")
    # Gleisbox
    s.wire((226, 510), (260, 510))
    s.rect(260, 496, 180, 30, fill="#fff", rx=4)
    s.text(350, 515, "Gleisbox → Gleis", size=10.5, weight="600", anchor="middle")
    # Masse
    sx, sy = 520, 570
    s.add(f'<circle cx="{sx}" cy="{sy}" r="7" fill="{INK}"/>')
    s.text(sx + 14, sy + 4, "Sternpunkt GND", size=11, weight="600")
    for yy in (110, 180, 450):
        s.wire((30, yy), (16, yy), (16, sy), color=GND_C, dash="5 3")
    s.wire((16, sy), (sx - 7, sy), color=GND_C, dash="5 3")
    s.wire((350, 482), (350, sy), color=GND_C, dash="5 3")
    s.text(24, 600, "Gestrichelt: Minus/GND, auch vom Step-down und den Platinen. "
                    "Die Gleisbox hängt nur über die CAN-Masse daran.", size=10, color=MUTED)
    s.save("sch_anlage_versorgung.svg")


# ======================================================================= I2C
def i2c_bus():
    s = Sheet(760, 470, "I2C-Bus: neun Platinen an einem Bus",
              "3,3 V, SDA, SCL und GND laufen als Kette von Platine zu Platine. Adressen mit den Lötbrücken A0–A2.")
    pi = s.ic(24, 80, 150, "Raspberry Pi 4", sub="Stiftleiste",
              right=["3,3 V (1)", "SDA (3)", "SCL (5)", "GND (9)"])
    bx = 200
    for name, (px, py) in pi.items():
        s.wire((px, py), (bx, py), width=1.4)
    s.add(f'<rect x="{bx}" y="{pi["3,3 V (1)"][1] - 6}" width="12" height="{410 - pi["3,3 V (1)"][1]}" '
          f'rx="3" fill="{ACCENT}" fill-opacity="0.25" stroke="{ACCENT}"/>')
    s.text(bx + 6, 432, "I2C-Bus (4 Adern)", size=10, color=ACCENT, anchor="middle")
    xs = [250, 430, 610]
    rows = [("PCA9685", ["pwm1 · 0x40", "pwm2 · 0x41", "pwm3 · 0x42"],
             ["A0–A5 offen", "A0 gebrückt", "A1 gebrückt"], 200),
            ("MCP23017", ["mcp1 · 0x20", "mcp2 · 0x21", "mcp3 · 0x22"],
             ["A2 A1 A0 = 0 0 0", "0 0 1", "0 1 0"], 290),
            ("PCF8574 Relaiskarte", ["rel1 · 0x24", "rel2 · 0x25", "rel3 · 0x26"],
             ["A2 A1 A0 = 1 0 0", "1 0 1", "1 1 0"], 380)]
    for title, labels, jumpers, y in rows:
        s.text(xs[0], y - 8, title, size=10.5, weight="600", color=MUTED)
        s.wire((bx + 12, y + 25), (xs[0], y + 25), color=ACCENT, width=2)
        for i, (x, lab, jmp) in enumerate(zip(xs, labels, jumpers)):
            s.rect(x, y, 140, 50, fill="#fff")
            s.text(x + 70, y + 20, lab, size=11.5, weight="600", anchor="middle")
            s.text(x + 70, y + 38, jmp, size=9.5, color=MUTED, anchor="middle")
            if i < 2:
                s.wire((x + 140, y + 25), (xs[i + 1], y + 25), color=ACCENT, width=2)
    s.note(250, 446, ["Leitungslänge gesamt möglichst unter 2 m; SDA und SCL nicht neben Gleis- oder 16-V-Leitungen."],
           size=10)
    s.note(24, 220, ["Pull-ups:", "Fast jede Platine hat", "10 kΩ an SDA/SCL.", "9 × 10 kΩ ≈ 1,1 kΩ",
                     "ist zu stark: nur an", "3 Platinen lassen", "(pwm1, mcp1, rel1),", "bei den anderen", "ablöten."],
           size=10)
    s.note(610, 80, ["Adressen:", "0x20–0x22 MCP23017", "0x24–0x26 PCF8574", "0x40–0x42 PCA9685",
                     "PCF8574A statt", "PCF8574: 0x3C–0x3E"], size=10)
    s.save("sch_anlage_i2c.svg")


# ======================================================================= Weichen + Servos
def weichen():
    s = Sheet(760, 470, "pwm1 (PCA9685, 0x40): Weichen und Servos der TiH0-Modelle",
              "V+ vom 5-V-Netzteil (F1). Jeder Kanal: Signal orange, +5 V rot, GND braun.")
    names = [f"Kanal {i}" for i in range(16)]
    pca = s.ic(30, 80, 150, "PCA9685 pwm1", sub="0x40, 50 Hz", right=names, pitch=22)
    rows = [(f"Kanal {i}", f"Weiche W{i + 1}", "Servo SG90, Stelldraht") for i in range(8)] + [
        ("Kanal 8", "Schranke links (BU-S)", "SG90"), ("Kanal 9", "Schranke rechts (BU-S)", "SG90"),
        ("Kanal 10", "Lokschuppentor 1 links (LT1)", "SG90"), ("Kanal 11", "Lokschuppentor 1 rechts", "SG90"),
        ("Kanal 12", "Lokschuppentor 2 links (LT2)", "SG90"), ("Kanal 13", "Lokschuppentor 2 rechts", "SG90"),
        ("Kanal 14", "Drehkran schwenken (DK-D)", "SG90"), ("Kanal 15", "Drehkran Winde (DK-W)", "FS90R 360°")]
    fanout(s, pca, rows, 250, 330, color=ORANGE, h=18)
    s.note(600, 90, ["Konfiguration:", "turnouts W1–W8", "\"board\": \"pwm1\",", "\"channel\": 0 … 7",
                     "", "TiH0: BU-S, LT1, LT2,", "DK-D, DK-W"], size=10)
    s.note(600, 250, ["Einzel-Schaltplan:", "sch_servo_pca9685"], size=10)
    s.save("sch_anlage_weichen.svg")


# ======================================================================= Signale
def signale():
    s = Sheet(760, 470, "mcp1 (MCP23017, 0x20): Lichtsignale, Bahnübergang, Melder",
              "LEDs mit gemeinsamer Kathode, je ein Vorwiderstand. Eingänge mit internem Pull-up.")
    pins = ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "B0", "B1", "B2", "B3", "B4", "B5", "B6", "B7"]
    mcp = s.ic(30, 80, 150, "MCP23017 mcp1", sub="0x20, VDD 3,3 V", right=[f"GP{p}" for p in pins], pitch=22)
    rows = [("GPA0", "S1 Einfahrsignal A rot", "270 Ω"), ("GPA1", "S1 grün", "100 Ω"), ("GPA2", "S1 gelb", "270 Ω"),
            ("GPA3", "S2 Einfahrsignal B rot", "270 Ω"), ("GPA4", "S2 grün", "100 Ω"), ("GPA5", "S2 gelb", "270 Ω"),
            ("GPA6", "S3 Ausfahrsignal Gl. 1 rot", "270 Ω"), ("GPA7", "S3 grün", "100 Ω"),
            ("GPB0", "S4 Ausfahrsignal Gl. 2 rot", "270 Ω"), ("GPB1", "S4 grün", "100 Ω"),
            ("GPB2", "BU Blinklicht gelb (beide Seiten)", "2 LEDs parallel, je 270 Ω"),
            ("GPB3", "BU Blinklicht rot (beide Seiten)", "2 LEDs parallel, je 270 Ω"),
            ("GPB4", "Eingang: Reed BU Einschalt A", "gegen GND"),
            ("GPB5", "Eingang: Reed BU Einschalt B", "gegen GND"),
            ("GPB6", "Eingang: Reed BU Ausschalt", "gegen GND"),
            ("GPB7", "Eingang: Melder B7 Abstellgl. 1", "Optokoppler")]
    fanout(s, mcp, rows, 250, 330, color=INK, h=18)
    s.note(600, 90, ["Konfiguration:", "signals S1–S4", "BU (level_crossing)", "sensors BU-E1, BU-E2,",
                     "BU-A, B7", "", "Strom: ≤ 25 mA je Pin,", "125 mA je Baustein", "(hier ca. 50 mA)"], size=10)
    s.note(600, 300, ["Einzel-Schaltpläne:", "sch_signal_mcp23017", "sch_reed", "sch_opto_melder"], size=10)
    s.save("sch_anlage_signale.svg")


# ======================================================================= Melder
def melder():
    s = Sheet(760, 470, "Gleisbesetztmelder und Endschalter",
              "Optokoppler-Melder (PC817) an GPIO des Pi und am MCP23017; Endschalter der Seilbahnen an GPIO.")
    pi = s.ic(30, 80, 170, "Raspberry Pi 4", sub="GPIO (BCM), Pull-up intern",
              right=["GPIO 4 (7)", "GPIO 6 (31)", "GPIO 16 (36)", "GPIO 17 (11)", "GPIO 22 (15)",
                     "GPIO 27 (13)", "GPIO 20 (38)", "GPIO 21 (40)", "GPIO 23 (16)", "GPIO 24 (18)"], pitch=24)
    rows = [("GPIO 4 (7)", "B1 Bahnhof Gleis 1", "PC817"), ("GPIO 6 (31)", "B2 Bahnhof Gleis 2", "PC817"),
            ("GPIO 16 (36)", "B3 Einfahrt A", "PC817"), ("GPIO 17 (11)", "B4 Einfahrt B", "PC817"),
            ("GPIO 22 (15)", "B5 Strecke Nord", "PC817"), ("GPIO 27 (13)", "B6 Strecke Süd", "PC817"),
            ("GPIO 20 (38)", "SSB-BERG Standseilbahn oben", "Endschalter"),
            ("GPIO 21 (40)", "SSB-TAL Standseilbahn unten", "Endschalter"),
            ("GPIO 23 (16)", "SB-TAL1 Seilbahn Kabine 1", "Endschalter"),
            ("GPIO 24 (18)", "SB-TAL2 Seilbahn Kabine 2", "Endschalter")]
    fanout(s, pi, rows, 270, 300, h=20)
    s.note(30, 395, ["Am MCP23017: B7 = mcp1:B7, B8 = mcp3:B7. Bahnübergang-Reeds: mcp1:B4–B6.",
                     "Jeder Optokoppler-Melder wie im Einzelplan sch_opto_melder: 2,2 kΩ + 1N4148 auf der Gleisseite,",
                     "Kollektor an den Eingang, Emitter an GND. Endschalter direkt zwischen Eingang und GND."], size=10)
    s.save("sch_anlage_melder.svg")


# ======================================================================= Relais
def relais():
    s = Sheet(760, 520, "Relaiskarten rel1–rel3 (PCF8574): Glühlampen, Entkuppler, Formsignal, Fahrstrom",
              "Lastseite aus der 16-V-Schiene (F5). Ausnahme rel1 P0, P6, P7: sie schalten den Mittelleiter (Gleisstrom).")
    def board(x, y, title, rows):
        pins = s.ic(x, y, 100, title, sub="", right=[f"P{i}" for i in range(8)], pitch=20)
        fanout(s, pins, rows, x + 126, 260, h=16)
    board(30, 80, "rel1 · 0x24", [
        ("P0", "Klappbrücke Fahrstrom", "KB"), ("P1", "Glühlampen Bahnhof", "SW1"),
        ("P2", "Glühlampen Laternen", "SW2"), ("P3", "Märklin-Beleuchtung", "SW3"),
        ("P4", "Entkuppler Gleis 1", "Impuls 0,8 s"), ("P5", "Entkuppler Gleis 2", "Impuls 0,8 s"),
        ("P6", "Abstellgleis 1 stromlos", "SW6"), ("P7", "Abstellgleis 2 stromlos", "SW7")])
    board(30, 300, "rel2 · 0x25", [
        ("P0", "Formsignal S5 Spule Hp0", "Impuls 0,4 s"), ("P1", "Formsignal S5 Spule Hp1", "Impuls 0,4 s"),
        ("P2", "Rauchgenerator", "max. 120 s"), ("P3", "Lichterketten Kirmes", "SW9"),
        ("P4", "Glühlampen Lokschuppen", "SW10"), ("P5", "Glühlampen Bw", "SW11"),
        ("P6", "frei", ""), ("P7", "frei", "")])
    s.rect(440, 80, 300, 180, fill="#fff8f0", stroke=V16)
    s.text(450, 100, "Lastkreis je Relais", size=11.5, weight="600")
    s.term(470, 124)
    s.text(482, 128, "+16 V (F5)", size=10.5, color=V16)
    s.wire((470, 128), (470, 170))
    s.switch_no(470, 170, "")
    s.text(490, 192, "COM → NO", size=10, color=MUTED, anchor="middle")
    s.wire((510, 170), (580, 170))
    s.lamp(580, 170, "Verbraucher")
    s.wire((580, 210), (580, 226))
    s.gnd(580, 226, "GND (Sternpunkt)")
    s.note(450, 290, ["rel3 · 0x26: alle 8 Relais frei (Reserve)", "",
                      "Klappbrücke: Relais schaltet den Mittelleiter",
                      "der Gleise vor der Brücke (nur Fahrstrom,",
                      "wenn die Brücke unten ist).",
                      "",
                      "Abstellgleis stromlos: Mittelleiter des",
                      "Abschnitts isolieren, rote Zuleitung über",
                      "COM/NO. Gleisstrom nie mit 16 V verbinden!"], size=10)
    s.save("sch_anlage_relais.svg")


# ======================================================================= TiH0 Schrittmotoren
def tih0_schritt():
    s = Sheet(760, 830, "mcp2 und mcp3 (MCP23017): Schrittmotoren der TiH0-Modelle und Ampel",
              "Je Achse eine ULN2003-Platine (IN1–IN4) mit 28BYJ-48 und ein Hall-Sensor A3144 als Nullpunkt.")
    pins = ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "B0", "B1", "B2", "B3", "B4", "B5", "B6", "B7"]
    m2 = s.ic(30, 80, 120, "mcp2 · 0x21", right=[f"GP{p}" for p in pins], pitch=20)
    m3 = s.ic(30, 460, 120, "mcp3 · 0x22", right=[f"GP{p}" for p in pins], pitch=20)

    def group(m, a, b, y_mid, title, sub, color=INK, fill="#fff"):
        y1, y2 = m[a][1], m[b][1]
        for p in [k for k in m if y1 <= m[k][1] <= y2]:
            s.wire(m[p], (200, m[p][1]), color=color, width=1.2)
        s.wire((200, y1), (200, y2), color=color, width=1.2)
        ym = (y1 + y2) / 2
        s.wire((200, ym), (230, ym), color=color, width=1.2)
        if sub:
            s.rect(230, ym - 15, 300, 30, fill=fill, rx=4)
            s.text(238, ym - 1, title, size=10.5, weight="600")
            s.text(238, ym + 11, sub, size=9.5, color=MUTED)
        else:
            s.rect(230, ym - 9, 300, 18, fill="#fff", rx=4)
            s.text(238, ym + 4, title, size=10.5, weight="600")

    OK = "#eaf7ee"
    group(m2, "GPA0", "GPA3", 0, "Schiebebühne SBU: ULN2003 IN1–IN4", "bestückt (Motor 2 von 2), Hall an GPA4", fill=OK)
    group(m2, "GPA4", "GPA4", 0, "Hall SBU (A3144, Pull-up intern)", "")
    group(m2, "GPA5", "GPA7", 0, "Ampel: A rot/gelb/grün (2 LEDs je Ausgang)", "je LED 270 Ω (grün 100 Ω)", RED)
    group(m2, "GPB0", "GPB3", 0, "Klappbrücke KB: ULN2003 IN1–IN4", "nachrüsten · Fahrstrom-Relais rel1:P0")
    group(m2, "GPB4", "GPB4", 0, "Hall KB", "")
    group(m2, "GPB5", "GPB7", 0, "Ampel: B rot/gelb/grün", "je LED 270 Ω (grün 100 Ω)", RED)
    group(m3, "GPA0", "GPA3", 0, "Portalkran fahren PDK-F: ULN2003", "nachrüsten · Hall an GPA4")
    group(m3, "GPA4", "GPA4", 0, "Hall PDK-F", "")
    group(m3, "GPA5", "GPA7", 0, "Brückenkran Katze BK-K: IN1–IN3", "nachrüsten · IN4 an GPB5")
    group(m3, "GPB0", "GPB3", 0, "Brückenkran fahren BK-F: ULN2003", "nachrüsten · Hall an GPB4")
    group(m3, "GPB4", "GPB4", 0, "Hall BK-F", "")
    group(m3, "GPB5", "GPB6", 0, "BK-K IN4 (GPB5), Hall BK-K (GPB6)", "")
    group(m3, "GPB7", "GPB7", 0, "Eingang: Melder B8 Abstellgleis 2", "Optokoppler")
    s.rect(560, 90, 180, 140, fill="#fff")
    s.text(570, 108, "ULN2003-Platine", size=11, weight="600")
    s.note(570, 126, ["IN1–IN4 ← MCP-Pins", "+ ← 5 V (F2)", "− ← GND (Sternpunkt)",
                      "Motorstecker 28BYJ-48", "(5-V-Version)", "Motor 1 von 2: Drehscheibe D1", "an GPIO 5/12/13/19"], size=9.5)
    s.rect(560, 240, 180, 124, fill="#fff")
    s.text(570, 258, "Hall-Sensor A3144", size=11, weight="600")
    s.note(570, 276, ["VCC ← 3,3 V", "GND ← GND", "OUT → MCP-Pin", "(aktiv LOW, Pull-up", "intern), Magnet am", "Schlitten/Segment"], size=9.5)
    s.rect(560, 384, 180, 64, fill=OK, rx=4)
    s.note(570, 402, ["Grün: mit den 2 vorhandenen", "Motoren bestückt. Übrige", "Achsen: je 1 Satz nachrüsten."], size=9.5)
    s.note(560, 480, ["Einzel-Schaltplan:", "sch_drehscheibe", "(gleiche Schaltung", "mit GPIO)"], size=10)
    s.save("sch_anlage_tih0_schrittmotoren.svg")


# ======================================================================= TiH0 Antriebe
def tih0_antriebe():
    s = Sheet(760, 520, "pwm2, pwm3 und GPIO: Antriebe der TiH0-Modelle",
              "pwm2 und der Motortreiber an der 6-V-Schiene (Step-down). Leuchtturm an GPIO 18.")
    p2 = s.ic(30, 80, 130, "pwm2 · 0x41", sub="50 Hz, V+ = 6 V",
              right=[f"Kanal {i}" for i in range(8)], pitch=22)
    fanout(s, p2, [("Kanal 0", "Kettenkarussell KK-M", "MG996R 360°"),
                   ("Kanal 1", "Riesenrad RR-M", "MG996R 360°"),
                   ("Kanal 2", "Portalkran schwenken PDK-D", "SG90"),
                   ("Kanal 3", "Portalkran Winde PDK-W", "FS90R 360°"),
                   ("Kanal 4", "Brückenkran Drehkatze BK-D", "SG90"),
                   ("Kanal 5", "Brückenkran Winde BK-W", "FS90R 360°"),
                   ("Kanal 6", "Standseilbahn SSB-M", "MG996R 360°"),
                   ("Kanal 7", "Seilbahn SB-M", "MG996R 360°")], 230, 300, color=ORANGE, h=18)
    s.text(230, 296, "pwm2 Kanal 8–15: frei", size=10, color=MUTED)
    p3 = s.ic(30, 320, 130, "pwm3 · 0x42", sub="1000 Hz", right=["Kanal 0", "Kanal 1", "Kanal 2–7"], pitch=26)
    s.wire(p3["Kanal 0"], (230, p3["Kanal 0"][1]))
    s.wire(p3["Kanal 1"], (230, p3["Kanal 1"][1]))
    s.rect(230, p3["Kanal 0"][1] - 14, 160, 54, fill="#fff", rx=4)
    s.text(238, p3["Kanal 0"][1] + 2, "DRV8833 AIN1 / AIN2", size=10.5, weight="600")
    s.text(238, p3["Kanal 0"][1] + 16, "VM = 6 V, AOUT → N20", size=9.5, color=MUTED)
    s.text(238, p3["Kanal 0"][1] + 30, "Förderband STB-B", size=9.5, color=MUTED)
    s.wire(p3["Kanal 2–7"], (230, p3["Kanal 2–7"][1]), color=V16)
    s.rect(230, p3["Kanal 2–7"][1] - 12, 180, 24, fill="#fff8f0", stroke=V16, rx=4)
    s.text(238, p3["Kanal 2–7"][1] + 4, "LED-Gruppen (Beleuchtung)", size=10.5, weight="600")
    # GPIO 18
    s.rect(430, 320, 300, 120, fill="#fff")
    s.text(440, 340, "Leuchtturm LH: WS2812-Ring (8 LEDs)", size=11, weight="600")
    s.note(440, 358, ["DIN ← GPIO 18 (Pin 12) über 330 Ω", "5 V ← Netzteil 5 V (F4), GND ← Sternpunkt",
                      "1000 µF an 5 V/GND am Ring", "Bibliothek rpi_ws281x (siehe Zubehör)"], size=9.5)
    s.rect(560, 90, 180, 140, fill="#fff")
    s.text(570, 108, "Servos an pwm2", size=11, weight="600")
    s.note(570, 126, ["Stecker: orange = Signal,", "rot = V+ (6 V),", "braun = GND", "MG996R: bis 2,5 A",
                      "Spitzenstrom, darum", "eigene 6-V-Schiene"], size=9.5)
    s.note(30, 470, ["Geräte im WLAN (Containerbrücke, Car-System, Schaufelradbagger) brauchen keine Verdrahtung,",
                     "nur dasselbe WLAN wie der Pi."], size=10)
    s.save("sch_anlage_tih0_antriebe.svg")


# ======================================================================= Beleuchtung
def beleuchtung():
    s = Sheet(760, 520, "Beleuchtung: LED-Gruppen dimmbar (pwm3) und Glühlampen über Relais",
              "LEDs mit eigenen Vorwiderständen für 16 V. Glühlampen und Märklin-Beleuchtung über die Relaiskarten.")
    p3 = s.ic(30, 80, 130, "pwm3 · 0x42", sub="1000 Hz",
              right=[f"Kanal {i}" for i in range(2, 8)], pitch=40)
    names = ["LI1 Bahnsteige", "LI2 Straßenlaternen", "LI3 Häuser Dorf", "LI4 Bw / Lokschuppen",
             "LI5 Industrie", "LI6 Kirmes"]
    for (k, (px, py)), name in zip(p3.items(), names):
        s.wire((px, py), (210, py))
        s.resistor(210, py, label="100 Ω")
        # MOSFET-Symbol vereinfacht
        x = 270
        s.wire((250, py), (x, py))
        s.wire((x, py - 10), (x, py + 10), width=2.2)
        s.wire((x + 6, py - 12), (x + 6, py + 12), width=2.2)
        s.wire((x + 6, py - 8), (x + 22, py - 8), (x + 22, py - 16))
        s.wire((x + 6, py + 8), (x + 22, py + 8), (x + 22, py + 16))
        s.text(x + 28, py + 20, "GND", size=9, color=MUTED)
        s.wire((x + 22, py - 16), (360, py - 16))
        s.rect(360, py - 26, 200, 20, fill="#fff8f0", stroke=V16, rx=4)
        s.text(368, py - 12, name, size=10, weight="600")
        s.text(556, py - 12, "+16 V", size=9.5, color=V16, anchor="end")
    s.note(30, 392, ["MOSFET: Logic-Level-N-MOSFET, der bei 2,5 V Gate-Spannung voll durchschaltet",
                     "(z. B. IRLML6344, AO3400 oder fertiges MOSFET-Modul). Gate über 100 Ω, 10 kΩ nach GND.",
                     "LED-Gruppe zwischen +16 V und Drain; jede LED mit eigenem Vorwiderstand",
                     "(16 V, 5 mA, weiße LED: ca. 2,7 kΩ; 3 LEDs in Reihe: ca. 1 kΩ)."], size=10)
    s.rect(590, 80, 150, 210, fill="#fff")
    s.text(600, 98, "Glühlampen 16 V", size=11, weight="600")
    s.note(600, 116, ["über Relais rel1/rel2:", "SW1 Bahnhof", "SW2 Laternen", "SW3 Märklin-Häuser",
                      "SW9 Lichterketten", "SW10 Lokschuppen", "SW11 Bw", "", "Schaltplan:", "sch_anlage_relais"],
           size=9.5)
    s.note(30, 470, ["Abläufe: LI-ABEND dimmt LI1–LI6 nacheinander auf und schaltet die Kirmes-Lichterketten ein,",
                     "LI-MORGEN dimmt in umgekehrter Reihenfolge ab."], size=10)
    s.save("sch_anlage_beleuchtung.svg")


if __name__ == "__main__":
    versorgung()
    i2c_bus()
    weichen()
    signale()
    melder()
    relais()
    tih0_schritt()
    tih0_antriebe()
    beleuchtung()
