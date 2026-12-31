# Beispielanlage mit 3 × PCA9685, 3 × MCP23017 und 3 × PCF8574

Dieses Kapitel zeigt eine komplette Anlage mit der folgenden Hardware:

| Menge | Teil | Aufgabe in der Anlage |
| --- | --- | --- |
| 3 | PCA9685 (16 × PWM) | pwm1: Weichen und kleine Servos, pwm2: große Servos der TiH0-Modelle, pwm3: Motortreiber und dimmbare Beleuchtung |
| 3 | MCP23017 (16 × E/A) | mcp1: Lichtsignale und Bahnübergang, mcp2/mcp3: Schrittmotoren, Ampel, Melder |
| 3 | PCF8574-Relaiskarte (8 Relais) | rel1: Fahrstrom isolierter Abschnitte, rel2: Lichtausgänge der Märklin-Trafos, rel3: Reserve |
| 1 | I2C-Pegelwandler 3,3 ↔ 5 V (z. B. BSS138-Modul, 4 Kanäle) | trennt den 3,3-V-Bus des Pi vom 5-V-Bus der Platinen |
| 1 | I2C-Switch TCA9548A (8 Kanäle) | Kanal 0: PCA9685, Kanal 1: MCP23017, Kanal 2: Relaiskarten |
| 2 | 28BYJ-48 + ULN2003-Platine | Drehscheibe D1 (GPIO) und Schiebebühne SBU (mcp2) |
| 1 | Netzteil 5 V / 5 A | Schrittmotoren, Relaisspulen, WS2812, LED-Gruppen |
| 1 | regelbares Netzteil 0–48 V / 10 A | fest auf 5 V: alle Servos und der Förderband-Motor |
| 2 | Märklin-Trafo | nur bei Bedarf: Lichtausgang über rel2 schaltbar |
| 1 | Raspberry Pi 4 + Waveshare RS485 CAN HAT + Gleisbox 60116 | wie im Kapitel „Testkreis“ |

Die fertige Konfiguration liegt unter `examples/anlage/config.json`, die Variante mit drei Inseln unter `examples/anlage-inseln/config.json`. Erzeugt wird sie mit `python3 tools/make_anlage_example.py`; die Pläne in diesem Kapitel zeichnet `python3 tools/draw_anlage.py`.

## Spannungsversorgung

![Spannungsversorgung](img/sch_anlage_versorgung.svg)

Alle Verbraucher der Anlage laufen mit 5 V. Es gibt zwei getrennte 5-V-Schienen, damit Anlaufströme der Servos die Schrittmotoren, Relais und LEDs nicht stören.

1. **5-V-Netzteil (5 A):** Schrittmotoren (F1), Relaiskarten (F2), Leuchtturm (F3), LED-Gruppen (F4) und die I2C-Logik (F8): HV-Seite des Pegelwandlers, TCA9548A und VCC aller Platinen.
2. **Labornetzteil als Servo-Netzteil:** **Ohne Last** auf 5,0 V einstellen, Strombegrenzung auf 6 A. Erst dann anschließen. Dahinter kommen die Hauptsicherung F0 (5 A träge) und die Suppressordiode D1 (1.5KE6.8A, Kathode an +). Verstellt jemand den Regler und die Spannung steigt über etwa 6,5 V, schließt D1 kurz und F0 löst aus. Ohne D1 würde ein Dreh am Regler alle Servos und Platinen zerstören. Den Regler zusätzlich abkleben.
3. Alle Minus-Leitungen beider 5-V-Netzteile, alle Platinen und GND des Pi sternförmig an eine Masseschiene führen.
4. Der Pi bekommt sein eigenes USB-C-Netzteil.
5. Die Gleisbox hat ihr eigenes Märklin-Netzteil und hängt nur über die CAN-Masse (MS2-Stecker Pin 2) an der Anlage.
6. Die **Märklin-Trafos** brauchst du nur, wenn später etwas mit 16 V Wechselspannung dazukommt. Ihr Lichtausgang (gelb/braun) läuft über die Relais rel2 P0/P1. Dieser Kreis bleibt für sich: nicht an die Masseschiene, nicht ans Gleis. Den Fahrregler-Ausgang der Trafos nicht verwenden, das Gleis wird digital von der Gleisbox versorgt.

Wer lieber kein regelbares Netzteil im Dauerbetrieb nutzen möchte, nimmt statt dessen ein zweites festes 5-V-Netzteil mit mindestens 6 A. F0 und D1 können dann bleiben, sind aber nicht mehr zwingend.

### Strombilanz

| Schiene | Verbraucher | typisch | Spitze |
| --- | --- | --- | --- |
| 5 V Logik (F1) | 2 × 28BYJ-48 (je ca. 240 mA, nur beim Fahren) | 0,5 A | 0,5 A |
| 5 V Logik (F2) | Relaisspulen, die gerade angezogen sind (je ca. 70 mA, alle 24: 1,7 A) | 0,2 A | 1,7 A |
| 5 V Logik (F3) | WS2812-Ring 8 LEDs | 0,1 A | 0,5 A |
| 5 V Logik (F4) | sechs LED-Gruppen | 0,5 A | 1,5 A |
| 5 V Logik (F8) | VCC von 9 Platinen, Switch, Pegelwandler, Signal-LEDs am MCP23017 | 0,1 A | 0,3 A |
| 5 V Servos (F5) | 8 Weichen-Servos SG90 (nacheinander), Schranken, Tore, Drehkran | 0,3 A | 2,5 A |
| 5 V Servos (F6) | 4 × MG996R, 2 × FS90R, 2 × SG90 der TiH0-Modelle | 1 A | 4 A |
| 5 V Servos (F7) | N20-Motor über DRV8833 | 0,1 A | 0,5 A |

Das 5-V-Netzteil ist selbst im ungünstigsten Fall mit etwa 4,5 A gut ausgelastet, aber nicht überlastet. Auf der Servoschiene laufen nie alle Servos gleichzeitig an; 6 A Strombegrenzung reichen.

Die MG996R sind für 4,8–7,2 V gebaut. An 5 V haben sie etwas weniger Kraft als an 6 V, für die TiH0-Modelle reicht das.

## I2C-Bus, Pegelwandler und I2C-Switch

![I2C-Bus](img/sch_anlage_i2c.svg)

Der Pi arbeitet mit 3,3 V und verträgt an SDA/SCL keine 5 V. Deshalb sitzt direkt am Pi ein Pegelwandler. Dahinter läuft der Bus mit 5 V, und alle Platinen bekommen 5 V an VCC. Das hat drei Vorteile: Die Relaiskarten schalten sicher (auch Karten ohne JD-VCC-Jumper), die PCA9685 geben 5-V-Steuersignale an Servos und MOSFETs, und die Hall-Sensoren A3144 bekommen ihre Mindestspannung von 4,5 V.

Der I2C-Switch TCA9548A teilt den 5-V-Bus in getrennte Kanäle. Jeder Kanal hat nur drei Platinen, kurze Leitungen und eigene Pull-ups. Eine gestörte Platine legt nicht mehr den ganzen Bus lahm.

**Anschluss**

1. Pegelwandler LV an 3,3 V (Pin 1), LV1 an SDA (Pin 3), LV2 an SCL (Pin 5), GND an Pin 9.
2. Pegelwandler HV an +5 V (F8), HV1/HV2 an SDA/SCL des TCA9548A, GND an GND.
3. TCA9548A VIN an +5 V (F8). A0, A1 und A2 nach VCC brücken: Adresse **0x77**. Nicht 0x70 nehmen: Unter dieser Adresse antworten auch alle PCA9685 (All-Call-Adresse), sobald Kanal 0 offen ist.
4. Von SD0/SC0 eine Kette zu pwm1, pwm2, pwm3; von SD1/SC1 zu mcp1–mcp3; von SD2/SC2 zu rel1–rel3. Jede Kette führt SDA, SCL, 5 V und GND.
5. Pull-ups: Viele Platinen haben 10 kΩ an SDA/SCL. Drei je Kanal ergeben 3,3 kΩ, das passt; nichts ablöten. Der Pegelwandler bringt seine eigenen Pull-ups für beide Seiten mit.

**Pi einrichten**

In `/boot/firmware/config.txt` zusätzlich zu `dtparam=i2c_arm=on`:

```text
dtoverlay=i2c-mux,pca9548,addr=0x77
```

Nach dem Neustart legt Linux für jeden Kanal einen eigenen I2C-Bus an. `i2cdetect -l` zeigt sie als „i2c-1-mux (chan_id 0)“ bis „(chan_id 7)“. Die Busnummern (oft 22–29) sind nicht fest; deshalb gibst du in TiRail nicht die Nummer an, sondern den Kanal: `"bus": 1, "mux_channel": 0`. TiRail sucht den passenden Bus beim Start selbst. Prüfen mit `i2cdetect -y <Nummer>` für jeden Kanal.

| Board-ID | Platine | Kanal | Adresse | Lötbrücken |
| --- | --- | --- | --- | --- |
| pwm1 | PCA9685 | 0 | 0x40 | alle offen |
| pwm2 | PCA9685 | 0 | 0x41 | A0 |
| pwm3 | PCA9685 (1000 Hz) | 0 | 0x42 | A1 |
| mcp1 | MCP23017 | 1 | 0x20 | A2 A1 A0 = 0 0 0 |
| mcp2 | MCP23017 | 1 | 0x21 | 0 0 1 |
| mcp3 | MCP23017 | 1 | 0x22 | 0 1 0 |
| rel1 | PCF8574 | 2 | 0x24 | 1 0 0 |
| rel2 | PCF8574 | 2 | 0x25 | 1 0 1 |
| rel3 | PCF8574 | 2 | 0x26 | 1 1 0 |

Weil die Kanäle getrennt sind, dürften Platinen auf verschiedenen Kanälen sogar dieselbe Adresse haben. Die Tabelle hält die Adressen trotzdem verschieden, so findest du Fehler leichter. Hat die Relaiskarte einen PCF8574A, liegen die Adressen bei 0x3C–0x3E.

```json
"boards": {
  "pwm1": { "type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x40", "freq": 50 },
  "pwm2": { "type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x41", "freq": 50 },
  "pwm3": { "type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x42", "freq": 1000 },
  "mcp1": { "type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x20", "invert": false },
  "mcp2": { "type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x21", "invert": false },
  "mcp3": { "type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x22", "invert": false },
  "rel1": { "type": "pcf8574",  "bus": 1, "mux_channel": 2, "address": "0x24", "invert": true },
  "rel2": { "type": "pcf8574",  "bus": 1, "mux_channel": 2, "address": "0x25", "invert": true },
  "rel3": { "type": "pcf8574",  "bus": 1, "mux_channel": 2, "address": "0x26", "invert": true },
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

Vier Lichtsignale an mcp1 (A0–B1).

```json
{ "id": "S1", "name": "Einfahrsignal A", "default": "Hp0",
  "aspects": {
    "Hp0": { "mcp1:A0": 1, "mcp1:A1": 0, "mcp1:A2": 0 },
    "Hp1": { "mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 0 },
    "Hp2": { "mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 1 } } }
```

- Der MCP23017 schaltet hier **nach Plus** (HIGH = an, 5 V): Ausgang → Vorwiderstand → LED → GND. Bei etwa 10 mA: rot und gelb 330 Ω, grün 220 Ω. Je Pin höchstens 20 mA, je Platine höchstens 125 mA.
- Signale mit gemeinsamer Anode (viele Fertigsignale) brauchen `"invert": true` beim Board oder vertauschte Werte 0/1.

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

Die Relais sind potentialfreie Schalter für fremde Stromkreise: den Fahrstrom der Gleisbox und den Lichtausgang der Märklin-Trafos. Alle 5-V-Verbraucher der Anlage hängen direkt an den Platinen und brauchen keine Relais.

| Ausgang | Aufgabe | Konfiguration |
| --- | --- | --- |
| rel1 P0 | Fahrstrom vor der Klappbrücke | `release_output` der Klappbrücke KB |
| rel1 P1–P2 | Abstellgleis 1/2 stromlos | SW1, SW2 |
| rel1 P3–P4 | Lokschuppen Gleis 1/2 stromlos | SW3, SW4 |
| rel1 P5–P7 | frei | — |
| rel2 P0 | Lichtausgang Trafo 1 | SW5 |
| rel2 P1 | Lichtausgang Trafo 2 | SW6 |
| rel2 P2–P7, rel3 | Reserve | — |

```json
{ "id": "SW1", "name": "Abstellgleis 1 stromlos", "output": "rel1:1" },
{ "id": "SW5", "name": "Trafo 1 Lichtausgang", "output": "rel2:0" }
```

- **Fahrstrom:** Den Mittelleiter des Abschnitts isolieren (Mittelleiter-Isolierung beim C-Gleis). Rote Leitung der Gleisbox an COM, NC an den Mittelleiter des Abschnitts. Relais aus = Abschnitt hat Strom, Relais an = stromlos. So fährt nach einem Neustart des Pi alles wie gewohnt. Die braune Masse (Schienen) bleibt durchgehend verbunden.
- **Trafo:** Gelb an COM, NO an den Verbraucher, Rückleitung an Braun. Nur an/aus, nicht dimmbar.
- Fahrstrom-, Trafo- und 5-V-Kreise nie miteinander verbinden.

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

- Die ULN2003-Platine bekommt + von 5 V (F1), − von der Masseschiene.
- Magnete: für jeden Hall-Sensor eine Scheibe 3 × 2 mm (N35/N42), Südpol zum Sensor. Für die Reedkontakte am Bahnübergang je Lok eine Scheibe 6 × 3 mm (N42/N45), seitlich versetzt, siehe Anleitung „Reedkontakte und Magnete“.
- Die großen Servos (MG996R) hängen an pwm2 und damit an der Servoschiene, nicht am 5-V-Logiknetzteil.
- Der Förderband-Motor N20 läuft über einen DRV8833 an pwm3 Kanal 0/1, VM an der Servoschiene (F7).
- Der Leuchtturm (WS2812) hängt an GPIO 18 mit 330 Ω in der Datenleitung.

## Beleuchtung

![Beleuchtung](img/sch_anlage_beleuchtung.svg)

Sechs LED-Gruppen hängen an pwm3 Kanal 2–7 (1000 Hz, kein Flackern auf Fotos). Jeder Kanal schaltet über einen Logic-Level-MOSFET eine Gruppe zwischen +5 V (F4) und GND. Was später 16 V Wechselspannung braucht, kommt an einen Märklin-Trafo und wird über rel2 geschaltet (SW5, SW6), dann aber nur an/aus.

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
- Vorwiderstände an 5 V: weiße oder blaue LED mit 5 mA etwa 390 Ω, gelbe, rote oder orange etwa 680 Ω. Jede LED bekommt ihren eigenen Widerstand, keine Reihen. Fertige LED-Streifen und Lichterketten für 5 V schließt du ohne Widerstand an.
- Eine Gruppe darf mit dem MOSFET bis etwa 1,5 A ziehen; alle sechs zusammen höchstens 2 A (F4).
- MOSFET: Logic-Level-Typ, der bei 2,5 V voll durchschaltet (IRLML6344, AO3400 oder fertiges MOSFET-Modul). Gate über 100 Ω an den PCA9685-Kanal, 10 kΩ vom Gate nach GND.

Die Abläufe **LI-ABEND** und **LI-MORGEN** schalten die Beleuchtung nacheinander ein bzw. aus: LI-ABEND dimmt LI1–LI6 der Reihe nach hoch, LI-MORGEN in umgekehrter Reihenfolge ab. Beide lassen sich im Qt-Client und in der Weboberfläche unter „Abläufe“ starten.

## Variante: drei Inseln

![Drei Inseln](img/sch_anlage_inseln.svg)

Statt die neun Platinen nach Bausteintyp auf die Kanäle zu verteilen, kannst du **drei gleiche Inseln** bauen: je ein PCA9685, ein MCP23017 und eine PCF8574-Relaiskarte auf einem Brettchen, das dort unter der Anlage sitzt, wo die Antriebe sind. Jede Insel hängt an einem eigenen Kanal des I2C-Switch.

| Insel | Switch-Kanal | Platinen | Aufgaben im Beispiel |
| --- | --- | --- | --- |
| 1 · Bahnhof | 0 | pwm1, mcp1, rel1 | Weichen W1–W8, Schranken, Tore, Drehkran, Signale S1–S4, Bahnübergang, Fahrstrom |
| 2 · Modelle | 1 | pwm2, mcp2, rel2 | große Servos der TiH0-Modelle, Schiebebühne, Klappbrücke, Ampel, Trafo-Licht |
| 3 · Kräne + Licht | 2 | pwm3, mcp3, rel3 | Förderband, LED-Gruppen LI1–LI6, Portal- und Brückenkran, Melder B8, Reserve |

**Vorteile**

- Alle drei Inseln haben **dieselben Adressen**: PCA9685 0x40 (alle Lötbrücken offen), MCP23017 0x20 (A0–A2 an GND), PCF8574 0x27 (A0–A2 an VCC, bei vielen Relaiskarten so ab Werk). Das geht, weil der Switch immer nur einen Kanal durchschaltet. Inseln sind dadurch austauschbar, und du musst keine Lötbrücken unterschiedlich setzen. Ab Werk andere Adressen? Dann alle drei Inseln gleich umstellen und die Adressen in `boards` anpassen.
- Kurze Leitungen von der Insel zu Weichen, Signalen und Servos. Nur ein Kabel pro Insel läuft zum Pi.
- Fällt eine Insel aus oder ist ein Kabel locker, laufen die anderen beiden weiter.

**Verkabelung**

- Je Insel ein Cat-5-Kabel (Netzwerkkabel, bis etwa 2 m): Paar 1 SDA + GND, Paar 2 SCL + GND, Paare 3 und 4 je 5 V Logik + GND. SDA und SCL nicht im selben Paar führen.
- Die Servospannung bekommt je Insel eine eigene Leitung mit mindestens 0,75 mm² vom Labornetzteil. Sicherungen je Insel: Logik 2 A / 2 A / 3 A, Servo 4 A / 5 A / 1 A (siehe Plan).
- Alle GND-Leitungen am Sternpunkt verbinden.
- Der I2C-Takt bleibt bei 100 kHz (Standard des Pi). Bei Störungen in `config.txt` `dtparam=i2c_arm_baudrate=50000` setzen. Für Leitungen deutlich über 2 m gibt es Bus-Verlängerer (P82B715), die brauchst du hier nicht.
- Was direkt am Pi hängt, bleibt dort: Drehscheibe D1 (GPIO 5, 12, 13, 19, 26), Leuchtturm (GPIO 18) und die Melder an GPIO. Ihre Sicherungen F1 und F3 sitzen zentral.

**Konfiguration**

Die Belegung aller Pins und Kanäle bleibt wie in diesem Kapitel beschrieben. Es ändern sich nur die Boards. Die fertige Datei liegt unter `examples/anlage-inseln/config.json`:

```json
"boards": {
  "pwm1": { "type": "pca9685",  "bus": 1, "mux_channel": 0, "address": "0x40", "freq": 50 },
  "mcp1": { "type": "mcp23017", "bus": 1, "mux_channel": 0, "address": "0x20", "invert": false },
  "rel1": { "type": "pcf8574",  "bus": 1, "mux_channel": 0, "address": "0x27", "invert": true },
  "pwm2": { "type": "pca9685",  "bus": 1, "mux_channel": 1, "address": "0x40", "freq": 50 },
  "mcp2": { "type": "mcp23017", "bus": 1, "mux_channel": 1, "address": "0x20", "invert": false },
  "rel2": { "type": "pcf8574",  "bus": 1, "mux_channel": 1, "address": "0x27", "invert": true },
  "pwm3": { "type": "pca9685",  "bus": 1, "mux_channel": 2, "address": "0x40", "freq": 1000 },
  "mcp3": { "type": "mcp23017", "bus": 1, "mux_channel": 2, "address": "0x20", "invert": false },
  "rel3": { "type": "pcf8574",  "bus": 1, "mux_channel": 2, "address": "0x27", "invert": true },
  "pi":   { "type": "gpio", "invert": false }
}
```

Wenn du Antriebe einer anderen Insel zuordnen willst, weil sie räumlich dort liegen, änderst du nur den Board-Namen vor dem Doppelpunkt, z. B. `"mcp3:A0"` statt `"mcp1:A0"`. TiRail meldet beim Start, falls dabei ein Pin doppelt belegt wird.

## In Betrieb nehmen

1. Erst ohne Hardware testen: `python3 -m server --sim --config examples/anlage/config.json`. In der Weboberfläche müssen 2 Loks, 8 Weichen, 4 Signale, 6 Schalter, 15 Melder, 1 Drehscheibe und 41 Zubehörteile erscheinen.
2. Die Konfiguration nach `/etc/tirail/config.json` kopieren und die Lokadressen anpassen.
3. Erst Pegelwandler und Switch anschließen: `i2cdetect -y 1` muss 0x77 zeigen. Dann die Platinen kanalweise anschließen und mit `i2cdetect -y <Busnummer des Kanals>` prüfen.
4. Erst danach die Lastspannungen zuschalten: zuerst das 5-V-Netzteil, dann die Servoschiene (Spannung vorher am Labornetzteil prüfen).
5. Jede Weiche, jedes Signal und jedes Zubehör einmal einzeln bedienen. Doppelt belegte Pins oder Kanäle meldet TiRail beim Start im Log.
