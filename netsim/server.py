"""Asyncio TCP (telnet-compatible) front-end for simulated devices."""

from __future__ import annotations

import asyncio
from typing import List

from .engine import Session
from .topology import SimDevice, Topology

IAC = 255


def _strip_telnet(data: bytes) -> bytes:
    """Remove telnet IAC negotiation sequences from *data*."""
    out = bytearray()
    i = 0
    while i < len(data):
        b = data[i]
        if b == IAC:
            if i + 1 < len(data) and data[i + 1] == IAC:
                out.append(IAC)
                i += 2
                continue
            if i + 1 < len(data) and data[i + 1] in (251, 252, 253, 254):
                i += 3  # IAC WILL/WONT/DO/DONT <opt>
                continue
            i += 2
            continue
        out.append(b)
        i += 1
    return bytes(out)


async def handle_connection(device: SimDevice,
                            reader: asyncio.StreamReader,
                            writer: asyncio.StreamWriter) -> None:
    def send(text: str) -> None:
        writer.write(text.replace("\n", "\r\n").encode())

    session = Session(device.state, device.personality, send)
    banner = device.personality.banner()
    if banner:
        send(banner + "\n")
    try:
        while not session.done:
            send(session.prompt())
            await writer.drain()
            raw = await reader.readline()
            if not raw:
                break
            line = _strip_telnet(raw).decode(errors="replace").rstrip("\r\n")
            session.handle_line(line)
    except (ConnectionResetError, asyncio.IncompleteReadError):
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def serve_topology(topo: Topology, host: str = "127.0.0.1") -> None:
    servers: List[asyncio.AbstractServer] = []
    for name, dev in topo.devices.items():
        if dev.port is None:
            continue

        def make_handler(d: SimDevice):
            async def _handler(reader, writer):
                await handle_connection(d, reader, writer)
            return _handler

        server = await asyncio.start_server(make_handler(dev), host, dev.port)
        servers.append(server)
        p = dev.personality
        print(f"  {name:<12} {p.display_name:<17} {p.model:<18} "
              f"{p.version:<12} telnet {host} {dev.port}")
    if not servers:
        raise SystemExit("no device in the topology has a 'port' configured")
    print("Ready. Connect with: telnet/nc to the ports above. Ctrl-C to stop.")
    await asyncio.gather(*(s.serve_forever() for s in servers))


def run_server(topo: Topology, host: str = "127.0.0.1") -> None:
    try:
        asyncio.run(serve_topology(topo, host))
    except KeyboardInterrupt:
        print("\nStopped.")
