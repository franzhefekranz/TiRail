# TiRail – Tests (nur Standardbibliothek):  python3 -m unittest discover tests
import asyncio
import base64
import json
import os
import shutil
import socket
import struct
import tempfile
import unittest
from pathlib import Path

from server import protocol as P
from server.can2lan import Can2Lan
from server import accessories as A
from server.canbus import CanHub, SimBus
from server.controller import Controller
from server.hardware import Hardware
from server.webserver import WebServer

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class ProtocolTest(unittest.TestCase):
    def test_hash(self):
        # Beispiel aus der Märklin-Doku: UID 0x4711 ... ergibt das Bitmuster xxxx x11x xxxx xxxx
        h = P.compute_hash(0x54495241)
        self.assertEqual(h & 0x0380, 0x0300)

    def test_speed_frame(self):
        f = P.Builder().loco_speed(P.loco_uid(24), 500)
        self.assertEqual(f.command, P.CMD_LOCO_SPEED)
        self.assertEqual(f.data, bytes([0, 0, 0, 24, 0x01, 0xF4]))
        lan = f.to_lan()
        self.assertEqual(len(lan), 13)
        g = P.Frame.from_lan(lan)
        self.assertEqual((g.command, g.data, g.hash), (f.command, f.data, f.hash))
        sc = P.Frame.from_socketcan(f.to_socketcan())
        self.assertEqual(sc.can_id, f.can_id)

    def test_can_id_layout(self):
        f = P.Frame(command=0x04, data=b"", response=True, hash=0x4711)
        self.assertEqual(f.can_id, (0x04 << 17) | (1 << 16) | 0x4711)

    def test_uid(self):
        self.assertEqual(P.loco_uid(78, "mm"), 78)
        self.assertEqual(P.loco_uid(3, "dcc"), 0xC003)
        with self.assertRaises(ValueError):
            P.loco_uid(0)


class BootloaderTest(unittest.TestCase):
    def test_gleisbox_start_frames(self):
        from server import protocol as P
        b = P.Builder()
        q, st = b.bootloader_query(), b.bootloader_start()
        self.assertEqual(q.command, 0x1B)
        self.assertEqual(q.data, b"")
        self.assertEqual(st.command, 0x1B)
        self.assertEqual(st.data, bytes([0, 0, 0, 0, 0x11]))
        self.assertEqual(st.can_id >> 16, 0x0036)


class I2CMuxTest(unittest.TestCase):
    def test_resolve_bus(self):
        from server.hardware import resolve_bus
        with tempfile.TemporaryDirectory() as d:
            for n, name in ((1, "bcm2835 (i2c@7e804000)"), (22, "i2c-1-mux (chan_id 0)"),
                            (23, "i2c-1-mux (chan_id 1)")):
                os.makedirs(f"{d}/i2c-{n}")
                Path(f"{d}/i2c-{n}/name").write_text(name + "\n")
            self.assertEqual(resolve_bus(1, None, d), 1)
            self.assertEqual(resolve_bus(1, 0, d), 22)
            self.assertEqual(resolve_bus("1", 1, d), 23)
            with self.assertRaises(OSError):
                resolve_bus(1, 5, d)

    def test_i2c_address_conflict(self):
        boards = {"a": {"type": "pca9685", "bus": 1, "mux_channel": 0, "address": "0x40"},
                  "b": {"type": "pca9685", "bus": 1, "mux_channel": 1, "address": "0x40"}}
        self.assertEqual(A.check_conflicts({"boards": boards}), [])
        boards["b"]["mux_channel"] = 0
        self.assertEqual(A.check_conflicts({"boards": boards}),
                         ["I2C-Adresse Bus 1 Kanal 0 0x40 mehrfach belegt: a, b"])


class WsTestClient:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer

    @classmethod
    async def connect(cls, port):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        key = base64.b64encode(os.urandom(16)).decode()
        w.write(f"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        head = await r.readuntil(b"\r\n\r\n")
        assert b"101" in head.split(b"\r\n")[0]
        return cls(r, w)

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        head = struct.pack(">BB", 0x81, 0x80 | n) if n < 126 else struct.pack(">BBH", 0x81, 0x80 | 126, n)
        self.w.write(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    async def recv(self, want_type=None, timeout=2.0):
        async def one():
            b1, b2 = await self.r.readexactly(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", await self.r.readexactly(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", await self.r.readexactly(8))[0]
            return json.loads(await self.r.readexactly(n))
        while True:
            m = await asyncio.wait_for(one(), timeout)
            if want_type is None or m.get("type") == want_type:
                return m


class EndToEndTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = json.loads((ROOT / "config.example.json").read_text())
        self.web_port, self.lan_port = free_port(), free_port()
        cfg["web"] = {"host": "127.0.0.1", "port": self.web_port}
        cfg["can2lan"] = {"udp_listen_port": free_port(), "udp_dest_port": free_port(),
                          "tcp_port": self.lan_port, "broadcast": "127.0.0.1"}
        for t in cfg["turnouts"]:
            t["move_ms"] = 60
        self.cfg_path = self.tmp / "config.json"
        self.cfg_path.write_text(json.dumps(cfg))
        self.bus = SimBus()
        hub = CanHub(self.bus)
        self.ctrl = Controller(cfg, self.cfg_path, hub, Hardware(cfg["boards"], simulate=True))
        self.web = WebServer(self.ctrl, cfg["web"])
        self.bus_task = asyncio.ensure_future(hub.run())
        await Can2Lan(hub, cfg["can2lan"]).start()
        await self.web.start()
        await self.ctrl.start()

    async def asyncTearDown(self):
        self.bus_task.cancel()
        shutil.rmtree(self.tmp, ignore_errors=True)

    async def test_drive_and_switch(self):
        c = await WsTestClient.connect(self.web_port)
        st = await c.recv("state")
        self.assertEqual(len(st["locos"]), 2)

        c.send({"cmd": "power", "on": True})
        self.assertTrue((await c.recv("power"))["on"])

        c.send({"cmd": "loco_speed", "id": "L1", "speed": 400})
        m = await c.recv("loco")
        self.assertEqual(m["loco"]["speed"], 400)
        self.assertEqual(self.bus.sent[-1].data, bytes([0, 0, 0, 78, 0x01, 0x90]))

        c.send({"cmd": "loco_direction", "id": "L1", "direction": "toggle"})
        m = await c.recv("loco")
        self.assertEqual((m["loco"]["direction"], m["loco"]["speed"]), ("rev", 0))

        c.send({"cmd": "loco_function", "id": "L1", "fn": 0, "on": True})
        m = await c.recv("loco")
        self.assertTrue(m["loco"]["functions_on"]["0"])

        c.send({"cmd": "turnout", "id": "W1", "state": "toggle"})
        self.assertEqual((await c.recv("turnout"))["state"], "turn")

        c.send({"cmd": "signal", "id": "S2", "aspect": "next"})
        self.assertEqual((await c.recv("signal"))["aspect"], "Hp1")

        c.send({"cmd": "switch", "id": "SW1"})
        self.assertTrue((await c.recv("switch"))["on"])

        c.send({"cmd": "nonsense", "req": 7})
        e = await c.recv("error")
        self.assertEqual(e["req"], 7)

    async def test_can2lan_tcp_drives_and_updates_gui(self):
        c = await WsTestClient.connect(self.web_port)
        await c.recv("state")
        r, w = await asyncio.open_connection("127.0.0.1", self.lan_port)
        # Fremdprogramm (z. B. Rocrail) setzt Lok L2 (Adresse 72) auf 250
        w.write(P.Frame(P.CMD_LOCO_SPEED, struct.pack(">IH", 72, 250), hash=0x1234).to_lan())
        m = await c.recv("loco")
        self.assertEqual((m["loco"]["id"], m["loco"]["speed"]), ("L2", 250))
        # Bestätigung der (simulierten) Gleisbox kommt beim TCP-Client an
        # (Ping-Frames dazwischen überspringen)
        while True:
            f = P.Frame.from_lan(await asyncio.wait_for(r.readexactly(13), 2))
            if f.command == P.CMD_LOCO_SPEED:
                break
        self.assertTrue(f.response)
        w.close()

    async def test_save_items_and_layout(self):
        c = await WsTestClient.connect(self.web_port)
        st = await c.recv("state")
        locos = st["locos"] + [{"id": "L3", "name": "Neu", "address": 60, "protocol": "mm"}]
        c.send({"cmd": "save_items", "kind": "locos", "items": locos})
        st2 = await c.recv("state")
        self.assertEqual(len(st2["locos"]), 3)
        saved = json.loads(self.cfg_path.read_text())
        self.assertEqual(saved["locos"][2]["address"], 60)
        self.assertNotIn("speed", saved["locos"][0])

        layout = {"cols": 10, "rows": 5, "tiles": [{"x": 1, "y": 1, "type": "turnout_left", "rot": 0, "ref": "W1"}]}
        c.send({"cmd": "save_layout", "layout": layout})
        self.assertEqual((await c.recv("layout"))["layout"], layout)

        c.send({"cmd": "save_items", "kind": "locos", "items": [{"id": "X", "address": 999}], "req": 1})
        self.assertEqual((await c.recv("error"))["req"], 1)

    async def test_sensor_debounce_and_s88(self):
        c = await WsTestClient.connect(self.web_port)
        st = await c.recv("state")
        self.assertEqual({s["id"] for s in st["sensors"]}, {"B1", "B2", "B3", "R1", "R2", "K1"})
        c.send({"cmd": "sim_sensor", "id": "B1", "active": True})
        m = await c.recv("sensor")
        self.assertEqual((m["id"], m["occupied"]), ("B1", True))
        c.send({"cmd": "sim_sensor", "id": "B1", "active": False})
        t0 = asyncio.get_running_loop().time()
        m = await c.recv("sensor")
        self.assertFalse(m["occupied"])
        self.assertGreaterEqual(asyncio.get_running_loop().time() - t0, 0.5)  # off_ms 600
        # Link S88 über CAN (Kontakt 3)
        self.bus.on_receive(P.Frame(P.CMD_S88_EVENT, struct.pack(">HHBBH", 1, 3, 0, 1, 0), response=True))
        m = await c.recv("sensor")
        self.assertEqual((m["id"], m["occupied"]), ("B3", True))

    async def test_reed_contacts_and_block(self):
        c = await WsTestClient.connect(self.web_port)
        await c.recv("state")
        # Magnet fährt über R1: nur ein kurzer Impuls, Ruhepegel bleibt HIGH
        c.send({"cmd": "sim_sensor", "id": "R1", "active": True, "pulse": True})
        seen = {}
        for _ in range(2):
            m = await c.recv("sensor")
            seen[m["id"]] = m["occupied"]
        self.assertEqual(seen, {"R1": True, "K1": True})       # Kontakt ausgelöst, Block besetzt
        m = await c.recv("sensor", timeout=2)                     # hold_ms 1000 → R1 wieder aus
        self.assertEqual((m["id"], m["occupied"]), ("R1", False))
        c.send({"cmd": "sim_sensor", "id": "R2", "active": True, "pulse": True})
        seen = {}
        for _ in range(2):
            m = await c.recv("sensor")
            seen[m["id"]] = m["occupied"]
        self.assertEqual(seen, {"R2": True, "K1": False})      # Ausfahrt → Block frei
        c.send({"cmd": "sensor_set", "id": "K1", "occupied": True})
        m = await c.recv("sensor")
        self.assertEqual((m["id"], m["occupied"]), ("K1", True))

    async def test_pulse_switch_and_signal(self):
        c = await WsTestClient.connect(self.web_port)
        await c.recv("state")
        c.send({"cmd": "switch", "id": "SW3"})                 # Entkuppler, pulse_ms 800
        self.assertTrue((await c.recv("switch"))["on"])
        rel = self.ctrl.hw.outputs["rel1"]
        self.assertEqual(rel.state[4], False)                   # invert: an = LOW
        m = await c.recv("switch", timeout=2)
        self.assertEqual((m["id"], m["on"]), ("SW3", False))
        self.assertEqual(rel.state[4], True)
        c.send({"cmd": "signal", "id": "S3", "aspect": "Hp1"})
        await c.recv("signal")
        self.assertEqual(rel.state[3], False)                   # Spule Hp1 bestromt
        await asyncio.sleep(0.6)
        self.assertEqual((rel.state[2], rel.state[3]), (True, True))  # beide Spulen wieder aus

    async def _turntable_until(self, c, ok):
        while True:
            m = (await c.recv("turntable", timeout=5))["turntable"]
            if not m["busy"] and ok(m):
                return m

    async def test_turntable(self):
        c = await WsTestClient.connect(self.web_port)
        st = await c.recv("state")
        self.assertEqual(st["turntables"][0]["id"], "D1")
        for _ in range(50):                      # Referenzfahrt beim Start
            if self.ctrl.turntables["D1"].pos is not None and not self.ctrl.turntables["D1"].busy:
                break
            await asyncio.sleep(0.02)
        c.send({"cmd": "turntable", "id": "D1", "action": "track", "track": 2})
        tt = await self._turntable_until(c, lambda m: m["track"] == "2")
        self.assertEqual(tt["track"], "2")
        self.assertAlmostEqual(tt["angle"], 75.0, delta=0.1)
        c.send({"cmd": "turntable", "id": "D1", "action": "turn"})
        tt = await self._turntable_until(c, lambda m: abs(m["angle"] - 255.0) < 0.1)
        self.assertAlmostEqual(tt["angle"], 255.0, delta=0.1)
        # Märklin-App über can2lan: Magnetartikel 229 rot = Gleis 1 (wie Drehscheibe 7686)
        r, w = await asyncio.open_connection("127.0.0.1", self.lan_port)
        w.write(P.Frame(P.CMD_ACCESSORY, struct.pack(">IBB", 0x3000 + 228, 0, 1), hash=0x1234).to_lan())
        tt = await self._turntable_until(c, lambda m: m["track"] == "1")
        self.assertAlmostEqual(tt["angle"] % 180, 90.0, delta=0.1)
        w.close()
        # Kabelbereich: Bühne bleibt immer in cable_min .. cable_min + 360
        self.assertTrue(-90.0 <= tt["angle"] < 270.0)
        c.send({"cmd": "turntable", "id": "D1", "action": "jog", "deg": 2.5})
        tt = await self._turntable_until(c, lambda m: m["track"] is None)
        await asyncio.sleep(0.1)
        c.send({"cmd": "turntable_teach", "id": "D1", "track": "4"})
        tt = await self._turntable_until(c, lambda m: "4" in m["tracks"])
        self.assertEqual(tt["track"], "4")
        saved = json.loads(self.cfg_path.read_text())
        self.assertIn("4", saved["turntables"][0]["tracks"])

    async def test_static_files(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.web_port)
        w.write(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
        data = await r.read()
        self.assertIn(b"200 OK", data.split(b"\r\n")[0])
        self.assertIn(b"TiRail", data)
        r, w = await asyncio.open_connection("127.0.0.1", self.web_port)
        w.write(b"GET /../config.example.json HTTP/1.1\r\n\r\n")
        self.assertIn(b"404", (await r.read()).split(b"\r\n")[0])


if __name__ == "__main__":
    unittest.main()


# ----------------------------------------------------------------- Zubehör (TiH0)
def merged_config() -> dict:
    """config.example.json + examples/tih0_zubehoer.json, wie in docs/zubehoer.md beschrieben."""
    cfg = json.loads((ROOT / "config.example.json").read_text())
    ex = json.loads((ROOT / "examples" / "tih0_zubehoer.json").read_text())
    cfg["boards"].update(ex["boards"])
    cfg["sensors"] += ex["sensors"]
    cfg["accessories"] = ex["accessories"]
    return cfg


class AccessoryConfigTest(unittest.TestCase):
    def test_example_has_no_conflicts(self):
        self.assertEqual(A.check_conflicts(merged_config()), [])

    def test_conflicts_are_found(self):
        cfg = merged_config()
        cfg["accessories"][0]["coils"][0] = "pi:17"           # gehört Signal S2
        cfg["accessories"].append({"id": "X", "type": "servo", "board": "pwm1", "channel": 0,
                                   "poses": {"a": 1000}, "addresses": {"243": ["pose:a", None]}})
        msgs = "\n".join(A.check_conflicts(cfg))
        self.assertIn("pi:17", msgs)
        self.assertIn("PWM-Kanal pwm1:0", msgs)
        self.assertIn("Adresse 243", msgs)

    def test_parse_action(self):
        self.assertEqual(A.parse_action("goto:zu"), ("goto", {"value": "zu"}))
        self.assertEqual(A.parse_action("move:-20"), ("move", {"value": -20}))
        self.assertEqual(A.parse_action({"action": "run", "value": 1.0}), ("run", {"value": 1.0}))
        self.assertIsNone(A.parse_action(None))


class AccessoryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = merged_config()
        for a in cfg["accessories"]:
            if a["id"] == "AMP":
                a.pop("hours")                    # Test unabhängig von der Uhrzeit
                a["autostart"] = True
        self.cfg_path = self.tmp / "config.json"
        self.cfg_path.write_text(json.dumps(cfg))
        self.bus = SimBus()
        self.hub = CanHub(self.bus)
        self.hw = Hardware(cfg["boards"], simulate=True)
        self.ctrl = Controller(cfg, self.cfg_path, self.hub, self.hw)
        self.msgs = []
        self.ctrl.broadcast = self.msgs.append
        self.bus_task = asyncio.ensure_future(self.hub.run())
        await self.ctrl.start()
        self.acc = self.ctrl.accessories

    async def asyncTearDown(self):
        for a in self.acc.values():
            a.shutdown()
        self.bus_task.cancel()
        shutil.rmtree(self.tmp, ignore_errors=True)

    async def until(self, cond, timeout=5.0):
        t = 0.0
        while not cond():
            await asyncio.sleep(0.02)
            t += 0.02
            if t > timeout:
                self.fail("Zeitüberschreitung")

    async def cmd(self, **kw):
        await self.ctrl.handle({"cmd": "accessory", **kw})

    async def test_all_built_and_in_snapshot(self):
        self.assertEqual(self.hw.errors, [])
        snap = self.ctrl.snapshot()
        self.assertEqual(len(snap["accessories"]), 47)
        for a in snap["accessories"]:
            self.assertIn("controls", a)
            json.dumps(a)                          # alles muss als JSON verschickbar sein

    async def test_klappbruecke_relay(self):
        kb = self.acc["KB"]
        await self.until(lambda: kb.pos is not None and not kb.busy)
        relay = lambda: self.hw.outputs["mcp2"].state.get(13)
        self.assertTrue(relay())                   # Brücke unten: Fahrstrom an
        await self.cmd(id="KB", action="goto", value="auf")
        await self.until(lambda: kb.busy)
        self.assertFalse(relay())
        await self.until(lambda: not kb.busy and kb.at() == "auf")
        self.assertFalse(relay())                  # offen: Gleise vor der Brücke stromlos
        await self.cmd(id="KB", action="goto", value="zu")
        await self.until(lambda: not kb.busy and kb.at() == "zu")
        self.assertTrue(relay())
        self.assertGreaterEqual(kb.value, 0.0)     # nie unter die Endlage

    async def test_schiebebuehne_like_7686(self):
        sb = self.acc["SBU"]
        await self.until(lambda: sb.pos is not None and not sb.busy)
        # Märklin-App: 257 + 4 = Gleis 1/2, grün = Gleis 2 … 262 grün = Gleis 4
        self.hub_frame(257 + 5, 1)
        await self.until(lambda: not sb.busy and sb.at() == "4")
        self.assertAlmostEqual(sb.value, 232.5, delta=0.05)
        await self.cmd(id="SBU", action="prev")
        await self.until(lambda: not sb.busy and sb.at() == "3")
        await self.cmd(id="SBU", action="move", value=2.5)
        await self.until(lambda: not sb.busy and abs(sb.value - 157.5) < 0.05)
        await self.cmd(id="SBU", action="teach", value="5")
        saved = json.loads(self.cfg_path.read_text())
        self.assertEqual(next(a for a in saved["accessories"] if a["id"] == "SBU")["positions"]["5"], 157.5)

    def hub_frame(self, adr, pos):
        self.ctrl._on_frame(P.Frame(P.CMD_ACCESSORY, struct.pack(">IBB", 0x3000 + adr - 1, pos, 1)), None)

    async def test_lokschuppentor_servos(self):
        lt = self.acc["LT1"]
        self.hub_frame(241, 1)
        await self.until(lambda: lt.busy)
        await self.until(lambda: not lt.busy)
        self.assertEqual(lt.pose, "auf")
        self.assertEqual([round(u) for u in lt.pos_us], [1767, 1133])

    async def test_level_crossing(self):
        bu, s = self.acc["BU"], self.acc["BU-S"]
        yellow = lambda: self.hw.outputs["mcp4"].state.get(5)
        red = lambda: self.hw.outputs["mcp4"].state.get(6)
        await self.ctrl.handle({"cmd": "sim_sensor", "id": "BU-E1", "active": True, "pulse": True})
        await self.until(lambda: bu.state == "gelb")
        self.assertTrue(yellow())
        await self.until(lambda: bu.state == "zu")
        self.assertTrue(red())
        self.assertFalse(yellow())
        self.assertEqual(s.pose, "zu")
        await asyncio.sleep(0.5)
        self.assertEqual(bu.state, "zu")           # bleibt zu, bis der Zug den Ausschaltkontakt erreicht
        await self.ctrl.handle({"cmd": "sim_sensor", "id": "BU-A", "active": True, "pulse": True})
        await self.until(lambda: bu.state == "offen")
        self.assertFalse(red())
        self.assertEqual(s.pose, "offen")
        # Sperrzeit: der ausfahrende Zug am Gegenkontakt schaltet nicht wieder ein
        self.ctrl.sensors["BU-E2"].occupied = False
        await self.ctrl.handle({"cmd": "sim_sensor", "id": "BU-E2", "active": True, "pulse": True})
        await asyncio.sleep(0.1)
        self.assertEqual(bu.state, "offen")

    async def test_sequence_and_motor(self):
        kk, m = self.acc["KK"], self.acc["KK-M"]
        await self.cmd(id="KK", action="start")
        await self.until(lambda: m.speed > 0.85)
        self.assertEqual(kk.status, "Fahrt")
        await self.cmd(id="KK", action="stop")
        await self.until(lambda: not kk.running and m.speed == 0)

    async def test_crane_loading_sequence(self):
        dk = self.acc["DK"]
        await self.cmd(id="DK", action="start")
        await self.until(lambda: dk.running)
        await self.until(lambda: not dk.running, timeout=10)
        self.assertEqual(self.acc["DK-D"].pose, "mitte")
        self.assertFalse([m for m in self.msgs if m.get("type") == "error"])

    async def test_funicular_waits_for_end_switch(self):
        ssb, m = self.acc["SSB"], self.acc["SSB-M"]
        await self.cmd(id="SSB", action="start")
        await self.until(lambda: m.speed > 0.4)
        await asyncio.sleep(0.2)
        self.assertGreater(m.speed, 0.4)           # fährt, bis ein Endschalter kommt
        await self.ctrl.handle({"cmd": "sim_sensor", "id": "SSB-BERG", "active": True})
        await self.until(lambda: m.speed == 0)
        self.assertEqual(ssb.status, "Halt")
        await self.cmd(id="SSB", action="stop")

    async def test_traffic_lights(self):
        amp = self.acc["AMP"]
        st = self.hw.outputs["mcp4"].state
        await self.until(lambda: amp.running)
        self.assertTrue(st.get(10) and st.get(11))   # A grün (B2), B rot (B3)
        self.assertFalse(st.get(8) or st.get(13))    # A rot (B0), B grün (B5)
        await self.cmd(id="AMP", action="stop")
        await self.until(lambda: not amp.running)
        self.assertFalse(any(st.get(p) for p in range(8, 14)))

    async def test_hold_controls(self):
        w = self.acc["DK-W"]
        for _ in range(3):                         # Taste gehalten: alle 0,3 s ein run-Befehl
            await self.cmd(id="DK-W", action="run", args={"value": 0.4, "speed": 35})
            await asyncio.sleep(0.01)
        await self.until(lambda: w.speed > 0.3)
        await self.until(lambda: w.speed == 0)
        cb = self.acc["CB"]
        await self.cmd(id="CB", action="magnet", value=1)
        await self.until(lambda: cb.data.get("magnet") == 1)
        cs = self.acc["CS"]                      # Portalhubwagen im Car-System: Spreader und Magnet
        labels = [c["label"] for c in cs.controls() if "Portalhubwagen" in c.get("row", "")]
        self.assertEqual(labels, ["Heben", "Senken", "Magnet an", "Magnet aus"])
        await self.cmd(id="CS", action="vehicle", args={"id": 15, "b": 7, "wert": 1})
        await self.until(lambda: next(f for f in cs.data["fz"] if f["id"] == 15)["magnet"] == 1)
        bagger = self.acc["SRB"]
        await self.cmd(id="SRB", action="set", value=40, args={"arg": "rad"})
        await self.until(lambda: bagger.data.get("rad") == 40)

    async def test_beacon(self):
        lh = self.acc["LH"]
        self.assertTrue(lh.on)
        vals = lh.values(0.0)
        self.assertEqual(len(vals), 8)
        self.assertAlmostEqual(max(vals), 1.0)
        await self.cmd(id="LH", action="mode", value="fl2")
        await self.until(lambda: lh.mode == "fl2")
        with self.assertRaises(ValueError):
            await lh.perform("mode", {"value": "xyz"})

    async def test_save_accessories(self):
        items = [a for a in self.ctrl.snapshot()["accessories"] if a["id"] != "LH"]
        await self.ctrl.handle({"cmd": "save_items", "kind": "accessories", "items": items})
        self.assertNotIn("LH", self.ctrl.accessories)
        saved = json.loads(self.cfg_path.read_text())
        self.assertEqual(len(saved["accessories"]), 46)
        self.assertNotIn("controls", saved["accessories"][0])
        with self.assertRaises(ValueError):
            await self.ctrl.handle({"cmd": "save_items", "kind": "accessories",
                                    "items": [{"id": "Z", "type": "rakete"}]})

