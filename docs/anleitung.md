---
title: "TiRail"
subtitle: "Anleitung für Programm und Anlagenaufbau"
author: "Taxis Instruments"
lang: de-DE
---

# Überblick

TiRail macht einen Raspberry Pi zur Zentrale einer Märklin-Anlage. Er steuert fünf Bereiche:

- Über die Gleisbox 60116 fährt er die Delta-Loks.
- Über Servos stellt er die Weichen.
- Über I2C-Bausteine schaltet er Signale, Lampen und Relais.
- Über Optokoppler und Reedkontakte liest er die Gleisbesetztmeldung.
- Die Oberfläche läuft im Browser und im Qt-Programm.

Programme wie Rocrail können gleichzeitig über can2lan mitfahren.

![Aufbau einer TiRail-Anlage](img/architektur.svg)

# Stückliste

Für eine kleine Anlage reichen ein Pi mit CAN-HAT, die Gleisbox und je ein Baustein pro Ausgabeart.

| Bauteil | Wofür | Hinweis |
| --- | --- | --- |
| Raspberry Pi 4 oder 5 | Server, Oberfläche | Raspberry Pi OS, Python ≥ 3.10 |
| RS485/CAN-HAT (MCP2515) | Verbindung zur Gleisbox | Quarz prüfen (8 oder 12 MHz), 120-Ω-Abschluss einschalten |
| Märklin Gleisbox 60116 + Schaltnetzteil | Gleisspannung, Loksteuerung | Max. 1,9 A am Gleis |
| Kabel mit MS2-Stecker | CAN zur Gleisbox | z. B. aufgeschnittenes MS2-Verlängerungskabel |
| PCA9685-Modul (16 Kanäle) | Servos für Weichen | I2C-Adresse ab 0x40, eigene 5-V-Versorgung für Servos |
| Servos SG90 oder MG90S | Weichen stellen | Pro Weiche ein Servo, dazu Federstahldraht ca. 0,8 mm |
| MCP23017-Modul | LED-Signale, Lampen, Melder-Eingänge | 16 Pins, Adresse 0x20–0x27 |
| PCF8574-Relaismodul | Beleuchtung, Entkuppler, Gleisabschnitte | 8 Relais, meist aktiv LOW → `"invert": true` |
| Netzteil 5 V, mind. 3 A | Servos und Relaisspulen | Getrennt vom Pi-Netzteil, GND verbinden |
| Optokoppler PC817, Dioden 1N4148, Widerstände | Besetztmelder | Siehe Kapitel Gleisbesetztmeldung |
| Reedkontakte + Neodym-Magnete 6 × 3 mm (N42/N45) | Kontaktmelder, Blöcke | Reed zwischen die Schwellen, Magnet unter Lok oder Wagen, beide seitlich versetzt |
| ULN2803 (optional) | LED-Streifen, 12-V-Lampen | 8 Darlington-Ausgänge, schaltet gegen GND |
| Schrittmotor 28BYJ-48 + ULN2003-Platine (optional) | Drehscheibe | Set für ca. 3 €, dazu Hall-Sensor A3144, Magnet 3 × 2 mm (N35/N42, Südpol zum Sensor), 10 kΩ, Kugellager 623ZZ |

# Raspberry Pi vorbereiten und TiRail installieren

CAN und I2C werden in der Boot-Konfiguration eingeschaltet. Danach installierst du TiRail aus dem Paket oder aus dem Git-Repository.

**CAN und I2C einschalten**

1. In `/boot/firmware/config.txt` eintragen und neu starten:

    ```
    dtparam=spi=on
    dtparam=i2c_arm=on
    dtoverlay=mcp2515-can0,oscillator=12000000,interrupt=25
    ```

2. Prüfen, ob alles da ist:
    - `ip link show can0` muss das Interface zeigen.
    - `i2cdetect -y 1` (Paket `i2c-tools`) muss die Adressen deiner Boards zeigen, z. B. 20, 27, 40.

**Variante A: Debian-Paket (empfohlen)**

Unter „Releases“ im Repository liegen fertige Pakete: `tirail_<Version>_arm64.deb` für Raspberry Pi OS 64 Bit und `tirail_<Version>_amd64.deb` für einen Linux-PC. TiRail ist reines Python, der Inhalt beider Pakete ist gleich.

```bash
sudo apt install ./tirail_0.2.1_arm64.deb
sudo nano /etc/tirail/config.json          # Boards, Loks, Weichen … eintragen
sudo systemctl enable --now tirail-can0 tirail
```

| Was | Wo |
| --- | --- |
| Programm | `/usr/lib/tirail` |
| Konfiguration | `/etc/tirail/config.json` (wird bei der Installation angelegt) |
| Zustand, Gleisbild | `/var/lib/tirail` |
| Dienste | `tirail.service` (Server), `tirail-can0.service` (CAN mit 250 kbit/s) |
| Befehle | `tirail-server` (Server), `tirail` (Qt-Oberfläche, auch im Startmenü) |

Das Paket legt den Systembenutzer `tirail` an und trägt ihn in die Gruppen `i2c`, `gpio` und `spi` ein, soweit es sie gibt. Die Qt-Oberfläche braucht die Pakete `python3-pyqt6` und `python3-pyqt6.qtwebsockets`; `apt` installiert sie als Empfehlung mit.

**Variante B: aus dem Git-Repository**

```bash
git clone https://github.com/franzhefekranz/tirail ~/tirail
cd ~/tirail
cp config.example.json config.json
python3 -m server --sim -v                 # erst ohne Hardware testen
```

Als Dienst einrichten:

```bash
sudo usermod -aG i2c,gpio $USER
sudo cp systemd/can0-up.service systemd/tirail.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now can0-up tirail
journalctl -u tirail -f
```

In `tirail.service` Benutzer und Pfad anpassen, wenn sie nicht `pi` bzw. `/home/pi/tirail` sind.

**Windows (portabel)**

`TiRail-<Version>-windows-x64.zip` entpacken. Ein Installer ist nicht nötig.

- `TiRail.exe` ist die Qt-Oberfläche. Oben die Adresse des Pi eintragen, z. B. `raspberrypi.local:8080`.
- `TiRail-Server.exe` ist der Server zum Ausprobieren. Unter Windows gibt es kein SocketCAN und keinen I2C-Bus, darum läuft er dort immer im Simulationsmodus. Die `config.json` entsteht neben der EXE.

Pi, Gleisbox, Servo-Netzteil und alle Module brauchen eine gemeinsame Masse. Die Gleisspannung selbst darf nie direkt an den Pi.

# Gleisbox und Delta-Loks anschließen

Die Gleisbox hängt mit drei Adern am CAN-HAT: CAN-H, CAN-L und GND. Der Pi ersetzt damit die Mobile Station. Die Steuerbefehle laufen nach Märklins CAN-Protokoll für die Kommunikation zwischen Bedienteil und Gleisformat-Prozessor.

## Buchse, Stecker und Pinbelegung

Die 60116 hat zwei 10-polige Mini-DIN-Buchsen für Mobile Stations. Die rechte Buchse ist für das Schaltnetzteil reserviert. TiRail belegt eine der beiden MS2-Buchsen, an der anderen kann weiter eine MS2 hängen.

| Pin | Signal | Anschließen? |
| --- | --- | --- |
| 1 | Versorgung für die MS2 (+, ca. 18 V) | **nein**, gut isolieren |
| 2 | Masse (GND) | ja, an GND des CAN-HAT bzw. des Pi |
| 4 | CAN-H | ja, an H des CAN-HAT |
| 8 | CAN-L | ja, an L des CAN-HAT |
| 3, 5–7, 9, 10 | nicht belegt bzw. nicht nötig | nein |

Lage der Pins: Für den 10-poligen Märklin-Stecker gibt es keine verlässlich veröffentlichte Zeichnung, und Stecker- und Buchsenansicht sind spiegelverkehrt. Verlass dich deshalb nicht auf eine Skizze, sondern miss nach: Bei eingeschalteter Gleisbox liegt zwischen Pin 1 (+) und Pin 2 (GND) die Versorgungsspannung von etwa 18 V, CAN-H und CAN-L zeigen gegen GND je etwa 2,5 V. Mit dem Ersatzkabel E146781 brauchst du die Pin-Lage gar nicht (siehe unten).

![Schaltplan: CAN-Verbindung zur Gleisbox mit Pinbelegung](img/sch_can_gleisbox.svg)

**Woher bekommst du den Stecker?**

| Möglichkeit | Vorteil | Nachteil |
| --- | --- | --- |
| MS2-Ersatzkabel von Märklin („Kabel m. Stecker u. Zugentlastung“, E146781) | passt sicher, Zugentlastung dabei | über den Märklin-Ersatzteilservice bestellen |
| Altes MS2-Verlängerungskabel aufschneiden | schnell, günstig | Aderfarben vorher durchmessen |
| 10-poliger Mini-DIN-Stecker zum Selbstlöten | frei wählbare Kabellänge | sehr enge Lötstellen |
| Litzen innen an die Buchse der Gleisbox löten und eine eigene Buchse (z. B. Sub-D) ins Gehäuse setzen | robuste, steckbare Verbindung | Gehäuse öffnen, Garantie erlischt |

**Ersatzkabel E146781: Adern bestimmen**

Das E146781 ist das Ersatzkabel der MS2 (60653, 60657, Trix 66955): am einen Ende der 10-polige Stecker mit Zugentlastung, am anderen ein kleiner 4-poliger Stecker für die MS2-Platine. Es hat nur **vier Adern**, genau die vier belegten Pins 1, 2, 4 und 8. Märklin veröffentlicht keine Farbtabelle, und die Angaben in Foren widersprechen sich. Die Adern lassen sich aber ohne Pin-Skizze eindeutig bestimmen:

1. Den kleinen Stecker abschneiden (oder die Adern herausziehen: die weißen Rastnasen am Stecker vorsichtig anheben) und die vier Adern abisolieren. Die Enden dürfen sich nicht berühren.
2. Den 10-poligen Stecker in die linke oder mittlere MS2-Buchse der Gleisbox stecken und die Gleisbox einschalten.
3. Multimeter auf Gleichspannung. Das Adernpaar suchen, zwischen dem etwa 18 V liegen. Zeigt das Messgerät +18 V, liegt die rote Spitze an **Pin 1 (Versorgung)** und die schwarze an **Pin 2 (GND)**. Die Ader von Pin 1 sofort isolieren, sie kommt nie an den HAT.
4. Die beiden übrigen Adern sind CAN-H und CAN-L. Gegen GND zeigen beide etwa 2,5 V. Welche welche ist, findest du am einfachsten durch Ausprobieren: anschließen und TiRail starten.
5. Die Farben mit der Tabelle vergleichen.

| Pin | Signal | Aderfarbe (an einem E146781 gemessen und an Gleisbox 60116, SW 1.70, im Betrieb bestätigt, 01/2027) |
| --- | --- | --- |
| 1 | Versorgung +18 V, nicht anschließen | rot |
| 2 | GND | schwarz |
| 4 | CAN-H | orange |
| 8 | CAN-L | braun |

Märklin kann die Farben ändern. Prüf bei deinem Kabel zumindest, dass rot gegen schwarz etwa +18 V zeigt, bevor du anklemmst.

Sind CAN-H und CAN-L vertauscht, geht nichts kaputt: Es kommt nur keine Verbindung zustande. Dann die beiden Adern am HAT tauschen.

**Kabel**

- CAN-H und CAN-L als verdrilltes Paar führen, z. B. ein Adernpaar aus einem Netzwerkkabel. GND auf einer dritten Ader.
- Bei 250 kbit/s sind einige Meter problemlos. Halte das Kabel trotzdem kurz und lege es nicht direkt neben Gleis- oder Lichtleitungen.
- Wer eine steckbare Verbindung am Pi möchte, nimmt eine 9-polige Sub-D-Buchse mit der üblichen CAN-Belegung (Pin 7 = CAN-H, Pin 2 = CAN-L, Pin 3 = GND). Dann passen auch handelsübliche USB-CAN-Adapter.

**Am CAN-HAT**

- CAN-H an die Klemme **H**, CAN-L an die Klemme **L**.
- GND an die GND-Klemme des HAT. Hat der HAT keine, nimmst du einen GND-Pin der Stiftleiste (z. B. Pin 6).
- Den 120-Ω-Abschlusswiderstand am HAT einschalten (Jumper), weil der Pi ein Busende ist.
- Kontrolle bei ausgeschalteter Anlage: Zwischen CAN-H und CAN-L misst du etwa 60 Ω, wenn beide Busenden abgeschlossen sind, und etwa 120 Ω, wenn nur eines abgeschlossen ist. Beides funktioniert bei kurzen Kabeln.

**Test**

- `candump can0` (Paket `can-utils`) zeigt nach dem Start von TiRail alle 10 s einen Ping und die Antwort der Gleisbox.
- In der Oberfläche steht dann unten „Gleisbox (SW x.y)“.
- Kommt nichts an, sind meist CAN-H und CAN-L vertauscht oder der Quarzwert im Overlay ist falsch.
- **Gleisbox ohne MS2:** Nach dem Einschalten läuft in der Gleisbox nur der Bootloader. Sie bestätigt dann zwar jede CAN-Nachricht (`ip link` zeigt `ERROR-ACTIVE`), antwortet aber weder auf Ping noch auf „Gleis ein“. Sonst startet die MS2 ihre Software mit dem Bootloader-Befehl 0x1B / 0x11. TiRail ab Version 0.2.1 sendet ihn selbst: beim Start und so lange, bis sich die Gleisbox meldet (Protokoll: „Gerät gefunden“). Ältere Versionen: von Hand starten mit `cansend can0 00360301#` und danach `cansend can0 00360301#0000000011`.
- Diagnose in drei Stufen: `ip -details -statistics link show can0` zeigt `ERROR-PASSIVE` und keine TX-Pakete → Verdrahtung (Buchse, Adern, H/L vertauscht, GND). `ERROR-ACTIVE`, aber im Protokoll kein „Gerät gefunden“ → Gleisbox im Bootloader (siehe oben). „Gerät gefunden“, aber die Lok fährt nicht → Lokadresse oder Gleisanschluss.

**Delta-Loks anlegen** (Verwaltung → Loks … oder direkt in `config.json`):

```json
{ "id": "L1", "name": "BR 216", "address": 78, "protocol": "mm", "vmax": 1000,
  "functions": [ { "fn": 0, "name": "Licht" } ] }
```

Die Adresse steht in der Anleitung der Lok oder ergibt sich aus den Schaltern am Decoder. Typische Delta-Adressen sind 24, 60, 72 und 78. Delta-Decoder kennen meist nur Fahrstufen und Licht. Teste nach dem ersten Anlegen, ob der Richtungswechsel sauber ankommt.

# Weichen mit Servos

Jede Weiche bekommt ein Servo unter der Platte, das über einen Draht die Stellschwelle bewegt. TiRail fährt das Servo langsam um und schaltet es danach ab.

**Verdrahtung**

![Schaltplan: Weichenservo am PCA9685](img/sch_servo_pca9685.svg)

- PCA9685: VCC an 3,3 V des Pi, dazu GND, SDA und SCL an die I2C-Pins des Pi.
- Klemme V+ am PCA9685 an ein **eigenes** 5-V-Netzteil. Servos ziehen beim Anlaufen kurz mehrere hundert mA und würden den Pi sonst zum Absturz bringen. GND des Netzteils mit GND des Pi verbinden.
- Servo-Stecker auf Kanal 0–15 (braun/schwarz = GND, rot = V+, orange/gelb = Signal).

**Mechanik**

- Servo unter der Weiche mit einem Halter festschrauben, Ruderhorn quer zur Stellrichtung.
- Federstahldraht ca. 0,8 mm durch ein Loch in der Platte in die Stellschwelle führen. Der Draht federt etwas nach und drückt die Zunge sicher an.
- Beim C-Gleis den eingebauten Antrieb ausbauen oder die Mechanik freigängig machen, damit das Servo nicht gegen ihn arbeitet.

**Konfiguration**

```json
"boards": { "pwm1": { "type": "pca9685", "bus": 1, "address": "0x40" } },
"turnouts": [
  { "id": "W1", "name": "Einfahrt links", "board": "pwm1", "channel": 0,
    "straight_us": 1300, "turn_us": 1700, "move_ms": 800, "detach": true,
    "feedback_output": "mcp1:B7" }
]
```

- `straight_us` / `turn_us`: Impulslänge für die beiden Lagen, typisch 1000–2000 µs. Bei gespiegeltem Einbau die Werte tauschen.
- `move_ms`: Stellzeit. 500–1500 ms sieht vorbildnah aus.
- `detach`: Servo nach dem Stellen abschalten, damit es nicht brummt.
- `feedback_output` (optional): Ein Ausgang, der bei „Abzweig“ einschaltet, z. B. für eine Weichenlaterne oder eine Anzeige im Stellpult.

**Kalibrieren**

1. Im Qt-Client Verwaltung → Weichen … öffnen und die Weiche markieren.
2. Im Feld „µs“ in 10er-Schritten verstellen. Das Servo fährt live mit.
3. Den Wert, bei dem die Zunge gerade sicher anliegt, in „Gerade µs“ eintragen. Für den Abzweig genauso.
4. Mit „Gerade testen“ und „Abzweig testen“ prüfen, dann speichern.

Fahr das Servo nicht gegen den Anschlag. Ein blockiertes Servo wird heiß und zieht dauerhaft Strom, wenn `detach` aus ist.

# Signale

Ein Signal ist in TiRail eine Liste von Signalbildern. Jedes Bild setzt mehrere Ausgänge gleichzeitig. So lassen sich zwei-, drei- und mehrbegriffige Lichtsignale abbilden.

**LED-Signale direkt am MCP23017**

![Schaltplan: LED-Signal am MCP23017](img/sch_signal_mcp23017.svg)

- MCP23017 mit **3,3 V** versorgen, dann passen die I2C-Pegel zum Pi.
- Jede LED bekommt einen eigenen Vorwiderstand. Für ca. 5 mA an 3,3 V: rot/gelb 270 Ω, grün/weiß 100 Ω (je nach LED-Flussspannung anpassen).
- Ein Pin darf höchstens 25 mA liefern, der ganze Baustein über VDD 125 mA. Bei 16 LEDs à 5 mA bist du mit 80 mA auf der sicheren Seite.
- Signale mit **gemeinsamer Anode** (Plus) schalten gegen GND. Dann das Board mit `"invert": true` anlegen, damit „1“ auch „leuchtet“ heißt.

**Beispiel: Ausfahrsignal mit Hp0, Hp1, Hp2**

```json
"boards": { "mcp1": { "type": "mcp23017", "bus": 1, "address": "0x20" } },
"signals": [
  { "id": "S1", "name": "Ausfahrt Gleis 1", "default": "Hp0",
    "aspects": {
      "Hp0": { "mcp1:A0": 1, "mcp1:A1": 0, "mcp1:A2": 0 },
      "Hp1": { "mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 0 },
      "Hp2": { "mcp1:A0": 0, "mcp1:A1": 1, "mcp1:A2": 1 }
    } }
]
```

Dabei ist A0 = rot, A1 = grün und A2 = gelb. Im Qt-Client gibst du dasselbe kompakt ein: `Hp0 = mcp1:A0=1 mcp1:A1=0 mcp1:A2=0; Hp1 = …`. Die Namen der Signalbilder sind frei wählbar. Namen mit Hp0, Hp1, Hp2 oder Sh1 bekommen im Gleisbild automatisch die passende Farbe.

**Märklin-Lichtsignale und andere Signale mit 16 V**

- Diese Signale sind für Digitaldecoder oder 16 V gebaut und dürfen **nicht** an einen 3,3-V-Pin.
- **Variante 1:** ein Relais pro Signallicht (PCF8574-Relaiskarte), gespeist aus dem Lichttrafo.
- **Variante 2:** ein ULN2803, der gegen GND schaltet. Das passt, wenn das Signal eine gemeinsame Plus-Leitung hat und mit Gleichspannung betrieben werden kann.

**Formsignale mit Magnetspulen**

Formsignale brauchen nur einen kurzen Stellimpuls je Spule. Dafür setzt du am Signal `pulse_ms`. TiRail schaltet dann die Ausgänge des gewählten Signalbilds ein und nach der Impulszeit alle Spulen wieder aus.

```json
{ "id": "S3", "name": "Formsignal Einfahrt", "default": "Hp0", "pulse_ms": 400,
  "aspects": { "Hp0": { "rel1:2": 1 }, "Hp1": { "rel1:3": 1 } } }
```

# Gleisbesetztmeldung

Beim Märklin-Mittelleitergleis meldest du einen Abschnitt am einfachsten über die Masse: Eine Außenschiene wird isoliert, und jede Metallachse im Abschnitt verbindet sie mit der Gleismasse. TiRail liest die Eingänge zyklisch (Standard alle 20 ms), entprellt sie und färbt besetzte Abschnitte im Gleisbild rot.

## Optokoppler am isolierten Abschnitt

**Gleis vorbereiten**

- Beim K- und C-Gleis an beiden Enden des Abschnitts eine Außenschiene isolieren. So beschreibt es auch Uhlenbrock für seine Rückmelder (Anleitung 63330). Beim M-Gleis gibt es dafür Kontaktgleise.
- Die zweite Außenschiene bleibt durchgehend mit der Masse (braun) der Gleisbox verbunden.
- Gemeldet wird nur, was Metallachsen hat. Wagen mit Kunststoffrädern bleiben unsichtbar.

**Optokoppler-Schaltung pro Abschnitt** (typische Werte, vor dem Einbau mit einem Abschnitt testen)

![Schaltplan: Gleisbesetztmelder mit Optokoppler](img/sch_opto_melder.svg)

| Seite | Verbindung |
| --- | --- |
| Gleis | Mittelleiter/Gleisspannung (rot) → Widerstand 2,2 kΩ / 0,25 W → Anode der LED im PC817 |
| Gleis | Kathode der LED → isolierte Außenschiene |
| Gleis | Diode 1N4148 antiparallel zur LED (schützt sie bei der Gegenhalbwelle) |
| Pi | Kollektor des PC817 → Eingang am MCP23017, PCF8574 oder GPIO, dazu 10 kΩ nach 3,3 V |
| Pi | Emitter des PC817 → GND des Pi |

Steht eine Achse im Abschnitt, fließt über die Achse ein Strom von wenigen mA, und der Eingang geht auf LOW. Weil das Digitalsignal wechselt, pulst der Ausgang. Die Abfallverzögerung `off_ms` überbrückt das.

Der Optokoppler trennt Gleis und Pi galvanisch. Verbinde die Gleisspannung **nie** direkt mit einem Pin.

**Konfiguration**

```json
"sensor_poll_ms": 20,
"sensors": [
  { "id": "B1", "name": "Hauptgleis Bahnhof", "input": "mcp1:B4",
    "active_low": true, "on_ms": 0, "off_ms": 600 },
  { "id": "B2", "name": "Abstellgleis", "input": "pi:5", "active_low": true },
  { "id": "B3", "name": "Ausfahrt (Link S88)", "input": "s88:3", "off_ms": 300 }
]
```

- `input`: Ein Pin am MCP23017 (`mcp1:B4`), PCF8574 (`rel2:6`) oder GPIO (`pi:5`, BCM-Nummer). Alternativ `s88:<Kontakt>` für einen Märklin Link S88 am CAN-Bus der Gleisbox.
- `active_low`: true für die Optokoppler-Schaltung oben (besetzt = LOW).
- `on_ms`: Mindestdauer bis „besetzt“. 0 meldet sofort.
- `off_ms`: Abfallverzögerung bis „frei“. 400–800 ms überbrücken Kontaktaussetzer.

Im Gleisbild-Editor ordnest du die Gleiskacheln eines Abschnitts dem Melder zu (Feld „Melder“). Melder-Pins am MCP23017 bekommen automatisch den internen Pull-up. Für saubere Pegel empfiehlt sich trotzdem der externe 10-kΩ-Widerstand.

## Reedkontakte und Magnete

Ein Reedkontakt ist ein kleiner Glasröhrchen-Schalter, der schließt, wenn ein Magnet darüber fährt. Er ist potentialfrei und kommt deshalb ohne Optokoppler direkt zwischen Eingang und GND. Damit meldest du Zugspitzen, Zugenden und Durchfahrten, auch auf Gleisen ohne isolierte Abschnitte.

![Schaltplan: Reedkontakt als Melder](img/sch_reed.svg)

**Einbau**

- Den Reed zwischen zwei Schwellen legen, quer zur Fahrtrichtung, und leicht versenken. **Nicht in die Gleismitte**, sondern etwa 8–10 mm zu einer Schiene hin versetzt. Er darf nicht am Mittelleiter oder an den Schleifern anstoßen.
- Einen Neodym-Magneten unter die Lok oder unter den letzten Wagen kleben, **auf derselben Seite versetzt** wie der Reed. Mit Sekundenkleber oder 2K-Kleber, nicht bohren. Abstand halten zum Schleifer und zum Motor.
- Warum nicht mittig: Die Punktkontakte des C-Gleises sind vermutlich aus Stahl. Ein starker Magnet direkt darüber wird angezogen und klappert. Einmal mit dem Magneten an einem Gleisstück ausprobieren.
- Welcher Magnet: Scheibe **6 × 3 mm, N42 oder N45, axial magnetisiert**, wenn der Reed unter der C-Gleis-Bettung liegt (etwa 5–8 mm Abstand zum Lokboden). Liegt der Reed direkt unter den Schwellen, reicht 5 × 2 mm. Der Reed reagiert auf beide Pole.
- Ein Magnet pro Lok; ein zweiter unter dem letzten Wagen, wenn der Block erst mit dem Zugende frei werden soll (`clear_by`). Bei `toggle_by` dagegen genau ein Magnet pro Zug.
- Liegt die Scheibe flach über dem Reed, schließt er manchmal zweimal kurz hintereinander. Die Haltezeit `off_ms` des Melders (z. B. 300 ms) fasst das zu einer Meldung zusammen.
- Erst ausprobieren: Den Zug langsam und schnell überfahren lassen und im Protokoll prüfen, ob jedes Mal „Kontakt … ausgelöst“ erscheint.
- Mehrere Reeds dürfen parallel am selben Eingang hängen.

**Kurze Impulse gehen nicht verloren.** Ein schneller Zug schließt den Reed nur für wenige Millisekunden. TiRail stellt den Eingang deshalb auf Festhalten:

- Am **MCP23017** speichert der Chip den Pegel beim ersten Wechsel im Interrupt-Capture-Register, bis TiRail ihn liest.
- Am **GPIO** des Pi meldet ein Flanken-Interrupt den Impuls.
- Am **PCF8574** gibt es kein Festhalten. Hier `sensor_poll_ms` auf 5 setzen oder den Reed lieber an einen MCP23017 hängen.

**Kontakte konfigurieren** (`kind: contact`)

```json
{ "id": "R1", "name": "Reed Einfahrt Strecke", "kind": "contact",
  "input": "mcp1:B6", "active_low": true, "hold_ms": 1000 }
```

`hold_ms` legt fest, wie lange ein ausgelöster Kontakt in der Oberfläche als „ausgelöst“ (gelb) sichtbar bleibt.

**Abschnitte über Reedkontakte besetzen** (`kind: block`)

Ein Block hat keinen eigenen Eingang. Er wird von Kontakten besetzt und wieder frei gemeldet:

```json
{ "id": "K1", "name": "Streckenblock", "kind": "block", "toggle_by": ["R1", "R2"] }
```

- `set_by`: diese Kontakte melden den Block besetzt, z. B. der Reed an der Einfahrt.
- `clear_by`: diese Kontakte melden ihn frei, z. B. der Reed an der Ausfahrt. Liegt der Magnet unter dem letzten Wagen, ist der Block erst frei, wenn der ganze Zug draußen ist.
- `toggle_by`: jeder Kontakt schaltet um. Mit einem Reed an jedem Ende funktioniert das in beiden Fahrtrichtungen, solange immer nur ein Zug mit genau einem Magneten im Block ist.
- Der Zustand eines Blocks bleibt über einen Neustart erhalten. Stimmt er nicht, korrigierst du ihn in der Oberfläche mit „Freigeben“ bzw. „Besetzen“.

Gleiskacheln im Gleisbild ordnest du einem Block genauso zu wie einem Optokoppler-Melder.

## Fertige Rückmelder

**Fertige Alternative:** Handelsübliche s88-Rückmelder für das Mittelleitergleis arbeiten nach demselben Prinzip, viele davon mit Optokopplern. Ein Märklin Link S88 meldet über den CAN-Bus und wird in TiRail mit `s88:<Kontakt>` eingebunden. Rocrail sieht dieselben Meldungen über can2lan.

# Beleuchtung und sonstige Ausgänge

Alles, was nur ein oder aus kennt, legst du in TiRail als **Schalter** an. Welcher Baustein passt, hängt von Spannung und Strom des Verbrauchers ab.

| Verbraucher | Baustein | Beispiel-Ausgang |
| --- | --- | --- |
| Einzelne LEDs (Haus, Laterne mit LED) | MCP23017-Pin + Vorwiderstand | `mcp1:B0` |
| LED-Streifen 12 V, viele LEDs | ULN2803 am MCP23017 oder GPIO | `mcp1:B1` |
| Glühlampen, Märklin-Beleuchtung 16 V | PCF8574-Relaiskarte | `rel1:0` |
| Gleisabschnitt stromlos schalten | Relais in der roten Zuleitung des Abschnitts | `rel1:1` |
| Entkupplungsgleis | Relais, nur als Impuls | `rel1:4` |
| Große Lasten, 230 V | nicht über diese Anleitung, nur mit Fachkraft | – |

**PCF8574-Relaiskarte anschließen**

![Schaltplan: Beleuchtung und Entkupplungsgleis an der PCF8574-Relaiskarte](img/sch_relais_pcf8574.svg)

- PCF8574 mit 3,3 V versorgen (I2C-Pegel). Die meisten Karten haben eine eigene Versorgung für die Relaisspulen (JD-VCC) mit 5 V. Den Jumper so setzen, wie es die Karte beschreibt.
- Die Relais schalten meist bei LOW, darum `"invert": true`.
- Die Adresse mit den Jumpern A0–A2 einstellen. Sie darf nicht mit einem MCP23017 auf demselben Bus kollidieren, denn beide nutzen 0x20–0x27. Ein PCF8574A liegt bei 0x38–0x3F.

```json
"boards": {
  "rel1": { "type": "pcf8574", "bus": 1, "address": "0x27", "invert": true },
  "pi":   { "type": "gpio" }
},
"switches": [
  { "id": "SW1", "name": "Bahnhofsbeleuchtung", "output": "rel1:0" },
  { "id": "SW2", "name": "Abstellgleis 3 stromlos", "output": "rel1:1" },
  { "id": "SW3", "name": "Entkupplungsgleis Gleis 2", "output": "rel1:4", "pulse_ms": 800 },
  { "id": "SW4", "name": "Rauchgenerator", "output": "mcp1:B2", "max_on_s": 120 },
  { "id": "SW5", "name": "Straßenlaternen (LED)", "output": "pi:23" }
]
```

- `pulse_ms`: Der Schalter gibt nur einen Impuls dieser Länge. In der Oberfläche heißt der Knopf dann „Auslösen“.
- `max_on_s`: Ein Dauer-Schalter schaltet sich nach dieser Zeit selbst ab, als Sicherheit gegen Vergessen.
- Impuls-Schalter werden nach einem Neustart nie wieder eingeschaltet.

**Abschnitt stromlos schalten:** Den Mittelleiter des Abschnitts an beiden Enden isolieren und die rote Zuleitung über den Schließer des Relais führen. Eine Lok darin bleibt dann stehen, auch wenn sie Fahrbefehle bekommt.

**Entkupplungsgleis:** Die Spule darf nur kurz Strom bekommen. Märklin gibt für das Entkupplungsgleis eine Schaltzeit unter 25 s an. Mit `pulse_ms` (z. B. 800) bist du weit darunter.

# Drehscheibe

TiRail steuert eine Drehscheibe mit Schrittmotor direkt über vier GPIO-Pins. Die Laserteile dafür (Grube, Bühne, Antrieb mit Zahnrädern, Kugellager und Sensorhalter, passend zum Märklin C-Gleis) gibt es im Repository [TiH0](https://github.com/franzhefekranz/TiH0), Modell `Drehscheibe_Ringlokschuppen`. Dort stehen auch Stückliste und Einbau.

![Schaltplan: Drehscheibe mit Schrittmotor und Hall-Sensor](img/sch_drehscheibe.svg)

**Mechanik in Kürze**

- Schrittmotor 28BYJ-48 (5 V) mit Ritzel 12 Z. auf Zahnrad 40 Z. am Königszapfen: rund 13 600 Halbschritte je Bühnenumdrehung, am Bühnenende etwa 0,06 mm je Schritt.
- Nullpunkt: Magnet im Zahnrad über dem Hall-Sensor. Nach dem Start fährt die Bühne einmal langsam dorthin (Referenzfahrt).
- Magnet für den Hall-Sensor: Scheibe **3 × 2 mm, N35 oder N42**, 2–4 mm vor der beschrifteten Seite des A3144. Der A3144 reagiert **nur auf den Südpol**. Kommt keine Meldung, die Scheibe umdrehen. Die Pole vor dem Einkleben mit Filzstift markieren und bei allen Achsen dieselbe Seite zum Sensor kleben.
- Das Bühnengleis bekommt seinen Strom über eine flexible Litze durch den Grubenboden. TiRail dreht die Bühne deshalb nie mehr als eine Umdrehung (`cable_min_deg` bis `cable_min_deg` + 360°). Beim Märklin-Dreileitersystem gibt es beim Wenden keinen Kurzschluss, Trennstellen sind nicht nötig.
- Das Getriebe des Motors hat etwas Spiel. TiRail fährt jedes Ziel deshalb immer aus derselben Richtung an (`backlash_deg`).
- Im Stillstand ist der Motor stromlos, das Getriebe hält die Bühne.

**Konfiguration** (`turntables` in `config.json`)

```json
{ "id": "D1", "name": "Drehscheibe Bw",
  "coils": ["pi:5", "pi:12", "pi:13", "pi:19"], "hall": "pi:26", "hall_active_low": true,
  "motor_halfsteps": 4076, "gear": [12, 40], "step_ms": 2.5, "backlash_deg": 1.5,
  "zero_deg": 0.0, "cable_min_deg": -90.0,
  "tracks": { "1": 90.0, "2": 75.0, "3": 105.0 },
  "address": 225, "home_on_start": true }
```

- `coils`: IN1 bis IN4 der ULN2003-Platine. Am besten GPIO-Pins, weil sie schnell genug für die Schrittfolge sind. Läuft der Motor falsch herum, `"reverse": true` setzen.
- `tracks`: Gleisnummer → Winkel in Grad. Die Bühne fluchtet bei diesem Winkel und bei +180°; TiRail nimmt jeweils den kürzeren Weg.
- `address`: erste Magnetartikel-Adresse wie bei der Märklin-Drehscheibe 7686 (siehe unten). Weglassen, wenn die Drehscheibe nur über TiRail bedient wird.
- `step_ms`: Zeit je Halbschritt bei voller Fahrt. 2,5 ms ergeben etwa 34 s je Umdrehung, das wirkt vorbildnah.

**Einmessen:** In der Oberfläche unter „Weichen & Signale“ → „Drehscheibe“ mit ◀ / ▶ oder dem Befehl `turntable` mit `action: "jog"` die Bühne an ein Gleis fahren, dann `turntable_teach` mit der Gleisnummer schicken. Der Winkel wird in `config.json` gespeichert.

**Bedienen über Märklin-App, MS2 oder Rocrail:** Magnetartikel-Befehle an die Adressen ab `address` steuern die Drehscheibe wie eine 7686:

| Adresse | rot | grün |
| --- | --- | --- |
| 225 | End (Halt) | Input (ohne Funktion) |
| 226 | Clear (Referenzfahrt) | Turn (180° wenden) |
| 227 | Step links | Step rechts |
| 228 | Drehrichtung links | Drehrichtung rechts |
| 229 … 240 | Gleis 1, 3, … 23 | Gleis 2, 4, … 24 |

# Programm bedienen

Browser und Qt-Client zeigen denselben Stand, weil beide über den Server laufen. Was du an einer Stelle schaltest, erscheint sofort überall, auch Befehle von einer MS2 oder von Rocrail.

![Gleisbild im Browser: Abschnitt B1 ist besetzt (rot)](img/gleisbild.png)

**Browser** (`http://<pi>:8080/`, auch auf dem Handy)

- **Fahrpult:** Schieberegler für die Geschwindigkeit, ◀/▶ für die Richtung (die Lok hält dabei an), „Halt“ und die Funktionstasten.
- **Gleisbild:** Weiche antippen stellt sie um, Signal antippen schaltet auf das nächste Signalbild, Schalter antippen schaltet ein oder aus. Besetzte Abschnitte sind rot.
- **Weichen & Signale:** alle Elemente als Liste mit Knöpfen, dazu die Melder. Reedkontakte leuchten kurz gelb, Blöcke lassen sich von Hand freigeben.
- **Zubehör:** die Funktionsmodelle aus TiH0 (nur sichtbar, wenn welche eingerichtet sind), siehe Kapitel „Zubehör aus TiH0“.
- **Oben:** „Gleis EIN/AUS“ und „Alle Loks halt“. Bei Kurzschluss schaltet die Gleisbox ab, und der Knopf wird rot.

![Liste der Weichen, Signale, Schalter und Melder](img/weichen-signale.png)

**Qt-Client** (`python3 -m client`, auf dem Pi oder dem PC)

- Serveradresse oben eintragen, z. B. `raspberrypi.local:8080`.
- Links das Fahrpult, rechts Weichen, Signale, Schalter und Melder, in der Mitte das Gleisbild.
- Menü **Verwaltung:** Loks, Weichen, Signale, Schalter und Melder anlegen und ändern, das Zubehör als JSON. Gespeichert wird in `config.json` auf dem Pi.
- Fenster **Zubehör** (Menü Ansicht, als Reiter neben Weichen, Signale, Schalter): Bedienung der Funktionsmodelle.
- **F12** schaltet das Gleis sofort aus.

**Gleisbild zeichnen**

1. „Bearbeiten“ anklicken. Rechts erscheinen die Werkzeuge.
2. Oben Spalten und Zeilen einstellen.
3. Ein Werkzeug wählen (Gerade, Diagonale, Bogen, Weiche links/rechts, Signal, Schalter, Text …) und ins Raster klicken.
4. Drehen: Nochmal auf dieselbe Kachel klicken, rechtsklicken oder die Taste R drücken (Shift+R dreht zurück). Jeder Schritt sind 45°.
5. Bei Weichen, Signalen und Schaltern unter „Zuordnung“ das Element wählen. Bei Gleiskacheln unter „Melder“ den Abschnitt wählen.
6. Entf löscht die markierte Kachel. Strg + Mausrad zoomt.
7. „Speichern“ anklicken. Das Gleisbild erscheint sofort auch im Browser.

**Andere Programme über can2lan**

| Programm | Einstellung |
| --- | --- |
| Rocrail | Zentrale „mcs2“, UDP, Host = IP des Pi |
| JMRI | Märklin CS2, Host = IP des Pi |
| RailControl | „Märklin CS2 UDP“, Host = IP des Pi |

can2lan nutzt UDP-Port 15731 (Empfang), UDP-Port 15730 (Broadcast) und TCP-Port 15731. Die Lokliste einer CS2 kann die Märklin-App von TiRail noch nicht abrufen. Fahren per Adresse geht.

# Fehlersuche

Die meisten Probleme zeigt das Protokoll: `journalctl -u tirail -f`. Alternativ startest du den Server von Hand mit `-v`.

| Symptom | Wahrscheinliche Ursache | Abhilfe |
| --- | --- | --- |
| Unten steht „keine Gleisbox gefunden“ | CAN nicht oben, CAN-H/L vertauscht, Quarz falsch | `ip -details link show can0`, `candump can0`, `oscillator` in config.txt prüfen |
| „CAN can0: nicht verbunden“ | Interface fehlt oder ist down | Ist `can0-up.service` aktiv? Ist das Overlay geladen? |
| Gleis geht sofort wieder aus | Kurzschluss oder Überlast | Fahrzeuge und Weichen prüfen. Strom über 1,9 A? |
| Lok reagiert nicht | Falsche Adresse oder Gleis aus | Adresse laut Lok prüfen, „Gleis EIN“ |
| Lok fährt, aber der Richtungswechsel klappt nicht | Altes Delta-/MM1-Verhalten | Lok kurz anhalten, Richtung erneut senden |
| Board „wird simuliert“ im Protokoll | I2C-Adresse falsch oder I2C aus | `i2cdetect -y 1`, Adresse in `boards` anpassen |
| „I2C-Switch Kanal … nicht gefunden“ | Overlay für den TCA9548A fehlt oder Adresse falsch | `dtoverlay=i2c-mux,pca9548,addr=0x77` in `config.txt`, `i2cdetect -l` (siehe Kapitel Beispielanlage) |
| Servo zittert oder Pi startet neu | Servos hängen am Pi-Netzteil | Eigenes 5-V-Netzteil an V+ des PCA9685 |
| Servo brummt im Stand | `detach` aus oder Weiche drückt gegen den Anschlag | `detach: true`, Impuls nachjustieren |
| Relais schaltet verkehrt herum | Aktiv-LOW-Karte | `"invert": true` am Board |
| Melder flackert zwischen frei und besetzt | `off_ms` zu kurz, schlechter Radkontakt | `off_ms` auf 800 erhöhen, Räder reinigen |
| Melder bleibt immer besetzt | `active_low` falsch oder Isolierung fehlt | `active_low` umstellen, Isolierstellen prüfen |
| Reed löst nicht oder nur manchmal aus | Magnet zu weit weg oder falsch ausgerichtet | Magnet tiefer setzen, um 90° drehen, Reed näher an die Oberkante |
| Block bleibt besetzt, obwohl der Zug weg ist | Zweiter Magnet im Zug, oder ein Kontakt hat den Impuls verpasst | Nur ein Magnet pro Zug bei `toggle_by`, Block von Hand freigeben, Reed an MCP23017 statt PCF8574 |
| Browser zeigt „getrennt“ | Server läuft nicht oder Port 8080 ist blockiert | `systemctl status tirail`, Firewall |

# Quellen

- TiRail-Repository: <https://github.com/franzhefekranz/tirail>
- Microchip MCP23017 Datenblatt (25 mA pro Pin, 125 mA VDD)
- Uhlenbrock Rückmeldemodul 63330, Anleitung (Masse-Meldung bei K- und C-Gleis)
- Märklin-Anleitung mit Hinweis zur Schaltzeit des Entkupplungsgleises
- Stummiforum: „Gleisbox als Zentrale“
