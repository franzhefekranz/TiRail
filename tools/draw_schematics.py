#!/usr/bin/env python3
# TiRail – Schaltpläne für die Anleitung erzeugen:  python3 tools/draw_schematics.py
# Copyright (c) 2026 Taxis Instruments
"""Zeichnet die Hardware-Beispiele als SVG nach docs/img/sch_*.svg.

Symbole nach DIN EN 60617 (Widerstand als Rechteck). Nur Standardbibliothek.
"""
from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"

INK = "#1f2328"
MUTED = "#57606a"
WIRE = "#1f2328"
ACCENT = "#0969da"
RED = "#cf222e"
GREEN = "#1a7f37"
YELLOW = "#bf8700"
BROWN = "#8a4b1f"
ORANGE = "#d4700a"
BOXFILL = "#f6f8fa"
FONT = "DejaVu Sans, Arial, sans-serif"


class Sheet:
    def __init__(self, w: int, h: int, title: str, subtitle: str = ""):
        self.w, self.h = w, h
        self.parts: list[str] = []
        self.text(24, 30, title, size=15, weight="600")
        if subtitle:
            self.text(24, 50, subtitle, size=11.5, color=MUTED)

    # ---------------------------------------------------------- Grundformen
    def add(self, s: str):
        self.parts.append(s)

    def text(self, x, y, s, size=12, color=INK, anchor="start", weight="normal", italic=False):
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        st = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
                 f'font-weight="{weight}"{st}>{s}</text>')

    def wire(self, *pts, color=WIRE, width=1.6, dash=None):
        d = " ".join(f"{x},{y}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
                 f'stroke-linejoin="round"{da}/>')

    def dot(self, x, y, color=WIRE):
        self.add(f'<circle cx="{x}" cy="{y}" r="3.2" fill="{color}"/>')

    def term(self, x, y):
        self.add(f'<circle cx="{x}" cy="{y}" r="4" fill="#fff" stroke="{WIRE}" stroke-width="1.6"/>')

    def rect(self, x, y, w, h, fill=BOXFILL, stroke=INK, rx=6, dash=None, sw=1.4):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="{sw}"{da}/>')

    def note(self, x, y, lines, color=MUTED, size=11):
        for i, l in enumerate(lines):
            self.text(x, y + i * 15, l, size=size, color=color)

    # ---------------------------------------------------------- Bauteile
    def resistor(self, x, y, vertical=False, label="", label_side=1):
        """Widerstand mit 40 px Länge ab (x, y) nach rechts bzw. unten."""
        if vertical:
            self.wire((x, y), (x, y + 8))
            self.rect(x - 6, y + 8, 12, 24, fill="#fff", rx=1)
            self.wire((x, y + 32), (x, y + 40))
            if label:
                self.text(x + 12 * label_side, y + 24, label, size=11,
                          anchor="start" if label_side > 0 else "end")
        else:
            self.wire((x, y), (x + 8, y))
            self.rect(x + 8, y - 6, 24, 12, fill="#fff", rx=1)
            self.wire((x + 32, y), (x + 40, y))
            if label:
                self.text(x + 20, y - 11 if label_side > 0 else y + 22, label, size=11, anchor="middle")

    def diode_v(self, x, y, color=INK, led=False, up=False, label=""):
        """Diode senkrecht, 40 px ab (x, y) nach unten. Anode oben (up=False)."""
        self.wire((x, y), (x, y + 12))
        self.wire((x, y + 28), (x, y + 40))
        if not up:
            self.add(f'<polygon points="{x-9},{y+12} {x+9},{y+12} {x},{y+27}" fill="{color}" '
                     f'fill-opacity="0.25" stroke="{color}" stroke-width="1.6"/>')
            self.wire((x - 10, y + 28), (x + 10, y + 28), color=color, width=2)
        else:
            self.add(f'<polygon points="{x-9},{y+28} {x+9},{y+28} {x},{y+13}" fill="{color}" '
                     f'fill-opacity="0.25" stroke="{color}" stroke-width="1.6"/>')
            self.wire((x - 10, y + 12), (x + 10, y + 12), color=color, width=2)
        if led:
            for dy in (14, 22):
                self.wire((x + 12, y + dy), (x + 22, y + dy - 8), color=color, width=1.3)
                self.add(f'<polygon points="{x+22},{y+dy-8} {x+16},{y+dy-7} {x+20},{y+dy-3}" fill="{color}"/>')
        if label:
            self.text(x + (28 if led else 14), y + 24, label, size=11)

    def gnd(self, x, y, label=""):
        self.wire((x, y), (x, y + 8))
        for i, w in enumerate((12, 8, 4)):
            self.wire((x - w, y + 8 + i * 4), (x + w, y + 8 + i * 4), width=1.6)
        if label:
            self.text(x + 16, y + 16, label, size=10.5, color=MUTED)

    def vcc(self, x, y, label="3,3 V"):
        self.wire((x, y), (x, y - 10))
        self.wire((x - 8, y - 10), (x + 8, y - 10), width=2)
        self.text(x, y - 15, label, size=11, anchor="middle")

    def cap_v(self, x, y, label=""):
        self.wire((x, y), (x, y + 16))
        self.wire((x - 10, y + 16), (x + 10, y + 16), width=2)
        self.wire((x - 10, y + 22), (x + 10, y + 22), width=2)
        self.wire((x, y + 22), (x, y + 40))
        self.text(x - 13, y + 14, "+", size=11, anchor="end")
        if label:
            self.text(x + 14, y + 23, label, size=11)

    def ic(self, x, y, w, name, left=(), right=(), sub="", pitch=22, top=34):
        """Baustein mit Anschlüssen links/rechts. Gibt dict Name -> (x, y) der Pin-Enden zurück."""
        n = max(len(left), len(right))
        h = top + n * pitch + 6
        self.rect(x, y, w, h)
        self.text(x + w / 2, y + 18, name, size=12.5, weight="600", anchor="middle")
        if sub:
            self.text(x + w / 2, y + 31, sub, size=10, color=MUTED, anchor="middle")
            top += 6
        pins = {}
        for i, p in enumerate(left):
            py = y + top + i * pitch
            if p:
                self.wire((x - 14, py), (x, py))
                self.text(x + 6, py + 4, p, size=11)
                pins[p] = (x - 14, py)
        for i, p in enumerate(right):
            py = y + top + i * pitch
            if p:
                self.wire((x + w, py), (x + w + 14, py))
                self.text(x + w - 6, py + 4, p, size=11, anchor="end")
                pins[p] = (x + w + 14, py)
        return pins

    def reed(self, x, y, label=""):
        """Reedkontakt waagerecht, 60 px ab (x, y)."""
        self.wire((x, y), (x + 14, y))
        self.wire((x + 46, y), (x + 60, y))
        self.add(f'<rect x="{x+10}" y="{y-9}" width="40" height="18" rx="9" fill="#eef6ff" '
                 f'stroke="{ACCENT}" stroke-width="1.3"/>')
        self.wire((x + 14, y), (x + 30, y - 4), width=1.8)
        self.wire((x + 28, y + 1), (x + 46, y), width=1.8)
        if label:
            self.text(x + 30, y - 14, label, size=11, anchor="middle")

    def reed_v(self, x, y, label=""):
        """Reedkontakt senkrecht, 60 px ab (x, y) nach unten."""
        self.wire((x, y), (x, y + 14))
        self.wire((x, y + 46), (x, y + 60))
        self.add(f'<rect x="{x-9}" y="{y+10}" width="18" height="40" rx="9" fill="#eef6ff" '
                 f'stroke="{ACCENT}" stroke-width="1.3"/>')
        self.wire((x, y + 14), (x - 4, y + 30), width=1.8)
        self.wire((x + 1, y + 28), (x, y + 46), width=1.8)
        if label:
            self.text(x + 14, y + 34, label, size=10.5)

    def switch_no(self, x, y, label=""):
        """Schließer waagerecht, 40 px ab (x, y)."""
        self.wire((x, y), (x + 10, y))
        self.wire((x + 10, y), (x + 30, y - 10), width=1.8)
        self.wire((x + 30, y), (x + 40, y))
        self.dot(x + 10, y)
        if label:
            self.text(x + 20, y - 15, label, size=11, anchor="middle")

    def coil(self, x, y, label=""):
        self.rect(x - 10, y, 20, 30, fill="#fff", rx=1)
        self.wire((x - 10, y + 30), (x + 10, y))
        if label:
            self.text(x + 16, y + 20, label, size=11)

    def lamp(self, x, y, label=""):
        """Glühlampe senkrecht, 40 px ab (x, y)."""
        self.wire((x, y), (x, y + 8))
        self.add(f'<circle cx="{x}" cy="{y+20}" r="12" fill="#fff8c5" stroke="{INK}" stroke-width="1.5"/>')
        self.wire((x - 8, y + 12), (x + 8, y + 28), width=1.3)
        self.wire((x + 8, y + 12), (x - 8, y + 28), width=1.3)
        self.wire((x, y + 32), (x, y + 40))
        if label:
            self.text(x + 18, y + 24, label, size=11)

    def warn(self, x, y, s):
        self.add(f'<rect x="{x-6}" y="{y-14}" width="{len(s)*6.6+14}" height="22" rx="4" fill="#fff1f0" '
                 f'stroke="{RED}" stroke-width="1"/>')
        self.text(x, y + 1, s, size=11, color=RED)

    def save(self, name: str):
        body = "\n  ".join(self.parts)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
               f'font-family="{FONT}">\n  <rect width="{self.w}" height="{self.h}" fill="#fff"/>\n  {body}\n</svg>\n')
        (OUT / name).write_text(svg, encoding="utf-8")
        print("geschrieben:", OUT / name)


# ============================================================== Pläne
def pi_header(s: Sheet, x, y, pins, w=150):
    """Raspberry-Pi-Stiftleiste mit physischen Pin-Nummern."""
    return s.ic(x, y, w, "Raspberry Pi", right=pins, sub="Stiftleiste (Pin-Nr.)")


def can_gleisbox():
    s = Sheet(760, 400, "CAN-Verbindung zwischen Pi und Gleisbox 60116",
              "Drei Adern: CAN-H und CAN-L verdrillt, dazu GND. Pin 1 (Versorgung der MS2) bleibt frei.")
    hat = s.ic(40, 80, 190, "RS485/CAN-HAT", sub="MCP2515, auf dem Pi",
               right=["CAN-H (H)", "CAN-L (L)", "GND", ""])
    s.text(135, 186, "Jumper 120 Ω: EIN", size=11, color=ACCENT, anchor="middle")
    gb = s.ic(440, 80, 180, "Gleisbox 60116", sub="10-pol. Mini-DIN (MS2)",
              left=["Pin 4  CAN-H", "Pin 6  CAN-L", "Pin 2  GND", "Pin 1  +18 V"],
              right=["Gleis rot (B)", "Gleis braun (0)", "", ""])
    pairs = (("CAN-H (H)", "Pin 4  CAN-H"), ("CAN-L (L)", "Pin 6  CAN-L"), ("GND", "Pin 2  GND"))
    for a, b in pairs:
        s.wire(hat[a], gb[b])
    # Verdrillung andeuten
    y1, y2 = hat["CAN-H (H)"][1], hat["CAN-L (L)"][1]
    for x in range(282, 380, 24):
        s.add(f'<path d="M{x},{y1} C{x+6},{y1} {x+6},{y2} {x+12},{y2}" fill="none" stroke="{MUTED}" stroke-width="0.8"/>')
    s.text(335, y1 - 8, "verdrilltes Paar", size=10.5, color=MUTED, anchor="middle")
    vx, vy = gb["Pin 1  +18 V"]
    s.wire((vx, vy), (vx - 40, vy), dash="4 3", color=RED)
    s.add(f'<path d="M{vx-48},{vy-8}l16,16M{vx-48},{vy+8}l16,-16" stroke="{RED}" stroke-width="2"/>')
    s.warn(262, vy + 4, "nicht anschließen")
    rx, ry = gb["Gleis rot (B)"]
    bx, by = gb["Gleis braun (0)"]
    s.wire((rx, ry), (rx + 20, ry), color=RED)
    s.wire((bx, by), (bx + 20, by), color=BROWN)
    s.text(rx + 26, ry + 4, "→ Mittelleiter", size=11, color=RED)
    s.text(bx + 26, by + 4, "→ Schienen", size=11, color=BROWN)
    s.rect(440, 250, 180, 46)
    s.text(530, 270, "Märklin-Schaltnetzteil", size=12, anchor="middle", weight="600")
    s.text(530, 287, "an die rechte Buchse", size=10.5, color=MUTED, anchor="middle")
    s.wire((530, 250), (530, 214))
    s.note(40, 250, ["Stecker: MS2-Ersatzkabel (Märklin E146781)",
                     "oder 10-poliger Mini-DIN-Stecker.",
                     "Pin 1 unten links, Pin 2 in der Mitte",
                     "(unten = runde Seite ohne Abflachung).",
                     "Vor dem Anschließen mit dem Multimeter",
                     "prüfen: Pin 1 gegen Pin 2 ≈ 18 V."])
    s.note(440, 330, ["Prüfen nach dem Start von TiRail:",
                      "candump can0 zeigt alle 10 s Ping und Antwort."])
    s.save("sch_can_gleisbox.svg")


def servo():
    s = Sheet(760, 400, "Weichenservo am PCA9685",
              "Servos bekommen ein eigenes 5-V-Netzteil. Nur die Masse wird mit dem Pi verbunden.")
    pi = pi_header(s, 30, 80, ["3,3 V (1)", "SDA (3)", "SCL (5)", "GND (6)"])
    pca = s.ic(300, 80, 180, "PCA9685", sub="16 Kanäle, 0x40",
               left=["VCC", "SDA", "SCL", "GND"], right=["PWM 0", "V+", "GND "])
    for a, b in (("3,3 V (1)", "VCC"), ("SDA (3)", "SDA"), ("SCL (5)", "SCL"), ("GND (6)", "GND")):
        s.wire(pi[a], pca[b])
    sv = s.ic(600, 80, 130, "Servo", sub="SG90 / MG90S", left=["Signal", "+ 5 V", "− GND"])
    s.wire(pca["PWM 0"], (540, pca["PWM 0"][1]), (540, sv["Signal"][1]), sv["Signal"], color=ORANGE)
    s.wire(pca["V+"], (560, pca["V+"][1]), (560, sv["+ 5 V"][1]), sv["+ 5 V"], color=RED)
    s.wire(pca["GND "], (575, pca["GND "][1]), (575, sv["− GND"][1]), sv["− GND"], color=BROWN)
    # Netzteil
    s.rect(300, 270, 180, 50)
    s.text(390, 292, "Netzteil 5 V, ≥ 3 A", size=12, weight="600", anchor="middle")
    s.text(390, 309, "nur für Servos/Relais", size=10.5, color=MUTED, anchor="middle")
    s.wire((440, 270), (440, 240), (520, 240), (520, pca["V+"][1]), pca["V+"], color=RED)
    s.dot(520, pca["V+"][1], color=RED)
    s.wire((340, 270), (340, 240), (286, 240), (286, pca["GND"][1]))
    s.dot(286, pca["GND"][1])
    s.cap_v(620, 240, "470–1000 µF")
    s.wire((520, 240), (620, 240), color=RED)
    s.wire((620, 280), (620, 300), (480, 300))
    s.note(30, 270, ["Kanal 0 = \"channel\": 0 in config.json.",
                     "Stecker: braun = GND, rot = +5 V,",
                     "orange = Signal.",
                     "Elko puffert den Anlaufstrom."])
    s.text(600, 200, "Stelldraht 0,8 mm", size=11, color=MUTED)
    s.text(600, 215, "zur Weichenschwelle", size=11, color=MUTED)
    s.save("sch_servo_pca9685.svg")


def signal_mcp():
    s = Sheet(760, 420, "LED-Signal (Hp0/Hp1/Hp2) am MCP23017",
              "Gemeinsame Kathode: der Pin liefert den Strom (ca. 5 mA je LED).")
    pi = pi_header(s, 30, 80, ["3,3 V (1)", "", "SDA (3)", "SCL (5)", "GND (9)"])
    mcp = s.ic(290, 80, 190, "MCP23017", sub="Adresse 0x20",
               left=["VDD", "RESET", "SDA", "SCL", "VSS", "A0 A1 A2"],
               right=["GPA0", "GPA1", "GPA2"])
    for a, b in (("3,3 V (1)", "VDD"), ("SDA (3)", "SDA"), ("SCL (5)", "SCL"), ("GND (9)", "VSS")):
        s.wire(pi[a], mcp[b])
    ax, ay = mcp["A0 A1 A2"]
    s.wire((ax, ay), (ax - 30, ay))
    s.gnd(ax - 30, ay)
    rx, ry = mcp["RESET"]
    vx, vy = mcp["VDD"]
    s.wire((rx, ry), (rx - 14, ry), (rx - 14, vy))
    s.dot(rx - 14, vy)

    leds = [("GPA0", "270 Ω", RED, "rot"), ("GPA1", "100 Ω", GREEN, "grün"),
            ("GPA2", "270 Ω", YELLOW, "gelb")]
    xs = [540, 620, 700]
    for (pin, r, col, name), x in zip(leds, xs):
        px, py = mcp[pin]
        s.wire((px, py), (x, py), (x, 190))
        s.resistor(x, 190, vertical=True)
        s.text(x - 10, 214, r, size=10.5, anchor="end")
        s.diode_v(x, 230, color=col, led=True)
        s.text(x - 14, 256, name, size=10.5, anchor="end", color=col)
        s.wire((x, 270), (x, 300))
    s.wire((540, 300), (700, 300))
    s.dot(620, 300)
    s.gnd(620, 300, "gemeinsame Kathode")
    s.note(30, 300, ["Signalbilder in config.json:",
                     "Hp0 = A0=1  A1=0  A2=0",
                     "Hp1 = A0=0  A1=1  A2=0",
                     "Hp2 = A0=0  A1=1  A2=1",
                     "Gemeinsame Anode: Anode an 3,3 V,",
                     "Kathoden über R an die Pins,",
                     "Board mit \"invert\": true."])
    s.save("sch_signal_mcp23017.svg")


def opto_melder():
    s = Sheet(760, 480, "Gleisbesetztmelder mit Optokoppler (Massemelder)",
              "Die Achse verbindet die isolierte Außenschiene mit der Masse. Gleis und Pi bleiben getrennt.")
    # Gleis-Skizze
    s.text(40, 82, "Gleis (Draufsicht)", size=11.5, weight="600")
    s.wire((40, 110), (420, 110), color=BROWN, width=4)                # durchgehende Schiene
    s.wire((40, 160), (130, 160), color=BROWN, width=4)
    s.wire((140, 160), (330, 160), color=ACCENT, width=4)              # isoliert
    s.wire((340, 160), (420, 160), color=BROWN, width=4)
    for x in (135, 335):
        s.add(f'<rect x="{x-4}" y="152" width="8" height="16" fill="#fff" stroke="{INK}" stroke-width="1.2"/>')
    s.text(135, 186, "Isolierung", size=10, anchor="middle", color=MUTED)
    s.text(335, 186, "Isolierung", size=10, anchor="middle", color=MUTED)
    s.wire((40, 135), (420, 135), color=RED, width=2, dash="2 4")      # Mittelleiter
    s.text(424, 139, "Mittelleiter (rot, B)", size=10.5, color=RED)
    s.text(424, 114, "Schiene, Masse (braun, 0)", size=10.5, color=BROWN)
    s.text(424, 164, "isolierte Schiene", size=10.5, color=ACCENT)
    s.add(f'<rect x="210" y="104" width="14" height="62" rx="4" fill="#d0d7de" stroke="{INK}"/>')
    s.text(217, 98, "Achse", size=10, anchor="middle", color=MUTED)
    # Optokoppler
    ox, oy = 230, 230
    s.rect(ox, oy, 150, 150, dash="5 3", fill="#fff", stroke=MUTED)
    s.text(ox + 75, oy + 16, "PC817", size=12, weight="600", anchor="middle")
    lx = ox + 40
    s.diode_v(lx, oy + 60, color=RED, led=True)
    s.wire((lx, oy + 60), (lx, oy + 40), (ox - 30, oy + 40))
    s.wire((lx, oy + 100), (lx, oy + 125), (ox - 30, oy + 125))
    # Schutzdiode antiparallel
    dx = ox - 30
    s.diode_v(dx, oy + 62, up=True)
    s.wire((dx, oy + 40), (dx, oy + 62))
    s.wire((dx, oy + 102), (dx, oy + 125))
    s.dot(dx, oy + 40)
    s.dot(dx, oy + 125)
    s.text(dx - 12, oy + 88, "1N4148", size=10.5, anchor="end")
    s.resistor(dx - 100, oy + 40, label="2,2 kΩ")
    s.wire((dx - 60, oy + 40), (dx, oy + 40))
    s.wire((dx - 100, oy + 40), (60, oy + 40), (60, 135), color=RED)
    s.dot(60, 135, color=RED)
    s.wire((dx, oy + 125), (100, oy + 125), (100, 160), color=ACCENT)
    s.dot(100, 160, color=ACCENT)
    # Fototransistor
    tx = ox + 110
    s.wire((tx - 8, oy + 62), (tx - 8, oy + 98), width=2.5)
    s.wire((tx - 8, oy + 72), (tx + 10, oy + 55), (tx + 10, oy + 45))
    s.wire((tx - 8, oy + 88), (tx + 10, oy + 105), (tx + 10, oy + 115))
    s.add(f'<polygon points="{tx+10},{oy+105} {tx+2},{oy+103} {tx+6},{oy+97}" fill="{INK}"/>')
    for dy in (70, 82):
        s.wire((lx + 26, oy + dy), (tx - 18, oy + dy), color=RED, width=1.1)
    s.text(tx + 14, oy + 49, "C", size=10.5)
    s.text(tx + 14, oy + 119, "E", size=10.5)
    # Pi-Seite
    cx = ox + 150
    s.wire((tx + 10, oy + 45), (cx + 70, oy + 45))
    s.wire((tx + 10, oy + 115), (tx + 10, oy + 135), (cx + 70, oy + 135))
    s.dot(cx + 70, oy + 45)
    s.resistor(cx + 70, oy + 5 - 0, vertical=True, label="10 kΩ")
    s.wire((cx + 70, oy + 45), (cx + 70, oy + 45))
    s.vcc(cx + 70, oy + 5)
    s.wire((cx + 70, oy + 45), (cx + 150, oy + 45))
    s.text(cx + 156, oy + 49, "→ MCP23017 GPB4", size=11)
    s.text(cx + 156, oy + 64, "(oder GPIO)", size=10.5, color=MUTED)
    s.wire((cx + 70, oy + 135), (cx + 150, oy + 135))
    s.text(cx + 156, oy + 139, "→ GND Pi", size=11)
    s.text(ox + 75, oy + 170, "galvanische Trennung", size=10.5, color=MUTED, anchor="middle")
    s.note(430, 420, ["config.json:  \"kind\": \"occupancy\",  \"input\": \"mcp1:B4\",",
                      "\"active_low\": true,  \"off_ms\": 600"], size=10.5)
    s.note(40, 420, ["Werte typisch, erst an einem Abschnitt testen.",
                     "Nur Metallachsen werden gemeldet."], size=10.5)
    s.save("sch_opto_melder.svg")


def reed_contact():
    s = Sheet(760, 360, "Reedkontakt mit Magnet als Melder",
              "Potentialfreier Kontakt: direkt zwischen Eingang und GND, ohne Optokoppler.")
    # Skizze
    s.text(40, 82, "Seitenansicht", size=11.5, weight="600")
    s.wire((40, 160), (360, 160), color=BROWN, width=4)
    s.rect(120, 108, 150, 40, fill="#eaeef2")
    s.text(195, 133, "Lok / Wagen", size=11, anchor="middle")
    for x in (140, 250):
        s.add(f'<circle cx="{x}" cy="152" r="8" fill="#d0d7de" stroke="{INK}"/>')
    s.add(f'<rect x="186" y="148" width="18" height="6" fill="{RED}"/>')
    s.text(195, 104, "Magnet unter dem Fahrzeug", size=10.5, anchor="middle", color=RED)
    s.reed(165, 178)
    s.text(195, 206, "Reed zwischen den Schwellen", size=10.5, anchor="middle", color=ACCENT)
    # Schaltung
    s.vcc(470, 110)
    s.resistor(470, 110, vertical=True, label="10 kΩ")
    s.dot(470, 150)
    s.wire((470, 150), (600, 150))
    s.text(606, 154, "→ MCP23017 GPB6", size=11)
    s.text(606, 169, "(oder GPIO 6 = Pin 31)", size=10.5, color=MUTED)
    s.wire((470, 150), (470, 175))
    s.wire((430, 175), (510, 175))
    s.dot(470, 175)
    s.reed_v(430, 175, "Reed A")
    s.reed_v(510, 175, "Reed B")
    s.wire((430, 235), (510, 235))
    s.dot(470, 235)
    s.gnd(470, 235)
    s.note(40, 250, ["Ein Kontakt schließt nur wenige Millisekunden.",
                     "TiRail hält den Impuls fest: MCP23017 per",
                     "Interrupt-Capture, GPIO per Flanken-Interrupt.",
                     "Mehrere Reeds dürfen parallel am selben Eingang",
                     "hängen (z. B. beide Fahrtrichtungen)."])
    s.note(560, 230, ["config.json:", "\"kind\": \"contact\",", "\"input\": \"mcp1:B6\",",
                      "\"hold_ms\": 1000"], size=10.5)
    s.save("sch_reed.svg")


def relais_pcf():
    s = Sheet(760, 420, "Beleuchtung und Entkupplungsgleis über PCF8574-Relaiskarte",
              "Logik mit 3,3 V vom Pi, Relaisspulen mit eigenen 5 V (JD-VCC). Relais schalten bei LOW.")
    pi = pi_header(s, 30, 80, ["3,3 V (1)", "SDA (3)", "SCL (5)", "GND (6)"])
    pcf = s.ic(290, 80, 170, "PCF8574", sub="Adresse 0x27, invert: true",
               left=["VCC", "SDA", "SCL", "GND", "JD-VCC"], right=["P0", "P4"])
    for a, b in (("3,3 V (1)", "VCC"), ("SDA (3)", "SDA"), ("SCL (5)", "SCL"), ("GND (6)", "GND")):
        s.wire(pi[a], pcf[b])
    jx, jy = pcf["JD-VCC"]
    s.wire((jx, jy), (jx - 40, jy))
    s.term(jx - 44, jy)
    s.text(jx - 22, jy - 6, "5 V", size=11, anchor="middle")
    # Relais K1, K5
    for pin, kx, name in (("P0", 520, "K1"), ("P4", 640, "K5")):
        px, py = pcf[pin]
        s.wire((px, py), (kx, py), (kx, 120))
        s.coil(kx, 120, name)
        s.wire((kx, 150), (kx, 165))
    s.wire((520, 165), (660, 165))
    s.dot(520, 165)
    s.wire((640, 165), (640, 165))
    s.text(666, 169, "+5 V (JD-VCC)", size=10.5)
    s.text(470, 190, "vereinfacht, Kartentreiber nicht gezeigt", size=10, color=MUTED)
    # Lastkreise
    s.rect(470, 200, 270, 170, fill="none", dash="5 3", stroke=MUTED)
    s.text(605, 218, "Lastseite (Relaiskontakte)", size=11, anchor="middle", color=MUTED)
    s.term(520, 240)
    s.text(510, 244, "16 V ~", size=10.5, anchor="end")
    s.wire((520, 244), (520, 280))
    s.switch_no(520, 280, "K1")
    s.wire((560, 280), (580, 280))
    s.lamp(580, 280, "Beleuchtung")
    s.wire((580, 320), (580, 350), (520, 350))
    s.term(520, 350)
    s.text(510, 354, "Trafo", size=10.5, anchor="end")
    s.term(640, 240)
    s.text(630, 244, "16 V ~", size=10.5, anchor="end")
    s.wire((640, 244), (640, 280))
    s.switch_no(640, 280, "K5")
    s.wire((680, 280), (700, 280), (700, 300))
    s.coil(700, 300, "")
    s.text(688, 322, "Entk.", size=10.5, anchor="end")
    s.wire((700, 330), (700, 350), (640, 350))
    s.term(640, 350)
    s.note(30, 270, ["SW1 Beleuchtung: \"output\": \"rel1:0\"",
                     "SW3 Entkuppler: \"output\": \"rel1:4\",",
                     "     \"pulse_ms\": 800",
                     "Die Entkuppler-Spule bekommt nur",
                     "einen kurzen Impuls (Märklin: < 25 s)."])
    s.save("sch_relais_pcf8574.svg")


def drehscheibe():
    s = Sheet(760, 560, "Drehscheibe: Schrittmotor 28BYJ-48 und Hall-Sensor",
              "Motor über ULN2003 an vier GPIO-Pins, Nullpunkt über Hall-Sensor A3144 und Magnet im Zahnrad.")
    pi = pi_header(s, 30, 80, ["5 V (2)", "GPIO 5 (29)", "GPIO 12 (32)", "GPIO 13 (33)", "GPIO 19 (35)",
                                "GND (34)", "3,3 V (17)", "GPIO 26 (37)", "GND (39)"])
    uln = s.ic(330, 91, 150, "ULN2003-Platine", sub="Set mit dem Motor",
               left=["IN1", "IN2", "IN3", "IN4", "+ 5 V", "− GND"],
               right=["A", "B", "C", "D", "+"])
    for (a, b), x in zip((("GPIO 5 (29)", "IN1"), ("GPIO 12 (32)", "IN2"), ("GPIO 13 (33)", "IN3"),
                          ("GPIO 19 (35)", "IN4")), (250, 262, 274, 286)):
        s.wire(pi[a], (x, pi[a][1]), (x, uln[b][1]), uln[b], color=ACCENT)
    m = s.ic(600, 91, 130, "28BYJ-48", sub="5 V, Stecker 5-pol.",
             left=["blau", "rosa", "gelb", "orange", "rot"])
    for a, b, col in (("A", "blau", ACCENT), ("B", "rosa", "#bf3989"), ("C", "gelb", YELLOW),
                      ("D", "orange", ORANGE), ("+", "rot", RED)):
        s.wire(uln[a], m[b], color=col)
    s.text(665, 270, "Ritzel 12 Z. → Zahnrad 40 Z.", size=10.5, color=MUTED, anchor="middle")
    s.text(665, 285, "auf dem Königszapfen", size=10.5, color=MUTED, anchor="middle")
    h = s.ic(470, 360, 160, "A3144 (TO-92S)", sub="Schrift zum Magneten",
             left=["3 OUT", "1 VCC", "2 GND"])
    # 5 V: Pi -> ULN2003 -> Hall-Sensor
    s.wire(pi["5 V (2)"], (300, pi["5 V (2)"][1]), (300, uln["+ 5 V"][1]), uln["+ 5 V"], color=RED)
    s.wire((300, uln["+ 5 V"][1]), (300, h["1 VCC"][1]), h["1 VCC"], color=RED)
    s.dot(300, uln["+ 5 V"][1], color=RED)
    # GND
    s.wire(pi["GND (34)"], (238, pi["GND (34)"][1]), (238, uln["− GND"][1]), uln["− GND"])
    s.wire(pi["GND (39)"], (226, pi["GND (39)"][1]), (226, h["2 GND"][1]), h["2 GND"])
    # Ausgang mit Pull-up nach 3,3 V
    ox, oy = h["3 OUT"]
    s.wire(pi["3,3 V (17)"], (410, pi["3,3 V (17)"][1]), (410, 330), color=RED)
    s.resistor(410, 330, vertical=True, label="10 kΩ")
    s.wire((410, 370), (410, oy), color=GREEN)
    s.dot(410, oy, color=GREEN)
    s.wire(pi["GPIO 26 (37)"], (214, pi["GPIO 26 (37)"][1]), (214, oy), (ox, oy), color=GREEN)
    s.note(30, 490, ["Der A3144 braucht mindestens 4,5 V; sein Ausgang zieht nach GND",
                     "(offener Kollektor). Der Pull-up an 3,3 V schützt den Eingang des Pi.",
                     "Magnet 3 × 2 mm bündig im Zahnrad, Südpol zum Sensor."])
    s.note(470, 490, ["config.json:", "\"coils\": [\"pi:5\", \"pi:12\", \"pi:13\", \"pi:19\"],",
                      "\"hall\": \"pi:26\""], size=10.5)
    s.save("sch_drehscheibe.svg")


def testkreis_aufbau():
    """Aufbauplan: kleines Oval aus C-Gleis R1 mit Anschlussgleis, Gleisbox und Pi (Draufsicht)."""
    import math
    s = Sheet(760, 640, "Aufbauplan Testkreis: C-Gleis R1 (Draufsicht)",
              "12 × 24130 (R1, 30°) + 24088 Anschlussgleis + 24188 gegenüber. Maße auf Gleismitte.")
    k = 0.5                    # px pro mm
    cx, cy = 380, 300          # Mitte des Ovals
    r = 360 * k
    half = 188.3 / 2 * k
    bed = 20 * k               # halbe Bettungsbreite (ca. 40 mm)
    def pt(px, py):
        return f"{cx + px:.1f},{cy + py:.1f}"
    # Bettung + Mittellinie
    for rad, col, w in ((r, "#d8d2c4", 2 * bed), (r, "#8c959f", 2.0)):
        d = (f"M{pt(-half, -rad)} L{pt(half, -rad)} A{rad},{rad} 0 0 1 {pt(half, rad)} "
             f"L{pt(-half, rad)} A{rad},{rad} 0 0 1 {pt(-half, -rad)} Z")
        s.add(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}"/>')
    # Stoßstellen
    def tick(px, py, ang):
        nx, ny = math.cos(ang), math.sin(ang)
        x1, y1 = cx + px + nx * (bed + 3), cy + py + ny * (bed + 3)
        x2, y2 = cx + px - nx * (bed + 3), cy + py - ny * (bed + 3)
        s.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{INK}" stroke-width="1.6"/>')
    for i in range(7):
        a = -math.pi / 2 + i * math.pi / 6           # rechter Halbkreis, oben → unten
        tick(half + r * math.cos(a), r * math.sin(a), a)
        tick(-half - r * math.cos(a), r * math.sin(a), math.pi - a)
    # Beschriftung der Bögen
    for i in range(6):
        a = -math.pi / 2 + (i + 0.5) * math.pi / 6
        for side in (1, -1):
            x = cx + side * (half + (r - 32) * math.cos(a))
            y = cy + (r - 32) * math.sin(a) + 4
            s.text(x, y, "24130", size=9.5, color=MUTED, anchor="middle")
    s.text(cx, cy - r - 16, "24188 gerade 188,3 mm", size=10.5, anchor="middle")
    s.add(f'<rect x="{cx - half + 4}" y="{cy + r - bed - 1}" width="{2 * half - 8}" height="{2 * bed + 2}" '
          f'fill="none" stroke="{RED}" stroke-width="2" rx="3"/>')
    s.text(cx, cy + r - bed - 6, "24088 Anschlussgleis", size=10.5, color=RED, anchor="middle", weight="600")
    # Maße
    s.wire((cx - half - r, cy), (cx + half + r, cy), color=MUTED, width=0.8, dash="3 3")
    s.text(cx, cy - 6, "≈ 908 mm (Gleismitte)", size=10.5, color=MUTED, anchor="middle")
    s.wire((cx + 60, cy - r), (cx + 60, cy + r), color=MUTED, width=0.8, dash="3 3")
    s.text(cx + 66, cy + 110, "720 mm", size=10.5, color=MUTED)
    s.text(cx, cy + 22, "Platzbedarf ca. 95 × 76 cm", size=10.5, color=MUTED, anchor="middle")
    # Geräte
    gy = cy + r + 48
    s.rect(cx - 70, gy, 140, 44)
    s.text(cx, gy + 18, "Gleisbox 60116", size=11.5, weight="600", anchor="middle")
    s.text(cx, gy + 34, "Gleisausgang → 24088", size=10, color=MUTED, anchor="middle")
    s.wire((cx, gy), (cx, cy + r + bed + 1), color=RED, width=2)
    s.rect(cx + 150, gy, 130, 44)
    s.text(cx + 215, gy + 18, "Schaltnetzteil", size=11.5, weight="600", anchor="middle")
    s.text(cx + 215, gy + 34, "rechte Buchse", size=10, color=MUTED, anchor="middle")
    s.wire((cx + 150, gy + 22), (cx + 70, gy + 22))
    s.rect(cx - 290, gy, 160, 44, fill="#eef6ff", stroke=ACCENT)
    s.text(cx - 210, gy + 18, "Raspberry Pi 4", size=11.5, weight="600", anchor="middle")
    s.text(cx - 210, gy + 34, "+ Waveshare RS485 CAN HAT", size=10, color=MUTED, anchor="middle")
    s.wire((cx - 130, gy + 22), (cx - 70, gy + 22), color=ACCENT, width=2)
    s.text(cx - 100, gy + 15, "CAN", size=10, color=ACCENT, anchor="middle")
    s.text(cx - 210, gy + 62, "WLAN/LAN → Browser oder Qt-Client", size=10, color=MUTED, anchor="middle")
    s.save("testkreis_aufbau.svg")


def testkreis_schaltplan():
    s = Sheet(760, 470, "Schaltplan Testkreis: Pi 4 + Waveshare RS485 CAN HAT + Gleisbox 60116",
              "Der HAT steckt auf der Stiftleiste. Zur Gleisbox gehen nur drei Adern.")
    # Pi + HAT
    pi = s.ic(30, 80, 190, "Raspberry Pi 4", sub="Stiftleiste, vom HAT belegt",
              right=["3,3 V (Pin 1)", "MOSI GPIO10 (19)", "MISO GPIO9 (21)", "SCLK GPIO11 (23)",
                     "CE0 GPIO8 (24)", "INT GPIO25 (22)", "GND (6)"])
    hat = s.ic(290, 80, 170, "RS485 CAN HAT", sub="MCP2515 + SN65HVD230",
               left=["3V3", "MOSI", "MISO", "SCK", "CS", "INT", "GND"],
               right=["CAN_H", "CAN_L", "GND ", "", "", "", ""])
    for a, b in zip(["3,3 V (Pin 1)", "MOSI GPIO10 (19)", "MISO GPIO9 (21)", "SCLK GPIO11 (23)",
                     "CE0 GPIO8 (24)", "INT GPIO25 (22)", "GND (6)"],
                    ["3V3", "MOSI", "MISO", "SCK", "CS", "INT", "GND"]):
        s.wire(pi[a], hat[b])
    s.text(375, 298, "120 Ω: EIN (DIP-Schalter/Jumper)", size=10.5, color=ACCENT, anchor="middle")
    s.text(375, 314, "Quarz 12 MHz (alt: 8 MHz) prüfen", size=10.5, color=ACCENT, anchor="middle")
    gb = s.ic(560, 80, 170, "Gleisbox 60116", sub="MS2-Buchse (Mini-DIN 10)",
              left=["Pin 4  CAN-H", "Pin 6  CAN-L", "Pin 2  GND", "Pin 1  +18 V"],
              right=["", "", "", ""])
    s.wire(hat["CAN_H"], gb["Pin 4  CAN-H"])
    s.wire(hat["CAN_L"], gb["Pin 6  CAN-L"])
    s.wire(hat["GND "], (500, hat["GND "][1]), (500, gb["Pin 2  GND"][1]), gb["Pin 2  GND"])
    vx, vy = gb["Pin 1  +18 V"]
    s.wire((vx, vy), (vx - 24, vy), dash="4 3", color=RED)
    s.add(f'<path d="M{vx-32},{vy-7}l14,14M{vx-32},{vy+7}l14,-14" stroke="{RED}" stroke-width="2"/>')
    s.text(vx - 36, vy + 20, "frei lassen", size=10, color=RED, anchor="end")
    # Gleis + Netzteil
    s.rect(560, 250, 170, 50)
    s.text(645, 270, "Gleisausgang 60116", size=11.5, weight="600", anchor="middle")
    s.text(645, 287, "Anschlusskabel", size=10, color=MUTED, anchor="middle")
    s.wire((645, 208), (645, 250))
    s.rect(560, 330, 170, 50, fill="#fff1f0", stroke=RED)
    s.text(645, 350, "24088 Anschlussgleis", size=11.5, weight="600", anchor="middle")
    s.text(645, 367, "rot: Mittelleiter, braun: Schiene", size=9.5, color=MUTED, anchor="middle")
    s.wire((620, 300), (620, 330), color=RED, width=2)
    s.wire((670, 300), (670, 330), color=BROWN, width=2)
    s.rect(560, 400, 170, 44)
    s.text(645, 420, "Märklin-Schaltnetzteil", size=11.5, weight="600", anchor="middle")
    s.text(645, 436, "230 V → rechte Buchse", size=10, color=MUTED, anchor="middle")
    s.wire((730, 422), (746, 422), (746, 190), (730, 190))
    s.text(742, 300, "Netz", size=10, color=MUTED, anchor="end")
    s.rect(30, 330, 190, 44)
    s.text(125, 350, "USB-C-Netzteil 5 V / 3 A", size=11.5, weight="600", anchor="middle")
    s.text(125, 366, "für den Pi 4", size=10, color=MUTED, anchor="middle")
    s.wire((125, 330), (125, 274))
    s.note(240, 340, ["config.txt:",
                      "dtparam=spi=on",
                      "dtoverlay=mcp2515-can0,oscillator=12000000,",
                      "    interrupt=25,spimaxfrequency=2000000",
                      "(alter HAT mit 8-MHz-Quarz: oscillator=8000000,",
                      "    spimaxfrequency=1000000)"], size=10)
    s.save("testkreis_schaltplan.svg")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    can_gleisbox()
    servo()
    signal_mcp()
    opto_melder()
    reed_contact()
    relais_pcf()
    drehscheibe()
    testkreis_aufbau()
    testkreis_schaltplan()
