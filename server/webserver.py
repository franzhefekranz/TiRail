# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""Minimaler HTTP- und WebSocket-Server (RFC 6455) – nur Standardbibliothek.

  GET /            Browser-Oberfläche (server/web/)
  GET /api/state   aktueller Zustand als JSON
  GET /ws          WebSocket mit JSON-Nachrichten (siehe API.md)
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import mimetypes
import struct
from pathlib import Path

from .controller import Controller

log = logging.getLogger("tirail.web")

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WEB_DIR = Path(__file__).parent / "web"
MAX_MSG = 4 * 1024 * 1024


class WsClient:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer
        self.closed = False

    async def recv(self) -> str | None:
        parts: list[bytes] = []
        while True:
            b1, b2 = await self.reader.readexactly(2)
            fin, opcode = b1 & 0x80, b1 & 0x0F
            masked, ln = b2 & 0x80, b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", await self.reader.readexactly(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", await self.reader.readexactly(8))[0]
            if ln > MAX_MSG:
                raise ConnectionError("WebSocket-Nachricht zu groß")
            mask = await self.reader.readexactly(4) if masked else b"\0\0\0\0"
            payload = bytearray(await self.reader.readexactly(ln))
            for i in range(ln):
                payload[i] ^= mask[i % 4]
            if opcode == 0x8:          # Close
                self._send_frame(0x8, bytes(payload[:2]))
                return None
            if opcode == 0x9:          # Ping
                self._send_frame(0xA, bytes(payload))
                continue
            if opcode == 0xA:          # Pong
                continue
            if opcode in (0x1, 0x2, 0x0):
                parts.append(bytes(payload))
                if fin:
                    return b"".join(parts).decode("utf-8", errors="replace")

    def _send_frame(self, opcode: int, payload: bytes):
        if self.closed:
            return
        n = len(payload)
        if n < 126:
            head = struct.pack(">BB", 0x80 | opcode, n)
        elif n < 65536:
            head = struct.pack(">BBH", 0x80 | opcode, 126, n)
        else:
            head = struct.pack(">BBQ", 0x80 | opcode, 127, n)
        try:
            self.writer.write(head + payload)
        except Exception:
            self.closed = True

    def send_json(self, obj: dict):
        self._send_frame(0x1, json.dumps(obj, ensure_ascii=False).encode("utf-8"))


class WebServer:
    def __init__(self, ctrl: Controller, cfg: dict):
        self.ctrl = ctrl
        self.host = cfg.get("host", "0.0.0.0")
        self.port = int(cfg.get("port", 8080))
        self.clients: set[WsClient] = set()
        ctrl.broadcast = self.broadcast

    async def start(self):
        await asyncio.start_server(self._handle, self.host, self.port)
        log.info("Weboberfläche: http://%s:%d/", self.host, self.port)

    def broadcast(self, msg: dict):
        for c in list(self.clients):
            c.send_json(msg)
            if c.closed:
                self.clients.discard(c)

    # ----------------------------------------------------------------- HTTP
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
        except Exception:
            writer.close()
            return
        lines = head.decode("latin-1").split("\r\n")
        try:
            method, target, _ = lines[0].split(" ", 2)
        except ValueError:
            writer.close()
            return
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        path = target.split("?", 1)[0]

        if path == "/ws" and "websocket" in headers.get("upgrade", "").lower():
            await self._websocket(reader, writer, headers)
            return
        if method != "GET":
            self._respond(writer, 405, b"Method Not Allowed", "text/plain")
        elif path == "/api/state":
            body = json.dumps(self.ctrl.snapshot(), ensure_ascii=False).encode()
            self._respond(writer, 200, body, "application/json; charset=utf-8")
        else:
            self._static(writer, path)
        await writer.drain()
        writer.close()

    def _respond(self, writer, status: int, body: bytes, ctype: str):
        reason = {200: "OK", 404: "Not Found", 405: "Method Not Allowed"}.get(status, "")
        writer.write(f"HTTP/1.1 {status} {reason}\r\nContent-Type: {ctype}\r\n"
                     f"Content-Length: {len(body)}\r\nCache-Control: no-cache\r\n"
                     f"Connection: close\r\n\r\n".encode() + body)

    def _static(self, writer, path: str):
        rel = path.lstrip("/") or "index.html"
        f = (WEB_DIR / rel).resolve()
        if WEB_DIR.resolve() not in f.parents or not f.is_file():
            self._respond(writer, 404, b"Not Found", "text/plain")
            return
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._respond(writer, 200, f.read_bytes(), ctype)

    # ------------------------------------------------------------ WebSocket
    async def _websocket(self, reader, writer, headers):
        key = headers.get("sec-websocket-key", "")
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        client = WsClient(reader, writer)
        self.clients.add(client)
        peer = writer.get_extra_info("peername")
        log.info("WebSocket-Client verbunden: %s", peer)
        client.send_json(self.ctrl.snapshot())
        try:
            while True:
                text = await client.recv()
                if text is None:
                    break
                await self._on_message(client, text)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            client.closed = True
            self.clients.discard(client)
            writer.close()
            log.info("WebSocket-Client getrennt: %s", peer)

    async def _on_message(self, client: WsClient, text: str):
        req = None
        try:
            msg = json.loads(text)
            req = msg.get("req")
            result = await self.ctrl.handle(msg)
            if result is not None:
                if req is not None:
                    result = {**result, "req": req}
                client.send_json(result)
            elif req is not None:
                client.send_json({"type": "ok", "req": req})
        except Exception as e:
            log.warning("Befehl fehlgeschlagen: %s (%s)", e, text[:200])
            client.send_json({"type": "error", "req": req, "message": str(e)})
