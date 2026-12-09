"""Self-check for the WebSocket server. Run: python tests/test_ws.py (no Blender needed)."""
import os
import socket
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "blender", "asender"))
import ws  # noqa: E402

# RFC 6455 section 1.3 example
assert ws.accept_key(b"dGhlIHNhbXBsZSBub25jZQ==") == b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo="

# Encode/decode round trip for all three length forms, masked like a client
for size in (0, 5, 125, 126, 70000):
    payload = bytes(range(256)) * (size // 256) + bytes(size % 256)
    buf = bytearray(ws.encode_frame(payload, mask=b"\x01\x02\x03\x04"))
    assert ws.decode_frames(buf) == [(True, 2, payload)] and not buf, size

# Partial frames stay in the buffer until complete
buf = bytearray(ws.encode_frame(b"hello", mask=b"abcd"))
tail = buf[5:]
del buf[5:]
assert ws.decode_frames(buf) == [] and len(buf) == 5
buf += tail
assert ws.decode_frames(buf) == [(True, 2, b"hello")]


def pump(server, until):
    for _ in range(200):
        server.poll()
        if until():
            return
        time.sleep(0.01)
    raise AssertionError("timeout")


def handshake(port, extra=b""):
    c = socket.create_connection(("127.0.0.1", port))
    c.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
              b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n"
              + extra + b"\r\n")
    return c


got = []
srv = ws.Server(0, got.append)
port = srv.sock.getsockname()[1]

# Browser page (has Origin) is refused
bad = handshake(port, b"Origin: http://evil.example\r\n")
pump(srv, lambda: not srv.clients)
bad.close()

# Real client (Aseprite's ixwebsocket sends a ws:// Origin): handshake, messages both ways
c = handshake(port, b"Origin: ws://127.0.0.1:%d\r\n" % port)
pump(srv, srv.connected)
assert b"101" in c.recv(1024)
big = os.urandom(100000)
c.sendall(ws.encode_frame(big, mask=b"wxyz"))
pump(srv, lambda: got)
assert got == [big], "single message"
got.clear()

head = bytearray(ws.encode_frame(big[:10], mask=b"wxyz"))
head[0] = 0x02  # binary, FIN clear
rest = bytearray(ws.encode_frame(big[10:], mask=b"wxyz"))
rest[0] = 0x80  # continuation, FIN set
c.sendall(bytes(head) + bytes(rest))
pump(srv, lambda: got)
assert got == [big], "fragmented message"

# A 1 MiB texture (512 x 512) arrives within a few polls, not one 64 KiB read per poll
got.clear()
huge = os.urandom(1 << 20)
c.sendall(ws.encode_frame(huge, mask=b"wxyz"))
for polls in range(1, 50):
    srv.poll()
    if got:
        break
    time.sleep(0.01)
assert got == [huge] and polls < 10, f"1 MiB took {polls} polls"
got.clear()

srv.broadcast(b"pong-data")
c.settimeout(2)
data = c.recv(1024)
assert data == ws.encode_frame(b"pong-data")

c.close()
pump(srv, lambda: not srv.clients)

# Shutting down sends a close frame (1001 going away) to open clients
c = handshake(port)
pump(srv, srv.connected)
c.recv(1024)
srv.close()
buf = bytearray(c.recv(1024))
assert ws.decode_frames(buf) == [(True, 8, b"\x03\xe9")]
c.close()
print("ok")
