# TiRail – Märklin-Modellbahnsteuerung
# Copyright (c) 2026 Taxis Instruments
"""can2lan: stellt den CAN-Bus wie das CS2-Gateway im Netzwerk bereit.

  UDP  Port 15731  <- Befehle von Programmen (Rocrail, JMRI, RailControl ...)
  UDP  Port 15730  -> CAN-Frames als Broadcast an alle
  TCP  Port 15731  <-> beidseitig, 13-Byte-Frames (u. a. Märklin-App, Rocrail per TCP)

Nicht umgesetzt: das Config-Data-Streaming (Befehl 0x20/0x21), mit dem die
Märklin-App Loklisten und Gleisbilder einer CS2 abruft. Fahren und Schalten
über die reinen CAN-Befehle funktioniert trotzdem.
"""
from __future__ import annotations

import asyncio
import logging

from .canbus import CanHub
from .protocol import Frame

log = logging.getLogger("tirail.can2lan")

CMD_CONFIG_DATA = 0x20


class _UdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, owner: "Can2Lan"):
        self.owner = owner

    def datagram_received(self, data: bytes, addr):
        for i in range(0, len(data) - len(data) % 13, 13):
            try:
                frame = Frame.from_lan(data[i:i + 13])
            except ValueError:
                continue
            self.owner.udp_peers.add(addr[0])
            asyncio.ensure_future(self.owner.from_client(frame, self.owner.UDP_ORIGIN))


class Can2Lan:
    UDP_ORIGIN = object()

    def __init__(self, hub: CanHub, cfg: dict):
        self.hub = hub
        self.listen_port = int(cfg.get("udp_listen_port", 15731))
        self.dest_port = int(cfg.get("udp_dest_port", 15730))
        self.tcp_port = int(cfg.get("tcp_port", 15731))
        self.broadcast = cfg.get("broadcast", "255.255.255.255")
        self.tcp_clients: set[asyncio.StreamWriter] = set()
        self.udp_peers: set[str] = set()
        self._udp_out: asyncio.DatagramTransport | None = None
        self._warned_config = False
        hub.add_listener(self._on_frame)

    async def start(self):
        loop = asyncio.get_running_loop()
        await loop.create_datagram_endpoint(lambda: _UdpProtocol(self),
                                            local_addr=("0.0.0.0", self.listen_port))
        self._udp_out, _ = await loop.create_datagram_endpoint(
            asyncio.DatagramProtocol, local_addr=("0.0.0.0", 0), allow_broadcast=True)
        await asyncio.start_server(self._tcp_client, "0.0.0.0", self.tcp_port)
        log.info("can2lan aktiv: UDP %d -> %s:%d, TCP %d",
                 self.listen_port, self.broadcast, self.dest_port, self.tcp_port)

    async def from_client(self, frame: Frame, origin):
        if frame.command == CMD_CONFIG_DATA and not self._warned_config:
            self._warned_config = True
            log.warning("Config-Data-Anfrage (0x20) erhalten – wird von TiRail nicht beantwortet")
        await self.hub.send(frame, origin)

    def _on_frame(self, frame: Frame, origin):
        raw = frame.to_lan()
        if origin is not self.UDP_ORIGIN and self._udp_out:
            try:
                self._udp_out.sendto(raw, (self.broadcast, self.dest_port))
            except OSError as e:
                log.debug("UDP-Broadcast fehlgeschlagen: %s", e)
        for w in list(self.tcp_clients):
            if w is origin:
                continue
            try:
                w.write(raw)
            except Exception:
                self.tcp_clients.discard(w)

    async def _tcp_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        peer = writer.get_extra_info("peername")
        log.info("can2lan TCP-Client verbunden: %s", peer)
        self.tcp_clients.add(writer)
        try:
            while True:
                raw = await reader.readexactly(13)
                await self.from_client(Frame.from_lan(raw), writer)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.tcp_clients.discard(writer)
            writer.close()
            log.info("can2lan TCP-Client getrennt: %s", peer)

    @property
    def client_count(self) -> int:
        return len(self.tcp_clients) + len(self.udp_peers)
