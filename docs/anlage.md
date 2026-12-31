# Beispielanlage mit 3 × PCA9685, 3 × MCP23017 und 3 × PCF8574

Dieses Kapitel zeigt eine komplette Anlage mit der folgenden Hardware:

| Menge | Teil | Aufgabe in der Anlage |
| --- | --- | --- |
| 3 | PCA9685 (16 × PWM) | pwm1: Weichen und kleine Servos, pwm2: große Servos der TiH0-Modelle, pwm3: Motortreiber und dimmbare Beleuchtung |
| 3 | MCP23017 (16 × E/A) | mcp1: Lichtsignale und Bahnübergang, mcp2/mcp3: Schrittmotoren, Ampel, Melder |
| 3 | PCF8574-Relaiskarte (8 Relais) | rel1/rel2: Glühlampen, Entkuppler, Formsignal, Fahrstrom; rel3: Reserve |
| 2 | 28BYJ-48 + ULN2003-Platine | Drehscheibe D1 (GPIO) und Schiebebühne SBU (mcp2) |
| 1 | Netzteil 5 V / 5 A | Servos pwm1, Schrittmotoren, Relaisspulen, WS2812 |
| 1 | regelbares Netzteil 0–48 V / 10 A | fest auf 16 V: Glühlampen, LED-Gruppen, Spulen, Step-down auf 6 V |
| 1 | Raspberry Pi 4 + Waveshare RS485 CAN HAT + Gleisbox 60116 | wie im Kapitel „Testkreis“ |

Die fertige Konfiguration liegt unter `examples/anlage/config.json`. Erzeugt wird sie mit `python3 tools/make_anlage_example.py`; die Pläne in diesem Kapitel zeichnet `python3 tools/draw_anlage.py`.

## Spannungsversorgung

![Spannungsversorgung](img/sch_anlage_versorgung.svg)

1. Das regelbare Netzteil **vor dem Anschließen** ohne Last auf 16,0 V einstellen und die Strombegrenzung auf 3 A setzen. Danach den Spannungsregler nicht mehr verstellen (Abdeckung oder Klebeband).
2. Hinter jedes Netzteil eine Sicherungsleiste setzen (Flachsicherungen oder Feinsicherungen), Werte wie im Plan.
3. Den Step-down 16 → 6 V **vor dem Anschließen der Servos** ohne Last auf 6,0 V einstellen.
4. Alle Minus-Leitungen sternförmig an eine Masseschiene führen: 5-V-Netzteil, 16-V-Netzteil, Step-down-Ausgang, alle Platinen, GND des Pi.
5. Die Gleisbox hat ihr eigenes Märklin-Netzteil. Sie ist nur über die CAN-Masse (MS2-Stecker Pin 2) mit dem Rest verbunden. Gleis und 16-V-Schiene niemals miteinander verbinden.
6. Der Pi bekommt sein eigenes USB-C-Netzteil, nicht die 5-V-Schiene (Störungen durch Servos und Relais).

### Strombilanz

| Schiene | Verbraucher | typisch | Spitze |
| --- | --- | --- | --- |
| 5 V (F1) | 8 Weichen-Servos SG90 nacheinander, Schranken, Tore, Drehkran | 0,3 A | 2,5 A |
| 5 V (F2) | 2 × 28BYJ-48 (je ca. 240 mA, nur beim Fahren) | 0,5 A | 0,5 A |
| 5 V (F3) | 16 Relaisspulen (je ca. 70 mA), wenn alle an | 0,6 A | 1,2 A |
| 5 V (F4) | WS2812-Ring 8 LEDs | 0,1 A | 0,5 A |
| 16 V (F5) | Glühlampen, Entkuppler, Formsignalspulen | 1 A | 2 A |
| 16 V (F6) | sechs LED-Gruppen | 0,3 A | 0,6 A |
| 16 V (F7) | Step-down → 6 V: MG996R-Servos, N20-Motor | 0,5 A | 3 A |

Das 5-V-Netzteil reicht damit sicher aus. Vom Labornetzteil werden höchstens etwa 5 A gebraucht; die Strombegrenzung von 3 A dient als Schutz, bei vielen Glühlampen auf 5 A erhöhen.

## I2C-Bus und Adressen

![I2C-Bus](img/sch_anlage_i2c.svg)

| Board-ID | Platine | Adresse | Lötbrücken |
| --- | --- | --- | --- |
| pwm1 | PCA9685 | 0x40 | alle offen |
| pwm2 | PCA9685 | 0x41 | A0 |
| pwm3 | PCA9685 (1000 Hz) | 0x42 | A1 |
| mcp1 | MCP23017 | 0x20 | A2 A1 A0 = 0 0 0 |
| mcp2 | MCP23017 | 0x21 | 0 0 1 |
| mcp3 | MCP23017 | 0x22 | 0 1 0 |
| rel1 | PCF8574 | 0x24 | 1 0 0 |
| rel2 | PCF8574 | 0x25 | 1 0 1 |
| rel3 | PCF8574 | 0x26 | 1 1 0 |

- Die Logikversorgung (VCC) aller I2C-Platinen kommt von 3,3 V des Pi. Die Lastspannungen (V+ der PCA9685, JD-VCC der Relaiskarten) kommen von den Netzteilen.
- Relaiskarten mit JD-VCC-Jumper: Jumper ziehen, JD-VCC an 5 V (F3), VCC an 3,3 V. Karten ohne diesen Jumper brauchen 5 V an VCC; dann einen I2C-Pegelwandler davorsetzen.
- Pull-ups nur an drei Platinen lassen. Mit `i2cdetect -y 1` müssen alle neun Adressen erscheinen.
- Hat die Relaiskarte einen PCF8574A, liegen die Adressen bei 0x3C–0x3E. Dann in `boards` die Adressen ändern.

```json
"boards": {
  "pwm1": { "type": "pca9685", "bus": 1, "address": "0x40", "freq": 50 },
  "pwm2": { "type": "pca9685", "bus": 1, "address": "0x41", "freq": 50 },
  "pwm3": { "type": "pca9685", "bus": 1, "address": "0x42", "freq": 1000 },
  "mcp1": { "type": "mcp23017", "bus": 1, "address": "0x20", "invert": false },
  "mcp2": { "type": "mcp23017", "bus": 1, "address": "0x21", "invert": false },
  "mcp3": { "type": "mcp23017", "bus": 1, "address": "0x22", "invert": false },
  "rel1": { "type": "pcf8574",  "bus": 1, "address": "0x24", "invert": true },
  "rel2": { "type": "pcf8574",  "bus": 1, "address": "0x25", "invert": true },
  "rel3": { "type": "pcf8574",  "bus": 1, "address": "0x26", "invert": true },
  "pi":   { "type": "gpio", "invert": false }
}
```

`invert: true` bei den Relaiskarten, weil sie bei LOW anziehen.

## Weichen

![Weichen an pwm1](img/sch_anlage_weichen.svg)

Acht Servo-Weichen an pwm1, Kanal 0–7. Kanal 8–15 von pwm1 treiben die kleinen Servos der TiH0-Modelle (Schranken, Tore, Drehkran).

```json
{ "id": "W1", "name": "Weiche 1", "board": "pwm1", "channel": 0,
  "straight_us": 1300, "turn_us": 1700, "move_ms": 800, "detach": true }
```

- `straight_us` / `turn_us` an jeder Weiche einzeln einstellen (Qt-Client: Verwaltung → Weichen → Testen). Der Servo darf in der Endlage nicht brummen.
- `detach: true` schaltet das PWM-Signal nach der Bewegung ab. Der Servo bleibt stehen, brummt nicht und zieht kaum Strom.

## Signale

![Lichtsignale an mcp1](img/sch_anlage_signale.svg)

Vier Lichtsignale an mcp1 (A0–B1), ein Formsignal S5 mit Doppelspulenantrieb an rel2 P0/P1.

```json
{ "id": "S1", "name": "Einfahrsignal A", "default": "Hp0",
  "aspects": {
    "Hp0": { "mcp1:A0": 1, "mcp1:A1": 0, "mcp1:A2": 0 },
    "Hp1": { "mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 0 },
    "Hp2": { "mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 1 } } }
```

- Der MCP23017 schaltet hier **nach Plus** (HIGH = an): Ausgang → Vorwiderstand → LED → GND. Je Pin höchstens 20 mA, je Platine höchstens 125 mA.
- Signale mit gemeinsamer Anode (viele Fertigsignale) brauchen `"invert": true` beim Board oder vertauschte Werte 0/1.
- Das Formsignal S5 bekommt `pulse_ms: 400`: Das Relais zieht nur kurz an, die Spule brennt nicht durch.

## Gleisbesetztmelder

![Melder und Endschalter](img/sch_anlage_melder.svg)

| ID | Abschnitt | Eingang |
| --- | --- | --- |
| B1–B6 | Bahnhof 1/2, Einfahrt A/B, Strecke Nord/Süd | GPIO 4, 6, 16, 17, 22, 27 |
| B7 | Abstellgleis 1 | mcp1:B7 |
| B8 | Abstellgleis 2 | mcp3:B7 |
| BU-E1, BU-E2, BU-A | Bahnübergang Ein-/Ausschaltkontakte (Reed) | mcp1:B4–B6 |
| SSB-BERG/TAL, SB-TAL1/2 | Endschalter Standseilbahn, Seilbahn | GPIO 20, 21, 23, 24 |

```json
{ "id": "B1", "name": "Bahnhof Gleis 1", "kind": "occupancy", "input": "pi:4",
  "active_low": true, "on_ms": 0, "off_ms": 600 }
```

- Besetztmelder über Optokoppler PC817 (Schaltung im Einzelplan „Optokoppler-Melder“): Er trennt die Gleisspannung sicher vom Pi.
- `off_ms: 600` hält die Meldung kurz, damit sie beim Überfahren schmutziger Stellen nicht flackert.
- Reedkontakte und Endschalter direkt zwischen Eingang und GND; der interne Pull-up ist eingeschaltet.

## Relaiskarten

![Relaiskarten](img/sch_anlage_relais.svg)

| Ausgang | Aufgabe | Konfiguration |
| --- | --- | --- |
| rel1 P0 | Fahrstrom vor der Klappbrücke | `release_output` der Klappbrücke KB |
| rel1 P1–P3 | Glühlampen Bahnhof, Laternen, Märklin-Beleuchtung Häuser | SW1–SW3 |
| rel1 P4–P5 | Entkupplungsgleise | SW4/SW5, `pulse_ms: 800` |
| rel1 P6–P7 | Abstellgleise stromlos | SW6/SW7 |
| rel2 P0–P1 | Formsignal S5 | Signal S5 |
| rel2 P2 | Rauchgenerator | SW8, `max_on_s: 120` (schaltet nach 2 Minuten ab) |
| rel2 P3–P5 | Lichterketten Kirmes, Lokschuppen, Bw | SW9–SW11 |
| rel3 P0–P7 | Reserve | — |

```json
{ "id": "SW4", "name": "Entkupplungsgleis Gleis 1", "output": "rel1:4", "pulse_ms": 800 }
```

Die Relais für Fahrstrom (rel1 P0, P6, P7) schalten nur den **Mittelleiter** eines isolierten Abschnitts zum Gleisausgang der Gleisbox. Diese Kontakte nie mit der 16-V-Schiene verbinden.

## Funktionsmodelle aus TiH0

Die Antriebe aus dem Kapitel „Zubehör“ sind auf diese Hardware umverteilt.

![Schrittmotoren an mcp2 und mcp3](img/sch_anlage_tih0_schrittmotoren.svg)

![Servos und Motortreiber](img/sch_anlage_tih0_antriebe.svg)

Mit den zwei vorhandenen 28BYJ-48 + ULN2003 sind die **Drehscheibe D1** (GPIO 5, 12, 13, 19, Hall an GPIO 26) und die **Schiebebühne SBU** (mcp2 GPA0–GPA3, Hall an GPA4) bestückt. Klappbrücke, Portalkran fahren, Brückenkran fahren und Brückenkran Katze sind schon vorbereitet und heißen in der Oberfläche „(Motor nachrüsten)“. Ohne Motor schaltet TiRail dort nur die Ausgänge, es passiert nichts. Für jede weitere Achse einen Satz 28BYJ-48 + ULN2003 an die Pins im Plan setzen und „(Motor nachrüsten)“ aus dem Namen löschen.

Die Schiebebühne als Beispiel:

```json
{ "id": "SBU", "name": "Schiebebühne", "type": "stepper_axis",
  "coils": ["mcp2:A0", "mcp2:A1", "mcp2:A2", "mcp2:A3"], "hall": "mcp2:A4", ... }
```

- Die ULN2003-Platine bekommt + von 5 V (F2), − von der Masseschiene.
- Die großen Servos (MG996R) hängen an pwm2 und der 6-V-Schiene, nicht an 5 V.
- Der Förderband-Motor N20 läuft über einen DRV8833 an pwm3 Kanal 0/1.
- Der Leuchtturm (WS2812) hängt an GPIO 18 mit 330 Ω in der Datenleitung.

## Beleuchtung

![Beleuchtung](img/sch_anlage_beleuchtung.svg)

Es gibt zwei Arten:

1. **Dimmbare LED-Gruppen** an pwm3 Kanal 2–7 (1000 Hz, kein Flackern auf Fotos). Jeder Kanal schaltet über einen Logic-Level-MOSFET eine Gruppe zwischen +16 V (F6) und Drain.
2. **Glühlampen und Märklin-Beleuchtung** (z. B. Häuser mit 16-V-Birnchen) über die Relais SW1–SW3, SW9–SW11: nur ein/aus.

| ID | Gruppe | Kanal | Helligkeit |
| --- | --- | --- | --- |
| LI1 | Bahnsteige | pwm3:2 | 80 % |
| LI2 | Straßenlaternen | pwm3:3 | 70 % |
| LI3 | Häuser Dorf | pwm3:4 | 60 % |
| LI4 | Bw / Lokschuppen | pwm3:5 | 75 % |
| LI5 | Industrie | pwm3:6 | 65 % |
| LI6 | Kirmes | pwm3:7 | 90 % |

```json
{ "id": "LI1", "name": "Licht Bahnsteige", "group": "Beleuchtung",
  "type": "motor", "drive": "pwm", "output": "pwm3:2",
  "light": true, "ramp_s": 4.0, "on_speed": 80, "controls": "slider" }
```

- `light: true` zeigt in der Oberfläche „an 80 %“ statt „läuft“.
- `ramp_s: 4` blendet sanft auf und ab.
- Vorwiderstände für 16 V: weiße LED mit 5 mA etwa 2,7 kΩ; drei LEDs in Reihe etwa 1 kΩ. Jede LED oder Reihe bekommt ihren eigenen Widerstand.
- MOSFET: Logic-Level-Typ, der bei 2,5 V voll durchschaltet (IRLML6344, AO3400 oder fertiges MOSFET-Modul). Gate über 100 Ω an den PCA9685-Kanal, 10 kΩ vom Gate nach GND.

Die Abläufe **LI-ABEND** und **LI-MORGEN** schalten die Beleuchtung nacheinander ein bzw. aus. LI-ABEND dimmt LI1–LI6 der Reihe nach hoch und schaltet am Ende die Kirmes-Lichterketten (SW9) ein. Beide lassen sich im Qt-Client und in der Weboberfläche unter „Abläufe“ starten.

## In Betrieb nehmen

1. Erst ohne Hardware testen: `python3 -m server --sim --config examples/anlage/config.json`. In der Weboberfläche müssen 2 Loks, 8 Weichen, 5 Signale, 11 Schalter, 15 Melder, 1 Drehscheibe und 41 Zubehörteile erscheinen.
2. Die Konfiguration nach `/etc/tirail/config.json` kopieren und die Lokadressen anpassen.
3. Die Platinen einzeln anschließen und mit `i2cdetect -y 1` prüfen, ob die Adresse erscheint.
4. Erst danach die Lastspannungen zuschalten: 5 V, dann 16 V, zuletzt den Step-down.
5. Jede Weiche, jedes Signal und jedes Zubehör einmal einzeln bedienen. Doppelt belegte Pins oder Kanäle meldet TiRail beim Start im Log.
