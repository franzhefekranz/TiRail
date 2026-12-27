# TiRail WebSocket-API

Die Verbindung läuft über `ws://<pi>:8080/ws`. Alle Nachrichten sind JSON-Objekte. Ein optionales Feld `req` im Befehl wird in der Antwort (`ok` oder `error`) zurückgegeben.

Direkt nach dem Verbinden schickt der Server den kompletten Zustand (`{"type": "state", …}`). Denselben Zustand liefert auch `GET /api/state`.

## Befehle (Client → Server)

| cmd | Felder | Wirkung |
| --- | --- | --- |
| `get_state` | – | Antwort: `state` |
| `power` | `on` | Gleis ein/aus (System Go/Stop) |
| `stop_all` | – | Alle Loks auf Fahrstufe 0 |
| `loco_speed` | `id`, `speed` (0–1000) | Geschwindigkeit |
| `loco_direction` | `id`, `direction` (`fwd`/`rev`/`toggle`) | Richtung, die Lok hält dabei an |
| `loco_function` | `id`, `fn`, `on` | Funktion schalten |
| `loco_emergency` | `id` | Nothalt einer Lok |
| `turnout` | `id`, `state` (`straight`/`turn`/`toggle`) | Weiche stellen |
| `turnout_pulse` | `id`, `us` | Servo direkt anfahren (Kalibrierung) |
| `signal` | `id`, `aspect` (Name oder `next`) | Signalbild setzen |
| `switch` | `id`, `on` (weglassen = umschalten) | Ausgang schalten. Bei `pulse_ms` löst jeder Befehl einen Impuls aus |
| `sim_sensor` | `id`, `active`, `pulse` | Nur Simulation: Melder setzen, mit `pulse` nur kurzer Impuls (Reed) |
| `sensor_set` | `id`, `occupied` (weglassen = umschalten) | Block-Melder von Hand korrigieren |
| `turntable` | `id`, `action` (`home`/`track`/`turn`/`step`/`jog`/`angle`/`stop`), dazu `track`, `dir` (+1 rechts, −1 links) oder `deg` | Drehscheibe fahren. Die Fahrt läuft im Hintergrund, Fortschritt kommt als `turntable` |
| `turntable_teach` | `id`, `track` | Aktuellen Bühnenwinkel als Gleis speichern (`config.json`) |
| `accessory` | `id`, `action`, dazu `value` und/oder `args` | Zubehör bedienen (TiH0-Funktionsmodelle), z. B. `{"cmd": "accessory", "id": "KB", "action": "goto", "value": "auf"}`. Aktionen je Art in docs/zubehoer.md. `action: "teach"` speichert die aktuelle Lage einer Achse als Stellung |
| `save_layout` | `layout` | Gleisbild speichern |
| `save_items` | `kind` (`locos`/`turnouts`/`signals`/`switches`/`sensors`/`turntables`/`accessories`), `items` | Liste ersetzen, speichert in `config.json` |

## Meldungen (Server → Client)

`state`, `power` (`on`, `overload`), `loco` (`loco`), `turnout` (`id`, `state`), `signal` (`id`, `aspect`), `switch` (`id`, `on`), `sensor` (`id`, `occupied`), `turntable` (`turntable` mit `angle`, `track`, `busy`, `homed`), `accessory` (`accessory`, siehe unten), `layout`, `devices`, `ok`, `error` (`message`).

## Zubehör

Jedes Zubehör kommt im Zustand (`accessories`) und in der Meldung `accessory` mit seiner Konfiguration und diesen Feldern:

- `type`, `status` (Text für die Anzeige), `busy`, `live` (Messwerte je Art, z. B. `value` und `at` einer Achse, `online` und `data` eines ESP32-Geräts)
- `controls`: Bedienelemente, die eine Oberfläche ohne eigenen Code anzeigen kann:

| `kind` | Felder | Bedienung |
| --- | --- | --- |
| `button` | `label`, `action`, `value`, `args`, `active`, `row` | einmal `accessory` mit `action`, `value`, `args` schicken; `active` = hervorheben |
| `hold` | `label`, `action`, `args`, `release`, `row` | solange gedrückt alle 0,3 s schicken, beim Loslassen `release` (`action`, `args`) |
| `slider` | `label`, `action`, `min`, `max`, `current`, `unit`, `args` | beim Loslassen `accessory` mit `value` = Reglerwert schicken |

Elemente mit demselben `row` gehören in eine eigene Zeile mit dieser Überschrift.

## Gleisbild

```json
{"cols": 24, "rows": 8, "tiles": [{"x": 5, "y": 3, "type": "turnout_left", "rot": 0, "ref": "W1"}]}
```

- `sensor` (optional) ordnet eine Gleiskachel einem Melder zu. Besetzte Kacheln werden rot gezeichnet.
- `rot` dreht die Kachel in 45°-Schritten im Uhrzeigersinn (0–7).
- Die Kacheltypen stehen in `tile_defs` im Zustand. Jeder Pfad verbindet zwei Himmelsrichtungen über die Kachelmitte.
