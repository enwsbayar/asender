"""Asender: paint Blender textures live in Aseprite.

Messages between Blender and Aseprite are binary WebSocket frames:
four text lines (kind, image name, width, height) followed by a body.
  OPEN  Blender -> Aseprite  body = RGBA8 pixels, top row first
  UV    Blender -> Aseprite  body = one face per line: "<selected 0/1> x y x y ..." in pixels
  IMAGE Aseprite -> Blender  body = RGBA8 pixels, top row first
"""
import bmesh
import bpy
import numpy as np

from . import ws

PORT = 34620

server = None
server_error = ""
opened = set()   # image names sent to Aseprite
touched = set()  # image names painted from Aseprite, saved with the .blend
last_uv = None
was_connected = False
ticks = 0


def message(kind, name, w, h, body):
    return f"{kind}\n{name}\n{w}\n{h}\n".encode() + body


def find_image(obj):
    mat = obj.active_material
    if not mat or not mat.node_tree:
        return None
    nodes = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    if mat.node_tree.nodes.active in nodes:
        return mat.node_tree.nodes.active.image
    return nodes[0].image if nodes else None


def image_bytes(img):
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    return (px.reshape(h, w, 4)[::-1] * 255 + 0.5).clip(0, 255).astype(np.uint8).tobytes()


def set_pixels(img, w, h, raw):
    if tuple(img.size) != (w, h):
        img.scale(w, h)
    px = np.frombuffer(raw, np.uint8).reshape(h, w, 4)[::-1].astype(np.float32) / 255
    img.pixels.foreach_set(px.ravel())
    img.update()
    img.update_tag()
    touched.add(img.name)
    redraw(force=True)


def redraw(force=False):
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
                area.tag_redraw()
        if force and not bpy.app.background:
            # an unfocused Blender window may not repaint until it gets an event; draw and swap now
            with bpy.context.temp_override(window=win):
                bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)


def on_message(data):
    try:
        kind, name, w, h, body = data.split(b"\n", 4)
        w, h, name = int(w), int(h), name.decode()
    except ValueError:
        return
    img = bpy.data.images.get(name)
    if kind == b"IMAGE" and img and 0 < w * h and len(body) == w * h * 4:
        set_pixels(img, w, h, body)


def uv_faces(obj):
    """[(selected, [(u, v), ...]), ...] for every face of the active UV map."""
    me = obj.data
    if obj.mode == "EDIT":
        bm = bmesh.from_edit_mesh(me)
        uv = bm.loops.layers.uv.active
        if uv is None:
            return []
        return [(f.select, [l[uv].uv[:] for l in f.loops]) for f in bm.faces]
    layer = me.uv_layers.active
    if layer is None:
        return []
    # outside Edit Mode the stored selection is stale, so nothing is highlighted
    return [(False, [layer.uv[i].vector[:] for i in p.loop_indices]) for p in me.polygons]


def send_uv(obj, img, force=False):
    global last_uv
    w, h = img.size
    lines = []
    # shortcut: sends every face of the object, even faces using other materials; filter by material_index when multi-material lands
    for sel, pts in uv_faces(obj):
        coords = " ".join(f"{u * w:.2f} {(1 - v) * h:.2f}" for u, v in pts)
        lines.append(f"{int(sel)} {coords}")
    payload = message("UV", img.name, w, h, "\n".join(lines).encode())
    if force or payload != last_uv:
        last_uv = payload
        server.broadcast(payload)


def tick():
    global was_connected, ticks
    if server is None:
        return None
    server.poll()
    connected = server.connected()
    if connected != was_connected:
        was_connected = connected
        redraw()
    ticks += 1
    scene = bpy.context.scene
    obj = bpy.context.view_layer.objects.active if bpy.context.view_layer else None
    # shortcut: rebuilds the UV text every 0.3 s in Edit Mode; use a depsgraph dirty flag if big meshes lag
    if (connected and ticks % 3 == 0 and scene and scene.asender_follow and obj
            and obj.type == "MESH" and obj.mode == "EDIT"):
        img = find_image(obj)
        if img and img.name in opened:
            send_uv(obj, img)
    return 0.1


def new_texture(obj, size):
    img = bpy.data.images.new(f"{obj.name}_texture", size, size, alpha=True)
    img.generated_color = (1, 1, 1, 1)
    mat = obj.active_material
    if mat is None:
        mat = bpy.data.materials.new(f"{obj.name}_material")
        if obj.material_slots:
            obj.active_material = mat
        else:
            obj.data.materials.append(mat)
    if mat.node_tree is None:
        mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None) or nodes.new("ShaderNodeOutputMaterial")
        out.location = (300, 0)
        links.new(bsdf.outputs[0], out.inputs[0])
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"
    tex.location = (bsdf.location.x - 350, bsdf.location.y)
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nodes.active = tex
    return img


class ASENDER_OT_paint(bpy.types.Operator):
    bl_idname = "asender.paint"
    bl_label = "Paint in Aseprite"
    bl_description = "Open this object's texture in Aseprite (creates one if missing) and keep it in sync"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH"

    def execute(self, context):
        obj = context.active_object
        if not obj.data.uv_layers:
            self.report({"ERROR"}, "This object has no UV map. Unwrap it first (Edit Mode > U)")
            return {"CANCELLED"}
        img = find_image(obj) or new_texture(obj, int(context.scene.asender_size))
        for area in context.screen.areas if context.screen else ():
            if area.type == "VIEW_3D" and area.spaces.active.shading.type == "SOLID":
                area.spaces.active.shading.color_type = "TEXTURE"
        opened.add(img.name)
        if server is None or not server.connected():
            self.report({"WARNING"}, "Aseprite is not connected. Open Aseprite, then press again")
            return {"FINISHED"}
        w, h = img.size
        server.broadcast(message("OPEN", img.name, w, h, image_bytes(img)))
        send_uv(obj, img, force=True)
        return {"FINISHED"}


class ASENDER_PT_panel(bpy.types.Panel):
    bl_label = "Asender"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Asender"

    def draw(self, context):
        col = self.layout.column()
        if server is None:
            col.label(text=server_error or "Not running", icon="ERROR")
        elif server.connected():
            col.label(text="Aseprite connected", icon="CHECKMARK")
        else:
            col.label(text="Waiting for Aseprite...", icon="TIME")
        col.prop(context.scene, "asender_size")
        col.operator(ASENDER_OT_paint.bl_idname, icon="BRUSH_DATA")
        col.prop(context.scene, "asender_follow")
        if context.mode == "EDIT_MESH":
            col.label(text="Select faces to mark them in Aseprite", icon="INFO")


@bpy.app.handlers.persistent
def on_save(_):
    for name in touched:
        img = bpy.data.images.get(name)
        if img is None:
            continue
        if img.filepath and not img.packed_file:
            img.save()  # painted pixels go back to the texture file on disk
        else:
            img.pack()  # generated textures live inside the .blend
    touched.clear()


classes = (ASENDER_OT_paint, ASENDER_PT_panel)


def register():
    global server, server_error
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.asender_size = bpy.props.EnumProperty(
        name="New texture",
        description="Size of the texture created when the object has none",
        items=[(s, f"{s} x {s}", "") for s in ("16", "32", "64", "128", "256")],
        default="32",
    )
    bpy.types.Scene.asender_follow = bpy.props.BoolProperty(
        name="Show selected faces in Aseprite",
        description="In Edit Mode, outline and select the chosen faces on the Aseprite canvas",
        default=True,
    )
    bpy.app.handlers.save_pre.append(on_save)
    try:
        server = ws.Server(PORT, on_message)
        server_error = ""
    except OSError:
        server = None
        server_error = f"Port {PORT} is busy (another Blender open?)"
    bpy.app.timers.register(tick, persistent=True)


def unregister():
    global server
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    if server:
        server.close()
        server = None
    if on_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(on_save)
    del bpy.types.Scene.asender_follow
    del bpy.types.Scene.asender_size
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
