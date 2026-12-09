"""Asender: paint Blender textures live in Aseprite.

Messages between Blender and Aseprite are binary WebSocket frames:
four text lines (kind, image name, width, height) followed by a body.
  OPEN  Blender -> Aseprite  body = RGBA8 pixels, top row first
  UV    Blender -> Aseprite  body = one face per line: "<selected 0/1> x y x y ..." in pixels
  CANVAS Blender -> Aseprite body = empty; grow the sprite canvas to width x height, content stays top-left
  IMAGE Aseprite -> Blender  body = RGBA8 pixels, top row first
"""
import math

import bmesh
import bpy
import numpy as np

from . import materials, ws

PORT = 34620

server = None
server_error = ""
opened = set()   # image names sent to Aseprite
touched = set()  # image names painted from Aseprite, saved with the .blend
last_uv = None
was_connected = False
ticks = 0
# Blender's undo restores UVs but never image pixels or size. Remember which texture size each UV layout
# was made for, so after an undo the canvas can follow the UVs. Lives as long as the undo history: this session.
layouts = {}     # (mesh name, hash of its UVs) -> (width, height)
no_room = set()  # mesh names whose last Unwrap New Faces ran out of texture space
pending = {}     # image name -> newest IMAGE (w, h, body) received this tick


def message(kind, name, w, h, body):
    return f"{kind}\n{name}\n{w}\n{h}\n".encode() + body


def find_image(obj):
    return materials.color_image(obj.active_material)


def image_bytes(img):
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    return (px.reshape(h, w, 4)[::-1] * 255 + 0.5).clip(0, 255).astype(np.uint8).tobytes()


def set_pixels(img, w, h, raw):
    px = np.frombuffer(raw, np.uint8).reshape(h, w, 4)[::-1].astype(np.float32) / 255
    img.pixels.foreach_set(px.ravel())
    img.update()
    img.update_tag()
    touched.add(img.name)
    materials.refresh(img)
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
    if kind == b"IMAGE" and 0 < w * h and len(body) == w * h * 4:
        pending[name] = (w, h, body)  # several frames in one poll: only the newest is worth applying


def apply_pending():
    for name, (w, h, body) in pending.items():
        img = bpy.data.images.get(name)
        if img is None:
            continue
        if (w, h) != tuple(img.size):
            # Blender owns the canvas size (the UVs depend on it); put Aseprite back instead of scaling pixels
            server.broadcast(message("CANVAS", name, img.size[0], img.size[1], b""))
            continue
        set_pixels(img, w, h, body)
    pending.clear()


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


def uv_area(pts):
    return abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))) / 2


def faces_without_uv(obj):
    """Indices of faces whose UVs have collapsed to a line or point, as extrude leaves them."""
    return [i for i, (_, pts) in enumerate(uv_faces(obj)) if uv_area(pts) < 1e-8]


def unwrap_new(obj, w, h):
    """Unwrap collapsed faces at the pixel size of the others and pack them into free texture space.
    Must run in Edit Mode. Returns (faces unwrapped, whether they fit on the texture)."""
    me = obj.data
    bm = bmesh.from_edit_mesh(me)
    uv = bm.loops.layers.uv.active
    bm.faces.ensure_lookup_table()
    new = {f.index for f in bm.faces if uv_area([l[uv].uv for l in f.loops]) < 1e-8}
    if not new:
        return 0, True
    saved_select = [f.select for f in bm.faces]
    saved_pin = [[l[uv].pin_uv for l in f.loops] for f in bm.faces]
    saved_uv = {i: [l[uv].uv.copy() for l in bm.faces[i].loops] for i in new}
    old = [f for f in bm.faces if f.index not in new]
    old_uv = sum(uv_area([l[uv].uv for l in f.loops]) for f in old)
    old_3d = sum(f.calc_area() for f in old)

    for f in bm.faces:
        f.select = f.index in new
    bmesh.update_edit_mesh(me)
    bpy.ops.uv.smart_project(island_margin=0.0)

    bm = bmesh.from_edit_mesh(me)
    uv = bm.loops.layers.uv.active
    bm.faces.ensure_lookup_table()
    faces = [bm.faces[i] for i in new]
    new_uv = sum(uv_area([l[uv].uv for l in f.loops]) for f in faces)
    new_3d = sum(f.calc_area() for f in faces)
    if old_uv > 0 and old_3d > 0 and new_uv > 0 and new_3d > 0:
        k = math.sqrt((old_uv / old_3d) / (new_uv / new_3d))  # same pixels per metre as the painted faces
        for f in faces:
            for l in f.loops:
                l[uv].uv *= k
    for f in bm.faces:
        f.select = True
        for l in f.loops:
            l[uv].pin_uv = f.index not in new  # painted islands stay exactly where they are
    bmesh.update_edit_mesh(me)
    bpy.ops.uv.select_all(action="SELECT")
    # margin 0: a 1 px gap does not fit the tight layouts pixel art textures use
    bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=False, scale=False, margin_method="FRACTION",
                            margin=0.0, pin=True, pin_method="LOCKED", shape_method="CONCAVE")

    bm = bmesh.from_edit_mesh(me)
    uv = bm.loops.layers.uv.active
    bm.faces.ensure_lookup_table()
    fits = True
    for i in new:
        for l in bm.faces[i].loops:
            # shortcut: snaps each corner to the pixel grid; islands with non-integer pixel sizes may touch by 1 px
            u, v = round(l[uv].uv.x * w) / w, round(l[uv].uv.y * h) / h
            l[uv].uv = (u, v)
            fits = fits and 0 <= u <= 1 and 0 <= v <= 1
    for f in bm.faces:
        if not fits and f.index in new:
            for l, co in zip(f.loops, saved_uv[f.index]):
                l[uv].uv = co
        f.select = saved_select[f.index]
        for l, pin in zip(f.loops, saved_pin[f.index]):
            l[uv].pin_uv = pin
    bmesh.update_edit_mesh(me)
    return len(new), fits


def resize_canvas(img, w, h):
    """Change the canvas size without scaling: pixels stay anchored top-left, new area is white."""
    ow, oh = img.size
    px = np.empty(ow * oh * 4, np.float32)
    img.pixels.foreach_get(px)
    out = np.ones((h, w, 4), np.float32)  # white, like a new Asender texture
    cw, ch = min(w, ow), min(h, oh)
    out[h - ch:, :cw] = px.reshape(oh, ow, 4)[oh - ch:, :cw]  # Blender rows go bottom-up: the last rows are the top
    img.scale(w, h)
    img.pixels.foreach_set(out.ravel())
    img.update()
    touched.add(img.name)
    materials.refresh(img)
    redraw(force=True)


def uv_key(obj):
    data = np.array([c for _, pts in uv_faces(obj) for p in pts for c in p], np.float32)
    return obj.data.name, hash(data.tobytes())


def remember_layout(obj, img):
    layouts[uv_key(obj)] = tuple(img.size)


def objects_using(img):
    return [o for o in bpy.data.objects if o.type == "MESH" and any(
        s.material and s.material.node_tree and any(n.type == "TEX_IMAGE" and n.image == img
                                                    for n in s.material.node_tree.nodes)
        for s in o.material_slots)]


def double_texture(img):
    """Grow the canvas to 2x, old pixels in the top-left quarter, and move the UVs of every mesh using it.
    Objects must be in Object Mode."""
    w, h = img.size
    users = [o for o in objects_using(img) if o.data.uv_layers.active]
    for o in users:
        layouts[uv_key(o)] = (w, h)  # so an undo back to these UVs shrinks the canvas again
    resize_canvas(img, 2 * w, 2 * h)
    for me in {o.data for o in users}:
        layer = me.uv_layers.active
        co = np.empty(len(layer.uv) * 2, np.float32)
        layer.uv.foreach_get("vector", co)
        co = co.reshape(-1, 2)
        co[:, 0] *= 0.5
        co[:, 1] = 0.5 + co[:, 1] * 0.5
        layer.uv.foreach_set("vector", co.ravel())
        me.update()
    for o in users:
        layouts[uv_key(o)] = (2 * w, 2 * h)  # and a redo grows it back


@bpy.app.handlers.persistent
def on_undo(*_):
    """After Ctrl+Z / Ctrl+Shift+Z: give the texture the size its (restored) UVs were made for."""
    obj = bpy.context.view_layer.objects.active if bpy.context.view_layer else None
    if obj is None or obj.type != "MESH" or not obj.data.uv_layers:
        return
    img = find_image(obj)
    if img is None:
        return
    size = layouts.get(uv_key(obj))
    if size and size != tuple(img.size):
        resize_canvas(img, *size)
        if server and server.connected() and img.name in opened:
            server.broadcast(message("CANVAS", img.name, size[0], size[1], b""))
    else:
        materials.refresh(img)  # material choices may have been undone; the baked maps follow
    resend_uv(obj, img)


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
    apply_pending()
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
    name = f"{obj.name}_texture"
    img = bpy.data.images.get(name)
    if img is None or img.users:  # an undo can strip the material but keep the image: reuse it, painting and all
        img = bpy.data.images.new(name, size, size, alpha=True)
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
        remember_layout(obj, img)
        materials.refresh(img)
        if server is None or not server.connected():
            self.report({"WARNING"}, "Aseprite is not connected. Open Aseprite, then press again")
            return {"FINISHED"}
        w, h = img.size
        server.broadcast(message("OPEN", img.name, w, h, image_bytes(img)))
        send_uv(obj, img, force=True)
        broken = faces_without_uv(obj)
        if broken:
            self.report({"WARNING"}, f"{len(broken)} faces have no UV space and cannot be painted. "
                                     "Click Unwrap New Faces")
        return {"FINISHED"}


def mesh_with_uv(context):
    obj = context.active_object
    return obj is not None and obj.type == "MESH" and bool(obj.data.uv_layers)


def resend_uv(obj, img):
    if server and server.connected() and img and img.name in opened:
        send_uv(obj, img, force=True)


class ASENDER_OT_unwrap_new(bpy.types.Operator):
    bl_idname = "asender.unwrap_new"
    bl_label = "Unwrap New Faces"
    bl_description = ("Give faces that have no UV space (for example after Extrude) their own spot on the texture, "
                      "at the same pixel size as the rest. Faces you already painted do not move")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return mesh_with_uv(context)

    def execute(self, context):
        obj = context.active_object
        img = find_image(obj)
        w, h = img.size if img else (int(context.scene.asender_size),) * 2
        mode = obj.mode
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            count, fits = unwrap_new(obj, w, h)
        finally:
            bpy.ops.object.mode_set(mode=mode)
        if count == 0:
            self.report({"INFO"}, "Every face already has UV space")
            return {"CANCELLED"}
        if not fits:
            no_room.add(obj.data.name)
            self.report({"WARNING"}, "Not enough free space on the texture. Click Double Texture Size, then try again")
            return {"CANCELLED"}
        no_room.discard(obj.data.name)
        if img:
            remember_layout(obj, img)
        resend_uv(obj, img)
        self.report({"INFO"}, f"Unwrapped {count} faces")
        return {"FINISHED"}


class ASENDER_OT_double(bpy.types.Operator):
    bl_idname = "asender.double_texture"
    bl_label = "Double Texture Size"
    bl_description = ("Double the texture canvas to make room for new faces. Painted pixels stay in place and the "
                      "UVs are moved to match")
    bl_options = {"REGISTER", "UNDO"}  # undo restores the UVs; on_undo then restores the matching canvas size

    @classmethod
    def poll(cls, context):
        return mesh_with_uv(context) and find_image(context.active_object) is not None

    def execute(self, context):
        obj = context.active_object
        img = find_image(obj)
        w, h = img.size
        if max(w, h) * 2 > 8192:
            self.report({"ERROR"}, "The texture is already as large as Asender allows (8192 px)")
            return {"CANCELLED"}
        mode = obj.mode
        bpy.ops.object.mode_set(mode="OBJECT")  # write Edit Mode changes to the mesh before moving its UVs
        double_texture(img)
        bpy.ops.object.mode_set(mode=mode)
        if server and server.connected() and img.name in opened:
            server.broadcast(message("CANVAS", img.name, 2 * w, 2 * h, b""))
        resend_uv(obj, img)
        self.report({"INFO"}, f"Texture is now {2 * w} x {2 * h}")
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
        obj = context.active_object
        img = find_image(obj) if obj and obj.type == "MESH" else None
        if img:
            col.label(text=f"Texture: {img.size[0]} x {img.size[1]}", icon="IMAGE_DATA")
        else:
            col.prop(context.scene, "asender_size")
        col.operator(ASENDER_OT_paint.bl_idname, icon="BRUSH_DATA")
        col.prop(context.scene, "asender_follow")
        if context.mode == "EDIT_MESH":
            col.label(text="Select faces to mark them in Aseprite", icon="INFO")
        if not mesh_with_uv(context):
            return
        # shortcut: counts collapsed faces on every redraw; cache per depsgraph update if heavy meshes lag
        broken = faces_without_uv(obj)
        if broken:
            box = col.box()
            box.label(text=f"{len(broken)} faces have no UV space", icon="ERROR")
            box.operator(ASENDER_OT_unwrap_new.bl_idname, icon="UV")
            if obj.data.name in no_room and img:
                box.label(text="No free space left on the texture")
                box.operator(ASENDER_OT_double.bl_idname, icon="FULLSCREEN_ENTER")
        if img:
            materials.draw(col, context, img)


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
    for img in bpy.data.images:
        if materials.is_props(img) and img.is_dirty:
            img.pack()  # baked material maps are always generated


classes = (ASENDER_OT_paint, ASENDER_OT_unwrap_new, ASENDER_OT_double, ASENDER_PT_panel)


def register():
    global server, server_error
    materials.register()
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.asender_size = bpy.props.EnumProperty(
        name="New texture size",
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
    bpy.app.handlers.undo_post.append(on_undo)
    bpy.app.handlers.redo_post.append(on_undo)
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
    for handlers in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if on_undo in handlers:
            handlers.remove(on_undo)
    del bpy.types.Scene.asender_follow
    del bpy.types.Scene.asender_size
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    materials.unregister()
