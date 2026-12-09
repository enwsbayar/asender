"""Minimal WebSocket server (RFC 6455), standard library only.

Runs on the Blender main thread: call poll() from a timer, it never blocks.
Listens on 127.0.0.1 only and rejects browser connections (web page Origin).
"""
import base64
import hashlib
import select
import socket
import struct

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_MESSAGE = 128 * 1024 * 1024  # 4096x4096 RGBA is 64 MiB


def accept_key(key):
    return base64.b64encode(hashlib.sha1(key.strip() + GUID).digest())


def encode_frame(payload, opcode=2, mask=None):
    n = len(payload)
    bit = 0x80 if mask else 0
    if n < 126:
        head = struct.pack("!BB", 0x80 | opcode, bit | n)
    elif n < 65536:
        head = struct.pack("!BBH", 0x80 | opcode, bit | 126, n)
    else:
        head = struct.pack("!BBQ", 0x80 | opcode, bit | 127, n)
    if mask:
        return head + mask + unmask(payload, mask)
    return head + payload


def unmask(data, mask):
    n = len(data)
    if n == 0:
        return b""
    key = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(n, "big")


def decode_frames(buf):
    """Remove every complete frame from bytearray buf; return [(fin, opcode, payload)]."""
    out = []
    while len(buf) >= 2:
        b0, b1 = buf[0], buf[1]
        n, i = b1 & 0x7F, 2
        if n == 126:
            if len(buf) < 4:
                break
            n, i = struct.unpack_from("!H", buf, 2)[0], 4
        elif n == 127:
            if len(buf) < 10:
                break
            n, i = struct.unpack_from("!Q", buf, 2)[0], 10
        if n > MAX_MESSAGE:
            raise ValueError("frame too large")
        mask = None
        if b1 & 0x80:
            if len(buf) < i + 4:
                break
            mask, i = bytes(buf[i:i + 4]), i + 4
        if len(buf) < i + n:
            break
        data = bytes(buf[i:i + n])
        del buf[:i + n]
        out.append((bool(b0 & 0x80), b0 & 0x0F, unmask(data, mask) if mask else data))
    return out


class _Client:
    def __init__(self):
        self.buf = bytearray()
        self.open = False
        self.parts = []


class Server:
    def __init__(self, port, on_message):
        self.on_message = on_message
        self.clients = {}
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(4)
        self.sock.setblocking(False)

    def connected(self):
        return any(c.open for c in self.clients.values())

    def poll(self):
        readable, _, _ = select.select([self.sock, *self.clients], [], [], 0)
        for s in readable:
            if s is self.sock:
                conn, _ = s.accept()
                conn.setblocking(True)  # recv only runs after select says data is waiting
                self.clients[conn] = _Client()
            elif s in self.clients:
                self._read(s)
                # drain what is already waiting: one 64 KiB read per tick capped sync at 640 KB/s, so a
                # 512 px texture took seconds to arrive. Bounded to 64 MiB per poll to keep Blender responsive.
                for _ in range(1024):
                    if s not in self.clients or not select.select([s], [], [], 0)[0]:
                        break
                    self._read(s)

    def broadcast(self, payload):
        frame = encode_frame(payload)
        for s, c in list(self.clients.items()):
            if c.open:
                try:
                    s.sendall(frame)
                except OSError:
                    self._drop(s)

    def close(self):
        for s, c in list(self.clients.items()):
            if c.open:
                try:
                    # a bare TCP close leaves Aseprite's client hanging; a close frame makes it reconnect
                    s.sendall(encode_frame(struct.pack("!H", 1001), 8))
                except OSError:
                    pass
            self._drop(s)
        self.sock.close()

    def _drop(self, s):
        self.clients.pop(s, None)
        s.close()

    def _read(self, s):
        c = self.clients[s]
        try:
            data = s.recv(1 << 16)
        except OSError:
            data = b""
        if not data:
            return self._drop(s)
        c.buf += data
        if not c.open and not self._handshake(s, c):
            return
        try:
            frames = decode_frames(c.buf)
        except ValueError:
            return self._drop(s)
        for fin, op, payload in frames:
            if op == 8:
                return self._drop(s)
            if op == 9:
                s.sendall(encode_frame(payload, 10))
            elif op in (0, 1, 2):
                c.parts.append(payload)
                if fin:
                    self.on_message(b"".join(c.parts))
                    c.parts.clear()

    def _handshake(self, s, c):
        end = c.buf.find(b"\r\n\r\n")
        if end < 0:
            if len(c.buf) > 16384:
                self._drop(s)
            return False
        lines = bytes(c.buf[:end]).decode("latin-1").split("\r\n")[1:]
        del c.buf[:end + 4]
        headers = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines)}
        key = headers.get("sec-websocket-key")
        origin = headers.get("origin", "ws://")
        # browsers always send an http(s)/file/null Origin; Aseprite's client sends ws://host:port
        if not key or not origin.startswith("ws://"):
            self._drop(s)
            return False
        s.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                  b"Connection: Upgrade\r\nSec-WebSocket-Accept: "
                  + accept_key(key.encode()) + b"\r\n\r\n")
        c.open = True
        return True
