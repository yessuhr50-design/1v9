"""Builds 15 goofy party-game contestants from Blender primitives.

Run:  python3 build_characters.py            (full quality renders)
      python3 build_characters.py --quick    (fast low-res renders)
      python3 build_characters.py --no-render

Outputs (next to this file):
  glb/<slug>.glb             rigged + skinned, T-pose, Mixamo bone names plus Pupil_L/R eye bones
  fbx/<slug>.fbx             Mixamo upload: one mesh, standard Mixamo skeleton, embedded palette texture
  characters.blend           everything, posed on game-show bleachers
  renders/lineup.png         all 15 together
  renders/<slug>.png         3/4 portrait of each character
  renders/contact_sheet.png  labelled grid of the portraits

Characters are modelled in T-pose from named parts (Body, Eye_L, Arm_R, Shoe_L, Hat...).
Each part is weighted to a bone by its name, then everything is joined into one skinned
mesh per character. L = character's left (+X). Characters face -Y.
"""
import bpy, bmesh, math, os, sys
from math import radians, degrees, sin, cos, atan2
from mathutils import Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
GLB_DIR = os.path.join(HERE, "glb")
REN_DIR = os.path.join(HERE, "renders")
QUICK = "--quick" in sys.argv
RENDER = "--no-render" not in sys.argv
os.makedirs(GLB_DIR, exist_ok=True)
os.makedirs(REN_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
META = {}  # rig landmarks recorded while the current character is built
scene = bpy.context.scene

# ---------------------------------------------------------------- materials
def lin(h):
    h = h.lstrip("#")
    def c(v):
        v = int(v, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(h[0:2]), c(h[2:4]), c(h[4:6]), 1.0)

_MATS = {}
def mat(name, hexc, rough=0.5, metal=0.0, coat=0.0, trans=0.0, ior=1.45):
    if name in _MATS:
        return _MATS[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = m.node_tree.nodes.get("Principled BSDF")
    col = lin(hexc)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if trans:
        b.inputs["Transmission Weight"].default_value = trans
        b.inputs["IOR"].default_value = ior
    m.diffuse_color = col
    _MATS[name] = m
    return m

WHITE_EYE = mat("EyeWhite", "#FFFFFF", 0.2, coat=0.6)
PUPIL = mat("Pupil", "#121212", 0.1, coat=1.0)
MOUTH = mat("MouthDark", "#3A0D16", 0.6)
TONGUE = mat("Tongue", "#FF6B81", 0.45)
TEETH = mat("Teeth", "#FFFDF2", 0.3)
BLUSH = mat("Blush", "#FF8FA3", 0.7)
BLACK = mat("Black", "#1C1C1C", 0.5)
GLOVE = mat("Glove", "#FFFFFF", 0.55)
MARKER = mat("Marker", "#151515", 0.8)
GOLD = mat("Gold", "#F4C430", 0.25, metal=1.0)

# ---------------------------------------------------------------- mesh helpers
def cut_mesh(o, axis, keep_positive=True, eps=1e-4):
    idx = "xyz".index(axis)
    bm = bmesh.new(); bm.from_mesh(o.data)
    kill = [v for v in bm.verts if (v.co[idx] < -eps if keep_positive else v.co[idx] > eps)]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(o.data); bm.free()

def select_only(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o

def apply_rot(o):
    select_only(o)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

def prim(kind, name, loc, scale=(1, 1, 1), m=None, parent=None, rot=(0, 0, 0),
         bevel=0.0, seg=32, cut=None, mesh_fn=None, **kw):
    """Add a primitive. Spheres/cylinders/cubes are unit-sized so `scale` = radii/half-sizes.
    `rot` is in degrees. With a parent, `loc` is in the parent's space."""
    r = tuple(radians(a) for a in rot)
    if kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=max(8, seg // 2), radius=1, location=loc, rotation=r)
    elif kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(vertices=kw.get("verts", seg), radius=1, depth=2, location=loc, rotation=r)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=kw.get("verts", seg), radius1=1, radius2=kw.get("r2", 0.0), depth=2, location=loc, rotation=r)
    elif kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=2, location=loc, rotation=r)
    elif kind == "torus":
        bpy.ops.mesh.primitive_torus_add(major_radius=kw["R"], minor_radius=kw["r"], major_segments=kw.get("maj", 40),
                                         minor_segments=kw.get("mn", 10), location=loc, rotation=r)
    o = bpy.context.active_object
    o.name = name; o.data.name = name
    if kw.get("loops"):  # extra edge loops along a cylinder so elbows/knees can bend
        bm = bmesh.new(); bm.from_mesh(o.data)
        edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-6]
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=kw["loops"], use_grid_fill=False)
        bm.to_mesh(o.data); bm.free()
    if cut:
        cut_mesh(o, *cut)
    if mesh_fn:
        for v in o.data.vertices:
            mesh_fn(v)
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if m:
        o.data.materials.append(m)
    if bevel:
        bpy.ops.object.shade_smooth()
        mod = o.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel; mod.segments = kw.get("bseg", 3); mod.limit_method = "ANGLE"
        mod.harden_normals = True
    elif kind in ("sphere", "torus"):
        bpy.ops.object.shade_smooth()
    else:
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=radians(35))
        except Exception:
            bpy.ops.object.shade_smooth()
    if parent:
        o.parent = parent
    return o

def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.location = loc; e.rotation_euler = tuple(radians(a) for a in rot)
    e.empty_display_size = 0.15
    if parent:
        e.parent = parent
    return e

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
    """Euler (degrees) that turns +Z to direction d."""
    e = Vector((0, 0, 1)).rotation_difference(Vector(d).normalized()).to_euler()
    return tuple(degrees(a) for a in e)

# ---------------------------------------------------------------- surface helpers
def surf(objs, fallback=0.0):
    """S(x, z) -> y of the front-most body surface (character faces -Y)."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    data = []
    for o in objs:
        ev = o.evaluated_get(dg)
        mw = o.matrix_world.copy()
        data.append((ev, mw, mw.inverted()))
    def S(x, z):
        best = None
        for ev, mw, mi in data:
            org = mi @ Vector((x, -20, z))
            d = (mi.to_3x3() @ Vector((0, 1, 0))).normalized()
            hit, loc, _, _ = ev.ray_cast(org, d)
            if hit:
                y = (mw @ loc).y
                if best is None or y < best:
                    best = y
        return fallback if best is None else best
    return S

def conform(o, S):
    """Bend a face decal so it follows the body surface."""
    apply_rot(o)
    bpy.context.view_layer.update()
    mw = o.matrix_world
    c0 = S(mw.translation.x, mw.translation.z)
    for v in o.data.vertices:
        w = mw @ v.co
        v.co.y += S(w.x, w.z) - c0

# ---------------------------------------------------------------- face kit
def eyes(R, ch, S, z, sep, r, look_l=(0, 0), look_r=(0, 0), pupil=0.5, flat=0.6,
         lid=0.0, lid_m=None, brow=0.0, brow_m=None, lashes=False):
    """Googly eyes. look = (x, z) in -1..1; lid = 0..1 how closed; brow +1 angry, -1 worried."""
    for side, sx, look in (("L", 1, look_l), ("R", -1, look_r)):
        x = sx * sep
        cy = S(x, z) + r * flat * 0.45
        prim("sphere", f"{ch}_Eye_{side}", (x, cy, z), (r, r * flat, r), WHITE_EYE, R)
        lx, lz = look[0] * r * 0.42, look[1] * r * 0.42
        px, pz = x + lx, z + lz
        pr = r * pupil
        dy = r * flat * math.sqrt(max(0.0, 1 - (lx / r) ** 2 - (lz / r) ** 2))
        fy = cy - dy
        prim("sphere", f"{ch}_Pupil_{side}", (px, fy + pr * 0.12, pz), (pr, pr * 0.35, pr), PUPIL, R, seg=24)
        prim("sphere", f"{ch}_Glint_{side}", (px + pr * 0.35, fy - pr * 0.2, pz + pr * 0.38),
             (pr * 0.28, pr * 0.1, pr * 0.28), WHITE_EYE, R, seg=12)
        if lid > 0:
            prim("sphere", f"{ch}_Lid_{side}", (x, cy, z), (r * 1.07, r * flat * 1.2, r * 1.07), lid_m, R,
                 rot=(lid * 70, 0, 0), cut=("z", True))
        if brow:
            bz = z + r * 1.3
            b = prim("sphere", f"{ch}_Brow_{side}", (x, S(x, bz) - 0.004, bz), (r * 0.85, 0.018, r * 0.17),
                     brow_m or BLACK, R, rot=(0, -sx * brow * 22, 0), seg=16)
            conform(b, S)
        if lashes:
            for i, a in enumerate((35, 60, 85)):
                a = radians(a)
                d = (sx * cos(a), 0, sin(a))
                base = Vector((x, cy - r * flat * 0.25, z)) + Vector(d) * r * 1.08
                prim("cube", f"{ch}_Lash_{side}{i}", tuple(base), (0.007, 0.007, r * 0.22), BLACK, R,
                     rot=(0, degrees(atan2(d[0], d[2])), 0))

def mouth(R, ch, S, z, kind="open", w=0.1, h=0.06, tilt=0.0, tongue=True, teeth=False, m=None):
    """kind: open | smile | frown | flat | o"""
    if kind in ("smile", "frown"):
        o = prim("torus", f"{ch}_Mouth", (0, S(0, z), z), (1, h / w, 1), m or MOUTH, R, rot=(90, 0, tilt),
                 R=w, r=0.017, maj=40, mn=8, cut=("y", kind == "frown"))
        conform(o, S)
        return o
    if kind == "flat":
        o = prim("sphere", f"{ch}_Mouth", (0, S(0, z) + 0.008, z), (w, 0.02, 0.016), m or MOUTH, R, rot=(0, tilt, 0))
        conform(o, S)
        return o
    if kind == "o":
        o = prim("sphere", f"{ch}_Mouth", (0, S(0, z) + 0.012, z), (w, 0.03, h), m or MOUTH, R)
        conform(o, S)
        return o
    o = prim("sphere", f"{ch}_Mouth", (0, S(0, z) + 0.012, z), (w, 0.03, h), m or MOUTH, R, rot=(0, tilt, 0))
    conform(o, S)
    if tongue:
        t = prim("sphere", f"{ch}_Tongue", (w * 0.2, S(w * 0.2, z - h * 0.45) + 0.006, z - h * 0.45),
                 (w * 0.5, 0.025, h * 0.42), TONGUE, R, seg=16)
        conform(t, S)
    if teeth:
        for sx in (1, -1):
            t = prim("cube", f"{ch}_Tooth_{'L' if sx > 0 else 'R'}", (sx * w * 0.24, S(sx * w * 0.24, z + h * 0.55) + 0.004, z + h * 0.55),
                     (w * 0.2, 0.012, h * 0.45), TEETH, R, bevel=0.006)
            conform(t, S)
    return o

def blush(R, ch, S, z, x, r=0.05):
    for side, sx in (("L", 1), ("R", -1)):
        b = prim("sphere", f"{ch}_Blush_{side}", (sx * x, S(sx * x, z) + 0.006, z), (r, 0.012, r * 0.6), BLUSH, R, seg=16)
        conform(b, S)

def arms(R, ch, shoulder, length, r, m, angle=(50, 50), hand_m=None, hand_r=None):
    """Arms are built straight out (T-pose). angle = degrees below horizontal for (L, R)
    used only as the display pose for renders; negative raises the arm."""
    META.update(shoulder=shoulder, arm_len=length, hand_r=hand_r or r * 2.2, pose_arm=angle)
    for side, sx in (("L", 1), ("R", -1)):
        d = Vector((sx, 0, 0))
        sh = Vector((sx * shoulder[0], shoulder[1], shoulder[2]))
        prim("cyl", f"{ch}_Arm_{side}", tuple(sh + d * length / 2), (r, r, length / 2), m, R,
             rot=(0, degrees(atan2(d.x, d.z)), 0), seg=16, loops=10)
        prim("sphere", f"{ch}_Hand_{side}", tuple(sh + d * length), (hand_r or r * 2.2,) * 3, hand_m or GLOVE, R, seg=20)

def legs(R, ch, x, top, r, m, shoe_m, shoe=(0.09, 0.14, 0.06), y=None):
    META["legs"] = dict(x=x, top=top, shoe=shoe, y=-shoe[1] * 0.35 if y is None else y)
    for side, sx in (("L", 1), ("R", -1)):
        h = top - shoe[2]
        if h > 0.01 and m:
            prim("cyl", f"{ch}_Leg_{side}", (sx * x, 0, shoe[2] + h / 2), (r, r, h / 2), m, R, seg=16, loops=8)
        sy = -shoe[1] * 0.35 if y is None else y
        prim("sphere", f"{ch}_Shoe_{side}", (sx * x, sy, shoe[2]), shoe, shoe_m, R, seg=24)

def taper(kt, kb):
    def fn(v):
        z = v.co.z
        f = 1 - kt * z if z > 0 else 1 - kb * z
        v.co.x *= f; v.co.y *= f
    return fn

# ================================================================= CHARACTERS
def beanbo(R, ch):
    pink = mat("Bean_Pink", "#FF5FA2", 0.35, coat=0.4)
    body = prim("sphere", f"{ch}_Body", (0, 0, 0.64), (0.42, 0.38, 0.6), pink, R, seg=48)
    S = surf([body])
    eyes(R, ch, S, 0.88, 0.15, 0.13, look_l=(0.6, -0.4), look_r=(-0.7, 0.5), pupil=0.5)
    mouth(R, ch, S, 0.62, "open", w=0.13, h=0.08)
    blush(R, ch, S, 0.72, 0.27, 0.06)
    arms(R, ch, (0.37, 0, 0.6), 0.26, 0.045, pink, angle=(55, 55), hand_m=pink, hand_r=0.075)
    legs(R, ch, 0.16, 0.0, 0.0, None, mat("Sneaker_White", "#F4F4F4", 0.5), shoe=(0.11, 0.17, 0.075))
    hat = empty(f"{ch}_Hat", (0, 0, 1.12), parent=R)
    yel = mat("Beanie_Yellow", "#FFD23F", 0.6)
    red = mat("Beanie_Red", "#EE4266", 0.5)
    blue = mat("Beanie_Blue", "#3BCEAC", 0.5)
    prim("sphere", f"{ch}_Beanie", (0, 0, 0), (0.27, 0.27, 0.2), yel, hat, cut=("z", True))
    prim("torus", f"{ch}_BeanieBand", (0, 0, 0), (1, 1, 1), red, hat, R=0.268, r=0.028)
    prim("sphere", f"{ch}_BeanieButton", (0, 0, 0.2), (0.035,) * 3, red, hat, seg=16)
    prim("cyl", f"{ch}_PropStem", (0, 0, 0.24), (0.012, 0.012, 0.04), BLACK, hat, seg=12)
    prim("cube", f"{ch}_PropA", (0, 0, 0.285), (0.17, 0.035, 0.008), red, hat, rot=(8, 0, 20), bevel=0.006)
    prim("cube", f"{ch}_PropB", (0, 0, 0.285), (0.17, 0.035, 0.008), blue, hat, rot=(-8, 0, 110), bevel=0.006)

def toastin(R, ch):
    crust = mat("Toast_Crust", "#B5651D", 0.8)
    bread = mat("Toast_Bread", "#F6D58E", 0.9)
    parts = [prim("cube", f"{ch}_Body", (0, 0, 0.62), (0.4, 0.09, 0.4), crust, R, bevel=0.04)]
    for sx in (1, -1):
        prim("cyl", f"{ch}_CrustTop_{sx}", (sx * 0.18, 0, 1.0), (0.24, 0.24, 0.09), crust, R, rot=(90, 0, 0), bevel=0.03)
        prim("cyl", f"{ch}_BreadTop_{sx}", (sx * 0.18, -0.008, 1.0), (0.2, 0.2, 0.085), bread, R, rot=(90, 0, 0), bevel=0.02)
    face = prim("cube", f"{ch}_Bread", (0, -0.012, 0.62), (0.35, 0.085, 0.36), bread, R, bevel=0.03)
    S = surf([face] + parts)
    prim("cube", f"{ch}_Butter", (0.17, -0.105, 0.97), (0.09, 0.018, 0.07), mat("Butter", "#FFE66D", 0.3, coat=0.5),
         R, rot=(0, 15, 0), bevel=0.015)
    eyes(R, ch, S, 0.7, 0.13, 0.095, look_l=(0, 0.3), look_r=(0, 0.3), flat=0.5)
    mouth(R, ch, S, 0.5, "smile", w=0.1, h=0.06)
    blush(R, ch, S, 0.56, 0.24, 0.05)
    arms(R, ch, (0.38, 0, 0.62), 0.3, 0.025, BLACK, angle=(35, -30), hand_r=0.065)
    legs(R, ch, 0.12, 0.26, 0.028, BLACK, mat("Sneaker_Red", "#E63946", 0.45), shoe=(0.08, 0.13, 0.06))

def eggward(R, ch):
    shell = mat("Egg_Shell", "#FFF3DC", 0.45, coat=0.3)
    body = prim("sphere", f"{ch}_Body", (0, 0, 0.6), (0.34, 0.34, 0.48), shell, R, seg=48, mesh_fn=taper(0.15, 0.15))
    S = surf([body])
    eyes(R, ch, S, 0.72, 0.12, 0.1, look_l=(0, 0.6), look_r=(0, 0.6), pupil=0.4, brow=-1)
    mouth(R, ch, S, 0.52, "o", w=0.045, h=0.06)
    b = prim("cube", f"{ch}_Bandaid", (0.12, S(0.12, 0.95), 0.95), (0.08, 0.01, 0.028), mat("Bandaid", "#F7B2A8", 0.6),
             R, rot=(0, 28, 0), bevel=0.01)
    conform(b, S)
    drop = mat("Sweat", "#8ECAE6", 0.1, coat=1.0)
    def teardrop(v):
        if v.co.z > 0:
            f = 1 - v.co.z
            v.co.x *= f; v.co.y *= f
    prim("sphere", f"{ch}_Sweat", (0.3, -0.08, 0.92), (0.035, 0.035, 0.06), drop, R, seg=20, mesh_fn=teardrop)
    arms(R, ch, (0.29, 0, 0.55), 0.12, 0.03, shell, angle=(40, 40), hand_m=shell, hand_r=0.045)
    orange = mat("Chicken_Orange", "#F4A261", 0.5)
    META["legs"] = dict(x=0.12, top=0.2, shoe=(0.02, 0.075, 0.02), y=-0.06)
    for side, sx in (("L", 1), ("R", -1)):
        prim("cyl", f"{ch}_Leg_{side}", (sx * 0.12, 0, 0.11), (0.022, 0.022, 0.09), orange, R, seg=12, loops=8)
        for i, a in enumerate((-28, 0, 28)):
            prim("sphere", f"{ch}_Toe_{side}{i}", (sx * 0.12 + sin(radians(a)) * 0.06, -cos(radians(a)) * 0.06, 0.018),
                 (0.02, 0.075, 0.017), orange, R, rot=(0, 0, -a), seg=12)

def conehead(R, ch):
    org = mat("Cone_Orange", "#FF7A00", 0.4, coat=0.3)
    white = mat("Cone_Stripe", "#FAFAFA", 0.3, coat=0.3)
    prim("cube", f"{ch}_Base", (0, 0, 0.035), (0.42, 0.42, 0.035), mat("Cone_Base", "#D9480F", 0.6), R, bevel=0.02)
    rr = lambda z: 0.36 - (0.36 - 0.029) * (z - 0.07) / 1.2
    body = prim("cone", f"{ch}_Body", (0, 0, 0.67), (0.36, 0.36, 0.6), org, R, seg=48, r2=0.08)
    for i, (z1, z2) in enumerate(((0.3, 0.42), (0.98, 1.08))):
        a, b = rr(z1) + 0.004, rr(z2) + 0.004
        prim("cone", f"{ch}_Stripe{i}", (0, 0, (z1 + z2) / 2), (a, a, (z2 - z1) / 2), white, R, seg=48, r2=b / a)
    S = surf([body])
    eyes(R, ch, S, 0.76, 0.085, 0.085, look_l=(-0.6, 0), look_r=(0.6, 0), brow=1)
    mouth(R, ch, S, 0.58, "open", w=0.09, h=0.055, teeth=True, tongue=False)
    arms(R, ch, (rr(0.62) - 0.02, 0, 0.62), 0.38, 0.022, BLACK, angle=(-45, 50), hand_r=0.06)
    legs(R, ch, 0.15, 0.0, 0.0, None, mat("Sneaker_Black", "#2B2D42", 0.45), shoe=(0.08, 0.13, 0.055), y=-0.36)

def boxley(R, ch):
    card = mat("Cardboard", "#C8A26B", 0.85)
    metal = mat("DryerHose", "#B8C0C8", 0.35, metal=0.8)
    body = prim("cube", f"{ch}_Body", (0, 0, 0.46), (0.3, 0.24, 0.25), card, R, bevel=0.012)
    head = prim("cube", f"{ch}_Head", (0, 0, 0.98), (0.3, 0.27, 0.24), card, R, bevel=0.012)
    prim("cyl", f"{ch}_Neck", (0, 0, 0.725), (0.08, 0.08, 0.03), metal, R)
    for side, sx in (("L", 1), ("R", -1)):
        d = Vector((sx * sin(radians(35)), 0, cos(radians(35))))
        c = Vector((sx * 0.3, 0, 1.22)) + d * 0.11
        prim("cube", f"{ch}_Flap_{side}", tuple(c), (0.005, 0.26, 0.11), card, R, rot=(0, sx * 35, 0))
    S = surf([head])
    for side, sx, s in (("L", 1, 1.0), ("R", -1, 1.3)):
        prim("sphere", f"{ch}_Eye_{side}", (sx * 0.1, -0.272, 1.0), (0.045 * s, 0.008, 0.065 * s), MARKER, R, seg=20)
        prim("sphere", f"{ch}_Glint_{side}", (sx * 0.1 + 0.015, -0.281, 1.025 * 1.0), (0.012, 0.004, 0.012), WHITE_EYE, R, seg=10)
    pts = [(-0.12 + 0.06 * i, 0.86 + (0.015 if i % 2 else -0.015)) for i in range(5)]
    segs = []
    for i in range(4):
        (x1, z1), (x2, z2) = pts[i], pts[i + 1]
        ln = math.hypot(x2 - x1, z2 - z1)
        segs.append(prim("cube", f"{ch}_MouthSeg{i}", ((x1 + x2) / 2, -0.272, (z1 + z2) / 2), (ln / 2 + 0.006, 0.006, 0.008),
                         MARKER, R, rot=(0, -degrees(atan2(z2 - z1, x2 - x1)), 0)))
    join(segs, f"{ch}_Mouth")
    bpy.ops.object.text_add(location=(0, -0.247, 0.42), rotation=(radians(90), radians(4), 0))
    t = bpy.context.active_object
    t.data.body = "ROBOT"; t.data.align_x = "CENTER"; t.data.align_y = "CENTER"; t.data.size = 0.13; t.data.extrude = 0.002
    t.data.materials.append(MARKER)
    bpy.ops.object.convert(target="MESH")
    t.name = f"{ch}_Label"; t.parent = R
    prim("cyl", f"{ch}_Antenna", (0, 0.04, 1.36), (0.01, 0.01, 0.14), metal, R, seg=12)
    prim("sphere", f"{ch}_AntennaBall", (0, 0.04, 1.52), (0.04,) * 3, mat("Antenna_Red", "#FF3B30", 0.2, coat=1), R, seg=20)
    for side, sx in (("L", 1), ("R", -1)):
        d = Vector((sx, 0, 0))
        sh = Vector((sx * 0.31, 0, 0.62))
        for k in range(5):
            prim("torus", f"{ch}_Rib_{side}{k}", tuple(sh + d * (0.04 + k * 0.07)), (1, 1, 1), metal, R,
                 rot=(0, degrees(atan2(d.x, d.z)), 0), R=0.05, r=0.014, maj=24, mn=8)
    arms(R, ch, (0.31, 0, 0.62), 0.36, 0.045, metal, angle=(75, 75), hand_m=mat("Mitt_Grey", "#6C757D", 0.6), hand_r=0.07)
    META["head_z"] = 0.73
    legs(R, ch, 0.13, 0.24, 0.05, metal, mat("Sneaker_Blue", "#3A86FF", 0.45), shoe=(0.085, 0.13, 0.06))

def gumbo(R, ch):
    red = mat("Gum_Red", "#E63946", 0.12, coat=1.0)
    body = prim("sphere", f"{ch}_Body", (0, 0, 0.52), (0.43,) * 3, red, R, seg=48)
    S = surf([body])
    purple = mat("Wrapper_Purple", "#9D4EDD", 0.25, coat=0.8)
    hat = empty(f"{ch}_Hat", (0, 0, 0.97), rot=(0, 0, 0), parent=R)
    for sx in (1, -1):
        prim("cone", f"{ch}_Bow_{sx}", (sx * 0.1, 0, 0), (0.12, 0.12, 0.09), purple, hat, rot=(0, -sx * 90, 0), r2=0.15, seg=16)
    prim("sphere", f"{ch}_Knot", (0, 0, 0), (0.045,) * 3, purple, hat, seg=16)
    eyes(R, ch, S, 0.64, 0.15, 0.14, look_l=(0.3, -0.6), look_r=(0.3, -0.6), pupil=0.55)
    mouth(R, ch, S, 0.4, "open", w=0.11, h=0.07, teeth=True)
    arms(R, ch, (0.4, 0, 0.5), 0.2, 0.03, BLACK, angle=(30, 30), hand_r=0.065)
    legs(R, ch, 0.15, 0.2, 0.035, BLACK, mat("Sneaker_Yellow", "#FFD60A", 0.45), shoe=(0.11, 0.17, 0.07))

def shroomie(R, ch):
    stem = mat("Shroom_Stem", "#F2E8CF", 0.7)
    body = prim("sphere", f"{ch}_Body", (0, 0, 0.4), (0.26, 0.24, 0.4), stem, R, seg=40, mesh_fn=taper(0.0, 0.18))
    cap = empty(f"{ch}_Hat", (0, 0, 0.68), rot=(0, -10, 0), parent=R)
    a, c = 0.56, 0.42
    prim("sphere", f"{ch}_Cap", (0, 0, 0), (a, a, c), mat("Shroom_Red", "#E63946", 0.4, coat=0.3), cap, seg=48, cut=("z", True))
    prim("cyl", f"{ch}_Gills", (0, 0, 0), (a - 0.02, a - 0.02, 0.02), mat("Shroom_Gills", "#E8C9A0", 0.8), cap, seg=48)
    spots = []
    spot_m = mat("Shroom_Spot", "#FFF8EC", 0.6)
    for th, ph, s in ((0, 0, 1.1), (30, 45, 1), (110, 42, 0.9), (190, 48, 1.1), (270, 40, 0.8), (65, 72, 0.8),
                      (150, 75, 1), (230, 72, 0.9), (310, 70, 1.05), (350, 78, 0.7)):
        t, p = radians(th), radians(ph)
        pt = Vector((a * sin(p) * cos(t), a * sin(p) * sin(t), c * cos(p)))
        n = Vector((pt.x / a ** 2, pt.y / a ** 2, pt.z / c ** 2)).normalized()
        spots.append(prim("sphere", f"{ch}_Spot", tuple(pt - n * 0.006), (0.075 * s, 0.075 * s, 0.02), spot_m, cap,
                          rot=point_along(n), seg=20))
    join(spots, f"{ch}_Spots")
    S = surf([body])
    eyes(R, ch, S, 0.45, 0.09, 0.075, look_l=(0, -0.3), look_r=(0, -0.3), lid=0.55, lid_m=stem)
    mouth(R, ch, S, 0.3, "smile", w=0.055, h=0.035)
    blush(R, ch, S, 0.36, 0.17, 0.04)
    arms(R, ch, (0.22, 0, 0.4), 0.1, 0.035, stem, angle=(45, 45), hand_m=stem, hand_r=0.05)
    legs(R, ch, 0.12, 0.0, 0.0, None, stem, shoe=(0.08, 0.11, 0.05))

def binny(R, ch):
    metal = mat("Can_Metal", "#8D9B8C", 0.35, metal=0.7)
    body = prim("cyl", f"{ch}_Body", (0, 0, 0.57), (0.33, 0.33, 0.45), metal, R, seg=48)
    for i, z in enumerate((0.35, 0.79)):
        prim("torus", f"{ch}_Ridge{i}", (0, 0, z), (1, 1, 1), metal, R, R=0.333, r=0.014, maj=48, mn=8)
    lid = empty(f"{ch}_Hat", (0.04, 0, 1.06), rot=(0, 14, 0), parent=R)
    prim("cyl", f"{ch}_Lid", (0, 0, 0), (0.37, 0.37, 0.03), metal, lid, seg=48)
    prim("torus", f"{ch}_LidRim", (0, 0, 0), (1, 1, 1), metal, lid, R=0.37, r=0.02, maj=48, mn=8)
    prim("torus", f"{ch}_Handle", (0, 0, 0.03), (1, 1, 1), metal, lid, rot=(90, 0, 0), R=0.08, r=0.018, cut=("y", True))
    peel = mat("Banana", "#FFE135", 0.5)
    base = Vector((-0.17, 0.06, 0.04))
    prim("sphere", f"{ch}_BananaTop", tuple(base + Vector((0, 0, 0.07))), (0.035, 0.035, 0.08), peel, lid, seg=16)
    prim("cyl", f"{ch}_BananaStem", tuple(base + Vector((0, 0, 0.16))), (0.012, 0.012, 0.02), mat("Banana_Stem", "#5C4033", 0.7), lid, seg=10)
    for i, th in enumerate((20, 140, 260)):
        d = Vector((cos(radians(th)), sin(radians(th)), -0.25)).normalized()
        prim("sphere", f"{ch}_Peel{i}", tuple(base + d * 0.1 + Vector((0, 0, 0.03))), (0.045, 0.025, 0.12), peel, lid,
             rot=point_along(d), seg=16)
    S = surf([body])
    eyes(R, ch, S, 0.79, 0.11, 0.09, look_l=(0.6, 0), look_r=(0.6, 0), lid=0.4, lid_m=metal, brow=1)
    mouth(R, ch, S, 0.6, "flat", w=0.08, tilt=10)
    arms(R, ch, (0.31, 0, 0.6), 0.32, 0.025, BLACK, angle=(60, 60), hand_m=mat("DishGlove", "#FFD60A", 0.35, coat=0.6), hand_r=0.065)
    legs(R, ch, 0.13, 0.16, 0.03, BLACK, mat("Boot_Black", "#2B2D42", 0.4), shoe=(0.09, 0.14, 0.06))

def frank(R, ch):
    bun = mat("Bun", "#E9A857", 0.75)
    sausage = mat("Sausage", "#B23A2E", 0.3, coat=0.5)
    for sx in (1, -1):
        prim("sphere", f"{ch}_Bun_{'L' if sx > 0 else 'R'}", (sx * 0.165, 0.03, 0.62), (0.15, 0.19, 0.53), bun, R, seg=40)
    body = prim("sphere", f"{ch}_Body", (0, -0.02, 0.68), (0.15, 0.15, 0.62), sausage, R, seg=40)
    S = surf([body])
    must = mat("Mustard", "#FFC300", 0.35, coat=0.5)
    blobs = []
    n = 46
    for i in range(n):
        z = 0.22 + 0.3 * i / (n - 1)
        x = 0.075 * sin((i / (n - 1)) * 3 * math.pi)
        blobs.append(prim("sphere", f"{ch}_Mustard", (x, S(x, z) + 0.008, z), (0.022,) * 3, must, R, seg=12))
    join(blobs, f"{ch}_Mustard")
    eyes(R, ch, S, 0.88, 0.075, 0.08, look_l=(-0.3, 0.4), look_r=(0.3, 0.4))
    mouth(R, ch, S, 0.68, "open", w=0.07, h=0.06)
    arms(R, ch, (0.3, 0.03, 0.64), 0.3, 0.025, BLACK, angle=(40, -35), hand_r=0.06)
    legs(R, ch, 0.14, 0.14, 0.025, BLACK, mat("Sneaker_Teal", "#2A9D8F", 0.45), shoe=(0.08, 0.13, 0.06))

def boort(R, ch):
    sheet = mat("Ghost_Sheet", "#F4F4FF", 0.65)
    head = prim("sphere", f"{ch}_Body", (0, 0, 0.88), (0.38,) * 3, sheet, R, seg=48)
    prim("cone", f"{ch}_Skirt", (0, 0, 0.55), (0.47, 0.47, 0.33), sheet, R, seg=48, r2=0.8)
    for i in range(9):
        t = radians(i * 40 + 20)
        prim("sphere", f"{ch}_Hem{i}", (0.44 * cos(t), 0.44 * sin(t), 0.22), (0.09, 0.09, 0.06), sheet, R, seg=16)
    S = surf([head])
    for side, sx in (("L", 1), ("R", -1)):
        e = prim("sphere", f"{ch}_Eye_{side}", (sx * 0.12, S(sx * 0.12, 0.93) + 0.01, 0.93), (0.06, 0.03, 0.095), BLACK, R, seg=20)
        conform(e, S)
    mouth(R, ch, S, 0.76, "o", w=0.05, h=0.07, m=BLACK)
    arms(R, ch, (0.33, 0, 0.72), 0.2, 0.07, sheet, angle=(-25, -25), hand_m=sheet, hand_r=0.08)
    legs(R, ch, 0.13, 0.26, 0.028, BLACK, mat("Sneaker_Hotpink", "#FF006E", 0.45), shoe=(0.085, 0.13, 0.055))

def croakley(R, ch):
    green = mat("Frog_Green", "#5DBB63", 0.4, coat=0.3)
    body = prim("sphere", f"{ch}_Body", (0, 0, 0.34), (0.5, 0.42, 0.31), green, R, seg=48)
    prim("sphere", f"{ch}_Belly", (0, -0.1, 0.27), (0.36, 0.33, 0.22), mat("Frog_Belly", "#C8E6A0", 0.6), R, seg=40)
    bulbs = [prim("sphere", f"{ch}_EyeBulb_{s}", (sx * 0.2, -0.06, 0.6), (0.14,) * 3, green, R, seg=32)
             for s, sx in (("L", 1), ("R", -1))]
    S_body = surf([body])
    S = surf([body] + bulbs)
    eyes(R, ch, S, 0.63, 0.2, 0.11, look_l=(-0.4, -0.2), look_r=(0.4, -0.2), lid=0.25, lid_m=green)
    mouth(R, ch, S_body, 0.5, "smile", w=0.3, h=0.09)
    blush(R, ch, S_body, 0.42, 0.33, 0.05)
    crown = empty(f"{ch}_Hat", (0, 0.06, 0.66), rot=(0, 10, 0), parent=R)
    prim("cyl", f"{ch}_Crown", (0, 0, 0), (0.13, 0.13, 0.05), GOLD, crown)
    for i in range(5):
        t = radians(i * 72 + 90)
        prim("cone", f"{ch}_CrownPt{i}", (0.12 * cos(t), 0.12 * sin(t), 0.085), (0.035, 0.035, 0.04), GOLD, crown, seg=12)
    prim("sphere", f"{ch}_Gem", (0, -0.13, 0.0), (0.03, 0.015, 0.03), mat("Gem_Red", "#D00000", 0.05, coat=1), crown, seg=16)
    for s, sx in (("L", 1), ("R", -1)):
        prim("sphere", f"{ch}_Thigh_{s}", (sx * 0.4, 0.08, 0.13), (0.17, 0.24, 0.12), green, R, seg=32)
        prim("sphere", f"{ch}_Foot_{s}", (sx * 0.44, -0.08, 0.025), (0.1, 0.14, 0.025), green, R, seg=24)
    arms(R, ch, (0.3, -0.22, 0.28), 0.18, 0.04, green, angle=(80, 80), hand_m=green, hand_r=0.065)
    META["legs"] = dict(x=0.4, top=0.2, shoe=(0.1, 0.14, 0.025), y=-0.08)

def spud(R, ch):
    brown = mat("Potato", "#B5835A", 0.85)
    def lumpy(v):
        n = v.co.normalized()
        d = noise.noise(v.co * 1.6 + Vector((3.1, 7.7, 1.3))) * 0.09 + noise.noise(v.co * 4.2) * 0.03
        v.co += n * d
    body = prim("sphere", f"{ch}_Body", (0, 0, 0.5), (0.36, 0.32, 0.45), brown, R, seg=48, mesh_fn=lumpy)
    S = surf([body])
    dot = mat("Potato_Eye", "#6B4A2E", 0.9)
    for i, (x, z) in enumerate(((0.25, 0.75), (-0.27, 0.35), (0.2, 0.22), (-0.05, 0.15), (0.29, 0.5))):
        d = prim("sphere", f"{ch}_Speck{i}", (x, S(x, z) + 0.004, z), (0.018, 0.008, 0.014), dot, R, seg=10)
        conform(d, S)
    eyes(R, ch, S, 0.62, 0.1, 0.075, look_l=(0.2, 0.2), look_r=(0.2, 0.2), brow=-0.5, flat=0.55)
    stache = mat("Mustache", "#3B2416", 0.8)
    for side, sx in (("L", 1), ("R", -1)):
        m = prim("sphere", f"{ch}_Mustache_{side}", (sx * 0.085, S(sx * 0.085, 0.47) + 0.012, 0.47), (0.1, 0.035, 0.04),
                 stache, R, rot=(0, -sx * 15, 0), seg=20)
        conform(m, S)
        prim("sphere", f"{ch}_Curl_{side}", (sx * 0.185, S(sx * 0.185, 0.5) + 0.01, 0.5), (0.03,) * 3, stache, R, seg=12)
    ey = S(-0.1, 0.62)
    prim("torus", f"{ch}_Monocle", (-0.1, ey - 0.04, 0.62), (1, 1, 1), GOLD, R, rot=(90, 0, 0), R=0.095, r=0.011, maj=32, mn=8)
    hat = empty(f"{ch}_Hat", (0.02, 0, 0.9), rot=(0, -12, 0), parent=R)
    silk = mat("TopHat", "#1B1B1E", 0.3, coat=0.5)
    prim("cyl", f"{ch}_Brim", (0, 0, 0.02), (0.24, 0.24, 0.012), silk, hat)
    prim("cyl", f"{ch}_HatCrown", (0, 0, 0.17), (0.15, 0.15, 0.15), silk, hat)
    prim("cyl", f"{ch}_HatBand", (0, 0, 0.06), (0.153, 0.153, 0.03), mat("HatBand", "#C1121F", 0.5), hat)
    wood = mat("Toothpick", "#E3C08D", 0.7)
    arms(R, ch, (0.32, 0, 0.48), 0.32, 0.014, wood, angle=(55, 40), hand_r=0.05)
    legs(R, ch, 0.12, 0.14, 0.015, wood, mat("DressShoe", "#111111", 0.15, coat=1), shoe=(0.075, 0.14, 0.05))

def wobbles(R, ch):
    jelly = mat("Jelly", "#3DDC84", 0.05, trans=0.85, ior=1.35)
    body = prim("cube", f"{ch}_Body", (0, 0, 0.4), (0.36, 0.36, 0.36), jelly, R, bevel=0.12, bseg=5)
    prim("sphere", f"{ch}_Fruit_Orange", (0.1, 0.06, 0.24), (0.1,) * 3, mat("Fruit_Orange", "#FF9F1C", 0.4), R, seg=24)
    prim("sphere", f"{ch}_Fruit_Cherry", (-0.14, 0.08, 0.55), (0.07,) * 3, mat("Fruit_Cherry", "#D00000", 0.15, coat=1), R, seg=24)
    prim("sphere", f"{ch}_Fruit_Berry", (0.17, 0.12, 0.57), (0.05,) * 3, mat("Fruit_Berry", "#3A0CA3", 0.4), R, seg=20)
    S = surf([body])
    eyes(R, ch, S, 0.52, 0.13, 0.1, look_l=(0, 0.5), look_r=(0, 0.5), pupil=0.6)
    mouth(R, ch, S, 0.28, "open", w=0.12, h=0.085)
    arms(R, ch, (0.33, 0, 0.38), 0.12, 0.045, jelly, angle=(30, 30), hand_m=jelly, hand_r=0.06)
    legs(R, ch, 0.14, 0.0, 0.0, None, mat("Sneaker_Lime", "#B5E61D", 0.45), shoe=(0.08, 0.12, 0.05))

def moolissa(R, ch):
    white = mat("Carton_White", "#FBFBF8", 0.5)
    blue = mat("Carton_Blue", "#4D96FF", 0.45)
    body = prim("cube", f"{ch}_Body", (0, 0, 0.55), (0.27, 0.27, 0.4), white, R, bevel=0.015)
    prim("cube", f"{ch}_Band", (0, 0, 0.22), (0.275, 0.275, 0.07), blue, R, bevel=0.01)
    r = 0.3175
    prim("cyl", f"{ch}_Roof", (0, 0, 1.045), (0.6 * r, r, 0.275), blue, R, rot=(0, -90, 0), verts=3)
    prim("cube", f"{ch}_Fin", (0, 0, 1.25), (0.275, 0.012, 0.03), white, R, bevel=0.005)
    spot = mat("CowSpot", "#222222", 0.6)
    prim("sphere", f"{ch}_SpotA", (0.27, 0.05, 0.72), (0.012, 0.09, 0.07), spot, R, seg=20)
    prim("sphere", f"{ch}_SpotB", (-0.27, -0.08, 0.45), (0.012, 0.07, 0.09), spot, R, seg=20)
    prim("sphere", f"{ch}_SpotC", (-0.18, -0.27, 0.86), (0.065, 0.012, 0.045), spot, R, seg=20)
    S = surf([body])
    eyes(R, ch, S, 0.66, 0.1, 0.09, look_l=(0.3, 0.1), look_r=(0.3, 0.1), lashes=True, flat=0.55)
    mouth(R, ch, S, 0.47, "smile", w=0.07, h=0.045)
    blush(R, ch, S, 0.53, 0.19, 0.045)
    prim("cyl", f"{ch}_Straw", (0.12, 0.08, 1.25), (0.018, 0.018, 0.2), mat("Straw", "#FF4D6D", 0.3), R, rot=(0, 12, 0), seg=12)
    arms(R, ch, (0.27, 0, 0.6), 0.28, 0.022, BLACK, angle=(50, -40), hand_r=0.06)
    legs(R, ch, 0.12, 0.17, 0.03, BLACK, mat("Shoe_Pink", "#FF8FAB", 0.45), shoe=(0.08, 0.13, 0.055))

def spike(R, ch):
    terracotta = mat("Terracotta", "#D9733B", 0.8)
    green = mat("Cactus", "#2E9E5B", 0.55)
    prim("cone", f"{ch}_Pot", (0, 0, 0.17), (0.25, 0.25, 0.17), terracotta, R, seg=40, r2=1.2)
    prim("cyl", f"{ch}_PotRim", (0, 0, 0.36), (0.32, 0.32, 0.045), terracotta, R, seg=40, bevel=0.01)
    prim("cyl", f"{ch}_Soil", (0, 0, 0.405), (0.29, 0.29, 0.01), mat("Soil", "#4A3022", 0.95), R, seg=40)
    def ribs(v):
        a = atan2(v.co.y, v.co.x)
        k = 1 - 0.07 * (0.5 + 0.5 * cos(10 * a))
        v.co.x *= k; v.co.y *= k
    body = prim("cyl", f"{ch}_Body", (0, 0, 0.72), (0.19, 0.19, 0.36), green, R, seg=60, mesh_fn=ribs)
    prim("sphere", f"{ch}_Top", (0, 0, 1.08), (0.19,) * 3, green, R, seg=60, mesh_fn=ribs)
    pale = mat("Spines", "#FFF3B0", 0.5)
    for side, sx in (("L", 1), ("R", -1)):
        sh, ln = 0.15, 0.33
        prim("cyl", f"{ch}_Arm_{side}", (sx * (sh + ln / 2), 0, 0.72), (0.08, 0.08, ln / 2), green, R, rot=(0, 90, 0),
             seg=40, mesh_fn=ribs, loops=10)
        prim("sphere", f"{ch}_Hand_{side}", (sx * (sh + ln), 0, 0.72), (0.08,) * 3, green, R, seg=40, mesh_fn=ribs)
        for i, (dx, up) in enumerate(((0.08, 1), (0.22, -1), (0.3, 1))):
            prim("cone", f"{ch}_ArmSpine_{side}{i}", (sx * (sh + dx), 0, 0.72 + up * 0.078), (0.012, 0.012, 0.035), pale, R,
                 rot=(0 if up > 0 else 180, 0, 0), seg=8)
    META.update(shoulder=(0.15, 0, 0.72), arm_len=0.33, hand_r=0.08, pose_arm=(0, 0), pose_fore=(-90, -90))
    spikes = []
    for i, (ang, z) in enumerate(((20, 0.55), (60, 0.9), (110, 0.5), (150, 0.6), (200, 0.6), (240, 1.0),
                                  (320, 0.52), (340, 0.95), (200, 0.95), (20, 1.0), (130, 1.05))):
        t = radians(ang)
        n = Vector((cos(t), sin(t), 0))
        spikes.append(prim("cone", f"{ch}_Spine", tuple(Vector((0, 0, z)) + n * 0.19), (0.012, 0.012, 0.035), pale, R,
                           rot=point_along(n), seg=8))
    join(spikes, f"{ch}_Spines")
    flower = empty(f"{ch}_Hat", (0, 0, 1.27), parent=R)
    prim("sphere", f"{ch}_FlowerCenter", (0, 0, 0.01), (0.04,) * 3, mat("Flower_Yellow", "#FFD60A", 0.5), flower, seg=16)
    for i in range(5):
        t = radians(i * 72)
        prim("sphere", f"{ch}_Petal{i}", (0.06 * cos(t), 0.06 * sin(t), 0), (0.06, 0.035, 0.02),
             mat("Flower_Pink", "#FF5D8F", 0.5), flower, rot=(0, 0, degrees(t)), seg=16)
    S = surf([body])
    eyes(R, ch, S, 0.84, 0.075, 0.07, brow=1, look_l=(-0.3, 0), look_r=(-0.3, 0))
    mouth(R, ch, S, 0.66, "frown", w=0.06, h=0.03)
    legs(R, ch, 0.13, 0.0, 0.0, None, mat("Boot_Brown", "#7F4F24", 0.6), shoe=(0.09, 0.13, 0.05), y=-0.2)

CHARACTERS = [  # (display name, builder)
    ("Beanbo", beanbo), ("Toastin", toastin), ("Eggward", eggward), ("Conehead Carl", conehead),
    ("Boxley", boxley), ("Gumbo", gumbo), ("Shroomie", shroomie), ("Binny", binny),
    ("Frank", frank), ("Boo-rt", boort), ("Croakley", croakley), ("Spud", spud),
    ("Wobbles", wobbles), ("Moo-lissa", moolissa), ("Spike", spike),
]
slug = lambda n: n.lower().replace(" ", "_").replace("-", "")

# ================================================================= RIGGING
from mathutils import Quaternion
FBX_DIR = os.path.join(HERE, "fbx")
os.makedirs(FBX_DIR, exist_ok=True)
MX = "mixamorig:"
HEAD_PARTS = {"EyeBulb", "Head", "Flap", "Antenna", "AntennaBall"}  # rigid with the head bone
# face decals ride on the body surface: each takes the body's skin weight at its own centre
DECALS = {"Eye", "Lid", "Brow", "Lash", "Blush", "Mustache", "Curl", "Monocle", "Bandaid", "Sweat",
          "Mouth", "Tongue", "Tooth"}
EXTRA_BONES = ("Pupil_L", "Pupil_R")

def skeleton(meta, top, extras):
    """Mixamo-named humanoid skeleton from the landmarks recorded during the build."""
    sx_, sy_, sz_ = meta["shoulder"]
    lg = meta["legs"]
    foot_z, shoe = lg["shoe"][2], lg["shoe"]
    hip = max(lg["top"], foot_z + 0.08)
    neck = sz_ + 0.02
    head = meta.get("head_z", neck + 0.04)
    sp = [hip + (neck - hip) * f for f in (0.25, 0.5, 0.75)]
    V = lambda x, y, z: Vector((x, y, z))
    b = {}
    b["Hips"] = (V(0, 0, hip), V(0, 0, sp[0]), None)
    b["Spine"] = (V(0, 0, sp[0]), V(0, 0, sp[1]), "Hips")
    b["Spine1"] = (V(0, 0, sp[1]), V(0, 0, sp[2]), "Spine")
    b["Spine2"] = (V(0, 0, sp[2]), V(0, 0, neck), "Spine1")
    b["Neck"] = (V(0, 0, neck), V(0, 0, head), "Spine2")
    b["Head"] = (V(0, 0, head), V(0, 0, top), "Neck")
    b["HeadTop_End"] = (V(0, 0, top), V(0, 0, top + 0.06), "Head")
    L, hr = meta["arm_len"], meta["hand_r"]
    knee = (hip + foot_z) / 2
    for side, s in (("Left", 1), ("Right", -1)):
        sh = V(s * sx_, sy_, sz_)
        b[f"{side}Shoulder"] = (V(s * min(0.06, sx_ * 0.4), sy_, sz_), sh, "Spine2")
        b[f"{side}Arm"] = (sh, sh + V(s * L / 2, 0, 0), f"{side}Shoulder")
        b[f"{side}ForeArm"] = (sh + V(s * L / 2, 0, 0), sh + V(s * L, 0, 0), f"{side}Arm")
        b[f"{side}Hand"] = (sh + V(s * L, 0, 0), sh + V(s * (L + hr * 1.6), 0, 0), f"{side}ForeArm")
        x, y = s * lg["x"], lg["y"]
        b[f"{side}UpLeg"] = (V(x, 0, hip), V(x, 0, knee), "Hips")
        b[f"{side}Leg"] = (V(x, 0, knee), V(x, 0, foot_z), f"{side}UpLeg")
        b[f"{side}Foot"] = (V(x, 0, foot_z), V(x, y - shoe[1] * 0.4, foot_z * 0.5), f"{side}Leg")
        b[f"{side}ToeBase"] = (V(x, y - shoe[1] * 0.4, foot_z * 0.5), V(x, y - shoe[1] * 0.9, foot_z * 0.5), f"{side}Foot")
        b[f"{side}Toe_End"] = (V(x, y - shoe[1] * 0.9, foot_z * 0.5), V(x, y - shoe[1] * 1.2, foot_z * 0.5), f"{side}ToeBase")
    bones = {MX + k: (h, t, MX + p if p else None) for k, (h, t, p) in b.items()}
    for k, (pos, size) in extras.items():  # face bones, not part of the Mixamo skeleton
        bones[k] = (pos, pos + Vector((0, -max(size, 0.03), 0)), MX + "Head")
    return bones, dict(hip=hip, neck=neck, head=head, sp=sp, knee=knee, foot=foot_z)

def part_weights(o, ch, meta, lm, has_pupils):
    """Per-vertex {bone: weight} for one part, decided by the part's name."""
    n = o.name[len(ch) + 1:].split(".")[0]
    tok = n.split("_")
    kind = tok[0]
    side = tok[1][0] if len(tok) > 1 and tok[1][:1] in ("L", "R") else None
    S = "Left" if side == "L" else "Right"
    in_hat = any(p.name.endswith("_Hat") for p in iter_parents(o))
    mw = o.matrix_world
    sx_, _, _ = meta["shoulder"]
    L = meta["arm_len"]
    chain = [(lm["hip"], "Hips"), (lm["sp"][0], "Spine"), (lm["sp"][1], "Spine1"), (lm["sp"][2], "Spine2"),
             (lm["neck"], "Neck"), (lm["anchor"], "Head")]
    clamp = lambda v: max(0.0, min(1.0, v))
    decal = kind in DECALS or (kind in ("Pupil", "Glint") and not has_pupils)
    if decal:
        center = sum((mw @ v.co for v in o.data.vertices), Vector()) / len(o.data.vertices)
    out = []
    for v in o.data.vertices:
        w = mw @ v.co
        if decal:
            w = center
        if in_hat or kind in HEAD_PARTS:
            g = {MX + "Head": 1.0}
        elif kind in ("Pupil", "Glint"):
            g = {f"Pupil_{side}": 1.0}
        elif kind in ("Arm", "Rib", "ArmSpine") and side:
            t = (abs(w.x) - sx_) / L
            u = clamp((0.6 - t) / 0.2)
            g = {MX + f"{S}Arm": u, MX + f"{S}ForeArm": 1 - u}
        elif kind == "Hand" and side:
            g = {MX + f"{S}Hand": 1.0}
        elif kind == "Leg" and side:
            t = (lm["hip"] - w.z) / max(0.01, lm["hip"] - lm["foot"])
            u = clamp((0.6 - t) / 0.2)
            g = {MX + f"{S}UpLeg": u, MX + f"{S}Leg": 1 - u}
        elif kind == "Thigh" and side:
            g = {MX + f"{S}UpLeg": 1.0}
        elif kind in ("Shoe", "Toe", "Foot") and side:
            g = {MX + f"{S}Foot": 1.0}
        else:  # torso: blend up the spine chain by height
            z = w.z
            if z <= chain[0][0]:
                g = {MX + "Hips": 1.0}
            elif z >= chain[-1][0]:
                g = {MX + "Head": 1.0}
            else:
                for (z0, b0), (z1, b1) in zip(chain, chain[1:]):
                    if z0 <= z < z1:
                        t = (z - z0) / max(1e-6, z1 - z0)
                        g = {MX + b0: 1 - t, MX + b1: t}
                        break
        out.append(g)
    return out

def iter_parents(o):
    p = o.parent
    while p:
        yield p
        p = p.parent

def build_armature(name, bones):
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(arm)
    select_only(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for bn, (h, t, p) in bones.items():
        e = data.edit_bones.new(bn)
        e.head, e.tail, e.roll = h, t, 0.0
        if p:
            e.parent = eb[p]
        eb[bn] = e
    bpy.ops.object.mode_set(mode="OBJECT")
    data.display_type = "STICK"
    arm.show_in_front = True
    return arm

def to_srgb(c):
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055

def palette_copy(mesh, arm, slug_):
    """Duplicate for Mixamo: one palette-textured material, face bones folded into Head."""
    m2 = mesh.copy(); m2.data = mesh.data.copy(); m2.name = mesh.name + "_Mixamo"
    bpy.context.collection.objects.link(m2)
    mats = list(m2.data.materials)
    n, B = len(mats), 8
    img = bpy.data.images.new(f"{slug_}_palette", B * n, B, alpha=False)
    px = [0.0] * (B * n * B * 4)
    for i, m in enumerate(mats):
        c = m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value
        rgb = [to_srgb(c[k]) for k in range(3)]
        for yy in range(B):
            for xx in range(B):
                j = ((yy * B * n) + i * B + xx) * 4
                px[j:j + 4] = rgb + [1.0]
    img.pixels = px
    img.filepath_raw = os.path.join(FBX_DIR, f"{slug_}_palette.png")
    img.file_format = "PNG"
    img.save()
    while m2.data.uv_layers:
        m2.data.uv_layers.remove(m2.data.uv_layers[0])
    uv = m2.data.uv_layers.new(name="UVMap")
    for poly in m2.data.polygons:
        u = (poly.material_index * B + B / 2) / (B * n)
        for li in poly.loop_indices:
            uv.data[li].uv = (u, 0.5)
    pm = bpy.data.materials.new(f"{slug_}_Palette")
    try:
        pm.use_nodes = True
    except Exception:
        pass
    nt = pm.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.interpolation = "Closest"
    bsdf = nt.nodes["Principled BSDF"]; bsdf.inputs["Roughness"].default_value = 0.5
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    m2.data.materials.clear()
    m2.data.materials.append(pm)
    for poly in m2.data.polygons:
        poly.material_index = 0
    vg = m2.vertex_groups
    head = vg[MX + "Head"]
    for extra in EXTRA_BONES:
        if extra in vg:
            g = vg[extra]
            idx = [v.index for v in m2.data.vertices if any(e.group == g.index for e in v.groups)]
            if idx:
                head.add(idx, 1.0, "ADD")
            vg.remove(g)
    a2 = arm.copy(); a2.data = arm.data.copy(); a2.name = arm.name.replace("_Rig", "")
    bpy.context.collection.objects.link(a2)
    select_only(a2)
    bpy.ops.object.mode_set(mode="EDIT")
    for extra in EXTRA_BONES:
        if extra in a2.data.edit_bones:
            a2.data.edit_bones.remove(a2.data.edit_bones[extra])
    bpy.ops.object.mode_set(mode="OBJECT")
    m2.parent = a2
    m2.modifiers["Armature"].object = a2
    return m2, a2

def rig(R, ch, name):
    meta = dict(META)
    parts = [o for o in R.children_recursive if o.type == "MESH"]
    for o in parts:
        if o.modifiers:
            select_only(o)
            for mod in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.update()
    for o in parts:  # add edge loops along height so every part bends as smoothly as its neighbours
        mw = o.matrix_world
        bm = bmesh.new(); bm.from_mesh(o.data)
        by_cuts = {}
        for e in bm.edges:
            dz = abs((mw @ e.verts[0].co).z - (mw @ e.verts[1].co).z)
            n = int(dz / 0.04)
            if n >= 1:
                by_cuts.setdefault(n, []).append(e)
        for n, es in sorted(by_cuts.items()):
            es = [e for e in es if e.is_valid]
            if es:
                bmesh.ops.subdivide_edges(bm, edges=es, cuts=n, use_grid_fill=True)
        bm.to_mesh(o.data); bm.free()
    top = max((o.matrix_world @ v.co).z for o in parts for v in o.data.vertices)
    extras = {}
    pupils = {o.name[len(ch) + 1:].split(".")[0]: o for o in parts if o.name[len(ch) + 1:].startswith("Pupil_")}
    for k, o in pupils.items():
        extras[k] = (o.matrix_world.translation.copy(), o.dimensions.x)
    bones, lm = skeleton(meta, top, extras)
    eye_objs = [o for o in parts if o.name[len(ch) + 1:].startswith("Eye_")]
    eye_z = sum(o.matrix_world.translation.z for o in eye_objs) / len(eye_objs) if eye_objs else lm["head"]
    lm["anchor"] = max(lm["head"], eye_z)  # Neck->Head blend spans neck..eye level, so twists stay smooth
    for o in parts:
        ws = part_weights(o, ch, meta, lm, bool(pupils))
        groups = {}
        for vi, g in enumerate(ws):
            for bn, wt in g.items():
                if wt > 1e-4:
                    groups.setdefault(bn, []).append((vi, wt))
        for bn, lst in groups.items():
            vg = o.vertex_groups.new(name=bn)
            for vi, wt in lst:
                vg.add([vi], wt, "REPLACE")
    empties = [R] + [o for o in R.children_recursive if o.type == "EMPTY"]
    body = bpy.data.objects[f"{ch}_Body"]
    mesh = join([body] + [o for o in parts if o is not body], ch)
    mw = mesh.matrix_world.copy(); mesh.parent = None; mesh.matrix_world = mw
    select_only(mesh)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for e in empties:
        bpy.data.objects.remove(e)
    arm = build_armature(f"{ch}_Rig", bones)
    mesh.parent = arm
    mesh.modifiers.new("Armature", "ARMATURE").object = arm
    # ---- exports (rest pose)
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True); mesh.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(GLB_DIR, slug(name) + ".glb"), export_format="GLB",
                              use_selection=True, export_apply=False, export_skins=True)
    m2, a2 = palette_copy(mesh, arm, slug(name))
    bpy.ops.object.select_all(action="DESELECT")
    a2.select_set(True); m2.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(FBX_DIR, slug(name) + ".fbx"), use_selection=True,
                             object_types={"ARMATURE", "MESH"}, add_leaf_bones=False, bake_anim=False,
                             apply_scale_options="FBX_SCALE_ALL", path_mode="COPY", embed_textures=True,
                             mesh_smooth_type="FACE", armature_nodetype="NULL")
    for o in (m2, a2):
        bpy.data.objects.remove(o)
    print(f"rigged {name}: {len(mesh.data.vertices)} verts, {len(bones)} bones, extras={list(extras)}")
    return arm, meta

def rot_bone(arm, bn, axis, deg):
    if bn not in arm.pose.bones:
        return
    M = arm.data.bones[bn].matrix_local.to_3x3()
    q = Quaternion(axis, radians(deg)).to_matrix()
    pb = arm.pose.bones[bn]
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (M.inverted() @ q @ M).to_quaternion()

def pose(arm, meta, tilt):
    for (side, s), a, f in zip((("Left", 1), ("Right", -1)), meta["pose_arm"], meta.get("pose_fore", (0, 0))):
        rot_bone(arm, MX + f"{side}Arm", (0, 1, 0), s * a)
        rot_bone(arm, MX + f"{side}ForeArm", (0, 1, 0), s * f)
    rot_bone(arm, MX + "Head", (0, 1, 0), tilt)

# ================================================================= BUILD + EXPORT
roots = {}
for i, (name, fn) in enumerate(CHARACTERS):
    ch = name.replace(" ", "").replace("-", "")
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[col.name]
    META.clear()
    R = empty(f"{ch}_Root")
    fn(R, ch)
    arm, meta = rig(R, ch, name)
    pose(arm, meta, tilt=(-7, 6, -5, 8, -6, 7)[i % 6])
    roots[name] = (arm, col)

# ================================================================= STAGE
set_col = bpy.data.collections.new("Stage")
scene.collection.children.link(set_col)
bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Stage"]

ROWS = [
    ["Eggward", "Wobbles", "Croakley", "Gumbo", "Shroomie"],
    ["Toastin", "Boo-rt", "Spud", "Binny", "Frank"],
    ["Beanbo", "Conehead Carl", "Boxley", "Moo-lissa", "Spike"],
]
TOPS, ROW_Y, XS = [0.12, 1.15, 2.2], [0.0, 1.5, 3.0], [-3.4, -1.7, 0.0, 1.7, 3.4]
step_cols = ["#2EC4B6", "#9B5DE5", "#F15BB5"]
stage_objs = []
for i, row in enumerate(ROWS):
    stage_objs.append(prim("cube", f"Step{i}", (0, (ROW_Y[i] - 0.75 + 4.5) / 2, TOPS[i] / 2),
                           (4.6, (4.5 - (ROW_Y[i] - 0.75)) / 2, TOPS[i] / 2), mat(f"Step{i}", step_cols[i], 0.5), bevel=0.03))
    for x, name in zip(XS, row):
        roots[name][0].location = (x, ROW_Y[i], TOPS[i])
stage_objs.append(prim("cube", "Floor", (0, 0, -0.01), (30, 30, 0.01), mat("Floor", "#FFE8D6", 0.8)))

world = bpy.data.worlds.new("World"); scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = lin("#CDE7FF"); bg.inputs["Strength"].default_value = 1.1

bpy.ops.object.light_add(type="SUN", rotation=(radians(52), 0, radians(-32)))
sun = bpy.context.active_object; sun.data.energy = 4.0; sun.data.angle = radians(12)

cam_target = empty("CamTarget", (0, 1.5, 1.55))
bpy.ops.object.camera_add(location=(0, -20, 8.6))
cam = bpy.context.active_object; cam.data.lens = 72
tc = cam.constraints.new("TRACK_TO"); tc.target = cam_target
scene.camera = cam

# portrait studio far away
studio_x = 100.0
studio_floor = prim("cyl", "StudioFloor", (studio_x, 0, -0.005), (3, 3, 0.005), mat("StudioFloor", "#F8F9FA", 0.8), seg=64)
studio_target = empty("StudioTarget", (studio_x, 0, 0.62))
bpy.ops.object.camera_add(location=(studio_x + 1.5, -3.3, 1.5))
pcam = bpy.context.active_object; pcam.data.lens = 60
tc = pcam.constraints.new("TRACK_TO"); tc.target = studio_target

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "characters.blend"))

# ================================================================= RENDER
if RENDER:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Punchy"
        scene.view_settings.exposure = 0.25
    except Exception:
        pass
    scene.render.image_settings.file_format = "PNG"

    scene.cycles.samples = 24 if QUICK else 96
    scene.render.resolution_x, scene.render.resolution_y = (960, 600) if QUICK else (2400, 1500)
    scene.camera = cam
    scene.render.filepath = os.path.join(REN_DIR, "lineup.png")
    bpy.ops.render.render(write_still=True)

    scene.camera = pcam
    scene.cycles.samples = 16 if QUICK else 64
    scene.render.resolution_x = scene.render.resolution_y = 400 if QUICK else 800
    for o in stage_objs:
        o.hide_render = True
    for name, (R, col) in roots.items():
        col.hide_render = True
    for name, (R, col) in roots.items():
        old = R.location.copy()
        R.location = (studio_x, 0, 0)
        col.hide_render = False
        scene.render.filepath = os.path.join(REN_DIR, slug(name) + ".png")
        bpy.ops.render.render(write_still=True)
        col.hide_render = True
        R.location = old
    for name, (R, col) in roots.items():
        col.hide_render = False
    for o in stage_objs:
        o.hide_render = False

    try:
        from PIL import Image, ImageDraw, ImageFont
        tiles = [Image.open(os.path.join(REN_DIR, slug(n) + ".png")) for n, _ in CHARACTERS]
        t = tiles[0].size[0]
        label_h = t // 9
        sheet = Image.new("RGB", (5 * t, 3 * (t + label_h)), "white")
        try:
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", label_h // 2)
        except Exception:
            font = ImageFont.load_default()
        d = ImageDraw.Draw(sheet)
        for i, ((n, _), im) in enumerate(zip(CHARACTERS, tiles)):
            x, y = (i % 5) * t, (i // 5) * (t + label_h)
            sheet.paste(im.convert("RGB"), (x, y))
            tw = d.textlength(n, font=font)
            d.text((x + (t - tw) / 2, y + t + label_h * 0.2), n, fill=(40, 40, 40), font=font)
        sheet.save(os.path.join(REN_DIR, "contact_sheet.png"))
    except Exception as e:
        print("contact sheet skipped:", e)

print("done")
