# Zubehör aus TiH0 (Funktionsmodelle)

TiRail steuert alle Funktionsmodelle aus dem Repository [TiH0](https://github.com/franzhefekranz/TiH0) mit: Schiebebühne, Klappbrücke, Lokschuppentore, Bahnübergang, Krane, Förderband, Karussells, Seilbahnen, Ampel und Leuchtturm. Dazu kommen die Geräte mit eigenem ESP32 im WLAN: Schaufelradbagger, Containerbrücke und Car-System. Die Laserteile, Stücklisten und Einbauhinweise stehen jeweils bei den Modellen in TiH0.

Alle Geräte stehen in `config.json` in der Liste `accessories`. Ein fertiges Beispiel mit allen Modellen ist `examples/tih0_zubehoer.json`. Seine Belegung passt zu `config.example.json`, ohne dass ein Pin, ein PWM-Kanal oder eine Adresse doppelt vorkommt.

**Übernehmen:** Aus der Beispieldatei die Einträge unter `boards` und `sensors` zu deinen eigenen hinzufügen und `accessories` als neue Liste einfügen. Modelle, die du nicht hast, einfach weglassen. Danach TiRail neu starten. Im Browser erscheint der Reiter **Zubehör**, im Qt-Client das Fenster **Zubehör** (Menü Ansicht). Bearbeiten geht im Qt-Client unter **Verwaltung → Zubehör (TiH0-Modelle)** als JSON.

**Doppelbelegung:** Beim Start prüft TiRail die ganze Konfiguration. Pins, PWM-Kanäle und Magnetartikel-Adressen, die zwei Geräte gleichzeitig benutzen, erscheinen als Hinweis in der Fußzeile und im Log, zum Beispiel `Pin mcp2:13 mehrfach belegt: Klappbrücke, Signal S5`. Geräte, die sich Ausgänge absichtlich teilen (die Ampel bei Tag und bei Nacht), bekommen dieselbe `group`.

## Übersicht

| Modell (TiH0) | Art | ID im Beispiel | Antrieb | Magnetartikel |
| --- | --- | --- | --- | --- |
| Schiebebühne | `stepper_axis` | SBU | 28BYJ-48, GT2-Riemen, Hall | 257 … 272 wie 7686 |
| Klappbrücke | `stepper_axis` | KB | 28BYJ-48, Zahnsegment, Hall, Fahrstrom-Relais | 243 |
| Lokschuppentore | `servo` | LT1, LT2 | je Flügel ein SG90 | 241, 242 |
| Bahnübergang | `level_crossing` + `servo` | BU, BU-S | 2 SG90, LEDs, 3 Kontakte | 244 |
| Drehkran | `servo` + `motor` + `sequence` | DK-D, DK-W, DK | SG90 schwenken, FS90R Winde | 245 … 247 |
| Steinbruch-Förderband | `motor` | STB-B | N20 am DRV8833 | 248 |
| Kettenkarussell | `motor` + `sequence` | KK-M, KK | MG996R 360 | 249 |
| Riesenrad | `motor` + `sequence` | RR-M, RR | MG996R 360 | 250 |
| Portaldrehkran | `stepper_axis` + `servo` + `motor` + `sequence` | PDK-… | 28BYJ-48, SG90, FS90R | 251 … 254 |
| Brückenkran | 2 × `stepper_axis` + `servo` + `motor` + `sequence` | BK-… | 2 × 28BYJ-48, SG90, FS90R | 273 … 277 |
| Portalkran (über zwei Gleise) | 2 × `stepper_axis` + `motor` (Winde) + `motor` (Magnet, Ein/Aus) + `sequence` | PK-… | 2 × 28BYJ-48, FS90R, Haftmagnet 5 V | 286 … 292 |
| Hafenkran | `stepper_axis` + `servo` + 2 × `motor` + `sequence` | HK-… | 28BYJ-48, SG90, FS90R, Haftmagnet | 293 … 299 |
| Bekohlungskran | `servo` + 2 × `motor` + `sequence` | BEK-… | SG90, FS90R, Greifer mit Haftmagnet | 302 … 306 |
| Ampelkreuzung | 2 × `sequence` | AMP, AMP-N | 12 LEDs an 6 Ausgängen | 278, 279 |
| Leuchtturm | `beacon` | LH | WS2812-Ring | 280 |
| Standseilbahn | `motor` + `sequence` | SSB-M, SSB | MG996R 360, 2 Endschalter | 281 |
| Seilbahn | `motor` + `sequence` | SB-M, SB | MG996R 360, 2 Endschalter | 282 |
| Containerbrücke | `esp32` | CB | eigener ESP32 | 283 |
| Car-System | `esp32` | CS | Zentrale mit ESP32 | 284 |
| Schaufelradbagger | `esp32` | SRB | eigener ESP32, Akku | 285 |

Die Drehscheibe hat ihr eigenes Kapitel und ihren eigenen Abschnitt `turntables`.

**Platinen im Beispiel** (zusätzlich zu denen aus `config.example.json`):

| Board | Adresse | Wofür |
| --- | --- | --- |
| `pwm1` PCA9685 | 0x40 | Weichen (Kanal 0, 1), Schranken 2–3, Tore 4–7, Drehkran 8–9, Kettenkarussell 10, Portaldrehkran 11–12, Standseilbahn 13, Riesenrad 14, Seilbahn 15 |
| `pwm2` PCA9685 | 0x41 | Brückenkran: Drehkatze 0, Winde 1; Portalkran Winde 2; Hafenkran 3–4; Bekohlungskran 5–6 |
| `pwm3` PCA9685, 1000 Hz | 0x42 | Gleichstrommotoren: Förderband 0–1; Haftmagnete Portalkran 2, Hafenkran 3, Bekohlung 4 (je ein Logic-Level-MOSFET mit Freilaufdiode) |
| `mcp2` MCP23017 | 0x21 | Schiebebühne A0–A4, Klappbrücke B0–B5 |
| `mcp3` MCP23017 | 0x22 | Portaldrehkran A0–A4, Brückenkran fahren B0–B4 |
| `mcp4` MCP23017 | 0x23 | Laufkatze A0–A4, Bahnübergang LEDs A5–A6, Kontakte A7/B6/B7, Ampel B0–B5 |
| `mcp5` MCP23017 | 0x24 | Portalkran fahren A0–A4, Katze B0–B4; Hafenkran fahren A5–A7, B5, Hall B6 |
| `pi` GPIO | – | Endschalter Seilbahnen 20, 21, 23, 24; Leuchtturm 18 |

Die Adressen der Platinen stellt man mit den Lötbrücken A0–A2 ein. Servos und Motoren bekommen ein eigenes 5-V-Netzteil an V+ der PCA9685 (MG996R: mindestens 3 A), Masse gemeinsam mit dem Pi.

## Bedienen

Jedes Gerät zeigt seinen Zustand und passende Tasten. Tasten mit gestricheltem Rand (Browser) oder dem Hinweis „gedrückt halten“ (Qt) wirken nur, solange man sie drückt: die Oberfläche wiederholt den Befehl alle 0,3 s und schickt beim Loslassen „Halt“. Das gilt für das Tippen von Achsen, die Seilwinden und das Fahren des Baggers.

**Märklin-App, MS2, CS3, Rocrail:** Jedes Gerät hat unter `addresses` seine Magnetartikel. Zu jeder Adresse gehören zwei Aktionen, für rot und für grün:

```json
"addresses": { "243": ["goto:zu", "goto:auf"] }
```

Eine Aktion ist ein Text `aktion` oder `aktion:wert` oder ein Objekt mit weiteren Angaben, zum Beispiel `{"action": "run", "value": 1.0, "speed": -35}`. `null` heißt: diese Taste tut nichts.

**Aus anderen Programmen** über die WebSocket-API (siehe API.md):

```json
{ "cmd": "accessory", "id": "KB", "action": "goto", "value": "auf" }
```

## Schrittmotor-Achse (`stepper_axis`)

Für alles, was mit einem 28BYJ-48 an einer ULN2003-Platine geradeaus fährt oder schwenkt: Schiebebühne, Klappbrücke, Kranfahrwerke und Laufkatzen. Ein Hall-Sensor A3144 am unteren Ende der Bahn ist der Bezugspunkt, ausgelöst von einem Magneten 3 × 2 mm am Schlitten (Südpol zum Sensor). Nach dem Start fährt die Achse langsam dorthin (Referenzfahrt).

```json
{ "id": "SBU", "name": "Schiebebühne", "type": "stepper_axis",
  "coils": ["mcp2:A0", "mcp2:A1", "mcp2:A2", "mcp2:A3"], "hall": "mcp2:A4",
  "unit": "mm", "units_per_rev": 40.0, "zero": 0.0, "min": 0.0, "max": 240.0, "backlash": 0.5,
  "positions": { "1": 0.0, "2": 77.5, "3": 155.0, "4": 232.5 },
  "address_mode": "7686", "address": 257 }
```

- `units_per_rev`: Weg je Motorumdrehung. GT2-Riemenscheibe mit 20 Zähnen: 40 mm. Ritzel 12 Z. auf Zahnsegment 40 Z.: 108°.
- `zero`: Wert am Hall-Sensor. `min` und `max` sind Software-Endlagen; weiter fährt die Achse nie.
- `positions`: benannte Ziele. Zum Einmessen die Achse mit − / + an die Stelle tippen und `{"cmd": "accessory", "id": "SBU", "action": "teach", "value": "5"}` schicken. Die Lage wird in `config.json` gespeichert.
- `backlash`: Riemen- und Getriebespiel. Ziele werden immer von unten angefahren, aber nie unter `min`. Bei der Klappbrücke 0.
- `release_output`: `{"output": "mcp2:B5", "at": "zu"}` schaltet einen Ausgang nur ein, wenn die Achse genau dort steht. Bei der Klappbrücke ist das das Fahrstrom-Relais der Gleise vor der Brücke.
- `address_mode: "7686"`: Magnetartikel ab `address` wie bei der Märklin-Drehscheibe (Halt, Referenz, Schritt, Gleis 1, 2 …).
- Aktionen: `home`, `goto` (Name oder Zahl), `move` (relativ, z. B. `move:20`), `next`, `prev`, `jog` (Tippen), `stop`, `teach`.
- Die Spulen dürfen an einem MCP23017 hängen: TiRail schreibt alle vier in einem Zugriff. Für die volle Geschwindigkeit sind GPIO-Pins etwas besser.

## Servos (`servo`)

Ein oder mehrere Servos, die gemeinsam zwischen benannten Stellungen fahren.

```json
{ "id": "LT1", "name": "Lokschuppentor 1", "type": "servo", "board": "pwm1", "channels": [4, 5],
  "poses": { "zu": [817, 2083], "auf": [1767, 1133] }, "move_ms": 4000, "stagger_ms": 800,
  "addresses": { "241": ["pose:zu", "pose:auf"] } }
```

- `poses`: Impuls in µs je Servo. Eine einzelne Zahl gilt für alle Servos.
- `stagger_ms`: Versatz je weiterem Servo. Beim Öffnen startet der zweite Torflügel später, beim Schließen früher.
- `bounce`: leichtes Nachwippen am Ende, z. B. 0.15 für Schrankenbäume.
- `range` und `jog_us`: erlaubter Bereich und Schrittweite für ◀ / ▶ (Schwenken eines Krans).
- `default`: Stellung beim Start. Nach jeder Bewegung schaltet TiRail den Impuls ab (`detach`), damit die Servos nicht brummen.
- **Einmessen:** `{"cmd": "accessory", "id": "LT1", "action": "us", "value": 1500}` fährt alle Servos des Geräts auf einen Impuls. So die Werte für zu und auf suchen und in `poses` eintragen.

## Dauerläufer (`motor`)

360°-Servos (FS90R, MG996R 360) oder Gleichstrommotoren an einem Motortreiber, mit sanftem An- und Auslaufen.

```json
{ "id": "KK-M", "type": "motor", "drive": "servo360", "board": "pwm1", "channel": 10,
  "ramp_s": 9.0, "on_speed": 90 }
{ "id": "STB-B", "type": "motor", "drive": "pwm", "outputs": ["pwm3:0", "pwm3:1"],
  "ramp_s": 3.0, "on_speed": 60 }
```

- `drive: "servo360"`: `neutral_us` (1500) und `span_us` (500); `trim_us`, falls der Servo im Stand kriecht. Im Stand wird der Impuls abgeschaltet.
- `drive: "pwm"`: zwei PWM-Ausgänge an DRV8833 oder L9110S (vorwärts = erster Ausgang). Für die PCA9685 dafür eine eigene Platine mit `"freq": 1000` nehmen, GPIO-Pins des Pi gehen auch (`"pi:12"`).
- `ramp_s`: Zeit von 0 auf 100 %. `max_on_s` schaltet nach dieser Zeit ab.
- `controls`: `"slider"` (Schieberegler), `"onoff"` oder `"hold"` (▲ / ▼ halten, für Seilwinden; Beschriftung mit `hold_labels`).
- `bidirectional: true` erlaubt negative Werte (rückwärts).
- Aktionen: `speed` (in %), `on`, `off`, `toggle`, `run` (Sekunden mit `speed`), `stop` (sofort).

## Abläufe (`sequence`)

Eine Folge von Schritten, einmal oder als Schleife. Damit laufen Ampel, Karussellbetrieb, Ladespiele der Krane und Seilbahnen.

```json
{ "id": "KK", "name": "Kettenkarussell Betrieb", "type": "sequence", "loop": true,
  "steps": [ {"status": "Fahrt"}, {"accessory": "KK-M", "action": "speed", "value": 90}, {"wait": 40},
             {"status": "Auslauf"}, {"accessory": "KK-M", "action": "off"},
             {"status": "Einsteigen"}, {"wait": 15} ],
  "on_stop": [ {"accessory": "KK-M", "action": "off"} ] }
```

| Schritt | Wirkung |
| --- | --- |
| `{"set": {"mcp4:B0": 1}}` | Ausgänge schalten |
| `{"wait": 3}` | Sekunden warten |
| `{"accessory": "KK-M", "action": "speed", "value": 90}` | anderes Gerät bedienen und warten, bis es fertig ist (`"wait": false`: nur anstoßen) |
| `{"cmd": {"cmd": "turnout", "id": "W1", "state": "turn"}}` | beliebiger TiRail-Befehl, auch Loks fahren |
| `{"wait_sensor": "SB-TAL2", "timeout": 25}` | auf einen Melder warten (Liste: einer davon genügt); ohne Meldung hält der Ablauf an |
| `{"repeat": 3, "steps": [ … ]}` | Teilfolge wiederholen |
| `{"status": "Fahrt"}` | Text in der Oberfläche |

- `autostart: true` startet den Ablauf mit TiRail.
- `hours: ["05:00", "23:00"]` lässt ihn nur in dieser Zeit laufen; außerhalb startet `otherwise` (bei der Ampel das gelbe Blinklicht).
- `on_stop`: Schritte beim Anhalten, z. B. alle LEDs aus oder Motor stopp.

## Bahnübergang (`level_crossing`)

Der Bahnübergang arbeitet mit den Meldern von TiRail. Jede Fahrtrichtung hat einen Einschaltkontakt, am Übergang liegt der Ausschaltkontakt. Das können Reedkontakte (`kind: "contact"`) oder ein Gleisbesetztmelder sein.

```json
{ "id": "BU", "type": "level_crossing", "approach": ["BU-E1", "BU-E2"], "island": "BU-A",
  "lights": { "yellow": "mcp4:A5", "red": "mcp4:A6" }, "barrier": "BU-S",
  "yellow_s": 3, "prewarn_s": 4, "close_ms": 6000, "open_ms": 5000, "clear_s": 4, "lock_s": 8 }
```

Ablauf wie beim Vorbild: Einschaltkontakt → gelb (3 s) → rot → nach der Vorlaufzeit senken sich die Schranken. Erreicht der Zug den Ausschaltkontakt, öffnen die Schranken nach der Räumzeit, danach geht rot aus. Ist der Ausschaltkontakt ein Besetztmelder, öffnen sie erst, wenn er `clear_s` lang frei ist. Während der Sperrzeit `lock_s` schaltet der Gegenkontakt des ausfahrenden Zugs nicht wieder ein. Mit `monitor` lässt sich ein Überwachungssignal mitstellen: `{"signal": "S9", "closed": "Bü1", "open": "Bü0"}`. „Schließen“ in der Oberfläche schließt von Hand; dann bleibt der Übergang zu, bis man „Öffnen“ drückt.

## Leuchtturm (`beacon`)

WS2812-Ring mit 8 LEDs in der Laterne, Daten an GPIO 18 über 330 Ω. Kennungen: `dreh` (Drehfeuer), `blz` (Blitz), `fl2` (Gruppenblitz), `fest`. Dazu `period`, `color`, `brightness`. Die Bibliothek braucht Root-Rechte:

```sh
sudo pip install rpi_ws281x adafruit-circuitpython-neopixel --break-system-packages
```

Fehlt sie, meldet TiRail das und simuliert den Leuchtturm.

## Geräte im WLAN (`esp32`)

Schaufelradbagger, Containerbrücke und Car-System-Zentrale haben einen eigenen ESP32 mit Bedienseite. TiRail fragt alle 2 s ihren Zustand ab (`/status`) und schickt die Befehle über dieselbe HTTP-Schnittstelle.

```json
{ "id": "SRB", "name": "Schaufelradbagger", "type": "esp32", "profile": "bagger", "host": "bagger.local" }
```

- `profile`: `bagger`, `containerbruecke`, `carsystem` oder `generic` (eigene Tasten mit `buttons`).
- Damit der Pi die Geräte erreicht, müssen sie im selben WLAN sein: in den Sketches `WLAN_SSID` und `WLAN_PASS` eintragen. Das eigene Netz des ESP32 bleibt zusätzlich bestehen. Die Namen `bagger.local`, `containerbruecke.local` und `carsystem.local` kommen über mDNS; geht das im Heimnetz nicht, die IP-Adresse eintragen (steht im seriellen Monitor).
- **Car-System:** Im Heimnetz bestimmt der Router den Funkkanal, auch für ESP-NOW zu den Fahrzeugen. Im Router einen festen Kanal einstellen und denselben als `CS_KANAL` in `carsystem_protokoll.h` eintragen. Die Zentrale meldet im seriellen Monitor, wenn die Kanäle nicht passen.
- **Bagger:** Fahren geht nur, solange die Taste gedrückt ist. Kommt 1 s lang kein Befehl, hält der Bagger von selbst an (Totmann im Sketch).
- **Portalhubwagen (Car-System):** Er meldet sich bei der Car-System-Zentrale als eigene Fahrzeugart. TiRail zeigt für ihn zusätzlich „Heben“, „Senken“ und den Haftmagneten. Braucht die Zentrale mit dem Protokoll ab TiH0 v1.4 (Felder `art` und `kran`); ältere Fahrzeuge laufen unverändert weiter.
- **Containerbrücke:** Positionen P1–P6 werden auf ihrer eigenen Bedienseite gespeichert. Die Umschlag-Tasten in TiRail stellt man mit `transfers` ein, z. B. `[[1, 2], [2, 1]]`.

## Ohne TiRail

Die Einzelskripte in `TiH0/steuerung` gibt es weiterhin für den Betrieb ohne TiRail. Sie haben teilweise andere Magnetartikel-Adressen als das Beispiel hier; maßgeblich in TiRail ist `addresses` in `config.json`. Beide gleichzeitig an derselben Hardware zu betreiben geht nicht.
