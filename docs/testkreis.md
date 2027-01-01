# Testkreis mit C-Gleis

Für den ersten Test reicht ein kleines Oval aus C-Gleis. Der Raspberry Pi 4 mit dem Waveshare RS485 CAN HAT steuert darüber die Gleisbox 60116 und fährt eine Delta-Lok. Weitere Hardware wie Servos oder Melder ist dafür nicht nötig.

## Material

| Menge | Teil | Hinweis |
| --- | --- | --- |
| 12 | Märklin 24130, gebogen R1 (360 mm), 30° | 12 × 30° ergeben die beiden Halbkreise |
| 1 | Märklin 24088, Anschlussgleis gerade 188,3 mm | hier wird die Gleisbox angeschlossen |
| 1 | Märklin 24188, gerade 188,3 mm | gegenüber dem Anschlussgleis, damit das Oval schließt |
| 1 | Märklin Gleisbox 60116 + Schaltnetzteil + Kabel zum Anschlussgleis | Netzteil an die rechte Buchse |
| 1 | Raspberry Pi 4 + USB-C-Netzteil 5 V / 3 A + microSD mit Raspberry Pi OS (64 Bit) | |
| 1 | Waveshare RS485 CAN HAT | MCP2515, steckt auf der Stiftleiste |
| 1 | Kabel mit 10-poligem Mini-DIN-Stecker (MS2-Stecker), 3 Adern | siehe Kapitel „Gleisbox und Delta-Loks anschließen“ |
| 1 | Delta-Lok (oder eine andere Motorola-Lok) | Adresse aus der Lokanleitung |

Hast du kein Anschlussgleis 24088, kannst du den Gleisausgang auch mit einer Anschlussgarnitur (z. B. 74040) an ein beliebiges C-Gleis führen. Dann reicht auch ein reiner Kreis aus 12 × 24130.

## Aufbau

![Aufbauplan des Testkreises](img/testkreis_aufbau.svg)

1. Sechs 24130 zu einem Halbkreis zusammenstecken, die anderen sechs zum zweiten Halbkreis.
2. Die Halbkreise oben mit dem 24188 und unten mit dem 24088 verbinden. Das Oval misst auf Gleismitte etwa 908 × 720 mm, mit Bettung etwa 95 × 76 cm.
3. Gleisbox, Netzteil und Pi neben das Anschlussgleis stellen. Das Kabel der Gleisbox am Anschlussgleis einstecken.
4. Die Lok noch nicht aufgleisen, bevor die Verbindung getestet ist.

## Schaltplan

![Schaltplan Pi 4, CAN-HAT und Gleisbox](img/testkreis_schaltplan.svg)

1. Den HAT auf die Stiftleiste des Pi stecken. Er nutzt SPI (GPIO 8–11) und GPIO 25 als Interrupt.
2. Am HAT den 120-Ω-Abschlusswiderstand für CAN einschalten (DIP-Schalter bzw. Jumper).
3. Den Quarz auf dem HAT ansehen: 12 MHz bei aktuellen Versionen, 8 MHz bei alten. Davon hängt die Zeile in `config.txt` ab.
4. Am MS2-Stecker nur Pin 4 (CAN-H), Pin 8 (CAN-L) und Pin 2 (GND) anschließen, Pin 1 frei lassen und isolieren.
5. CAN-H an **CAN_H**, CAN-L an **CAN_L** des HAT. GND an die GND-Klemme des HAT oder an einen GND-Pin des Pi.
6. Den Stecker in eine der beiden MS2-Buchsen der Gleisbox stecken, nicht in die rechte Buchse (Netzteil).

## Pi einrichten

1. In `/boot/firmware/config.txt` eintragen und neu starten:

    ```
    dtparam=spi=on
    dtoverlay=mcp2515-can0,oscillator=12000000,interrupt=25,spimaxfrequency=2000000
    ```

    Bei einem alten HAT mit 8-MHz-Quarz statt dessen `oscillator=8000000,interrupt=25,spimaxfrequency=1000000`.

2. Prüfen: `dmesg | grep -i mcp` meldet den MCP2515, `ip link show can0` zeigt das Interface.
3. TiRail installieren und die Testkonfiguration übernehmen:

    ```bash
    sudo apt install ./tirail_0.2.0_arm64.deb can-utils
    BASE=https://raw.githubusercontent.com/franzhefekranz/tirail/main/examples/testkreis
    sudo curl -fsSL "$BASE/config.json" -o /etc/tirail/config.json
    sudo curl -fsSL "$BASE/layout.json" -o /var/lib/tirail/layout.json
    sudo chown tirail:tirail /etc/tirail/config.json /var/lib/tirail/layout.json
    sudo systemctl enable --now tirail-can0 tirail
    ```

## TiRail-Konfiguration

Die Datei liegt im Repository unter `examples/testkreis/config.json`. Sie enthält nur CAN, can2lan, die Weboberfläche und eine Lok. Boards, Weichen, Signale und Melder bleiben leer.

```json
{
  "data_dir": "/var/lib/tirail",
  "simulate_hardware": false,
  "can": { "interface": "can0", "uid": "0x54495241", "power_on_start": false },
  "can2lan": { "enabled": true, "udp_listen_port": 15731, "udp_dest_port": 15730,
               "tcp_port": 15731, "broadcast": "255.255.255.255" },
  "web": { "host": "0.0.0.0", "port": 8080 },
  "boards": {},
  "locos": [
    { "id": "L1", "name": "Delta-Lok", "address": 78, "protocol": "mm", "vmax": 1000,
      "functions": [ { "fn": 0, "name": "Licht" } ] }
  ],
  "turnouts": [], "signals": [], "switches": [], "sensors": [],
  "turntables": [], "accessories": []
}
```

- `address`: Die Adresse deiner Lok eintragen (Delta-Loks typisch 24, 60, 72 oder 78). Weitere Loks hängst du als weitere Einträge an, oder du legst sie später im Qt-Client unter Verwaltung → Loks an.
- `power_on_start: false`: Das Gleis bleibt nach dem Start aus, bis du „Gleis EIN“ drückst.
- `wake_gleisbox` (ohne Eintrag `true`): TiRail startet die Gleisbox aus dem Bootloader, wie es sonst die MS2 tut. Nur auf `false` stellen, wenn immer eine MS2 angeschlossen ist.
- `layout.json` zeichnet das Oval im Gleisbild als Rundkurs.

## Erster Test

1. `candump can0` starten. Alle 10 s erscheinen ein Ping von TiRail und die Antwort der Gleisbox.
2. Im Browser `http://<pi>:8080/` öffnen. Unten steht „Gleisbox (SW x.y)“.
3. „Gleis EIN“ drücken. Die Anzeige an der Gleisbox und der Knopf werden grün.
4. Die Lok aufgleisen und im Fahrpult langsam aufdrehen. Licht schalten, Richtung wechseln.

| Problem | Ursache | Abhilfe |
| --- | --- | --- |
| `can0` fehlt | Overlay nicht geladen, SPI aus | `config.txt` prüfen, neu starten |
| Keine Antwort der Gleisbox | CAN-H/L vertauscht, falscher Quarzwert, 120 Ω aus | Adern tauschen, `oscillator` prüfen, Abschluss ein |
| Gleis schaltet sofort ab | Kurzschluss im Oval | Gleisverbindungen und Lok prüfen |
| Lok fährt nicht | falsche Adresse | Adresse in `config.json` anpassen, Dienst neu starten |
