# TiRail

Modellbahnsteuerung für den Raspberry Pi. Die Delta-Loks fahren über eine Märklin-Gleisbox 60116 am CAN-Bus, die Weichen über Servos, die Signale und Relais über GPIO bzw. I2C. Bedienen lässt sich alles über eine PyQt6-Oberfläche und im Browser.

© 2026 Taxis Instruments

```
                    ┌──────────────────────── Raspberry Pi ────────────────────────┐
 Gleisbox 60116 ◄──►│ CAN-HAT (can0) ◄─► CanHub ◄─► can2lan  (UDP/TCP 15731) ◄─────┼──► Rocrail, JMRI,
  (Delta/MM-Loks)   │                       ▲                                       │    Märklin-App …
                    │                       ▼                                       │
                    │                   Controller ──► PCA9685  (Servo-Weichen)     │
                    │                       │      ──► MCP23017 / PCF8574 / GPIO    │
                    │                       ▼          (Signale, Relais, Licht)     │
                    │                 Web + WebSocket (Port 8080) ◄─────────────────┼──► Browser, PyQt6-Client
                    └──────────────────────────────────────────────────────────────┘
```

## Funktionen (Version 0.1)

- **Fahrpult:** Geschwindigkeit, Richtung, Halt, Funktionen (Dauer oder Taster), „Alle Loks halt“, Gleis ein/aus. Bei Kurzschluss oder Überlast schaltet die Gleisbox ab, und alle Oberflächen zeigen das an.
- **Delta-Loks** werden als Märklin-Motorola-Loks angesprochen (`"protocol": "mm"`). DCC ist ebenfalls möglich.
- **Weichen** laufen über Servos an einem PCA9685 (16 Kanäle, I2C). Die Stellbewegung ist langsam und einstellbar. Nach dem Stellen wird das Servo abgeschaltet, damit es nicht brummt. Optional schaltet ein Rückmelde-Ausgang mit. Die Kalibrierung geht live aus der Qt-Oberfläche.
- **Signale** haben beliebig viele Signalbilder, jedes Bild setzt eine Gruppe von Ausgängen.
- **Schalter** sind einfache Ausgänge, z. B. Relais am PCF8574, Beleuchtung oder stromlose Abschnitte. Mit `pulse_ms` geben sie nur einen kurzen Impuls (Entkupplungsgleis), mit `max_on_s` schalten sie sicherheitshalber selbst ab.
- **Melder** für die Gleisbesetztmeldung lesen Eingänge am MCP23017, PCF8574 oder an GPIO-Pins (Optokoppler am isolierten Gleisabschnitt) oder Link-S88-Meldungen vom CAN-Bus (`s88:<Kontakt>`). Sie sind entprellt und haben eine Abfallverzögerung. Besetzte Abschnitte erscheinen im Gleisbild rot.
- **Reedkontakte** (`kind: contact`) erkennen Magnete unter Loks oder Wagen. Kurze Impulse gehen nicht verloren: Am MCP23017 hält der Chip sie per Interrupt-Capture fest, am GPIO ein Flanken-Interrupt. **Block-Melder** (`kind: block`) werden von Reedkontakten besetzt und frei gemeldet und behalten ihren Zustand über einen Neustart.
- **Formsignale** mit Spulenantrieb gehen über `pulse_ms` am Signal: Die Ausgänge des Signalbilds werden nur kurz eingeschaltet.
- **Ausgänge** gehen über die GPIO-Pins des Pi, MCP23017 (16 Pins) oder PCF8574 (8 Pins). Invertierung pro Board ist möglich, weil Relaismodule meist bei LOW schalten.
- **Gleisbild-Stellpult** mit 45°-Kacheln. Im Qt-Client gibt es einen Editor, im Browser die Anzeige und Bedienung.
- **can2lan** ist eingebaut. Andere Programme können gleichzeitig fahren, und ihre Befehle erscheinen sofort in TiRail. Das gilt umgekehrt genauso. Auch eine zusätzlich angesteckte MS2 bleibt synchron.
- **Drehscheibe** mit Schrittmotor 28BYJ-48 (ULN2003) und Hall-Sensor als Nullpunkt: Gleise einmessen, Gleis anfahren, wenden, schrittweise drehen. Bedienbar auch über Magnetartikel-Adressen wie die Märklin-Drehscheibe 7686 (Märklin-App, MS2, Rocrail). Laserteile im Repository [TiH0](https://github.com/franzhefekranz/TiH0).
- **Zubehör aus [TiH0](https://github.com/franzhefekranz/TiH0):** Schiebebühne, Klappbrücke mit Fahrstrom-Relais, Lokschuppentore, Bahnübergang mit Halbschranken (ausgelöst von TiRail-Meldern), Dreh-, Portal- und Brückenkran, Förderband, Karussells, Seilbahnen, Ampelkreuzung mit Nachtbetrieb, Leuchtturm sowie Schaufelradbagger, Containerbrücke und Car-System über WLAN. Bedienung im Browser, im Qt-Client und über Magnetartikel. Beispiel mit allen Modellen: `examples/tih0_zubehoer.json`, Beschreibung: [docs/zubehoer.md](docs/zubehoer.md).
- Weichen-, Signal- und Schalterstellungen bleiben über einen Neustart erhalten (`data/state.json`).
- Der **Server** braucht nur die Python-Standardbibliothek (≥ 3.10). Nur für GPIO-Ausgänge wird `gpiozero` gebraucht, das auf Raspberry Pi OS schon vorinstalliert ist.

Noch nicht enthalten sind Blöcke, Fahrstraßen, Automatik, mfx-Anmeldung und das Config-Streaming der Märklin-App (Lokliste der CS2).

Die ausführliche Anleitung mit Hardware-Aufbau steht in [docs/anleitung.md](docs/anleitung.md). Als PDF wird sie bei jedem Push automatisch gebaut (GitHub Actions → „Dokumentation als PDF“ → Artefakt `TiRail-Dokumentation`).

## Hardware

| Teil | Anschluss | Hinweis |
| --- | --- | --- |
| Gleisbox 60116 + Netzteil | CAN-H, CAN-L, GND an die MS2-Buchse | Den Versorgungspin der Buchse **nicht** anschließen. Pinbelegung vorher messen. |
| RS485/CAN-HAT (MCP2515) | SPI | 120-Ω-Abschluss am HAT einschalten |
| PCA9685 | I2C (SDA/SCL), Servo-Versorgung **separat** 5–6 V | Adresse 0x40 |
| MCP23017 | I2C | 0x20–0x27 |
| PCF8574-Relaiskarte | I2C | 0x20–0x27 (PCF8574A: 0x38–0x3F). Die Adresse darf nicht mit dem MCP23017 kollidieren. `"invert": true` |
| Drehscheibe: 28BYJ-48 + ULN2003, Hall-Sensor A3144 | 4 GPIO-Pins + 1 Eingang | Schaltplan in der Anleitung, Kapitel Drehscheibe |
| Zubehör aus TiH0: weitere PCA9685 und MCP23017, DRV8833, WS2812-Ring | I2C | Belegung für alle Modelle in [docs/zubehoer.md](docs/zubehoer.md) |

## Pakete

Fertige Pakete gibt es unter **Releases**. Gebaut werden sie vom Workflow „Pakete bauen“ bei jedem Tag `v*`:

| Datei | Für |
| --- | --- |
| `tirail_<Version>_arm64.deb` | Raspberry Pi OS 64 Bit (Server + Qt-Oberfläche) |
| `tirail_<Version>_amd64.deb` | Linux-PC (Debian/Ubuntu) |
| `TiRail-<Version>-windows-x64.zip` | Windows, portabel: `TiRail.exe` und `TiRail-Server.exe` (Simulation) |
| `TiRail-Dokumentation-<Version>.pdf` | Anleitung mit Schaltplänen |

```bash
sudo apt install ./tirail_0.2.0_arm64.deb
sudo nano /etc/tirail/config.json
sudo systemctl enable --now tirail-can0 tirail
```

Selbst bauen: `tools/build_deb.sh` bzw. `python packaging/windows/build_windows.py` (unter Windows, mit `pip install pyinstaller PyQt6`).

## Installation auf dem Pi (aus dem Repository)

1. **CAN und I2C aktivieren.** In `/boot/firmware/config.txt` eintragen:
   ```
   dtparam=spi=on
   dtparam=i2c_arm=on
   dtoverlay=mcp2515-can0,oscillator=12000000,interrupt=25
   ```
   Der `oscillator` muss zum Quarz auf dem HAT passen (12 MHz oder 8 MHz). Danach neu starten.

2. **Programm holen:**
   ```bash
   git clone https://github.com/franzhefekranz/tirail ~/tirail
   cd ~/tirail
   cp config.example.json config.json     # anpassen!
   ```

3. **Testen ohne Hardware:**
   ```bash
   python3 -m server --sim -v
   ```
   Dann `http://<pi>:8080/` im Browser öffnen.

4. **Echtbetrieb als Dienst:**
   ```bash
   sudo cp systemd/can0-up.service systemd/tirail.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now can0-up tirail
   journalctl -u tirail -f
   ```
   Benutzer und Pfad in `tirail.service` anpassen, falls nicht `pi` bzw. `/home/pi/tirail`. Der Benutzer muss in der Gruppe `i2c` (und `gpio`) sein.

## Qt-Oberfläche (Pi oder PC)

```bash
pip install -r requirements-client.txt     # bzw. sudo apt install python3-pyqt6
python3 -m client
```

Oben die Serveradresse eintragen, z. B. `raspberrypi.local:8080`. Über **Verwaltung** legst du Loks, Weichen, Signale und Schalter an. Bei den Weichen kannst du eine Zeile markieren und mit „Anfahren“ bzw. dem µs-Feld das Servo live justieren. **F12** schaltet das Gleis aus.

**Gleisbild bearbeiten:**
1. „Bearbeiten“ anklicken.
2. Ein Werkzeug wählen und ins Raster klicken. Ein zweiter Klick oder ein Rechtsklick dreht die Kachel um 45°.
3. Bei Weichen, Signalen und Schaltern rechts die „Zuordnung“ wählen.
4. „Speichern“ anklicken.

## Konfiguration (`config.json`)

- `can.interface`: `can0`, oder `sim` zum Testen
- `boards`: Hardware, siehe `config.example.json`. Typen: `pca9685`, `mcp23017`, `pcf8574`, `gpio`, `sim`
- Ausgänge werden als `"board:pin"` angegeben:
  - GPIO mit BCM-Nummer: `pi:17`
  - MCP23017: `mcp1:A0` … `mcp1:B7` oder `mcp1:0` … `15`
  - PCF8574: `rel1:0` … `7`
- `locos[].address`: Die Delta-Adresse der Lok laut Anleitung bzw. Decoder-Einstellung.
- `turnouts[].straight_us` / `turn_us`: Servo-Impulse in µs, typisch 1000–2000.
- `accessories`: Funktionsmodelle aus TiH0 (Achsen, Servos, Motoren, Abläufe, Bahnübergang, Leuchtturm, ESP32-Geräte), siehe [docs/zubehoer.md](docs/zubehoer.md). Doppelt belegte Pins, PWM-Kanäle und Adressen meldet TiRail beim Start.

## Kompatibilität mit anderen Programmen

can2lan läuft auf UDP-Port 15731 (Empfang) und 15730 (Broadcast) sowie auf TCP-Port 15731. So richtest du die Programme ein:
- **Rocrail:** Zentrale „mcs2“, Typ UDP, Host = Pi
- **JMRI:** Märklin CS2, Host = Pi
- **RailControl:** „Märklin CS2 UDP“, Host = Pi

Die WebSocket-API für eigene Erweiterungen ist in [API.md](API.md) beschrieben.

## Entwicklung

```bash
python3 -m unittest discover tests
```

Die Tests laufen ohne Hardware: Protokoll, WebSocket, can2lan-TCP, Speichern von Elementen und Gleisbild.
