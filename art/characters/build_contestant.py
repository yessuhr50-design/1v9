"""One shared contestant body + swappable 2D faces + 15 cosmetics.

Run:  python3 build_contestant.py            (full quality renders)
      python3 build_contestant.py --quick    (fast low-res renders)
      python3 build_contestant.py --no-render

Outputs (next to this file):
  body/contestant.glb        rigged + skinned body for engines (tint the "Suit" material per player)
  body/contestant.fbx        Mixamo upload (palette texture + neutral face baked on)
  faces/<expression>.png     16 transparent face textures, plus faces/atlas.png (4x4 sprite sheet)
  cosmetics/<name>.glb       15 hats/costumes, origin = head-top socket (attach to mixamorig:Head)
  characters.blend           everything, including the showcase scenes
  renders/                   group shot, cosmetic portraits, face sheet

Character faces -Y in Blender (+Z forward in glTF / Mixamo). L = character's left (+X).
"""
import bpy, bmesh, math, os, sys
from math import radians, degrees, sin, cos, atan2, sqrt, pi
from mathutils import Vector, Matrix, Quaternion
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
D = {k: os.path.join(HERE, k) for k in ("body", "faces", "cosmetics", "renders")}
for p in D.values():
    os.makedirs(p, exist_ok=True)
QUICK = "--quick" in sys.argv
RENDER = "--no-render" not in sys.argv

# ================================================================= BODY DIMENSIONS
BODY_Z, BODY_R = 1.0, (0.33, 0.29, 0.52)     # bean body ellipsoid (centre z, radii)
TOP = BODY_Z + BODY_R[2]                       # 1.52: top of head
SOCKET = Vector((0, 0, TOP))                   # cosmetics attach here
FACE_W, FACE_H, FACE_Z0 = 0.46, 0.40, 1.06     # face decal rectangle on the front of the body
SHOULDER = Vector((0.28, 0, 1.0))
ARM_START, ARM_END = 0.2, 0.88                 # arm tube along x (T-pose)
HIP_Z, LEG_X, ANKLE_Z = 0.55, 0.13, 0.09
MX = "mixamorig:"
COLORS = {"Tangerine": "#FF8A3D", "Teal": "#2EC4B6", "Bubblegum": "#FF6FB5", "Lemon": "#FFD23F",
          "Grape": "#9B5DE5", "Lime": "#8AC926", "Sky": "#4DA3FF", "Tomato": "#EF476F"}
ACCENT = "#34343F"

def pear(z):  # width factor of the bean at normalised height z (-1..1): wide bottom, narrower top
    return 1 - 0.08 * z if z > 0 else 1 - 0.12 * z

def body_front_y(x, z):
    zz = (z - BODY_Z) / BODY_R[2]
    f = pear(zz)
    a, b = BODY_R[0] * f, BODY_R[1] * f
    return -b * sqrt(max(0.0, 1 - (x / a) ** 2 - zz ** 2))

def face_to_world(u, v):  # face texture uv (0..1, v up) -> point on the body
    x, z = -FACE_W / 2 + u * FACE_W, FACE_Z0 + v * FACE_H
    return Vector((x, body_front_y(x, z), z))

# ================================================================= 2D FACES
FACES = ["neutral", "happy", "grin", "talk", "shocked", "scared", "angry", "sad",
         "crying", "dead", "dizzy", "love", "smug", "sleepy", "derp", "determined"]

def draw_face(name):
    S = 2
    im = Image.new("RGBA", (512 * S, 512 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    K, MO, TG, WH = (30, 26, 29, 255), (84, 22, 36, 255), (255, 122, 138, 255), (255, 255, 255, 255)
    TEAR, BL = (120, 205, 255, 255), (255, 110, 140, 105)
    def box(cx, cy, rx, ry):
        return [(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S]
    def ell(cx, cy, rx, ry, fill=None, outline=None, w=0):
        d.ellipse(box(cx, cy, rx, ry), fill=fill, outline=outline, width=int(w * S))
    def line(pts, w=13, fill=K):
        pts = [(x * S, y * S) for x, y in pts]
        d.line(pts, fill=fill, width=int(w * S), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = w * S / 2
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)
    def arc(cx, cy, rx, ry, a0, a1, w=13, fill=K):
        d.arc(box(cx, cy, rx, ry), a0, a1, fill=fill, width=int(w * S))
    def pie(cx, cy, rx, ry, a0, a1, fill):
        d.pieslice(box(cx, cy, rx, ry), a0, a1, fill=fill)
    EYES, MXc, MYc = ((190, 235), (322, 235)), 256, 355
    def ovals(rx=26, ry=39, dy=0, glint=True):
        for x, y in EYES:
            ell(x, y + dy, rx, ry, K)
            if glint:
                ell(x + 8, y + dy - 14, 8, 8, WH)
    def whites(r=42, pr=11, off=(0, 0)):
        for x, y in EYES:
            ell(x, y, r, r, WH, K, 9)
            ell(x + off[0], y + off[1], pr, pr, K)
    def blush():
        for x in (148, 364):
            ell(x, 300, 34, 17, BL)
    def wavy(y, amp=9, w=11):
        line([(MXc - 55 + i * 5.5, y + amp * sin(i * 0.9)) for i in range(21)], w)
    def drop(x, y, s=1.0, fill=TEAR):
        d.polygon([((x) * S, (y - 30 * s) * S), ((x - 14 * s) * S, (y - 2 * s) * S), ((x + 14 * s) * S, (y - 2 * s) * S)], fill=fill)
        ell(x, y + 4 * s, 15 * s, 15 * s, fill)
    def heart(cx, cy, s=2.7, fill=(255, 51, 102, 255)):
        pts = []
        for i in range(60):
            t = i / 60 * 2 * pi
            hx = 16 * sin(t) ** 3
            hy = 13 * cos(t) - 5 * cos(2 * t) - 2 * cos(3 * t) - cos(4 * t)
            pts.append(((cx + hx * s) * S, (cy - hy * s) * S))
        d.polygon(pts, fill=fill)
    n = name
    if n == "neutral":
        ovals(); line([(MXc - 28, MYc), (MXc + 28, MYc)], 12)
    elif n == "happy":
        blush(); ovals(); arc(MXc, MYc - 22, 52, 40, 25, 155)
    elif n == "grin":
        blush()
        for x, y in EYES:
            arc(x, y + 12, 32, 28, 200, 340, 14)
        pie(MXc, MYc - 12, 72, 62, 0, 180, MO)
        pie(MXc, MYc + 22, 40, 26, 0, 180, TG)
        line([(MXc - 72, MYc - 12), (MXc + 72, MYc - 12)], 10)
        arc(MXc, MYc - 12, 72, 62, 0, 180, 10)
    elif n == "talk":
        ovals(); ell(MXc, MYc, 34, 27, MO, K, 8); pie(MXc, MYc + 14, 18, 10, 180, 360, TG)
    elif n == "shocked":
        whites(44, 11); ell(MXc, MYc + 6, 24, 34, MO, K, 8)
    elif n == "scared":
        whites(40, 8, (-6, 6)); line([(150, 178), (215, 160)], 11); line([(362, 178), (297, 160)], 11)
        wavy(MYc); drop(392, 175, 1.0)
    elif n == "angry":
        ovals(26, 32, 10); line([(150, 172), (226, 202)], 16); line([(362, 172), (286, 202)], 16)
        arc(MXc, MYc + 30, 50, 34, 200, 340)
    elif n == "sad":
        ovals(24, 36, 6); line([(152, 198), (222, 176)], 12); line([(360, 198), (290, 176)], 12)
        arc(MXc, MYc + 26, 40, 26, 205, 335); drop(196, 304, 0.9)
    elif n == "crying":
        for (x, y), s in zip(EYES, (1, -1)):
            line([(x - 30, y - 10 * s), (x + 30, y + 10 * s)], 13)
            d.rectangle([(x - 12) * S, (y + 10) * S, (x + 12) * S, 470 * S], fill=TEAR)
        ell(MXc, MYc + 12, 50, 40, MO, K, 9); pie(MXc, MYc + 30, 28, 16, 180, 360, TG)
    elif n == "dead":
        for x, y in EYES:
            line([(x - 28, y - 28), (x + 28, y + 28)], 14); line([(x - 28, y + 28), (x + 28, y - 28)], 14)
        line([(MXc - 50, MYc), (MXc + 45, MYc - 6)], 12)
        pie(MXc + 18, MYc + 2, 22, 36, 0, 180, TG); line([(MXc + 18, MYc + 8), (MXc + 18, MYc + 28)], 5, (220, 80, 100, 255))
    elif n == "dizzy":
        for x, y in EYES:
            pts = [(x + (3 + 37 * i / 79) * cos(i / 79 * 5.2 * pi), y + (3 + 37 * i / 79) * sin(i / 79 * 5.2 * pi)) for i in range(80)]
            line(pts, 9)
        wavy(MYc + 4, 10, 11)
    elif n == "love":
        blush()
        for x, y in EYES:
            heart(x, y - 4)
        arc(MXc, MYc - 22, 50, 38, 25, 155)
    elif n == "smug":
        for x, y in EYES:
            pie(x, y - 8, 30, 38, 0, 180, K)
            line([(x - 34, y - 8), (x + 34, y - 8)], 10)
        line([(296, 168), (360, 152)], 11)
        arc(MXc + 22, MYc - 26, 54, 38, 35, 140, 12)
    elif n == "sleepy":
        for x, y in EYES:
            arc(x, y - 6, 30, 22, 20, 160, 12)
        ell(MXc, MYc + 6, 14, 17, MO, K, 7)
        for i, (zx, zy, s) in enumerate(((392, 150, 1.0), (430, 104, 0.7))):
            line([(zx - 18 * s, zy - 18 * s), (zx + 18 * s, zy - 18 * s), (zx - 18 * s, zy + 18 * s), (zx + 18 * s, zy + 18 * s)], 8)
    elif n == "derp":
        ell(186, 232, 50, 50, WH, K, 9); ell(176, 248, 15, 15, K)
        ell(326, 240, 18, 26, K)
        arc(MXc, MYc - 24, 58, 40, 20, 160, 12)
        pie(MXc + 26, MYc + 10, 20, 30, 0, 180, TG)
    elif n == "determined":
        ovals(25, 32, 8); line([(152, 184), (224, 194)], 15); line([(360, 184), (288, 194)], 15)
        d.rounded_rectangle(box(MXc, MYc, 58, 22), radius=10 * S, fill=WH, outline=K, width=8 * S)
        line([(MXc - 58, MYc), (MXc + 58, MYc)], 6)
        for x in (-28, 0, 28):
            line([(MXc + x, MYc - 20), (MXc + x, MYc + 20)], 5)
    return im.resize((512, 512), Image.LANCZOS)

face_imgs = {}
atlas = Image.new("RGBA", (2048, 2048), (0, 0, 0, 0))
for i, n in enumerate(FACES):
    im = draw_face(n)
    face_imgs[n] = im
    im.save(os.path.join(D["faces"], f"{n}.png"))
    atlas.paste(im, ((i % 4) * 512, (i // 4) * 512))
atlas.save(os.path.join(D["faces"], "atlas.png"))

# ================================================================= BLENDER HELPERS
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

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
def mat(name, hexc, rough=0.85, metal=0.0, trans=0.0, ior=1.45):
    if name in _M:
        return _M[name]
    m = new_mat(name)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(hexc)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if trans:
        b.inputs["Transmission Weight"].default_value = trans
        b.inputs["IOR"].default_value = ior
    m.diffuse_color = lin(hexc)
    _M[name] = m
    return m

def face_mat(name, path, extension="EXTEND"):
    m = new_mat(name)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.9
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    tex.extension = extension
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    rnd = nt.nodes.new("ShaderNodeMath"); rnd.operation = "ROUND"  # glTF exporter reads this as alpha clip
    nt.links.new(tex.outputs["Alpha"], rnd.inputs[0])
    nt.links.new(rnd.outputs[0], b.inputs["Alpha"])
    try:
        m.surface_render_method = "DITHERED"
    except Exception:
        pass
    return m

BLACKM = mat("Black", "#1E1A1D", 0.7)
GOLD = mat("Gold", "#F4C430", 0.35, metal=1.0)
WHITEM = mat("White", "#F7F7F7", 0.6)

def select_only(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o

def cut_mesh(o, axis, keep_positive=True, eps=1e-4):
    idx = "xyz".index(axis)
    bm = bmesh.new(); bm.from_mesh(o.data)
    kill = [v for v in bm.verts if (v.co[idx] < -eps if keep_positive else v.co[idx] > eps)]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(o.data); bm.free()

def prim(kind, name, loc, scale=(1, 1, 1), m=None, parent=None, rot=(0, 0, 0), bevel=0.0, seg=20, cut=None,
         mesh_fn=None, smooth=True, **kw):
    """Unit primitive: scale = radii / half sizes. rot in degrees. With a parent, loc is in parent space."""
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
        bpy.ops.mesh.primitive_torus_add(major_radius=kw["R"], minor_radius=kw["r"], major_segments=kw.get("maj", 24),
                                         minor_segments=kw.get("mn", 6), location=loc, rotation=r)
    o = bpy.context.active_object
    o.name = name; o.data.name = name
    if kw.get("loops"):
        bm = bmesh.new(); bm.from_mesh(o.data)
        es = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-6]
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=kw["loops"], use_grid_fill=False)
        bm.to_mesh(o.data); bm.free()
    if cut:
        cut_mesh(o, *cut)
    if kw.get("del_bottom"):
        bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -0.9], context="FACES_ONLY")
        bm.to_mesh(o.data); bm.free()
    if mesh_fn:
        for v in o.data.vertices:
            mesh_fn(v)
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if m:
        o.data.materials.append(m)
    if bevel:
        mod = o.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel; mod.segments = kw.get("bseg", 2); mod.limit_method = "ANGLE"
    if smooth and kind in ("sphere", "torus") and not bevel:
        bpy.ops.object.shade_smooth()
    else:
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=radians(40))
        except Exception:
            bpy.ops.object.shade_smooth()
    if parent:
        o.parent = parent
    return o

def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.location = loc; e.rotation_euler = tuple(radians(a) for a in rot)
    if parent:
        e.parent = parent
    return e

def apply_mods(objs):
    for o in objs:
        if o.type == "MESH" and o.modifiers:
            select_only(o)
            for mod in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)

def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name; o.data.name = name
    return o

def point_along(d):
    e = Vector((0, 0, 1)).rotation_difference(Vector(d).normalized()).to_euler()
    return tuple(degrees(a) for a in e)

def use_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(col) if parent is None else parent.children.link(col)
    lc = bpy.context.view_layer.layer_collection
    def find(l):
        if l.collection == col:
            return l
        for c in l.children:
            r = find(c)
            if r:
                return r
    bpy.context.view_layer.active_layer_collection = find(lc)
    return col

# ================================================================= BODY
base_col = use_collection("Contestant")
SUIT = mat("Suit", COLORS["Tangerine"], 0.9)
ACC = mat("Accent", ACCENT, 0.8)
FACE_MATS = {n: face_mat(f"Face_{n}", os.path.join(D["faces"], f"{n}.png")) for n in FACES}

def pear_fn(v):
    f = pear(v.co.z)
    v.co.x *= f; v.co.y *= f

body = prim("sphere", "Body", (0, 0, BODY_Z), BODY_R, SUIT, seg=28, mesh_fn=pear_fn)
select_only(body); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# face decal: a copy of the front of the body, pushed out a hair, planar-mapped to the face texture
fp = body.copy(); fp.data = body.data.copy(); fp.name = "FacePatch"; fp.data.name = "FacePatch"
base_col.objects.link(fp)
bm = bmesh.new(); bm.from_mesh(fp.data); bm.normal_update()
for v in bm.verts:
    v.co += v.normal * 0.004
mg = 0.05
keep = {f for f in bm.faces if (lambda c: c.y < 0 and abs(c.x) < FACE_W / 2 + mg and FACE_Z0 - mg < c.z < FACE_Z0 + FACE_H + mg)(f.calc_center_median())}
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context="FACES")
uvl = bm.loops.layers.uv.verify()
for f in bm.faces:
    for l in f.loops:
        l[uvl].uv = ((l.vert.co.x + FACE_W / 2) / FACE_W, (l.vert.co.z - FACE_Z0) / FACE_H)
bm.to_mesh(fp.data); bm.free()
fp.data.materials.clear(); fp.data.materials.append(FACE_MATS["neutral"])

parts = [body, fp]
for side, s in (("L", 1), ("R", -1)):
    parts.append(prim("cyl", f"Leg_{side}", (s * LEG_X, 0, (HIP_Z + ANKLE_Z) / 2), (0.068, 0.068, (HIP_Z - ANKLE_Z) / 2),
                      SUIT, verts=12, loops=8))
    parts.append(prim("cube", f"Boot_{side}", (s * LEG_X, -0.035, 0.065), (0.088, 0.135, 0.065), ACC, bevel=0.045, bseg=3))
    L = ARM_END - ARM_START
    parts.append(prim("cyl", f"Arm_{side}", (s * (ARM_START + L / 2), 0, SHOULDER.z), (0.054, 0.054, L / 2), SUIT,
                      rot=(0, 90, 0), verts=12, loops=12))
    parts.append(prim("sphere", f"Hand_{side}", (s * (ARM_END + 0.06), -0.005, SHOULDER.z), (0.088, 0.066, 0.078), ACC, seg=16))
    parts.append(prim("sphere", f"Thumb_{side}", (s * (ARM_END + 0.035), -0.06, SHOULDER.z + 0.035), (0.036, 0.03, 0.032), ACC, seg=10))
apply_mods(parts)

# ---- skeleton (Mixamo names)
SP = [HIP_Z + (SHOULDER.z + 0.02 - HIP_Z) * f for f in (0.25, 0.5, 0.75)]
NECK, HEAD = SHOULDER.z + 0.02, SHOULDER.z + 0.06
EYE_Z = face_to_world(0.5, 1 - 235 / 512).z  # eye line of the face texture
V = lambda x, y, z: Vector((x, y, z))
B = {"Hips": (V(0, 0, HIP_Z), V(0, 0, SP[0]), None), "Spine": (V(0, 0, SP[0]), V(0, 0, SP[1]), "Hips"),
     "Spine1": (V(0, 0, SP[1]), V(0, 0, SP[2]), "Spine"), "Spine2": (V(0, 0, SP[2]), V(0, 0, NECK), "Spine1"),
     "Neck": (V(0, 0, NECK), V(0, 0, HEAD), "Spine2"), "Head": (V(0, 0, HEAD), V(0, 0, TOP), "Neck"),
     "HeadTop_End": (V(0, 0, TOP), V(0, 0, TOP + 0.06), "Head")}
ELBOW = (SHOULDER.x + ARM_END) / 2
KNEE = (HIP_Z + ANKLE_Z) / 2
for side, s in (("Left", 1), ("Right", -1)):
    B[f"{side}Shoulder"] = (V(s * 0.06, 0, SHOULDER.z), V(s * SHOULDER.x, 0, SHOULDER.z), "Spine2")
    B[f"{side}Arm"] = (V(s * SHOULDER.x, 0, SHOULDER.z), V(s * ELBOW, 0, SHOULDER.z), f"{side}Shoulder")
    B[f"{side}ForeArm"] = (V(s * ELBOW, 0, SHOULDER.z), V(s * ARM_END, 0, SHOULDER.z), f"{side}Arm")
    B[f"{side}Hand"] = (V(s * ARM_END, 0, SHOULDER.z), V(s * (ARM_END + 0.14), 0, SHOULDER.z), f"{side}ForeArm")
    B[f"{side}UpLeg"] = (V(s * LEG_X, 0, HIP_Z), V(s * LEG_X, 0, KNEE), "Hips")
    B[f"{side}Leg"] = (V(s * LEG_X, 0, KNEE), V(s * LEG_X, 0, ANKLE_Z), f"{side}UpLeg")
    B[f"{side}Foot"] = (V(s * LEG_X, 0, ANKLE_Z), V(s * LEG_X, -0.08, 0.035), f"{side}Leg")
    B[f"{side}ToeBase"] = (V(s * LEG_X, -0.08, 0.035), V(s * LEG_X, -0.15, 0.035), f"{side}Foot")
    B[f"{side}Toe_End"] = (V(s * LEG_X, -0.15, 0.035), V(s * LEG_X, -0.2, 0.035), f"{side}ToeBase")

CHAIN = [(HIP_Z, "Hips"), (SP[0], "Spine"), (SP[1], "Spine1"), (SP[2], "Spine2"), (NECK, "Neck"), (EYE_Z, "Head")]

def weights(o):
    kind, _, side = o.name.partition("_")
    S = "Left" if side == "L" else "Right"
    cl = lambda v: max(0.0, min(1.0, v))
    out = []
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        if kind == "Arm":
            t = (abs(w.x) - SHOULDER.x) / (ARM_END - SHOULDER.x)
            u = cl((0.6 - t) / 0.2)
            g = {f"{S}Arm": u, f"{S}ForeArm": 1 - u}
        elif kind in ("Hand", "Thumb"):
            g = {f"{S}Hand": 1.0}
        elif kind == "Leg":
            t = (HIP_Z - w.z) / (HIP_Z - ANKLE_Z)
            u = cl((0.6 - t) / 0.2)
            g = {f"{S}UpLeg": u, f"{S}Leg": 1 - u}
        elif kind == "Boot":
            g = {f"{S}Foot": 1.0}
        else:  # body + face decal: smooth blend up the spine; everything above eye level is Head
            z = w.z
            if z <= CHAIN[0][0]:
                g = {"Hips": 1.0}
            elif z >= CHAIN[-1][0]:
                g = {"Head": 1.0}
            else:
                for (z0, b0), (z1, b1) in zip(CHAIN, CHAIN[1:]):
                    if z0 <= z < z1:
                        t = (z - z0) / (z1 - z0)
                        t = t * t * (3 - 2 * t)
                        g = {b0: 1 - t, b1: t}
                        break
        out.append(g)
    return out

bpy.context.view_layer.update()
for o in parts:
    for vi, g in enumerate(weights(o)):
        for bn, wt in g.items():
            if wt > 1e-4:
                vg = o.vertex_groups.get(MX + bn) or o.vertex_groups.new(name=MX + bn)
                vg.add([vi], wt, "REPLACE")
MESH = join(parts, "Contestant")

arm_data = bpy.data.armatures.new("ContestantRig")
ARM = bpy.data.objects.new("ContestantRig", arm_data)
base_col.objects.link(ARM)
select_only(ARM)
bpy.ops.object.mode_set(mode="EDIT")
eb = {}
for bn, (h, t, p) in B.items():
    e = arm_data.edit_bones.new(MX + bn)
    e.head, e.tail, e.roll = h, t, 0.0
    if p:
        e.parent = eb[p]
    eb[bn] = e
bpy.ops.object.mode_set(mode="OBJECT")
arm_data.display_type = "STICK"
MESH.parent = ARM
MESH.modifiers.new("Armature", "ARMATURE").object = ARM

# ---- exports
bpy.ops.object.select_all(action="DESELECT")
ARM.select_set(True); MESH.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(D["body"], "contestant.glb"), export_format="GLB",
                          use_selection=True, export_apply=False, export_skins=True)

def to_srgb(c):
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055

def mixamo_fbx():
    """Copy with plain textures Mixamo can show: suit/accent palette + neutral face baked over the suit colour."""
    m2 = MESH.copy(); m2.data = MESH.data.copy(); m2.name = "Contestant_Mixamo"
    base_col.objects.link(m2)
    suit_rgb = tuple(int(round(to_srgb(c) * 255)) for c in lin(COLORS["Tangerine"])[:3])
    acc_rgb = tuple(int(round(to_srgb(c) * 255)) for c in lin(ACCENT)[:3])
    pal = Image.new("RGB", (16, 8), suit_rgb)
    pal.paste(acc_rgb, (8, 0, 16, 8))
    pal_path = os.path.join(D["body"], "contestant_palette.png"); pal.save(pal_path)
    face = Image.new("RGBA", (512, 512), suit_rgb + (255,))
    face.alpha_composite(face_imgs["neutral"])
    face_path = os.path.join(D["body"], "contestant_face.png"); face.convert("RGB").save(face_path)
    pm = new_mat("ContestantPalette")
    tex = pm.node_tree.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(pal_path); tex.interpolation = "Closest"
    pm.node_tree.links.new(tex.outputs["Color"], pm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    fm = new_mat("ContestantFace")
    tex = fm.node_tree.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(face_path); tex.extension = "EXTEND"
    fm.node_tree.links.new(tex.outputs["Color"], fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    old = [s.material.name for s in m2.material_slots]
    uv = m2.data.uv_layers.active
    for poly in m2.data.polygons:
        nm = old[poly.material_index]
        if not nm.startswith("Face"):
            u = 0.75 if nm == "Accent" else 0.25
            for li in poly.loop_indices:
                uv.data[li].uv = (u, 0.5)
            poly.material_index = 0
        else:
            poly.material_index = 1
    m2.data.materials.clear()
    m2.data.materials.append(pm); m2.data.materials.append(fm)
    bpy.ops.object.select_all(action="DESELECT")
    ARM.select_set(True); m2.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(D["body"], "contestant.fbx"), use_selection=True,
                             object_types={"ARMATURE", "MESH"}, add_leaf_bones=False, bake_anim=False,
                             apply_scale_options="FBX_SCALE_ALL", path_mode="COPY", embed_textures=True,
                             mesh_smooth_type="FACE", armature_nodetype="NULL")
    bpy.data.objects.remove(m2)
mixamo_fbx()
print("body:", len(MESH.data.vertices), "verts,", len(B), "bones")

# ================================================================= COSMETICS
cos_col = use_collection("Cosmetics")
FY = lambda x, z: body_front_y(x, SOCKET.z + z)  # front of body, z relative to socket

def c_beanie(H):
    yel, red, teal = mat("Beanie_Yellow", "#FFD23F"), mat("Beanie_Red", "#EE4266"), mat("Beanie_Teal", "#3BCEAC")
    prim("sphere", "Beanie", (0, 0, -0.19), (0.275, 0.255, 0.245), yel, H, cut=("z", True))
    prim("torus", "Band", (0, 0, -0.185), (1, 0.93, 1), red, H, R=0.27, r=0.032)
    prim("sphere", "Button", (0, 0, 0.055), (0.035,) * 3, red, H, seg=10)
    prim("cyl", "Stem", (0, 0, 0.09), (0.012, 0.012, 0.035), BLACKM, H, verts=8)
    prim("cube", "BladeA", (0, 0, 0.125), (0.17, 0.035, 0.008), red, H, rot=(6, 0, 20))
    prim("cube", "BladeB", (0, 0, 0.125), (0.17, 0.035, 0.008), teal, H, rot=(-6, 0, 110))

def c_cone(H):
    org, white = mat("Cone_Orange", "#FF7A00", 0.6), mat("Cone_White", "#F5F5F5", 0.6)
    prim("cube", "ConeBase", (0, 0, -0.03), (0.2, 0.2, 0.018), mat("Cone_Base", "#D9480F"), H, bevel=0.01)
    h, r1, r2 = 0.5, 0.16, 0.02
    prim("cone", "Cone", (0, 0, -0.012 + h / 2), (r1, r1, h / 2), org, H, r2=r2 / r1)
    rr = lambda z: r1 - (r1 - r2) * (z + 0.012) / h
    for i, (z1, z2) in enumerate(((0.08, 0.14), (0.26, 0.31))):
        a, b = rr(z1) + 0.004, rr(z2) + 0.004
        prim("cone", f"Stripe{i}", (0, 0, (z1 + z2) / 2), (a, a, (z2 - z1) / 2), white, H, r2=b / a)

def c_box(H):
    card = mat("Cardboard", "#C8A26B", 0.95)
    prim("cube", "Box", (0, 0, -0.25), (0.37, 0.34, 0.29), card, H, del_bottom=True)
    for side, sx in (("L", 1), ("R", -1)):
        dd = Vector((sx * sin(radians(35)), 0, cos(radians(35))))
        c = Vector((sx * 0.37, 0, 0.04)) + dd * 0.13
        prim("cube", f"Flap{side}", tuple(c), (0.005, 0.33, 0.13), card, H, rot=(0, sx * 35, 0))
    for sx, sc in ((1, 1.0), (-1, 1.25)):
        prim("sphere", "Eye", (sx * 0.1, -0.343, -0.2), (0.042 * sc, 0.006, 0.058 * sc), BLACKM, H, seg=12)
    pts = [(-0.12 + 0.06 * i, -0.34 + (0.016 if i % 2 else -0.016)) for i in range(5)]
    for i in range(4):
        (x1, z1), (x2, z2) = pts[i], pts[i + 1]
        ln = math.hypot(x2 - x1, z2 - z1)
        prim("cube", f"Mouth{i}", ((x1 + x2) / 2, -0.343, (z1 + z2) / 2), (ln / 2 + 0.006, 0.005, 0.008), BLACKM, H,
             rot=(0, -degrees(atan2(z2 - z1, x2 - x1)), 0))

def c_toast(H):
    crust, bread = mat("Toast_Crust", "#B5651D"), mat("Toast_Bread", "#F6D58E", 0.95)
    prim("cube", "Crust", (0, 0, 0.12), (0.17, 0.045, 0.15), crust, H, bevel=0.02)
    for sx in (1, -1):
        prim("cyl", f"CrustTop{sx}", (sx * 0.08, 0, 0.26), (0.105, 0.105, 0.045), crust, H, rot=(90, 0, 0), bevel=0.015)
        prim("cyl", f"BreadTop{sx}", (sx * 0.08, -0.004, 0.26), (0.085, 0.085, 0.042), bread, H, rot=(90, 0, 0))
    prim("cube", "Bread", (0, -0.006, 0.12), (0.145, 0.042, 0.13), bread, H, bevel=0.012)
    prim("cube", "Butter", (0.05, -0.052, 0.21), (0.045, 0.01, 0.035), mat("Butter", "#FFE66D", 0.5), H, rot=(0, 15, 0), bevel=0.008)

def c_bow(H):
    pink = mat("Bow_Pink", "#FF5DA2", 0.7)
    Bw = empty("BowPivot", (0.13, -0.03, -0.05), (0, 28, 0), H)
    for sx in (1, -1):
        prim("cone", f"Loop{sx}", (sx * 0.1, 0, 0), (0.11, 0.11, 0.09), pink, Bw, rot=(0, -sx * 90, 0), r2=0.15, seg=12)
    prim("sphere", "Knot", (0, 0, 0), (0.045,) * 3, pink, Bw, seg=10)

def c_mushroom(H):
    a, c, z0 = 0.45, 0.3, -0.12
    prim("sphere", "Cap", (0, 0, z0), (a, a, c), mat("Shroom_Red", "#E63946"), H, cut=("z", True), seg=24)
    prim("cyl", "Gills", (0, 0, z0), (a - 0.02, a - 0.02, 0.012), mat("Shroom_Gills", "#E8C9A0"), H, verts=24)
    spot = mat("Shroom_Spot", "#FFF8EC")
    for th, ph, s in ((0, 0, 1.1), (30, 45, 1), (110, 42, 0.9), (190, 48, 1.1), (270, 40, 0.8), (65, 72, 0.8),
                      (150, 75, 1), (230, 72, 0.9), (310, 70, 1.05)):
        t, p = radians(th), radians(ph)
        pt = Vector((a * sin(p) * cos(t), a * sin(p) * sin(t), c * cos(p)))
        n = Vector((pt.x / a ** 2, pt.y / a ** 2, pt.z / c ** 2)).normalized()
        prim("sphere", "Spot", tuple(pt - n * 0.006 + Vector((0, 0, z0))), (0.07 * s, 0.07 * s, 0.018), spot, H, rot=point_along(n), seg=12)

def c_trashlid(H):
    metal = mat("Can_Metal", "#8D9B8C", 0.45, metal=0.6)
    prim("cyl", "Lid", (0, 0, 0.0), (0.3, 0.3, 0.025), metal, H, verts=24)
    prim("torus", "Rim", (0, 0, 0), (1, 1, 1), metal, H, R=0.3, r=0.018)
    prim("torus", "Handle", (0, 0, 0.025), (1, 1, 1), metal, H, rot=(90, 0, 0), R=0.07, r=0.016, maj=16, cut=("y", True))
    peel = mat("Banana", "#FFE135", 0.7)
    base = Vector((-0.15, 0.05, 0.03))
    prim("sphere", "BananaTop", tuple(base + Vector((0, 0, 0.06))), (0.03, 0.03, 0.07), peel, H, seg=10)
    prim("cyl", "BananaStem", tuple(base + Vector((0, 0, 0.14))), (0.01, 0.01, 0.018), mat("Banana_Stem", "#5C4033"), H, verts=6)
    for i, th in enumerate((20, 140, 260)):
        dd = Vector((cos(radians(th)), sin(radians(th)), -0.25)).normalized()
        prim("sphere", f"Peel{i}", tuple(base + dd * 0.09 + Vector((0, 0, 0.02))), (0.04, 0.022, 0.1), peel, H, rot=point_along(dd), seg=10)

def c_hotdog(H):
    bun, sausage = mat("Bun", "#E9A857"), mat("Sausage", "#B23A2E", 0.55)
    for sy in (1, -1):
        prim("sphere", f"Bun{sy}", (0, sy * 0.055, 0.02), (0.27, 0.075, 0.075), bun, H, seg=16)
    prim("sphere", "Sausage", (0, 0, 0.065), (0.33, 0.06, 0.06), sausage, H, seg=16)
    must = mat("Mustard", "#FFC300", 0.6)
    blobs = [prim("sphere", "Mustard", (-0.25 + 0.5 * i / 39, 0.03 * sin(i / 39 * 6 * pi), 0.118), (0.014,) * 3, must, H, seg=8)
             for i in range(40)]
    join(blobs, "Mustard")

def c_ghost(H):
    sheet = mat("Sheet", "#F4F4FF", 0.95)
    prim("sphere", "SheetTop", (0, 0, -0.33), (0.37,) * 3, sheet, H, seg=24)
    prim("cone", "SheetSkirt", (0, 0, -0.6), (0.46, 0.46, 0.27), sheet, H, r2=0.37 / 0.46, seg=24)
    for i in range(10):
        t = radians(i * 36 + 18)
        prim("sphere", f"Hem{i}", (0.44 * cos(t), 0.44 * sin(t), -0.87), (0.085, 0.085, 0.055), sheet, H, seg=10)
    ex = face_to_world(322 / 512, 1 - 235 / 512)
    hz = ex.z - SOCKET.z
    for sx in (1, -1):
        hy = -sqrt(max(0.0, 0.37 ** 2 - ex.x ** 2 - (hz + 0.33) ** 2)) + 0.004
        prim("sphere", "Hole", (sx * ex.x, hy, hz), (0.045, 0.02, 0.065), BLACKM, H, seg=12)

def c_frog(H):
    green = mat("Frog_Green", "#5DBB63", 0.8)
    prim("sphere", "Hood", (0, 0.02, -0.2), (0.29, 0.28, 0.25), green, H, cut=("z", True))
    for sx in (1, -1):
        prim("sphere", "Bulb", (sx * 0.12, -0.02, 0.04), (0.085,) * 3, green, H, seg=14)
        prim("sphere", "EyeW", (sx * 0.12, -0.07, 0.05), (0.065, 0.04, 0.065), WHITEM, H, seg=14)
        prim("sphere", "Pupil", (sx * 0.12, -0.108, 0.05), (0.03, 0.012, 0.03), BLACKM, H, seg=10)
    prim("cyl", "Crown", (0, 0.05, 0.08), (0.05, 0.05, 0.02), GOLD, H, verts=10)
    for i in range(5):
        t = radians(i * 72)
        prim("cone", f"CrownPt{i}", (0.045 * cos(t), 0.05 + 0.045 * sin(t), 0.115), (0.014, 0.014, 0.018), GOLD, H, verts=6)

def c_gentleman(H):
    silk = mat("TopHat", "#1B1B1E", 0.6)
    T = empty("HatPivot", (0.02, 0, -0.03), (0, -10, 0), H)
    prim("cyl", "Brim", (0, 0, 0), (0.25, 0.25, 0.012), silk, T, verts=24)
    prim("cyl", "HatCrown", (0, 0, 0.16), (0.155, 0.155, 0.16), silk, T, verts=24)
    prim("cyl", "HatBand", (0, 0, 0.035), (0.158, 0.158, 0.025), mat("HatBand", "#C1121F"), T, verts=24)
    stache = mat("Mustache", "#3B2416", 0.9)
    z = face_to_world(0.5, 0.37).z - SOCKET.z
    for sx in (1, -1):
        prim("sphere", "Mustache", (sx * 0.05, FY(sx * 0.05, z) - 0.01, z), (0.06, 0.025, 0.026), stache, H, rot=(0, -sx * 14, 0), seg=12)
        prim("sphere", "Curl", (sx * 0.11, FY(sx * 0.11, z + 0.015) - 0.008, z + 0.015), (0.02,) * 3, stache, H, seg=8)
    ex = face_to_world(322 / 512, 1 - 235 / 512)
    prim("torus", "Monocle", (ex.x, ex.y - 0.03, ex.z - SOCKET.z), (1, 1, 1), GOLD, H, rot=(90, 0, 0), R=0.046, r=0.008)

def c_jelly(H):
    jelly = mat("Jelly", "#3DDC84", 0.08, trans=0.85, ior=1.33)
    prim("sphere", "Dome", (0, 0, -0.2), (0.3, 0.29, 0.28), jelly, H, cut=("z", True), seg=24)
    prim("sphere", "Cherry", (0, 0, 0.115), (0.05,) * 3, mat("Cherry", "#D00000", 0.3), H, seg=12)
    prim("cyl", "CherryStem", (0.01, 0, 0.18), (0.006, 0.006, 0.035), mat("Stem", "#4E6B2F"), H, rot=(0, 15, 0), verts=6)
    prim("sphere", "FruitA", (0.2, -0.06, -0.12), (0.035,) * 3, mat("Fruit_Orange", "#FF9F1C"), H, seg=10)
    prim("sphere", "FruitB", (-0.17, 0.1, -0.08), (0.03,) * 3, mat("Fruit_Berry", "#3A0CA3"), H, seg=10)

def c_milk(H):
    white, blue = mat("Carton_White", "#FBFBF8", 0.8), mat("Carton_Blue", "#4D96FF", 0.8)
    prim("cube", "Carton", (0, 0, 0.1), (0.1, 0.1, 0.13), white, H, bevel=0.006)
    prim("cube", "CartonBand", (0, 0, 0.0), (0.103, 0.103, 0.035), blue, H)
    r = 0.1155
    prim("cyl", "Roof", (0, 0, 0.23 + 0.6 * r / 2), (0.6 * r, r, 0.1), blue, H, rot=(0, -90, 0), verts=3)
    prim("cube", "Fin", (0, 0, 0.31), (0.1, 0.006, 0.014), white, H)
    prim("cyl", "Straw", (0.04, 0.03, 0.36), (0.01, 0.01, 0.09), mat("Straw", "#FF4D6D", 0.6), H, rot=(0, 14, 0), verts=8)
    prim("sphere", "Spot", (0.1, 0.02, 0.13), (0.006, 0.04, 0.03), BLACKM, H, seg=10)

def c_cactus(H):
    terra, green = mat("Terracotta", "#D9733B"), mat("Cactus", "#2E9E5B", 0.8)
    def ribs(v):
        a = atan2(v.co.y, v.co.x)
        k = 1 - 0.08 * (0.5 + 0.5 * cos(8 * a))
        v.co.x *= k; v.co.y *= k
    prim("cone", "Pot", (0, 0, 0.06), (0.12, 0.12, 0.07), terra, H, r2=1.25)
    prim("cyl", "PotRim", (0, 0, 0.135), (0.16, 0.16, 0.022), terra, H)
    prim("cyl", "Soil", (0, 0, 0.158), (0.145, 0.145, 0.006), mat("Soil", "#4A3022"), H)
    prim("cyl", "Cactus", (0, 0, 0.26), (0.06, 0.06, 0.1), green, H, verts=32, mesh_fn=ribs)
    prim("sphere", "CactusTop", (0, 0, 0.36), (0.06,) * 3, green, H, seg=32, mesh_fn=ribs)
    for sx, z0, up in ((1, 0.24, 0.08), (-1, 0.29, 0.06)):
        prim("cyl", "ArmH", (sx * 0.085, 0, z0), (0.03, 0.03, 0.035), green, H, rot=(0, 90, 0), verts=12)
        prim("sphere", "Elbow", (sx * 0.12, 0, z0), (0.03,) * 3, green, H, seg=12)
        prim("cyl", "ArmV", (sx * 0.12, 0, z0 + up / 2), (0.03, 0.03, up / 2), green, H, verts=12)
        prim("sphere", "ArmTip", (sx * 0.12, 0, z0 + up), (0.03,) * 3, green, H, seg=12)
    prim("sphere", "Flower", (0, 0, 0.425), (0.035, 0.035, 0.018), mat("Flower_Pink", "#FF5D8F"), H, seg=12)

def c_eggshell(H):
    def jag(v):
        if v.co.z < 0.05:
            a = atan2(v.co.y, v.co.x)
            v.co.z += 0.35 * abs(((a * 7 / pi) % 2) - 1)
    prim("sphere", "Shell", (0, 0, -0.16), (0.27, 0.26, 0.24), mat("Eggshell", "#FFF3DC", 0.8), H, cut=("z", True), seg=28, mesh_fn=jag)

COSMETICS = [  # (display name, builder, tilt)
    ("Propeller Beanie", c_beanie, (0, 0, 0)), ("Traffic Cone", c_cone, (0, 12, 0)), ("Cardboard Box", c_box, (0, 0, 6)),
    ("Toast", c_toast, (0, 14, 0), 1.4), ("Big Bow", c_bow, (0, 0, 0), 1.3), ("Mushroom Cap", c_mushroom, (0, -8, 0)),
    ("Trash Lid", c_trashlid, (0, 16, 0)), ("Hot Dog", c_hotdog, (0, -8, 15), 1.15), ("Bedsheet Ghost", c_ghost, (0, 0, 0)),
    ("Frog Hood", c_frog, (-15, 0, 0), 1.1), ("Gentleman", c_gentleman, (0, 0, 0)), ("Jelly Dome", c_jelly, (0, 0, 0)),
    ("Milk Carton", c_milk, (0, -14, 0), 1.45), ("Potted Cactus", c_cactus, (0, 8, 0), 1.45), ("Eggshell", c_eggshell, (0, 10, 0), 1.1),
]
COSMETICS = [c if len(c) == 4 else c + (1.0,) for c in COSMETICS]
slug = lambda n: n.lower().replace(" ", "_")
COSM = {}
for name, fn, tilt, scl in COSMETICS:
    H = empty(f"{name}_H", tuple(SOCKET), tilt)
    H.scale = (scl,) * 3
    fn(H)
    kids = [o for o in H.children_recursive if o.type == "MESH"]
    apply_mods(kids)
    bpy.context.view_layer.update()
    o = join(kids, slug(name))
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    select_only(o); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for v in o.data.vertices:
        v.co -= SOCKET
    for e in [H] + [c for c in H.children_recursive if c.type == "EMPTY"]:
        bpy.data.objects.remove(e)
    select_only(o)
    bpy.ops.export_scene.gltf(filepath=os.path.join(D["cosmetics"], slug(name) + ".glb"), export_format="GLB", use_selection=True)
    o.location = SOCKET
    COSM[name] = o
print("cosmetics:", len(COSM))

# ================================================================= SHOWCASE
for c in (base_col, cos_col):
    c.hide_render = True
show_col = use_collection("Showcase")
SUITS = {n: mat(f"Suit_{n}", h, 0.9) for n, h in COLORS.items()}
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)

def rot_bone(arm, bn, *rots):
    bn = MX + bn
    M = arm.data.bones[bn].matrix_local.to_3x3()
    q = Matrix.Identity(3)
    for ax, dg in rots:
        q = Quaternion(ax, radians(dg)).to_matrix() @ q
    pb = arm.pose.bones[bn]
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (M.inverted() @ q @ M).to_quaternion()

def arms_pose(aL, aR, fL=0, fR=0, zL=0, zR=0):
    return {"LeftArm": [(Y, aL), (Z, -zL)], "RightArm": [(Y, -aR), (Z, zR)],
            "LeftForeArm": [(Z, -fL)], "RightForeArm": [(Z, fR)]}

POSES = {
    "tpose": {},
    "idle": {**arms_pose(74, 74, 12, 12), "Head": [(Y, -6)]},
    "wave": {**arms_pose(-55, 74, 0, 10), "LeftForeArm": [(Y, -55)], "Head": [(Y, 8)], "Spine1": [(Y, -5)]},
    "cheer": {**arms_pose(-50, -50, 0, 0), "LeftForeArm": [(Y, -25)], "RightForeArm": [(Y, 25)], "Spine1": [(X, -8)], "Head": [(X, -10)]},
    "shock": {**arms_pose(-15, -15, 0, 0), "LeftForeArm": [(Y, -120)], "RightForeArm": [(Y, 120)], "Spine": [(X, -6)]},
    "angry": {**arms_pose(65, 65, 0, 0, 35, 35), "LeftForeArm": [(Z, -60)], "RightForeArm": [(Z, 60)], "Spine1": [(X, 12)], "Head": [(X, -6)],
              "LeftUpLeg": [(Y, -6)], "RightUpLeg": [(Y, 6)]},
    "love": {**arms_pose(55, 55, 0, 0, 55, 55), "LeftForeArm": [(Z, -60)], "RightForeArm": [(Z, 60)], "Head": [(Y, 14)], "Spine1": [(Y, 6)]},
    "dizzy": {**arms_pose(35, 60, 20, -30), "Spine": [(Y, 9)], "Spine1": [(Y, 8)], "Head": [(Y, -18)], "RightUpLeg": [(Y, 12)]},
    "run": {**arms_pose(70, 70, 0, 0, 40, -40), "LeftForeArm": [(Z, -70)], "RightForeArm": [(Z, 70)], "LeftUpLeg": [(X, 40)],
            "LeftLeg": [(X, -55)], "RightUpLeg": [(X, -30)], "RightLeg": [(X, -20)], "Spine1": [(X, 10)]},
    "dead": {**arms_pose(5, 15, -10, 25), "LeftUpLeg": [(Y, -14)], "RightUpLeg": [(Y, 18)], "Head": [(Y, 10)]},
}

def spawn(col, color, face, hat=None, loc=(0, 0, 0), rot=(0, 0, 0), pose="idle"):
    a = ARM.copy(); col.objects.link(a)
    a.location = loc; a.rotation_euler = tuple(radians(r) for r in rot)
    m = MESH.copy(); m.data = MESH.data.copy(); col.objects.link(m)
    m.parent = a; m.modifiers["Armature"].object = a
    for s in m.material_slots:
        if s.material.name.startswith("Suit"):
            s.material = SUITS[color]
        elif s.material.name.startswith("Face"):
            s.material = FACE_MATS[face]
    if hat:
        h = COSM[hat].copy(); col.objects.link(h)
        bpy.context.view_layer.update()
        h.parent = a; h.parent_type = "BONE"; h.parent_bone = MX + "Head"
        h.matrix_world = a.matrix_world @ Matrix.Translation(SOCKET)
    for bn, rots in POSES[pose].items():
        rot_bone(a, bn, *rots)
    return a

# group shot
grp = use_collection("GroupShot", show_col)
prim("cyl", "Stage", (0, 0.4, 0.075), (4.6, 4.6, 0.075), mat("Stage", "#3D5A80", 0.7), verts=64)
prim("torus", "StageRim", (0, 0.4, 0.15), (1, 1, 1), mat("StageRim", "#EE6C4D", 0.6), R=4.6, r=0.06, maj=64)
prim("cube", "Floor", (0, 0, -0.01), (40, 40, 0.01), mat("Floor", "#E9DCC9", 0.9))
SZ = 0.15
CAST = [  # colour, face, hat, location, pose, rotation
    ("Lemon", "shocked", "Cardboard Box", (-2.9, 1.0, SZ), "shock", (0, 0, -12)),
    ("Grape", "angry", "Gentleman", (-1.5, 1.5, SZ), "angry", (0, 0, -6)),
    ("Teal", "grin", "Traffic Cone", (0.0, 1.8, SZ), "cheer", (0, 0, 0)),
    ("Lime", "love", "Frog Hood", (1.5, 1.5, SZ), "love", (0, 0, 8)),
    ("Sky", "dizzy", "Toast", (2.9, 1.0, SZ), "dizzy", (0, 0, 14)),
    ("Tangerine", "happy", "Propeller Beanie", (-1.9, -0.6, SZ), "wave", (0, 0, -10)),
    ("Tomato", "talk", "Mushroom Cap", (1.9, -0.6, SZ), "run", (0, 0, 25)),
    ("Bubblegum", "dead", "Eggshell", (-0.1, -1.0, SZ + 0.3), "dead", (-90, 0, 20)),
]
for c, f, h, l, p, r in CAST:
    spawn(grp, c, f, h, l, r, p)

world = bpy.data.worlds.new("World"); scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = lin("#BFD7EA")
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
bpy.ops.object.light_add(type="SUN", rotation=(radians(55), 0, radians(-35)))
sun = bpy.context.active_object; sun.data.energy = 3.5; sun.data.angle = radians(10)

tgt = empty("GroupTarget", (0, 0.6, 0.85))
bpy.ops.object.camera_add(location=(0, -10.5, 3.6))
cam = bpy.context.active_object; cam.data.lens = 40
cam.constraints.new("TRACK_TO").target = tgt
scene.camera = cam

# portraits: one contestant per cosmetic, far away in a studio
port = use_collection("Portraits", show_col)
SX = 100.0
prim("cyl", "StudioFloor", (SX, 0, -0.005), (3, 3, 0.005), mat("StudioFloor", "#F3EEE7", 0.9), verts=48)
studio = {}
colors, faces = list(COLORS), ["happy", "grin", "smug", "determined", "love", "sleepy", "derp", "talk",
                                "neutral", "happy", "smug", "shocked", "grin", "angry", "scared"]
for i, (name, *_) in enumerate(COSMETICS):
    sc = use_collection(f"P_{slug(name)}", port)
    studio[name] = (sc, spawn(sc, colors[i % len(colors)], faces[i], name, (SX, 0, 0), (0, 0, 0), "idle"))
tc = use_collection("P_tpose", port)
studio["T-pose"] = (tc, spawn(tc, "Tangerine", "neutral", None, (SX, 0, 0), (0, 0, 0), "tpose"))
st = empty("StudioTarget", (SX, 0, 0.95))
bpy.ops.object.camera_add(location=(SX + 1.7, -4.0, 1.75))
pcam = bpy.context.active_object; pcam.data.lens = 52
pcam.constraints.new("TRACK_TO").target = st

for c in (base_col, cos_col):
    c.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "characters.blend"))

# ================================================================= RENDER
def lofi(path, grain=7.0):
    """A little film grain + vignette for the scrappy indie look."""
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    h, w = im.shape[:2]
    rng = np.random.default_rng(7)
    im += rng.normal(0, grain, (h, w, 1))
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    im *= (1 - 0.22 * np.clip(r - 0.55, 0, 1))[..., None]
    Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(path)

if RENDER:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Base Contrast"
    except Exception:
        pass
    scene.render.image_settings.file_format = "PNG"
    for c in port.children:
        c.hide_render = True
    scene.camera = cam
    scene.cycles.samples = 24 if QUICK else 128
    scene.render.resolution_x, scene.render.resolution_y = (960, 540) if QUICK else (2400, 1350)
    scene.render.filepath = os.path.join(D["renders"], "group.png")
    bpy.ops.render.render(write_still=True)
    lofi(scene.render.filepath)

    grp.hide_render = True
    scene.camera = pcam
    scene.cycles.samples = 16 if QUICK else 64
    scene.render.resolution_x = scene.render.resolution_y = 360 if QUICK else 720
    for key, (sc, _) in studio.items():
        sc.hide_render = False
        scene.render.filepath = os.path.join(D["renders"], f"{slug(key)}.png")
        bpy.ops.render.render(write_still=True)
        lofi(scene.render.filepath, 5.0)
        sc.hide_render = True
    grp.hide_render = False

    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 30)
    except Exception:
        font = ImageFont.load_default()
    tiles = [(n, Image.open(os.path.join(D["renders"], slug(n) + ".png")).convert("RGB")) for n, *_ in COSMETICS]
    t = tiles[0][1].size[0]; lh = 56
    sheet = Image.new("RGB", (5 * t, 3 * (t + lh)), "white")
    dr = ImageDraw.Draw(sheet)
    for i, (n, im) in enumerate(tiles):
        x, y = (i % 5) * t, (i // 5) * (t + lh)
        sheet.paste(im, (x, y))
        dr.text((x + (t - dr.textlength(n, font=font)) / 2, y + t + 10), n, fill=(40, 40, 40), font=font)
    sheet.save(os.path.join(D["renders"], "cosmetics_sheet.png"))

# face sheet (2D, no render needed)
try:
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 26)
except Exception:
    font = ImageFont.load_default()
T, lh = 300, 44
sheet = Image.new("RGB", (8 * T, 2 * (T + lh)), "white")
dr = ImageDraw.Draw(sheet)
hexes = list(COLORS.values())
for i, n in enumerate(FACES):
    x, y = (i % 8) * T, (i // 8) * (T + lh)
    tile = Image.new("RGBA", (T, T), (255, 255, 255, 255))
    td = ImageDraw.Draw(tile)
    td.ellipse([12, 12, T - 12, T - 12], fill=hexes[i % len(hexes)])
    tile.alpha_composite(face_imgs[n].resize((T - 40, T - 40), Image.LANCZOS), (20, 20))
    sheet.paste(tile.convert("RGB"), (x, y))
    dr.text((x + (T - dr.textlength(n, font=font)) / 2, y + T + 6), n, fill=(40, 40, 40), font=font)
sheet.save(os.path.join(D["renders"], "faces_sheet.png"))
print("done")
