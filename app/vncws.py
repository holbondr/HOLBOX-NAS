#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Holbox NAS – konzole vlastních virtuálních počítačů v prohlížeči: WebSocket (noVNC) ↔ VNC soket QEMU.
Poslouchá jen na unix soketu pro nginx (/run/archa-nas-vncws/vncws.sock). nginx sem pustí jen požadavek
/vnc/<pc-název>, který předtím ověřil web (přihlášený správce – auth_request). Žádný port VNC do sítě.
Bez knihoven navíc (asyncio + vlastní minimální WebSocket, jen binární rámce)."""
import asyncio
import base64
import grp
import hashlib
import os
import re
import struct
import sys

SOCK_DIR = "/run/archa-nas-vncws"
SOCK = SOCK_DIR + "/vncws.sock"
VM_RUN = "/run/archa-nas-vm"
PATH_RE = re.compile(r"^/vnc/(pc-[a-z0-9][a-z0-9-]{0,26})$")
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME = 1 << 20


async def read_frame(r):
    """Jeden rámec od prohlížeče → (opcode, data). Klient musí maskovat (RFC 6455)."""
    b0, b1 = await r.readexactly(2)
    op, masked, ln = b0 & 0x0F, b1 & 0x80, b1 & 0x7F
    if ln == 126:
        ln = struct.unpack(">H", await r.readexactly(2))[0]
    elif ln == 127:
        ln = struct.unpack(">Q", await r.readexactly(8))[0]
    if not masked or ln > MAX_FRAME:
        raise ConnectionError("neplatný rámec")
    mask = await r.readexactly(4)
    data = bytearray(await r.readexactly(ln))
    for i in range(ln):
        data[i] ^= mask[i & 3]
    return op, bytes(data)


def frame(op, data):
    ln = len(data)
    if ln < 126:
        head = struct.pack(">BB", 0x80 | op, ln)
    elif ln < 65536:
        head = struct.pack(">BBH", 0x80 | op, 126, ln)
    else:
        head = struct.pack(">BBQ", 0x80 | op, 127, ln)
    return head + data


async def handle(cr, cw):
    vw = None
    try:
        head = await asyncio.wait_for(cr.readuntil(b"\r\n\r\n"), 10)
        lines = head.decode("latin-1").split("\r\n")
        method, path, _ = (lines[0].split(" ") + ["", "", ""])[:3]
        hdr = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                hdr[k.strip().lower()] = v.strip()
        m = PATH_RE.match(path)
        key = hdr.get("sec-websocket-key", "")
        host, origin = hdr.get("host", ""), hdr.get("origin", "")
        # jiná stránka by mohla zkusit konzoli otevřít s cookie správce – povolit jen stejný původ
        if method != "GET" or not m or "websocket" not in hdr.get("upgrade", "").lower() or not key \
                or origin not in (f"https://{host}", f"http://{host}"):
            cw.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await cw.drain()
            return
        vnc = f"{VM_RUN}/{m.group(1)}.vnc"
        try:
            vr, vw = await asyncio.wait_for(asyncio.open_unix_connection(vnc), 5)
        except (OSError, asyncio.TimeoutError):
            cw.write(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await cw.drain()
            return
        acc = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        proto = "binary" if "binary" in [p.strip() for p in hdr.get("sec-websocket-protocol", "").split(",")] else ""
        cw.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {acc}\r\n" + (f"Sec-WebSocket-Protocol: {proto}\r\n" if proto else "") + "\r\n").encode())
        await cw.drain()

        async def to_vnc():
            while True:
                op, data = await read_frame(cr)
                if op == 0x8:                               # zavření
                    cw.write(frame(0x8, data[:2]))
                    await cw.drain()
                    return
                if op == 0x9:                               # ping → pong
                    cw.write(frame(0xA, data))
                    await cw.drain()
                elif op in (0x0, 0x1, 0x2):
                    vw.write(data)
                    await vw.drain()

        async def to_ws():
            while True:
                data = await vr.read(65536)
                if not data:
                    return
                cw.write(frame(0x2, data))
                await cw.drain()

        tasks = [asyncio.create_task(to_vnc()), asyncio.create_task(to_ws())]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError, OSError, ValueError):
        pass
    finally:
        for w in (vw, cw):
            if w:
                try:
                    w.close()
                except OSError:
                    pass


async def main():
    os.makedirs(SOCK_DIR, exist_ok=True)
    if os.path.exists(SOCK):
        os.remove(SOCK)
    srv = await asyncio.start_unix_server(handle, SOCK, limit=65536)
    try:
        os.chown(SOCK, -1, grp.getgrnam("www-data").gr_gid)      # připojit se smí jen nginx
    except (KeyError, OSError):
        pass
    os.chmod(SOCK, 0o660)
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
