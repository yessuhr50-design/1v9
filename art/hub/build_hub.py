"""Pre-game hub: the game show's backstage green room.

Players spawn here, mess about with physics toys, change suit colour and cosmetics,
vote for a mode (1v1 / 2v2 / Free For All) and slap the big READY button.

Run:  python3 build_hub.py [--quick | --no-render]
Needs ../characters/characters.blend (run build_contestant.py first) for the contestants in the renders.

Outputs:
  hub.glb            the level: STATIC_* meshes, PROP_* physics props, MARK_* empties with glTF extras
  hub.blend          the level plus the populated showcase
  renders/overview.png, renders/floor.png, renders/map.png (labelled top-down layout)
"""
import bpy, bmesh, math, os, sys, random
from math import radians, degrees, sin, cos, pi
from mathutils import Vector, Matrix, Quaternion
from bpy_extras.object_utils import world_to_camera_view
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
REN = os.path.join(HERE, "renders"); os.makedirs(REN, exist_ok=True)
CHAR_BLEND = os.path.join(HERE, "..", "characters", "characters.blend")
QUICK = "--quick" in sys.argv
RENDER = "--no-render" not in sys.argv
random.seed(4)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ================================================================= helpers
def lin(h):
    h = h.lstrip("#")
    def c(v):
        v = int(v, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(h[0:2]), c(h[2:4]), c(h[4:6]), 1.0)

def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m

_M = {}
def mat(name, hexc, rough=0.85, metal=0.0, emit=0.0):
    if name in _M:
        return _M[name]
    m = new_mat(name)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(hexc)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = lin(hexc)
        b.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = lin(hexc)
    _M[name] = m
    return m

def img_mat(name, path, emit=1.0):
    m = new_mat(name)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(path)
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = emit
    return m

def select_only(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o

def prim(kind, name, loc, scale=(1, 1, 1), m=None, rot=(0, 0, 0), bevel=0.0, seg=16, cut=None, **kw):
    r = tuple(radians(a) for a in rot)
    if kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=max(6, seg // 2), radius=1, location=loc, rotation=r)
    elif kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(vertices=kw.get("verts", seg), radius=1, depth=2, location=loc, rotation=r)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=kw.get("verts", seg), radius1=1, radius2=kw.get("r2", 0.0), depth=2, location=loc, rotation=r)
    elif kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=2, location=loc, rotation=r)
    elif kind == "torus":
        bpy.ops.mesh.primitive_torus_add(major_radius=kw["R"], minor_radius=kw["r"], major_segments=kw.get("maj", 32),
                                         minor_segments=kw.get("mn", 8), location=loc, rotation=r)
    o = bpy.context.active_object
    o.name = name; o.data.name = name
    if cut:
        idx = "xyz".index(cut[0])
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if (v.co[idx] < -1e-4 if cut[1] else v.co[idx] > 1e-4)], context="VERTS")
        bm.to_mesh(o.data); bm.free()
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if m:
        if isinstance(m, (list, tuple)):
            for mm in m:
                o.data.materials.append(mm)
        else:
            o.data.materials.append(m)
    if bevel:
        mod = o.modifiers.new("Bevel", "BEVEL"); mod.width = bevel; mod.segments = 2; mod.limit_method = "ANGLE"
    if kind in ("sphere", "torus") and not bevel:
        bpy.ops.object.shade_smooth()
    else:
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=radians(40))
        except Exception:
            bpy.ops.object.shade_smooth()
    return o

def text(body, name, loc, size, m, rot=(90, 0, 0), extrude=0.03, align="CENTER"):
    bpy.ops.object.text_add(location=loc, rotation=tuple(radians(a) for a in rot))
    t = bpy.context.active_object
    t.data.body = body; t.data.align_x = align; t.data.align_y = "CENTER"
    t.data.size = size; t.data.extrude = extrude
    t.data.materials.append(m)
    bpy.ops.object.convert(target="MESH")
    t.name = name; t.data.name = name
    return t

def join(objs, name):
    for o in objs:
        if o.modifiers:
            select_only(o)
            for mod in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name; o.data.name = name
    return o

def origin_to_center(o):
    select_only(o)
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    return o

def marker(name, loc, role, radius=1.0, **extra):
    """Gameplay marker: an empty the engine reads via glTF extras (hub_role, radius, ...)."""
    e = bpy.data.objects.new(f"MARK_{name}", None)
    bpy.context.collection.objects.link(e)
    e.location = loc; e.empty_display_type = "CIRCLE" if role != "spawn" else "SINGLE_ARROW"
    e.empty_display_size = radius
    e["hub_role"] = role; e["radius"] = radius
    for k, v in extra.items():
        e[k] = v
    return e

def use_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    (parent.children if parent else scene.collection.children).link(col)
    def find(l):
        if l.collection == col:
            return l
        for c in l.children:
            r = find(c)
            if r:
                return r
    bpy.context.view_layer.active_layer_collection = find(bpy.context.view_layer.layer_collection)
    return col

# ================================================================= palette
SUIT_COLORS = {"Tangerine": "#FF8A3D", "Teal": "#2EC4B6", "Bubblegum": "#FF6FB5", "Lemon": "#FFD23F",
               "Grape": "#9B5DE5", "Lime": "#8AC926", "Sky": "#4DA3FF", "Tomato": "#EF476F"}
INK = mat("Ink", "#22202B", 0.8)
WHITE = mat("White", "#F6F3EE", 0.8)
BULB = mat("Bulb", "#FFE7A8", 0.4, emit=6.0)
MODE = {"1v1": ("#EF476F", "1 V 1"), "2v2": ("#4DA3FF", "2 V 2"), "ffa": ("#FFD23F", "FREE FOR ALL")}

hub = use_collection("Hub")
W, Dp = 13.0, 9.0     # half width / half depth of the room

# ================================================================= shell
statics = []
fa, fb = mat("FloorA", "#F2E6D8", 0.9), mat("FloorB", "#E4D2BF", 0.9)
tiles = {0: [], 1: []}
for ix in range(13):
    for iy in range(9):
        x, y = -W + 1 + ix * 2, -Dp + 1 + iy * 2
        tiles[(ix + iy) % 2].append(prim("cube", "Tile", (x, y, -0.05), (1, 1, 0.05), fa if (ix + iy) % 2 == 0 else fb))
statics += [join(tiles[0], "STATIC_FloorA"), join(tiles[1], "STATIC_FloorB")]

wa, wb = mat("WallA", "#5E548E", 0.9), mat("WallB", "#6D63A0", 0.9)
panels = [prim("cube", "Panel", (-W + 1 + i * 2, Dp + 0.15, 3.5), (1, 0.15, 3.5), wa if i % 2 == 0 else wb) for i in range(13)]
statics.append(join(panels, "STATIC_BackWall"))
side = mat("SideWall", "#F4D9C6", 0.9)
trim = mat("Trim", "#E07A5F", 0.8)
for sx, nm in ((-1, "Left"), (1, "Right")):
    statics.append(prim("cube", f"STATIC_{nm}Wall", (sx * (W + 0.15), 0, 2.25), (0.15, Dp + 0.3, 2.25), side))
    statics.append(prim("cube", f"STATIC_{nm}Trim", (sx * (W - 0.02), 0, 0.5), (0.03, Dp, 0.5), trim))
statics.append(prim("cube", "STATIC_BackTrim", (0, Dp - 0.02, 0.5), (W, 0.03, 0.5), trim))
statics.append(prim("cube", "STATIC_FrontLip", (0, -Dp - 0.2, 0.15), (W + 0.3, 0.2, 0.15), trim))

# stage lights along the top of the back wall
can = mat("LightCan", "#2B2D42", 0.5, metal=0.6)
cans = []
for i, x in enumerate((-10, -6, -2, 2, 6, 10)):
    cans.append(prim("cyl", "Can", (x, Dp - 0.5, 6.6), (0.28, 0.28, 0.35), can, rot=(-55, 0, 0), verts=16))
    cans.append(prim("cyl", "Lens", (x, Dp - 0.5 - 0.29, 6.6 - 0.2), (0.24, 0.24, 0.02), BULB, rot=(-55, 0, 0), verts=16))
statics.append(join(cans, "STATIC_StageLights"))

# ================================================================= mode doors (vote zones)
def bulb_frame(name, corners, spacing=0.36, r=0.06):
    pts = []
    for (a, b) in zip(corners, corners[1:]):
        a, b = Vector(a), Vector(b)
        n = max(1, int((b - a).length / spacing))
        pts += [a.lerp(b, i / n) for i in range(n)]
    return join([prim("sphere", "Bulb", tuple(p), (r,) * 3, BULB, seg=8) for p in pts], name)

for key, x in (("1v1", -7.0), ("2v2", 0.0), ("ffa", 7.0)):
    hexc, label = MODE[key]
    col_m = mat(f"Door_{key}", hexc, 0.7)
    y = Dp
    parts = [prim("cube", "PillarL", (x - 1.85, y - 0.2, 1.9), (0.25, 0.25, 1.9), col_m, bevel=0.04),
             prim("cube", "PillarR", (x + 1.85, y - 0.2, 1.9), (0.25, 0.25, 1.9), col_m, bevel=0.04),
             prim("cube", "Lintel", (x, y - 0.2, 4.05), (2.1, 0.25, 0.3), col_m, bevel=0.04)]
    curtain = mat("Curtain", "#7A1F2B", 0.95)
    for i in range(9):
        parts.append(prim("cyl", "Fold", (x - 1.4 + i * 0.35, y - 0.05, 1.9), (0.2, 0.12, 1.9), curtain, verts=12))
    statics.append(join(parts, f"STATIC_Door_{key}"))
    statics.append(bulb_frame(f"STATIC_DoorBulbs_{key}", [(x - 1.6, y - 0.47, 0.2), (x - 1.6, y - 0.47, 3.75),
                                                           (x + 1.6, y - 0.47, 3.75), (x + 1.6, y - 0.47, 0.2)]))
    sign = prim("cube", "SignBoard", (x, y - 0.5, 4.95), (1.75 if key != "ffa" else 2.3, 0.08, 0.45), mat("SignBoard", "#22202B", 0.7), bevel=0.04)
    t = text(label, "SignText", (x, y - 0.6, 4.95), 0.55 if key != "ffa" else 0.42, mat(f"SignText_{key}", hexc, 0.5, emit=2.5))
    statics.append(join([sign, t], f"STATIC_Sign_{key}"))
    pad = prim("cyl", "VotePad", (x, y - 2.6, 0.02), (1.7, 1.7, 0.02), col_m, verts=48)
    ring = prim("torus", "VoteRing", (x, y - 2.6, 0.045), (1, 1, 0.4), WHITE, R=1.55, r=0.06, maj=48)
    ft = text(label, "VoteText", (x, y - 2.6, 0.05), 0.42 if key != "ffa" else 0.3, WHITE, rot=(0, 0, 0), extrude=0.005)
    statics.append(join([pad, ring, ft], f"STATIC_VotePad_{key}"))
    marker(f"Vote_{key}", (x, y - 2.6, 0), "vote_zone", 1.55, mode=key)
    marker(f"Exit_{key}", (x, y - 0.6, 0), "mode_door", 1.6, mode=key)

# big screen above the 2v2 door with the microwave host
def draw_screen(path):
    S = 2
    im = Image.new("RGB", (1024 * S, 512 * S), (24, 22, 48))
    d = ImageDraw.Draw(im)
    for i in range(0, 1024 * S, 40 * S):
        d.line([(i, 0), (i - 300 * S, 512 * S)], fill=(32, 30, 64), width=14 * S)
    try:
        big = ImageFont.truetype("DejaVuSans-Bold.ttf", 92 * S)
        small = ImageFont.truetype("DejaVuSans-Bold.ttf", 46 * S)
    except Exception:
        big = small = ImageFont.load_default()
    # the host: a microwave with a face in its window
    d.rounded_rectangle([60 * S, 120 * S, 380 * S, 360 * S], 26 * S, fill=(235, 235, 240))
    d.rounded_rectangle([88 * S, 150 * S, 290 * S, 330 * S], 16 * S, fill=(40, 46, 60))
    for x in (150, 230):
        d.ellipse([(x - 16) * S, 200 * S, (x + 16) * S, 246 * S], fill=(255, 255, 255))
    d.arc([140 * S, 230 * S, 240 * S, 300 * S], 20, 160, fill=(255, 255, 255), width=10 * S)
    for i, yy in enumerate((165, 205, 245)):
        d.ellipse([318 * S, (yy - 14) * S, 346 * S, (yy + 14) * S], fill=(60, 60, 70))
    d.rectangle([304 * S, 285 * S, 360 * S, 330 * S], fill=(90, 220, 120))
    d.text((415 * S, 120 * S), "STARTING", font=big, fill=(255, 210, 63))
    d.text((415 * S, 215 * S), "SOON!", font=big, fill=(255, 210, 63))
    d.text((420 * S, 345 * S), "VOTE  >  READY UP  >  GO", font=small, fill=(255, 255, 255))
    im.resize((1024, 512), Image.LANCZOS).save(path)
draw_screen(os.path.join(HERE, "screen.png"))
statics.append(prim("cube", "STATIC_ScreenFrame", (0, Dp - 0.12, 6.15), (2.55, 0.12, 1.33), INK, bevel=0.06))
bpy.ops.mesh.primitive_plane_add(size=2, location=(0, Dp - 0.25, 6.15), rotation=(radians(90), 0, 0))
scr = bpy.context.active_object; scr.name = "STATIC_Screen"; scr.scale = (2.4, 1.2, 1)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
scr.data.materials.append(img_mat("Screen", os.path.join(HERE, "screen.png"), 1.2))
statics.append(scr)
onair = prim("cube", "OnAirBox", (-3.6, Dp - 0.2, 6.15), (0.75, 0.12, 0.3), mat("OnAir", "#D62828", 0.5, emit=3.0), bevel=0.04)
statics.append(join([onair, text("ON AIR", "OnAirText", (-3.6, Dp - 0.33, 6.15), 0.28, WHITE)], "STATIC_OnAir"))

# ================================================================= centre: spawn ring + READY button
plat = prim("cyl", "Platform", (0, 0, 0.12), (1.6, 1.6, 0.12), mat("Platform", "#3D5A80", 0.7), verts=48)
edge = prim("torus", "PlatformEdge", (0, 0, 0.24), (1, 1, 1), mat("PlatformEdge", "#EE6C4D", 0.6), R=1.6, r=0.07, maj=48)
ped = prim("cyl", "Pedestal", (0, 0, 0.7), (0.42, 0.42, 0.46), mat("Pedestal", "#F6F3EE", 0.6), verts=24, bevel=0.03)
housing = prim("cyl", "Housing", (0, 0, 1.2), (0.62, 0.62, 0.06), mat("Housing", "#FFD23F", 0.5), verts=32, bevel=0.02)
statics.append(join([plat, edge, ped, housing], "STATIC_ReadyPodium"))
btn = prim("sphere", "PROP_ReadyButton", (0, 0, 1.24), (0.5, 0.5, 0.26), mat("Button", "#E63946", 0.35), seg=24, cut=("z", True))
btn["hub_role"] = "ready_button"
statics_sign = prim("cube", "ReadySign", (0, -0.62, 0.72), (0.38, 0.02, 0.12), INK, bevel=0.01)
statics.append(join([statics_sign, text("READY?", "ReadyText", (0, -0.645, 0.72), 0.17, mat("ReadyText", "#FFD23F", 0.5, emit=1.5))],
                    "STATIC_ReadySign"))
marker("ReadyButton", (0, 0, 1.3), "ready_button", 1.2)

spawn_pts = []
for i, (cname, hexc) in enumerate(SUIT_COLORS.items()):
    a = radians(90 + i * 45)
    p = Vector((3.4 * cos(a), 3.4 * sin(a) - 0.6, 0))
    pad = prim("cyl", "SpawnPad", (p.x, p.y, 0.02), (0.62, 0.62, 0.02), WHITE, verts=32)
    ring = prim("torus", "SpawnRing", (p.x, p.y, 0.04), (1, 1, 0.5), mat(f"Spawn_{cname}", hexc, 0.6), R=0.58, r=0.07, maj=32)
    num = text(str(i + 1), "SpawnNum", (p.x, p.y, 0.045), 0.5, INK, rot=(0, 0, 0), extrude=0.004)
    statics.append(join([pad, ring, num], f"STATIC_SpawnPad_{i + 1}"))
    yaw = degrees(math.atan2(-p.x, p.y))  # face the button
    m = marker(f"Spawn_{i + 1}", (p.x, p.y, 0.05), "spawn", 0.6, slot=i + 1)
    m.rotation_euler = (0, 0, radians(yaw))
    spawn_pts.append((p, yaw))

# ================================================================= wardrobe (left wall)
WX = -W + 0.45
wood = mat("Shelf", "#B07D56", 0.8)
form = mat("HeadForm", "#C9C4BD", 0.9)
shelf_parts, forms = [], []
SHELF_Z = (0.5, 1.75, 3.0)
YS = [-5.6 + i * 1.25 for i in range(5)]
for z in SHELF_Z:
    shelf_parts.append(prim("cube", "Shelf", (WX, -3.1, z - 0.04), (0.4, 3.3, 0.04), wood, bevel=0.01))
for y in (-6.4, 0.2):
    shelf_parts.append(prim("cube", "Upright", (WX, y, 1.7), (0.4, 0.05, 1.7), wood))
statics.append(join(shelf_parts, "STATIC_Wardrobe"))
FORM_TOP = 0.42
for z in SHELF_Z:
    for y in YS:
        forms.append(prim("sphere", "Form", (WX, y, z + 0.12), (0.26, 0.24, 0.3), form, seg=16, cut=("z", True)))
statics.append(join(forms, "STATIC_HeadForms"))
statics.append(join([prim("cube", "WSign", (WX + 0.3, -3.1, 4.05), (0.04, 1.6, 0.32), INK, bevel=0.03),
                     text("WARDROBE", "WText", (WX + 0.35, -3.1, 4.05), 0.42, mat("WText", "#FF6FB5", 0.5, emit=2.0), rot=(90, 0, 90))],
                    "STATIC_WardrobeSign"))
marker("Wardrobe", (WX + 1.6, -3.1, 0), "wardrobe", 2.6)
# dressing-room mirror
mir = prim("cube", "STATIC_Mirror", (-W + 0.12, 3.6, 1.7), (0.03, 1.0, 1.4), mat("Mirror", "#DDE6EE", 0.03, metal=1.0))
statics.append(mir)
statics.append(prim("cube", "STATIC_MirrorFrame", (-W + 0.08, 3.6, 1.7), (0.04, 1.15, 1.55), INK, bevel=0.02))
statics.append(bulb_frame("STATIC_MirrorBulbs", [(-W + 0.2, 2.55, 0.3), (-W + 0.2, 2.55, 3.2), (-W + 0.2, 4.65, 3.2), (-W + 0.2, 4.65, 0.3)], 0.4))
marker("Mirror", (-W + 1.4, 3.6, 0), "mirror", 1.2)

# ================================================================= paint buckets (front left)
paint_parts = []
for i, (cname, hexc) in enumerate(SUIT_COLORS.items()):
    x, y = -11.2 + (i % 4) * 1.55, -7.2 + (i // 4) * 1.55
    pm = mat(f"Paint_{cname}", hexc, 0.35)
    paint_parts += [prim("cyl", "Bucket", (x, y, 0.3), (0.42, 0.42, 0.3), mat("BucketMetal", "#B8C0C8", 0.4, metal=0.7), verts=24),
                    prim("cyl", "Paint", (x, y, 0.58), (0.4, 0.4, 0.015), pm, verts=24),
                    prim("cyl", "Drip", (x + 0.2, y - 0.37, 0.4), (0.06, 0.03, 0.2), pm, verts=8),
                    prim("cyl", "Puddle", (x + 0.15, y - 0.55, 0.008), (0.35, 0.26, 0.008), pm, verts=20),
                    prim("torus", "Handle", (x, y, 0.62), (1, 1, 1), mat("BucketMetal", "#B8C0C8"), rot=(90, 0, 20), R=0.4, r=0.012, maj=24, cut=("y", True))]
    marker(f"Paint_{cname}", (x, y, 0), "paint_bucket", 0.45, color=hexc, color_name=cname)
statics.append(join(paint_parts, "STATIC_PaintBuckets"))
statics.append(join([prim("cube", "PSign", (-8.9, -8.75, 1.35), (1.0, 0.04, 0.3), INK, bevel=0.03),
                     text("PAINT", "PText", (-8.9, -8.8, 1.35), 0.38, mat("PText", "#8AC926", 0.5, emit=2.0)),
                     prim("cyl", "PPost", (-8.9, -8.75, 0.55), (0.04, 0.04, 0.55), INK, verts=8)], "STATIC_PaintSign"))

# ================================================================= playground (right side)
# trampoline
tr = [prim("torus", "TrampFrame", (9.6, 3.2, 0.55), (1, 1, 1), mat("TrampFrame", "#4DA3FF", 0.5), R=1.5, r=0.08, maj=40),
      prim("cyl", "TrampMat", (9.6, 3.2, 0.5), (1.38, 1.38, 0.01), mat("TrampMat", "#22202B", 0.9), verts=40)]
for i in range(6):
    a = radians(i * 60 + 30)
    tr.append(prim("cyl", "TrampLeg", (9.6 + 1.5 * cos(a), 3.2 + 1.5 * sin(a), 0.27), (0.05, 0.05, 0.27), mat("TrampFrame", "#4DA3FF"), verts=8))
statics.append(join(tr, "STATIC_Trampoline"))
marker("Trampoline", (9.6, 3.2, 0.5), "trampoline", 1.38, bounce=14.0)

# ball pit
bp = mat("BallPitWall", "#FF8A3D", 0.7)
BPX, BPY = 9.4, -2.6
walls = [prim("cube", "BPWall", (BPX, BPY - 1.6, 0.35), (1.7, 0.1, 0.35), bp, bevel=0.04),
         prim("cube", "BPWall", (BPX, BPY + 1.6, 0.35), (1.7, 0.1, 0.35), bp, bevel=0.04),
         prim("cube", "BPWall", (BPX - 1.6, BPY, 0.35), (0.1, 1.5, 0.35), bp, bevel=0.04),
         prim("cube", "BPWall", (BPX + 1.6, BPY, 0.35), (0.1, 1.5, 0.35), bp, bevel=0.04)]
statics.append(join(walls, "STATIC_BallPit"))
ball_cols = [mat(f"Ball{i}", h, 0.4) for i, h in enumerate(("#EF476F", "#FFD23F", "#4DA3FF", "#8AC926", "#FFFFFF"))]
balls = {i: [] for i in range(5)}
for layer in range(3):
    z = 0.12 + layer * 0.18
    for ix in range(12):
        for iy in range(12):
            x = BPX - 1.38 + ix * 0.25 + random.uniform(-0.04, 0.04) + (0.12 if layer % 2 else 0)
            y = BPY - 1.38 + iy * 0.25 + random.uniform(-0.04, 0.04)
            if abs(x - BPX) < 1.43 and abs(y - BPY) < 1.43:
                c = random.randrange(5)
                balls[c].append(prim("sphere", "Ball", (x, y, z + random.uniform(-0.03, 0.05)), (0.12,) * 3, ball_cols[c], seg=10))
for c, objs in balls.items():
    statics.append(join(objs, f"STATIC_BallPitBalls{c}"))
marker("BallPit", (BPX, BPY, 0), "ball_pit", 1.5)

# seesaw
statics.append(prim("cyl", "STATIC_SeesawBase", (9.5, -6.8, 0.3), (0.35, 0.4, 0.3), mat("Seesaw", "#9B5DE5", 0.7), rot=(0, 90, 0), verts=3))
saw = join([prim("cube", "Plank", (9.5, -6.8, 0.62), (2.2, 0.28, 0.06), mat("Plank", "#FFD23F", 0.7), bevel=0.03),
            prim("cyl", "HandleA", (7.7, -6.8, 0.82), (0.03, 0.03, 0.18), INK, verts=8),
            prim("cyl", "HandleB", (11.3, -6.8, 0.82), (0.03, 0.03, 0.18), INK, verts=8)], "PROP_SeesawPlank")
origin_to_center(saw); saw.rotation_euler = (0, radians(11), 0); saw["hub_role"] = "hinge_prop"

# bop bag (punching dummy that springs back)
bag = join([prim("sphere", "BagBase", (6.2, -0.4, 0.32), (0.4, 0.4, 0.34), mat("BagRed", "#E63946", 0.5), seg=16),
            prim("sphere", "BagBody", (6.2, -0.4, 1.05), (0.3, 0.28, 0.6), mat("BagWhite", "#F6F3EE", 0.6), seg=16),
            prim("sphere", "BagEyeL", (6.12, -0.66, 1.3), (0.045, 0.02, 0.06), INK, seg=8),
            prim("sphere", "BagEyeR", (6.28, -0.66, 1.3), (0.045, 0.02, 0.06), INK, seg=8),
            prim("sphere", "BagNose", (6.2, -0.7, 1.2), (0.06,) * 3, mat("BagRed", "#E63946"), seg=10)], "PROP_BopBag")
select_only(bag); bpy.context.scene.cursor.location = (6.2, -0.4, 0); bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
bag.rotation_euler = (radians(-8), radians(14), 0); bag["hub_role"] = "spring_prop"

# loose physics toys
props = []
stripe_cols = [mat("BeachA", "#EF476F", 0.5), mat("BeachB", "#FFFFFF", 0.5), mat("BeachC", "#4DA3FF", 0.5)]
for i, (x, y) in enumerate(((4.6, 2.6), (-4.6, 4.8), (6.8, -4.6), (-3.2, -5.2))):
    b = prim("sphere", f"PROP_BeachBall_{i}", (x, y, 0.45), (0.45,) * 3, stripe_cols, seg=12)
    for poly in b.data.polygons:
        c = b.data.vertices[poly.vertices[0]].co
        ang = (math.atan2(poly.center.y, poly.center.x) + pi) / (2 * pi)
        poly.material_index = int(ang * 6) % 3
    b.rotation_euler = (random.uniform(0, 3), random.uniform(0, 3), 0)
    b["hub_role"] = "physics_prop"
for i, (x, y, rz, tip) in enumerate(((3.0, -3.9, 20, 0), (-2.6, 2.1, -30, 90), (5.4, 5.8, 10, 0), (-6.6, -0.8, 60, 90))):
    c = join([prim("cube", "ConeBase", (0, 0, 0.02), (0.22, 0.22, 0.02), mat("ConeBase", "#D9480F")),
              prim("cone", "Cone", (0, 0, 0.32), (0.18, 0.18, 0.3), mat("ConeOrange", "#FF7A00", 0.6), r2=0.12),
              prim("cone", "ConeStripe", (0, 0, 0.36), (0.135, 0.135, 0.05), WHITE, r2=0.85)], f"PROP_Cone_{i}")
    c.location = (x, y, 0.18 if tip else 0); c.rotation_euler = (radians(tip), 0, radians(rz))
    c["hub_role"] = "physics_prop"

# ================================================================= catering + couch (front right / back left)
tbl = [prim("cube", "Cloth", (4.8, -7.4, 0.78), (1.5, 0.5, 0.04), mat("Cloth", "#FFFFFF", 0.9)),
       prim("cube", "Skirt", (4.8, -7.4, 0.42), (1.48, 0.48, 0.36), mat("ClothSkirt", "#EF476F", 0.9))]
statics.append(join(tbl, "STATIC_CateringTable"))
for i, x in enumerate((4.0, 4.4, 4.8)):
    d = join([prim("torus", "Dough", (x, -7.5, 0.86), (1, 1, 0.8), mat("Dough", "#C68642", 0.8), R=0.09, r=0.045, maj=16, mn=8),
              prim("torus", "Icing", (x, -7.5, 0.885), (1, 1, 0.5), mat(f"Icing{i}", ("#FF6FB5", "#7B4B2A", "#FFFFFF")[i], 0.5), R=0.09, r=0.042, maj=16, mn=8)],
             f"PROP_Donut_{i}")
    origin_to_center(d); d["hub_role"] = "physics_prop"
for i, x in enumerate((5.4, 5.7, 6.0)):
    c = prim("cyl", f"PROP_Cup_{i}", (x, -7.35, 0.92), (0.06, 0.06, 0.1), mat("Cup", "#FFFFFF", 0.6), verts=12)
    c["hub_role"] = "physics_prop"
pz = prim("cube", "PROP_PizzaBox", (5.1, -7.15, 0.86), (0.3, 0.3, 0.035), mat("PizzaBox", "#D8B27A", 0.9), rot=(0, 0, 12))
pz["hub_role"] = "physics_prop"
couch_m = mat("Couch", "#9B5DE5", 0.9)
cp = [prim("cube", "Seat", (-11.0, 7.6, 0.3), (1.4, 0.5, 0.3), couch_m, bevel=0.08),
      prim("cube", "Back", (-11.0, 8.05, 0.75), (1.4, 0.15, 0.45), couch_m, bevel=0.08),
      prim("cube", "ArmL", (-12.35, 7.65, 0.5), (0.15, 0.55, 0.5), couch_m, bevel=0.08),
      prim("cube", "ArmR", (-9.65, 7.65, 0.5), (0.15, 0.55, 0.5), couch_m, bevel=0.08)]
statics.append(join(cp, "STATIC_Couch"))
pl = prim("cube", "PROP_Pillow", (-11.8, 7.45, 0.72), (0.22, 0.08, 0.2), mat("Pillow", "#FFD23F", 0.9), rot=(-15, 0, 20), bevel=0.06)
pl["hub_role"] = "physics_prop"

# ================================================================= export the level
for o in hub.all_objects:
    if o.type == "MESH" and o.modifiers:
        select_only(o)
        for mod in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
bpy.ops.object.select_all(action="DESELECT")
for o in hub.all_objects:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "hub.glb"), export_format="GLB", use_selection=True, export_extras=True)
print("hub objects:", len(hub.all_objects))

# ================================================================= populate with contestants
cast = use_collection("Contestants")
MX = "mixamorig:"
COS = ["propeller_beanie", "traffic_cone", "toast", "big_bow", "mushroom_cap", "frog_hood", "gentleman", "eggshell", "cardboard_box"]
with bpy.data.libraries.load(CHAR_BLEND, link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in ["ContestantRig", "Contestant"] + COS]
    dst.materials = [n for n in src.materials if n.startswith(("Suit_", "Face_"))]
lib = {o.name: o for o in dst.objects}
for o in dst.objects:
    cast.objects.link(o); o.hide_render = True; o.hide_set(True)
ARM, MESH = lib["ContestantRig"], lib["Contestant"]
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
SOCKET = Vector((0, 0, 1.52))

def rot_bone(a, bn, *rots):
    bn = MX + bn
    M = a.data.bones[bn].matrix_local.to_3x3()
    q = Matrix.Identity(3)
    for ax, dg in rots:
        q = Quaternion(ax, radians(dg)).to_matrix() @ q
    pb = a.pose.bones[bn]; pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (M.inverted() @ q @ M).to_quaternion()

def arms(aL, aR, fL=0, fR=0, zL=0, zR=0):
    return {"LeftArm": [(Y, aL), (Z, -zL)], "RightArm": [(Y, -aR), (Z, zR)], "LeftForeArm": [(Z, -fL)], "RightForeArm": [(Z, fR)]}

POSES = {
    "idle": {**arms(74, 74, 12, 12), "Head": [(Y, -6)]},
    "cheer": {**arms(-50, -50), "LeftForeArm": [(Y, -25)], "RightForeArm": [(Y, 25)], "Spine1": [(X, -8)], "Head": [(X, -10)]},
    "slap": {**arms(74, -20, 10, 0, 0, 35), "RightForeArm": [(Y, 30)], "Spine1": [(X, 14)], "Head": [(X, 8)]},
    "shock": {**arms(-15, -15), "LeftForeArm": [(Y, -120)], "RightForeArm": [(Y, 120)], "Spine": [(X, -6)]},
    "admire": {**arms(60, 40, 0, 0, 0, 30), "RightForeArm": [(Z, 100)], "Head": [(Y, 12)], "Spine1": [(Y, -6)]},
    "flail": {**arms(-70, -30, -40, 50), "LeftUpLeg": [(X, 35)], "RightUpLeg": [(X, -25)], "RightLeg": [(X, -50)], "Head": [(Y, 15)]},
    "sunk": {**arms(-40, -55, -30, 20), "Head": [(Y, -10)]},
    "dead": {**arms(5, 15, -10, 25), "LeftUpLeg": [(Y, -14)], "RightUpLeg": [(Y, 18)], "Head": [(Y, 10)]},
    "talk": {**arms(70, 50, 10, 0, 0, 40), "RightForeArm": [(Z, 60)], "Head": [(Y, 6)]},
}

def spawn(color, face, hat, loc, yaw=0, pose="idle", rot=None):
    a = ARM.copy(); cast.objects.link(a)
    a.hide_render = False; a.hide_set(False)
    a.location = loc
    a.rotation_euler = rot if rot else (0, 0, radians(yaw))
    m = MESH.copy(); m.data = MESH.data.copy(); cast.objects.link(m)
    m.hide_render = False; m.hide_set(False)
    m.parent = a; m.modifiers["Armature"].object = a
    for s in m.material_slots:
        if s.material.name.startswith("Suit"):
            s.material = bpy.data.materials[f"Suit_{color}"]
        elif s.material.name.startswith("Face"):
            s.material = bpy.data.materials[f"Face_{face}"]
    if hat:
        h = lib[hat].copy(); cast.objects.link(h); h.hide_render = False; h.hide_set(False)
        bpy.context.view_layer.update()
        h.parent = a; h.parent_type = "BONE"; h.parent_bone = MX + "Head"
        h.matrix_world = a.matrix_world @ Matrix.Translation(SOCKET)
    for bn, rots in POSES[pose].items():
        rot_bone(a, bn, *rots)
    return a

spawn("Lemon", "grin", "traffic_cone", (7.0, Dp - 2.6, 0), 0, "cheer")
spawn("Grape", "talk", "gentleman", (6.0, Dp - 3.2, 0), 35, "talk")
spawn("Tangerine", "determined", "propeller_beanie", (0.75, -0.2, 0.24), 105, "slap")
spawn("Bubblegum", "love", "big_bow", (-W + 1.5, 3.4, 0), -90, "admire")
spawn("Lime", "shocked", None, (-9.65, -7.2, 0.35), 160, "shock")
spawn("Sky", "dizzy", "toast", (9.6, 3.2, 1.55), -20, "flail")
spawn("Tomato", "derp", "mushroom_cap", (9.2, -2.4, -0.55), 10, "sunk")
spawn("Teal", "dead", "eggshell", (7.6, -5.4, 0.3), pose="dead", rot=(radians(-90), 0, radians(60)))
# wardrobe stock: cosmetics on the head forms (facing the room)
shelf_hats = ["propeller_beanie", "traffic_cone", "toast", "big_bow", "mushroom_cap",
              "frog_hood", "gentleman", "eggshell", "cardboard_box"]
slots = [(z, y) for z in SHELF_Z for y in YS]
for (z, y), hat in zip(slots, shelf_hats):
    h = lib[hat].copy(); cast.objects.link(h); h.hide_render = False; h.hide_set(False)
    h.location = (WX, y, z + 0.12 + 0.3 - 0.04); h.rotation_euler = (0, 0, radians(90)); h.scale = (0.92,) * 3

# ================================================================= lights + cameras
world = bpy.data.worlds.new("World"); scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = lin("#C9D6E8")
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9
bpy.ops.object.light_add(type="SUN", rotation=(radians(50), 0, radians(-25)))
bpy.context.active_object.data.energy = 3.0; bpy.context.active_object.data.angle = radians(8)
for x, hexc in ((-7, "#FF8FA3"), (0, "#9CC9FF"), (7, "#FFE38A")):
    bpy.ops.object.light_add(type="SPOT", location=(x, Dp - 1.0, 6.4), rotation=(radians(32), 0, 0))
    l = bpy.context.active_object; l.data.energy = 900; l.data.spot_size = radians(55); l.data.color = lin(hexc)[:3]
bpy.ops.object.light_add(type="AREA", location=(0, -2, 8))
l = bpy.context.active_object; l.data.energy = 1500; l.data.size = 10

def camera(name, loc, target, lens=30, ortho=None):
    t = bpy.data.objects.new(name + "_T", None); scene.collection.objects.link(t); t.location = target
    bpy.ops.object.camera_add(location=loc)
    c = bpy.context.active_object; c.name = name; c.data.lens = lens
    if ortho:
        c.data.type = "ORTHO"; c.data.ortho_scale = ortho
    c.constraints.new("TRACK_TO").target = t
    return c

cam_over = camera("CamOverview", (-2, -25, 17.5), (0, 0.8, 0.0), 30)
cam_floor = camera("CamFloor", (-3.8, -10.5, 2.3), (1.2, 3.5, 1.6), 24)
cam_map = camera("CamMap", (0, 0, 40), (0, 0.001, 0), ortho=28.5)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "hub.blend"))

# ================================================================= render
def lofi(path, grain=6.0):
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    h, w = im.shape[:2]
    im += np.random.default_rng(3).normal(0, grain, (h, w, 1))
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    im *= (1 - 0.22 * np.clip(r - 0.55, 0, 1))[..., None]
    Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(path)

if RENDER:
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.use_denoising = True
    try:
        scene.view_settings.view_transform = "AgX"; scene.view_settings.look = "AgX - Base Contrast"
    except Exception:
        pass
    for cam, name, res, spp in ((cam_over, "overview", (2400, 1500), 96), (cam_floor, "floor", (2400, 1350), 96),
                                (cam_map, "map", (2000, 1400), 32)):
        scene.camera = cam
        scene.render.resolution_x, scene.render.resolution_y = (res[0] // 2, res[1] // 2) if QUICK else res
        scene.cycles.samples = 16 if QUICK else spp
        path = os.path.join(REN, f"{name}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        if name != "map":
            lofi(path)
    # label the top-down map
    im = Image.open(os.path.join(REN, "map.png")).convert("RGB")
    d = ImageDraw.Draw(im)
    w, h = im.size
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", max(16, w // 55))
    except Exception:
        font = ImageFont.load_default()
    scene.camera = cam_map
    bpy.context.view_layer.update()
    labels = [("VOTE: 1v1", (-7, 4.8)), ("VOTE: 2v2", (0, 4.8)), ("VOTE: FFA", (7, 4.8)), ("READY BUTTON", (0, 1.9)),
              ("SPAWN RING", (-3.4, -5.2)), ("WARDROBE", (-10.6, -3.1)), ("MIRROR", (-10.8, 3.6)), ("PAINT", (-8.9, -5.4)),
              ("TRAMPOLINE", (9.6, 1.25)), ("BALL PIT", (9.4, -4.6)), ("SEESAW", (11.0, -7.9)), ("SNACKS", (4.8, -8.4)),
              ("BOP BAG", (6.2, 1.0)), ("COUCH", (-11.0, 6.5)), ("BIG SCREEN", (0, 8.5))]
    for txt, (x, y) in labels:
        p = world_to_camera_view(scene, cam_map, Vector((x, y, 0)))
        px, py = p.x * w, (1 - p.y) * h
        tw = d.textlength(txt, font=font)
        d.rounded_rectangle([px - tw / 2 - 8, py - 16, px + tw / 2 + 8, py + 18], 8, fill=(34, 32, 43))
        d.text((px - tw / 2, py - 14), txt, fill=(255, 255, 255), font=font)
    im.save(os.path.join(REN, "map.png"))
print("done")
