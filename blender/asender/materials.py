"""Colour materials: every colour painted on the texture gets a material (matte, metal, glow...).

The choices live on the Blender material (saved with the .blend, undoable). They are baked into two hidden
"<texture>_props" images wired into the Principled BSDF, so nobody has to touch shader nodes:
  props A: R = roughness, G = metallic, B = transmission
  props B: R = emission strength / 10, G = alpha, B = sheen
"""
import bpy
import numpy as np

MAX_COLORS = 256          # more than this is a photo-like texture, not a pixel art palette
MAX_PIXELS = 1024 * 1024  # baking bigger textures on every stroke would stall painting
EMISSION_MAX = 10.0

PRESETS = {
    "MATTE": dict(roughness=1.0, metallic=0.0, emission=0.0, alpha=1.0, transmission=0.0, sheen=0.0),
    "PLASTIC": dict(roughness=0.35, metallic=0.0, emission=0.0, alpha=1.0, transmission=0.0, sheen=0.0),
    "METAL": dict(roughness=0.3, metallic=1.0, emission=0.0, alpha=1.0, transmission=0.0, sheen=0.0),
    "GLOW": dict(roughness=1.0, metallic=0.0, emission=4.0, alpha=1.0, transmission=0.0, sheen=0.0),
    # see-through but keeps its color; real transmission looked almost invisible in Eevee
    "GLASS": dict(roughness=0.05, metallic=0.0, emission=0.0, alpha=0.5, transmission=0.0, sheen=0.0),
    "FABRIC": dict(roughness=1.0, metallic=0.0, emission=0.0, alpha=1.0, transmission=0.0, sheen=1.0),
}
PRESET_ITEMS = [
    ("MATTE", "Matte", "Flat, no shine (stone, wood, skin)"),
    ("PLASTIC", "Plastic", "Soft shine"),
    ("METAL", "Metal", "Shiny metal that reflects its surroundings"),
    ("GLOW", "Glow", "Gives off light (lava, lamps, screens, magic)"),
    ("GLASS", "Glass", "See-through"),
    ("FABRIC", "Fabric", "Soft cloth sheen"),
    ("CUSTOM", "Custom", "Values set by hand under Advanced"),
]
used = {}  # image name -> set of hex colours painted on it now ("too_big" / "too_many" when skipped)
_applying = False


def is_props(img):
    return bool(img.get("asender_props"))


def color_image(mat):
    """The texture painted in Aseprite: the active image node, else the first, skipping Asender's own maps."""
    if not mat or not mat.node_tree:
        return None
    nodes = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and not is_props(n.image)]
    if mat.node_tree.nodes.active in nodes:
        return mat.node_tree.nodes.active.image
    return nodes[0].image if nodes else None


def materials_using(img):
    return [m for m in bpy.data.materials if color_image(m) == img]


def _keys(img):
    """Per pixel colour key (0xRRGGBB) and whether the pixel is painted at all."""
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = (px.reshape(-1, 4) * 255 + 0.5).astype(np.int32)
    return (px[:, 0] << 16) | (px[:, 1] << 8) | px[:, 2], px[:, 3] > 0


def _apply_preset(self, context):
    global _applying
    if self.preset == "CUSTOM":
        return
    _applying = True
    try:
        for k, v in PRESETS[self.preset].items():
            setattr(self, k, v)
    finally:
        _applying = False
    bake(self.id_data)
    if self.preset != "MATTE":
        _show_materials(context)


def _changed(self, context):
    if _applying:
        return
    if self.preset != "CUSTOM" and any(abs(getattr(self, k) - v) > 1e-4 for k, v in PRESETS[self.preset].items()):
        self["preset"] = len(PRESET_ITEMS) - 1  # CUSTOM, without running _apply_preset
        self["transmission"] = self["sheen"] = 0.0  # no sliders for these, so drop what the old preset left behind
    bake(self.id_data)
    _show_materials(context)


def _show_materials(context):
    """Solid view hides materials; switch 3D views to Material Preview so the choice is visible right away."""
    for area in context.screen.areas if context and context.screen else ():
        if area.type == "VIEW_3D" and area.spaces.active.shading.type == "SOLID":
            area.spaces.active.shading.type = "MATERIAL"


def _swatch(self):
    v = int(self.hex, 16)
    return ((v >> 16) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255)


class ASENDER_ColorMaterial(bpy.types.PropertyGroup):
    hex: bpy.props.StringProperty()
    color: bpy.props.FloatVectorProperty(subtype="COLOR_GAMMA", size=3, get=_swatch, set=lambda s, v: None,
                                         description="A colour painted on the texture")
    preset: bpy.props.EnumProperty(name="Material", items=PRESET_ITEMS, default="MATTE", update=_apply_preset,
                                   description="What every pixel of this colour is made of")
    roughness: bpy.props.FloatProperty(name="Roughness", min=0, max=1, default=1, update=_changed,
                                       description="0 is mirror-like, 1 is fully matte")
    metallic: bpy.props.FloatProperty(name="Metallic", min=0, max=1, default=0, update=_changed)
    emission: bpy.props.FloatProperty(name="Glow", min=0, max=EMISSION_MAX, default=0, update=_changed,
                                      description="How much light this colour gives off")
    alpha: bpy.props.FloatProperty(name="Opacity", min=0, max=1, default=1, update=_changed)
    transmission: bpy.props.FloatProperty(min=0, max=1, default=0, update=_changed)
    sheen: bpy.props.FloatProperty(min=0, max=1, default=0, update=_changed)


def sync(mat, img):
    """Add an entry for every newly painted colour, then bake. Called whenever the texture changes."""
    if img.size[0] * img.size[1] > MAX_PIXELS:
        used[img.name] = "too_big"
        return
    keys, painted = _keys(img)
    present = np.unique(keys[painted])
    if len(present) > MAX_COLORS:
        used[img.name] = "too_many"
        return
    used[img.name] = {f"{k:06x}" for k in present}
    known = {e.hex for e in mat.asender_colors}
    for k in sorted(used[img.name] - known):
        mat.asender_colors.add().hex = k
    bake(mat, keys)


def refresh(img):
    for mat in materials_using(img):
        sync(mat, img)


def bake(mat, keys=None):
    """Write the material choices into the props maps. Nothing is created while every colour is still Matte."""
    img = color_image(mat)
    if img is None or img.size[0] * img.size[1] > MAX_PIXELS:
        return
    a_name, b_name = f"{img.name}_props_a", f"{img.name}_props_b"
    plain = all(e.preset == "MATTE" for e in mat.asender_colors)
    if plain and a_name not in bpy.data.images:
        return
    if keys is None:
        keys, _ = _keys(img)
    uniq, inverse = np.unique(keys, return_inverse=True)
    entries = {int(e.hex, 16): e for e in mat.asender_colors}
    matte = PRESETS["MATTE"]
    table = np.array([[getattr(entries[k], f) if k in entries else matte[f]
                       for f in ("roughness", "metallic", "transmission", "emission", "alpha", "sheen")]
                      for k in uniq.tolist()], np.float32).reshape(-1, 6)
    table[:, 3] /= EMISSION_MAX
    values = table[inverse]  # one row of six values per pixel
    w, h = img.size
    for name, cols in ((a_name, values[:, 0:3]), (b_name, values[:, 3:6])):
        out = bpy.data.images.get(name)
        if out is None:
            out = bpy.data.images.new(name, w, h, alpha=False)
            out.colorspace_settings.name = "Non-Color"
            out["asender_props"] = True
        elif tuple(out.size) != (w, h):
            out.scale(w, h)
        rgba = np.ones((w * h, 4), np.float32)
        rgba[:, :3] = cols
        out.pixels.foreach_set(rgba.ravel())
        out.update()
    _wire(mat, img, bpy.data.images[a_name], bpy.data.images[b_name])


def _wire(mat, img, a, b):
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    color = next((n for n in nodes if n.type == "TEX_IMAGE" and n.image == img), None)
    if bsdf is None or color is None or "Asender A" in nodes:
        return
    x, y = color.location.x, color.location.y - 320
    for name, image, outputs in (("Asender A", a, ("Roughness", "Metallic", "Transmission Weight")),
                                 ("Asender B", b, ("Emission Strength", "Alpha", "Sheen Weight"))):
        tex = nodes.new("ShaderNodeTexImage")
        tex.name = tex.label = name
        tex.image, tex.interpolation, tex.location = image, "Closest", (x, y)
        sep = nodes.new("ShaderNodeSeparateColor")
        sep.location = (x + 300, y)
        links.new(tex.outputs["Color"], sep.inputs[0])
        for out, target in zip(sep.outputs, outputs):
            if target == "Emission Strength":
                mul = nodes.new("ShaderNodeMath")
                mul.operation, mul.location = "MULTIPLY", (x + 480, y + 60)
                mul.inputs[1].default_value = EMISSION_MAX
                links.new(out, mul.inputs[0])
                out = mul.outputs[0]
            links.new(out, bsdf.inputs[target])
        y -= 320
    links.new(color.outputs["Color"], bsdf.inputs["Emission Color"])
    nodes.active = color  # keep Paint in Aseprite on the colour texture


class ASENDER_OT_refresh_colors(bpy.types.Operator):
    bl_idname = "asender.refresh_colors"
    bl_label = "Find Colors"
    bl_description = "List the colors painted on the texture so each can get a material"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mat = context.active_object.active_material
        sync(mat, color_image(mat))
        return {"FINISHED"}


def draw(layout, context, img):
    mat = context.active_object.active_material
    box = layout.box()
    box.label(text="Materials", icon="MATERIAL")
    state = used.get(img.name)
    if state == "too_big":
        box.label(text="Texture too large for color materials")
        return
    if state == "too_many":
        box.label(text=f"More than {MAX_COLORS} colors on the texture")
        return
    entries = [e for e in mat.asender_colors if state is None or e.hex in state]
    if state is None or not entries:
        box.operator(ASENDER_OT_refresh_colors.bl_idname, icon="FILE_REFRESH")
        return
    advanced = context.scene.asender_advanced
    col = box.column(align=True)
    for e in entries:
        row = col.split(factor=0.25, align=True)
        row.prop(e, "color", text="")
        row.prop(e, "preset", text="")
        if advanced:
            sub = col.column(align=True)
            for f in ("roughness", "metallic", "emission", "alpha"):
                sub.prop(e, f, slider=True)
            col.separator()
    box.prop(context.scene, "asender_advanced")
    shading = context.space_data.shading.type if context.space_data else "SOLID"
    if shading not in {"MATERIAL", "RENDERED"}:
        box.label(text="Press Z > Material Preview to see them", icon="INFO")


classes = (ASENDER_ColorMaterial, ASENDER_OT_refresh_colors)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Material.asender_colors = bpy.props.CollectionProperty(type=ASENDER_ColorMaterial)
    bpy.types.Scene.asender_advanced = bpy.props.BoolProperty(
        name="Advanced", description="Show the values behind each material")


def unregister():
    del bpy.types.Scene.asender_advanced
    del bpy.types.Material.asender_colors
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
