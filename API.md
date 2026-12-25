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
| `save_layout` | `layout` | Gleisbild speichern |
| `save_items` | `kind` (`locos`/`turnouts`/`signals`/`switches`/`sensors`/`turntables`), `items` | Liste ersetzen, speichert in `config.json` |

## Meldungen (Server → Client)

`state`, `power` (`on`, `overload`), `loco` (`loco`), `turnout` (`id`, `state`), `signal` (`id`, `aspect`), `switch` (`id`, `on`), `sensor` (`id`, `occupied`), `turntable` (`turntable` mit `angle`, `track`, `busy`, `homed`), `layout`, `devices`, `ok`, `error` (`message`).

## Gleisbild

```json
{"cols": 24, "rows": 8, "tiles": [{"x": 5, "y": 3, "type": "turnout_left", "rot": 0, "ref": "W1"}]}
```

- `sensor` (optional) ordnet eine Gleiskachel einem Melder zu. Besetzte Kacheln werden rot gezeichnet.
- `rot` dreht die Kachel in 45°-Schritten im Uhrzeigersinn (0–7).
- Die Kacheltypen stehen in `tile_defs` im Zustand. Jeder Pfad verbindet zwei Himmelsrichtungen über die Kachelmitte.
