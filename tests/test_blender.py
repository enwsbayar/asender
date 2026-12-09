"""End-to-end check of the Blender add-on with a fake Aseprite client.

Run: blender -b --factory-startup --python tests/test_blender.py
"""
import os
import socket
import sys
import tempfile
import time

import bmesh
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blender"))
import asender  # noqa: E402
from asender import ws  # noqa: E402

asender.PORT = 34699  # stay clear of a real Blender running the add-on
asender.register()
srv = asender.server
assert srv, asender.server_error


def wait(cond):
    for _ in range(300):
        srv.poll()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("timeout")


def read_messages(sock, count):
    buf, out = bytearray(), []
    sock.settimeout(3)
    while len(out) < count:
        buf += sock.recv(1 << 16)
        out += [p for _, _, p in ws.decode_frames(buf)]
    return out


client = socket.create_connection(("127.0.0.1", asender.PORT))
client.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n")
wait(srv.connected)
assert b"101" in client.recv(1024)

# Paint button on the default cube: creates a 32 px texture, sends OPEN then UV
cube = bpy.data.objects["Cube"]
bpy.context.view_layer.objects.active = cube
assert bpy.ops.asender.paint() == {"FINISHED"}
img = asender.find_image(cube)
assert img and tuple(img.size) == (32, 32)
opened, uv = read_messages(client, 2)
assert opened.startswith(b"OPEN\n" + img.name.encode() + b"\n32\n32\n")
assert len(opened.split(b"\n", 4)[4]) == 32 * 32 * 4
assert uv.startswith(b"UV\n") and uv.count(b"\n") == 4 + 5  # 6 faces

# Aseprite sends a red texture back
red = bytes([255, 0, 0, 255]) * (32 * 32)
client.sendall(ws.encode_frame(f"IMAGE\n{img.name}\n32\n32\n".encode() + red, mask=b"abcd"))
wait(lambda: img.pixels[0] > 0.99 and img.pixels[1] < 0.01)

# Wrong-size body is ignored
client.sendall(ws.encode_frame(f"IMAGE\n{img.name}\n32\n32\n".encode() + b"xx", mask=b"abcd"))
wait(lambda: True)

# Edit Mode, one face selected: UV message marks exactly one face
bpy.ops.object.mode_set(mode="EDIT")
bm = bmesh.from_edit_mesh(cube.data)
for f in bm.faces:
    f.select = f.index == 0
bmesh.update_edit_mesh(cube.data)
asender.ticks = 2  # next tick is a UV tick
asender.tick()
(uv,) = read_messages(client, 1)
faces = uv.split(b"\n", 4)[4].split(b"\n")
assert sum(line.startswith(b"1 ") for line in faces) == 1, faces
bpy.ops.object.mode_set(mode="OBJECT")

# Saving packs the painted texture into the .blend
path = os.path.join(tempfile.mkdtemp(), "t.blend")
bpy.ops.wm.save_as_mainfile(filepath=path)
assert img.packed_file is not None

client.close()
asender.unregister()
print("ok")
