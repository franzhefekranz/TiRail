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
