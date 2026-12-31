#!/usr/bin/env python3
# TiRail – Anschluss- und Schaltpläne der Beispielanlage (examples/anlage/config.json)
# Copyright (c) 2026 Taxis Instruments
"""3 × PCA9685, 3 × MCP23017, 3 × PCF8574-Relaiskarten, Netzteil 5 V/5 A,
Labornetzteil 0–48 V/10 A fest auf 5 V (Servos), 2 Märklin-Trafos über Relais.  python3 tools/draw_anlage.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from draw_schematics import (ACCENT, BROWN, GREEN, INK, MUTED, ORANGE, RED, YELLOW,  # noqa: E402
                             Sheet)

V5 = RED
V5S = ORANGE          # 5-V-Servoschiene (Labornetzteil)
VAC = BROWN           # Lichtausgang Märklin-Trafo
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
    s = Sheet(760, 660, "Spannungsversorgung der Beispielanlage: alles mit 5 V",
              "Zwei 5-V-Schienen, Minus an einem Sternpunkt. Gleis und Trafo-Wechselspannung bleiben davon getrennt.")
    device(s, 30, 80, 196, "Netzteil 5 V / 5 A", "Schrittmotoren, Relais, Licht", 40)
    device(s, 30, 230, 196, "Labornetzteil 0–48 V / 10 A", "fest 5,0 V, Strombegrenzung 6 A", 40,
           fill="#fff8f0", stroke=V5S)
    device(s, 30, 410, 196, "2 × Märklin-Trafo", "nur Lichtausgang, ca. 16 V~", 40,
           fill="#fbf3ec", stroke=VAC)
    device(s, 30, 500, 196, "USB-C-Netzteil 5 V / 3 A", "nur Raspberry Pi 4", 40)
    device(s, 30, 560, 196, "Märklin-Schaltnetzteil", "nur Gleisbox 60116 (Gleis)", 40)
    # Schiene A
    y5 = 100
    s.wire((226, y5), (740, y5), color=V5, width=2.4)
    s.text(736, y5 - 6, "+5 V Logik", size=11, color=V5, anchor="end", weight="600")
    for x, f, t, a, b in [(284, "F1 2 A", "ULN2003 × 2", "Drehscheibe D1,", "Schiebebühne"),
                          (390, "F2 2 A", "Relaiskarten", "VCC + JD-VCC", "3 × 8 Relais"),
                          (496, "F3 1 A", "WS2812-Ring", "Leuchtturm", "8 LEDs"),
                          (602, "F4 2 A", "LED-Gruppen", "MOSFETs an", "pwm3 Kanal 2–7"),
                          (708, "F8 0,5 A", "I2C-Logik 5 V", "Pegelwandler HV,", "Switch, VCC")]:
        s.dot(x, y5, color=V5)
        s.wire((x, y5), (x, 116), color=V5)
        fuse(s, x - 11, 126, f)
        s.wire((x, 131), (x, 150), color=V5)
        s.rect(x - 50, 150, 100, 54, fill="#fff", rx=4)
        s.text(x, 166, t, size=10.5, weight="600", anchor="middle")
        s.text(x, 180, a, size=9.5, color=MUTED, anchor="middle")
        s.text(x, 194, b, size=9.5, color=MUTED, anchor="middle")
    # Schiene B (Servos) mit Hauptsicherung und Suppressordiode
    yb = 250
    s.wire((226, yb), (250, yb), color=V5S, width=2.4)
    fuse(s, 250, yb, "F0 5 A träge")
    s.wire((272, yb), (740, yb), color=V5S, width=2.4)
    s.text(736, yb - 6, "+5 V Servos", size=11, color=V5S, anchor="end", weight="600")
    s.dot(310, yb, color=V5S)
    s.diode_v(310, yb, color=V5S, up=True)
    s.gnd(310, yb + 40)
    s.text(326, yb + 22, "D1 1.5KE6.8A", size=9.5, weight="600")
    s.text(326, yb + 34, "Überspannungsschutz", size=9, color=MUTED)
    for x, f, t, a, b in [(440, "F5 4 A", "pwm1 V+", "Weichen-Servos SG90,", "Schranken, Tore"),
                          (570, "F6 5 A", "pwm2 V+", "MG996R, FS90R, SG90", "der TiH0-Modelle"),
                          (690, "F7 1 A", "DRV8833 VM", "Förderband", "N20-Motor")]:
        s.dot(x, yb, color=V5S)
        s.wire((x, yb), (x, 266), color=V5S)
        fuse(s, x - 11, 276, f)
        s.wire((x, 281), (x, 300), color=V5S)
        s.rect(x - 58, 300, 116, 54, fill="#fff", rx=4)
        s.text(x, 316, t, size=10.5, weight="600", anchor="middle")
        s.text(x, 330, a, size=9.5, color=MUTED, anchor="middle")
        s.text(x, 344, b, size=9.5, color=MUTED, anchor="middle")
    # Trafos über Relais
    s.wire((226, 430), (300, 430), color=VAC, width=2)
    s.rect(300, 404, 150, 52, fill="#fff", rx=4)
    s.text(375, 422, "rel2 P0 / P1 (NO)", size=10.5, weight="600", anchor="middle")
    s.text(375, 436, "SW5 Trafo 1, SW6 Trafo 2", size=9.5, color=MUTED, anchor="middle")
    s.wire((450, 430), (500, 430), color=VAC, width=2)
    s.rect(500, 404, 240, 52, fill="#fbf3ec", stroke=VAC, rx=4)
    s.text(510, 422, "Verbraucher für 16 V~ (bei Bedarf)", size=10.5, weight="600")
    s.text(510, 436, "eigener Kreis: nicht an GND, nicht ans Gleis", size=9.5, color=MUTED)
    # Pi und Gleisbox
    s.wire((226, 520), (260, 520))
    s.rect(260, 498, 200, 44, fill="#eef6ff", stroke=ACCENT)
    s.text(360, 516, "Raspberry Pi 4", size=11, weight="600", anchor="middle")
    s.text(360, 531, "3,3 V → Pegelwandler (LV)", size=9.5, color=V33, anchor="middle")
    s.wire((226, 580), (260, 580))
    s.rect(260, 566, 200, 30, fill="#fff", rx=4)
    s.text(360, 585, "Gleisbox → Gleis", size=10.5, weight="600", anchor="middle")
    # Masse
    sx, sy = 540, 620
    s.add(f'<circle cx="{sx}" cy="{sy}" r="7" fill="{INK}"/>')
    s.text(sx + 14, sy + 4, "Sternpunkt GND", size=11, weight="600")
    for yy in (110, 260, 530):
        s.wire((30, yy), (16, yy), (16, sy), color=GND_C, dash="5 3")
    s.wire((16, sy), (sx - 7, sy), color=GND_C, dash="5 3")
    s.wire((360, 542), (360, 566), color=GND_C, dash="5 3")
    s.note(500, 490, ["Gleisbox nur über CAN-Masse verbunden.", "","Labornetzteil: erst ohne Last auf 5,0 V", "einstellen, dann anschließen. Steigt die",
                      "Spannung über ca. 6,5 V, schließt D1 kurz", "und F0 löst aus."], size=9.5)
    s.save("sch_anlage_versorgung.svg")


# ======================================================================= I2C
def i2c_bus():
    s = Sheet(760, 560, "I2C-Bus: Pegelwandler 3,3 → 5 V und I2C-Switch TCA9548A",
              "Der Pi bleibt bei 3,3 V. Hinter dem Pegelwandler läuft der Bus mit 5 V, der Switch teilt ihn in drei Kanäle.")
    pi = s.ic(24, 80, 130, "Raspberry Pi 4", sub="Stiftleiste",
              right=["3,3 V (1)", "SDA (3)", "SCL (5)", "GND (9)"])
    lv = s.ic(214, 80, 130, "Pegelwandler", sub="3,3 ↔ 5 V, z. B. BSS138",
              left=["LV", "LV1", "LV2", "GND "], right=["HV", "HV1", "HV2", "GND"])
    for a, b in (("3,3 V (1)", "LV"), ("SDA (3)", "LV1"), ("SCL (5)", "LV2"), ("GND (9)", "GND ")):
        s.wire(pi[a], lv[b], color=V33 if a.startswith("3") else INK, width=1.4)
    mux = s.ic(430, 80, 150, "TCA9548A · 0x77", sub="I2C-Switch, VCC 5 V",
               left=["VIN", "SDA", "SCL", "GND", "A0 A1 A2"],
               right=["SD0 / SC0", "SD1 / SC1", "SD2 / SC2", "SD3–SD7"])
    for a, b in (("HV", "VIN"), ("HV1", "SDA"), ("HV2", "SCL"), ("GND", "GND")):
        s.wire(lv[a], mux[b], color=V5 if a == "HV" else INK, width=1.4)
    # 5 V von F8
    hx, hy = lv["HV"]
    s.wire((hx + 20, hy), (hx + 20, 62), color=V5)
    s.text(hx + 26, 66, "+5 V (F8)", size=9.5, color=V5)
    ax, ay = mux["A0 A1 A2"]
    s.text(ax - 6, ay + 16, "alle 3 nach VCC gebrückt", size=9, color=MUTED, anchor="end")
    s.text(mux["SD3–SD7"][0] + 6, mux["SD3–SD7"][1] + 4, "frei", size=9.5, color=MUTED)
    xs = [230, 370, 510]
    rows = [("Kanal 0 · PCA9685", ["pwm1 · 0x40", "pwm2 · 0x41", "pwm3 · 0x42"],
             ["A0–A5 offen", "A0 gebrückt", "A1 gebrückt"], 300, "SD0 / SC0"),
            ("Kanal 1 · MCP23017", ["mcp1 · 0x20", "mcp2 · 0x21", "mcp3 · 0x22"],
             ["A2 A1 A0 = 0 0 0", "0 0 1", "0 1 0"], 380, "SD1 / SC1"),
            ("Kanal 2 · PCF8574-Relaiskarten", ["rel1 · 0x24", "rel2 · 0x25", "rel3 · 0x26"],
             ["A2 A1 A0 = 1 0 0", "1 0 1", "1 1 0"], 460, "SD2 / SC2")]
    for i, (title, labels, jumpers, y, ch) in enumerate(rows):
        lane = 660 + i * 22
        px, py = mux[ch]
        s.wire((px, py), (lane, py), (lane, y + 25), (xs[2] + 120, y + 25), color=ACCENT, width=2)
        s.text(xs[0], y - 8, title, size=10.5, weight="600", color=MUTED)
        for j, (x, lab, jmp) in enumerate(zip(xs, labels, jumpers)):
            s.rect(x, y, 120, 50, fill="#fff")
            s.text(x + 60, y + 20, lab, size=11, weight="600", anchor="middle")
            s.text(x + 60, y + 38, jmp, size=9, color=MUTED, anchor="middle")
            if j < 2:
                s.wire((x + 120, y + 25), (xs[j + 1], y + 25), color=ACCENT, width=2)
    s.note(24, 236, ["VCC aller Platinen:", "5 V (F8), GND an", "die Masseschiene.", "",
                     "Pull-ups: je Kanal", "3 × 10 kΩ ≈ 3,3 kΩ,", "nichts ablöten.", "",
                     "Je Kanal 4 Adern:", "SDA, SCL, 5 V, GND,", "unter 1 m."], size=10)
    s.note(230, 530, ["config.txt: dtoverlay=i2c-mux,pca9548,addr=0x77 · in TiRail: \"bus\": 1, \"mux_channel\": 0…2"],
           size=10)
    s.save("sch_anlage_i2c.svg")


# ======================================================================= Weichen + Servos
def weichen():
    s = Sheet(760, 470, "pwm1 (PCA9685, 0x40): Weichen und Servos der TiH0-Modelle",
              "V+ von der 5-V-Servoschiene (F5). Jeder Kanal: Signal orange, +5 V rot, GND braun.")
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
    mcp = s.ic(30, 80, 150, "MCP23017 mcp1", sub="0x20, VDD 5 V (Switch Kanal 1)", right=[f"GP{p}" for p in pins], pitch=22)
    rows = [("GPA0", "S1 Einfahrsignal A rot", "330 Ω"), ("GPA1", "S1 grün", "220 Ω"), ("GPA2", "S1 gelb", "330 Ω"),
            ("GPA3", "S2 Einfahrsignal B rot", "330 Ω"), ("GPA4", "S2 grün", "220 Ω"), ("GPA5", "S2 gelb", "330 Ω"),
            ("GPA6", "S3 Ausfahrsignal Gl. 1 rot", "330 Ω"), ("GPA7", "S3 grün", "220 Ω"),
            ("GPB0", "S4 Ausfahrsignal Gl. 2 rot", "330 Ω"), ("GPB1", "S4 grün", "220 Ω"),
            ("GPB2", "BU Blinklicht gelb (beide Seiten)", "2 LEDs parallel, je 330 Ω"),
            ("GPB3", "BU Blinklicht rot (beide Seiten)", "2 LEDs parallel, je 330 Ω"),
            ("GPB4", "Eingang: Reed BU Einschalt A", "gegen GND"),
            ("GPB5", "Eingang: Reed BU Einschalt B", "gegen GND"),
            ("GPB6", "Eingang: Reed BU Ausschalt", "gegen GND"),
            ("GPB7", "Eingang: Melder B7 Abstellgl. 1", "Optokoppler")]
    fanout(s, mcp, rows, 250, 330, color=INK, h=18)
    s.note(600, 90, ["Konfiguration:", "signals S1–S4", "BU (level_crossing)", "sensors BU-E1, BU-E2,",
                     "BU-A, B7", "", "Strom: ≤ 25 mA je Pin,", "125 mA je Baustein", "(hier ca. 80 mA)"], size=10)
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
    s = Sheet(760, 520, "Relaiskarten rel1–rel3 (PCF8574): Fahrstrom und Trafo-Lichtausgänge",
              "Die Relais sind potentialfreie Schalter. Sie schalten nur fremde Kreise, keine 5-V-Lasten der Anlage.")
    def board(x, y, title, rows):
        pins = s.ic(x, y, 100, title, sub="", right=[f"P{i}" for i in range(8)], pitch=20)
        fanout(s, pins, rows, x + 126, 260, h=16)
    board(30, 80, "rel1 · 0x24", [
        ("P0", "Klappbrücke Fahrstrom", "KB"), ("P1", "Abstellgleis 1 stromlos", "SW1"),
        ("P2", "Abstellgleis 2 stromlos", "SW2"), ("P3", "Lokschuppen Gleis 1 stromlos", "SW3"),
        ("P4", "Lokschuppen Gleis 2 stromlos", "SW4"), ("P5", "frei", ""), ("P6", "frei", ""),
        ("P7", "frei", "")])
    board(30, 300, "rel2 · 0x25", [
        ("P0", "Trafo 1 Lichtausgang", "SW5"), ("P1", "Trafo 2 Lichtausgang", "SW6"),
        ("P2", "frei", ""), ("P3", "frei", ""), ("P4", "frei", ""), ("P5", "frei", ""),
        ("P6", "frei", ""), ("P7", "frei", "")])
    # Fahrstrom
    s.rect(440, 80, 300, 150, fill="#fff")
    s.text(450, 100, "Fahrstrom (rel1): Ruhekontakt NC", size=11.5, weight="600")
    s.note(450, 120, ["Gleisbox-Ausgang rot (Mittelleiter) → COM,", "NC → Mittelleiter des isolierten Abschnitts.",
                      "Relais aus = Abschnitt hat Strom,", "Relais an = Abschnitt stromlos.",
                      "Masse (braun, Schienen) bleibt durchgehend.", "Nie mit 5 V oder Trafo verbinden!"], size=10)
    # Trafo
    s.rect(440, 250, 300, 150, fill="#fbf3ec", stroke=VAC)
    s.text(450, 270, "Trafo (rel2): Arbeitskontakt NO", size=11.5, weight="600")
    s.note(450, 290, ["Trafo gelb → COM, NO → Verbraucher,", "Verbraucher → Trafo braun.",
                      "Nur den Lichtausgang verwenden, nie den", "Fahrregler-Ausgang, und nie ans Gleis:",
                      "die Gleisbox fährt digital.", "Kreis nicht mit GND der Anlage verbinden."], size=10)
    s.note(450, 430, ["rel3 · 0x26: alle 8 Relais frei (Reserve)"], size=10)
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
    group(m2, "GPA5", "GPA7", 0, "Ampel: A rot/gelb/grün (2 LEDs je Ausgang)", "je LED 330 Ω (grün 220 Ω)", RED)
    group(m2, "GPB0", "GPB3", 0, "Klappbrücke KB: ULN2003 IN1–IN4", "nachrüsten · Fahrstrom-Relais rel1:P0")
    group(m2, "GPB4", "GPB4", 0, "Hall KB", "")
    group(m2, "GPB5", "GPB7", 0, "Ampel: B rot/gelb/grün", "je LED 330 Ω (grün 220 Ω)", RED)
    group(m3, "GPA0", "GPA3", 0, "Portalkran fahren PDK-F: ULN2003", "nachrüsten · Hall an GPA4")
    group(m3, "GPA4", "GPA4", 0, "Hall PDK-F", "")
    group(m3, "GPA5", "GPA7", 0, "Brückenkran Katze BK-K: IN1–IN3", "nachrüsten · IN4 an GPB5")
    group(m3, "GPB0", "GPB3", 0, "Brückenkran fahren BK-F: ULN2003", "nachrüsten · Hall an GPB4")
    group(m3, "GPB4", "GPB4", 0, "Hall BK-F", "")
    group(m3, "GPB5", "GPB6", 0, "BK-K IN4 (GPB5), Hall BK-K (GPB6)", "")
    group(m3, "GPB7", "GPB7", 0, "Eingang: Melder B8 Abstellgleis 2", "Optokoppler")
    s.rect(560, 90, 180, 140, fill="#fff")
    s.text(570, 108, "ULN2003-Platine", size=11, weight="600")
    s.note(570, 126, ["IN1–IN4 ← MCP-Pins", "+ ← 5 V (F1)", "− ← GND (Sternpunkt)",
                      "Motorstecker 28BYJ-48", "(5-V-Version)", "Motor 1 von 2: Drehscheibe D1", "an GPIO 5/12/13/19"], size=9.5)
    s.rect(560, 240, 180, 138, fill="#fff")
    s.text(570, 258, "Hall-Sensor A3144", size=11, weight="600")
    s.note(570, 276, ["VCC ← 5 V (wie MCP)", "GND ← GND", "OUT → MCP-Pin", "(aktiv LOW, Pull-up", "intern), Magnet", "3 × 2 mm am Schlitten,", "Südpol zum Sensor"], size=9.5)
    s.rect(560, 384, 180, 64, fill=OK, rx=4)
    s.note(570, 402, ["Grün: mit den 2 vorhandenen", "Motoren bestückt. Übrige", "Achsen: je 1 Satz nachrüsten."], size=9.5)
    s.note(560, 480, ["Einzel-Schaltplan:", "sch_drehscheibe", "(gleiche Schaltung", "mit GPIO)"], size=10)
    s.save("sch_anlage_tih0_schrittmotoren.svg")


# ======================================================================= TiH0 Antriebe
def tih0_antriebe():
    s = Sheet(760, 520, "pwm2, pwm3 und GPIO: Antriebe der TiH0-Modelle",
              "pwm2 und der Motortreiber an der 5-V-Servoschiene (Labornetzteil). Leuchtturm an GPIO 18.")
    p2 = s.ic(30, 80, 130, "pwm2 · 0x41", sub="50 Hz, V+ = 5 V",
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
    s.text(238, p3["Kanal 0"][1] + 16, "VM = 5 V, AOUT → N20", size=9.5, color=MUTED)
    s.text(238, p3["Kanal 0"][1] + 30, "Förderband STB-B", size=9.5, color=MUTED)
    s.wire(p3["Kanal 2–7"], (230, p3["Kanal 2–7"][1]), color=V5)
    s.rect(230, p3["Kanal 2–7"][1] - 12, 180, 24, fill="#fff", stroke=V5, rx=4)
    s.text(238, p3["Kanal 2–7"][1] + 4, "LED-Gruppen (Beleuchtung)", size=10.5, weight="600")
    # GPIO 18
    s.rect(430, 320, 300, 120, fill="#fff")
    s.text(440, 340, "Leuchtturm LH: WS2812-Ring (8 LEDs)", size=11, weight="600")
    s.note(440, 358, ["DIN ← GPIO 18 (Pin 12) über 330 Ω", "5 V ← Netzteil 5 V (F3), GND ← Sternpunkt",
                      "1000 µF an 5 V/GND am Ring", "Bibliothek rpi_ws281x (siehe Zubehör)"], size=9.5)
    s.rect(560, 90, 180, 140, fill="#fff")
    s.text(570, 108, "Servos an pwm2", size=11, weight="600")
    s.note(570, 126, ["Stecker: orange = Signal,", "rot = V+ (5 V),", "braun = GND", "MG996R: bis 2,5 A",
                      "Spitzenstrom, darum", "eigene Servoschiene"], size=9.5)
    s.note(30, 470, ["Geräte im WLAN (Containerbrücke, Car-System, Schaufelradbagger) brauchen keine Verdrahtung,",
                     "nur dasselbe WLAN wie der Pi."], size=10)
    s.save("sch_anlage_tih0_antriebe.svg")


# ======================================================================= Beleuchtung
def beleuchtung():
    s = Sheet(760, 520, "Beleuchtung: sechs LED-Gruppen dimmbar an pwm3",
              "LEDs an +5 V (F4), jede LED mit eigenem Vorwiderstand. Der MOSFET schaltet die Gruppe nach GND.")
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
        s.rect(360, py - 26, 200, 20, fill="#fff", stroke=V5, rx=4)
        s.text(368, py - 12, name, size=10, weight="600")
        s.text(556, py - 12, "+5 V", size=9.5, color=V5, anchor="end")
    s.note(30, 392, ["MOSFET: Logic-Level-N-MOSFET, der bei 2,5 V Gate-Spannung voll durchschaltet",
                     "(z. B. IRLML6344, AO3400 oder fertiges MOSFET-Modul). Gate über 100 Ω, 10 kΩ nach GND.",
                     "LED-Gruppe zwischen +5 V und Drain; jede LED mit eigenem Vorwiderstand an 5 V:",
                     "weiß/blau 5 mA ≈ 390 Ω, gelb/rot/orange 5 mA ≈ 680 Ω. Höchstens ca. 1,5 A je Gruppe."], size=10)
    s.rect(590, 80, 150, 210, fill="#fff")
    s.text(600, 98, "Trafo-Licht", size=11, weight="600")
    s.note(600, 116, ["Was 16 V~ braucht,", "hängt an einem der", "Märklin-Trafos und wird", "über rel2 geschaltet:",
                      "SW5 Trafo 1", "SW6 Trafo 2", "(nur an/aus, nicht", "dimmbar)", "",
                      "Schaltplan:", "sch_anlage_relais"], size=9.5)
    s.note(30, 470, ["Abläufe: LI-ABEND dimmt LI1–LI6 nacheinander auf,",
                     "LI-MORGEN dimmt in umgekehrter Reihenfolge ab."], size=10)
    s.save("sch_anlage_beleuchtung.svg")


# ======================================================================= Inseln
def inseln():
    s = Sheet(760, 640, "Variante: drei Inseln mit je PCA9685, MCP23017 und PCF8574",
              "Jede Insel hängt an einem eigenen Kanal des I2C-Switch. Alle drei Inseln sind gleich bestückt und adressiert.")
    pi = s.ic(24, 80, 120, "Raspberry Pi 4", sub="Stiftleiste",
              right=["3,3 V (1)", "SDA (3)", "SCL (5)", "GND (9)"])
    lv = s.ic(200, 80, 120, "Pegelwandler", sub="3,3 ↔ 5 V",
              left=["LV", "LV1", "LV2", "GND "], right=["HV", "HV1", "HV2", "GND"])
    for a, b in (("3,3 V (1)", "LV"), ("SDA (3)", "LV1"), ("SCL (5)", "LV2"), ("GND (9)", "GND ")):
        s.wire(pi[a], lv[b], color=V33 if a.startswith("3") else INK, width=1.4)
    mux = s.ic(400, 80, 150, "TCA9548A · 0x77", sub="I2C-Switch, VCC 5 V",
               left=["VIN", "SDA", "SCL", "GND"],
               right=["SD0 / SC0", "SD1 / SC1", "SD2 / SC2", "SD3–SD7"])
    for a, b in (("HV", "VIN"), ("HV1", "SDA"), ("HV2", "SCL"), ("GND", "GND")):
        s.wire(lv[a], mux[b], color=V5 if a == "HV" else INK, width=1.4)
    s.text(mux["SD3–SD7"][0] + 6, mux["SD3–SD7"][1] + 4, "frei", size=9.5, color=MUTED)
    # Versorgungsschienen
    yl, ys = 262, 278
    s.wire((24, yl), (740, yl), color=V5, width=2)
    s.text(150, yl - 5, "+5 V Logik", size=9.5, color=V5)
    s.wire((24, ys), (740, ys), color=V5S, width=2)
    s.text(556, ys + 13, "+5 V Servo", size=9.5, color=V5S)
    islands = [(30, "Insel 1 · Bahnhof", "SD0 / SC0", "Kanal 0",
                ["pwm1: Weichen W1–W8, Schranken,", "Tore, Drehkran", "mcp1: Signale S1–S4, BU, Melder",
                 "rel1: Fahrstrom (KB, Gleise)"], "2 A", "4 A"),
               (270, "Insel 2 · Modelle", "SD1 / SC1", "Kanal 1",
                ["pwm2: MG996R, FS90R, SG90", "der TiH0-Modelle", "mcp2: Schiebebühne, Klappbrücke,",
                 "Ampel · rel2: Trafo 1/2 Licht"], "2 A", "5 A"),
               (510, "Insel 3 · Kräne + Licht", "SD2 / SC2", "Kanal 2",
                ["pwm3: Förderband, LED-Gruppen", "LI1–LI6 (1000 Hz)", "mcp3: Portal-/Brückenkran,",
                 "Melder B8 · rel3: Reserve"], "3 A", "1 A")]
    for i, (x, title, ch, chname, lines, fl, fs) in enumerate(islands):
        cx = x + 110
        px, py = mux[ch]
        lane = 600 + i * 22
        yh = 236 - i * 0
        s.wire((px, py), (lane, py), (lane, 226 + i * 8), (cx, 226 + i * 8), (cx, 320), color=ACCENT, width=2)
        s.text(cx + 6, 312, f"I2C {chname}", size=9, color=ACCENT)
        # Versorgung je Insel
        for xx, yy, col, f in ((x + 30, yl, V5, fl), (x + 190, ys, V5S, fs)):
            s.dot(xx, yy, color=col)
            s.wire((xx, yy), (xx, 290), color=col)
            fuse(s, xx - 11, 300, f)
            s.wire((xx, 305), (xx, 320), color=col)
        s.rect(x, 320, 220, 250, fill="#fbfcfe", stroke=ACCENT, rx=8)
        s.text(cx, 340, title, size=12, weight="600", anchor="middle")
        for j, (lab, adr) in enumerate((("PCA9685", "0x40"), ("MCP23017", "0x20"), ("PCF8574-Relais", "0x27"))):
            yy = 352 + j * 34
            s.rect(x + 14, yy, 192, 28, fill="#fff", rx=4)
            s.text(x + 22, yy + 18, lab, size=10.5, weight="600")
            s.text(x + 198, yy + 18, adr, size=10.5, color=MUTED, anchor="end")
        for k, ln in enumerate(lines):
            s.text(x + 14, 470 + k * 14, ln, size=9.5, color=MUTED)
        s.text(x + 14, 540, "Logik " + fl + " · Servo " + fs, size=9.5, color=INK)
        s.text(x + 14, 556, "Kabel: Cat-5, max. ca. 2 m", size=9.5, color=INK)
    s.note(24, 594, ["Je Insel ein Cat-5-Kabel: Paar 1 SDA + GND, Paar 2 SCL + GND, Paar 3 + 4 je 5 V Logik + GND. "
                     "Servospannung (Labornetzteil)", "mit eigener Leitung (≥ 0,75 mm²). GND aller Inseln am Sternpunkt. "
                     "Lötbrücken: PCA9685 alle offen, MCP23017 A0–A2 an GND, PCF8574 A0–A2 an VCC."], size=9.5)
    s.save("sch_anlage_inseln.svg")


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
    inseln()
