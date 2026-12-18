"""
Builds models/rooftop_arena.glb (+ rooftop_ao.jpg, sky_sunset.hdr) for Sniper Duel.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_rooftop.py
  (FAST=1 for a quick low-quality bake)

All positions below are written in the game's Three.js space (x right, y up, +z towards
the player) and converted to Blender space by T(). The layout mirrors buildRooftop() in
index.html, so the visual meshes sit exactly on the game's invisible colliders.
Meshes are merged per material into two groups:
  R_*  rooftop props  -> get a second UV ("lm") and a baked ambient-occlusion atlas
  C_*  city / facades -> per-building tint + height grime in vertex colours
"""
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEXD = os.path.join(HERE, 'textures')
OUT = os.path.join(ROOT, 'models')
os.makedirs(OUT, exist_ok=True)
FAST = os.environ.get('FAST') == '1'
random.seed(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def T(x, y, z):
    return Vector((x, -z, y))

# ---------------------------------------------------------------- materials
IMG = {}
def img(name, cs):
    if name not in IMG:
        im = bpy.data.images.load(os.path.join(TEXD, name))
        im.colorspace_settings.name = cs
        IMG[name] = im
    return IMG[name]

def pbr(name, tex=None, tile=2.0, color=(.8, .8, .8), rough=.8, metal=0., nor=None,
        nor_strength=1., emit=None, emit_strength=1.):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    uv = N.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'
    if tex:
        d = N.new('ShaderNodeTexImage'); d.image = img(tex + '_diff.jpg', 'sRGB')
        L.new(uv.outputs[0], d.inputs[0]); L.new(d.outputs['Color'], b.inputs['Base Color'])
        a = N.new('ShaderNodeTexImage'); a.image = img(tex + '_arm.jpg', 'Non-Color')
        L.new(uv.outputs[0], a.inputs[0])
        s = N.new('ShaderNodeSeparateColor'); L.new(a.outputs['Color'], s.inputs[0])
        L.new(s.outputs['Green'], b.inputs['Roughness']); L.new(s.outputs['Blue'], b.inputs['Metallic'])
        nor = nor or tex
    if nor:
        n = N.new('ShaderNodeTexImage'); n.image = img(nor + '_nor.jpg', 'Non-Color')
        L.new(uv.outputs[0], n.inputs[0])
        nm = N.new('ShaderNodeNormalMap'); nm.uv_map = 'UVMap'
        nm.inputs['Strength'].default_value = nor_strength
        L.new(n.outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], b.inputs['Normal'])
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = emit_strength
    m['tile'] = tile
    m.use_backface_culling = True
    return m

M = dict(
    floor=pbr('floor', 'concrete_floor_worn_001', tile=3.2),
    plaster=pbr('plaster', 'plastered_wall_04', tile=3.0),
    conc=pbr('concrete', 'concrete_wall_008', tile=2.5),
    rust=pbr('rust', 'rusty_metal_02', tile=1.6),
    wood=pbr('wood', 'weathered_planks', tile=1.4),
    corr=pbr('corrugated', color=(.16, .17, .18), rough=.5, metal=.6, nor='corrugated_iron', tile=2.0),
    iron=pbr('iron', color=(.03, .03, .032), rough=.55, metal=.7, nor='rusty_metal_02', tile=1.),
    paint=pbr('acpaint', color=(.66, .66, .63), rough=.45, metal=.2, nor='rusty_metal_02', nor_strength=.4, tile=1.5),
    door=pbr('door', color=(.15, .22, .2), rough=.6, metal=.4, nor='rusty_metal_02', tile=1.2),
    dark=pbr('darkmetal', color=(.04, .045, .05), rough=.4, metal=.8),
    glass=pbr('glass', color=(.04, .06, .08), rough=.08, metal=.7),
    winlit=pbr('winlit', color=(.1, .08, .05), rough=.3, emit=(1., .6, .28), emit_strength=2.2),
    tar=pbr('tar', color=(.035, .033, .03), rough=.92),
    tank=pbr('tank', color=(.02, .02, .022), rough=.45),
    dish=pbr('dish', color=(.8, .8, .78), rough=.4),
    beacon=pbr('beacon', color=(.3, 0, 0), emit=(1, .05, .02), emit_strength=6),
    facade1=pbr('facade1', 'plastered_wall_04', tile=4.0),
    facade2=pbr('facade2', 'concrete_wall_008', tile=4.0),
)

# ---------------------------------------------------------------- geometry builder
R, C, N = 'R', 'C', 'N'   # N: rooftop detail that skips the AO bake (thin railings)
GROUPS = {}
TINT = [(1, 1, 1)]          # current vertex tint (stack top)

def bm_for(g, m):
    k = (g, m.name)
    if k not in GROUPS:
        bm = bmesh.new()
        if g == C: bm.loops.layers.color.new('Col')
        GROUPS[k] = (bm, m)
    return GROUPS[k][0]

def shade(g, p):
    t = TINT[-1]
    if g == C:   # cheap grime: lower floors darker
        f = .5 + .5 * max(0., min(1., (p.z + 32.) / 30.))
        return (t[0] * f, t[1] * f, t[2] * f, 1)
    return (*t, 1)

def add(g, m, verts, faces, smooth=False, skip=None):
    """verts in three space; faces as index lists (CCW seen from outside)."""
    bm = bm_for(g, m); col = bm.loops.layers.color.get('Col')
    vs = [bm.verts.new(T(*v)) for v in verts]
    for fi, f in enumerate(faces):
        if skip and fi in skip: continue
        try: face = bm.faces.new([vs[i] for i in f])
        except ValueError: continue
        face.smooth = smooth
        if col is not None:
            for l in face.loops: l[col] = shade(g, l.vert.co)

def rot(rx=0., ry=0., rz=0.):
    return Matrix.Rotation(rx, 3, 'X') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rz, 3, 'Z')

BOX_F = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (3, 7, 6, 2), (0, 4, 7, 3), (1, 2, 6, 5)]
def box(g, m, c, size, ry=0., rx=0., rz=0., Rm=None, top=True, bottom=None):
    w, h, d = size; c = Vector(c); Rm = Rm or rot(rx, ry, rz)
    pts = [c + Rm @ Vector((sx * w / 2, sy * h / 2, sz * d / 2)) for sx, sy, sz in
           [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]]
    if bottom is None: bottom = not (g == R and c.y - h / 2 < .02)
    skip = set()
    if not bottom: skip.add(2)
    if not top: skip.add(3)
    add(g, m, pts, BOX_F, skip=skip)

def cyl(g, m, c, r, h, seg=16, Rm=None, r2=None, caps=True, smooth=True):
    """cylinder along local y, centred on c."""
    c = Vector(c); Rm = Rm or Matrix.Identity(3); r2 = r if r2 is None else r2
    pts = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        pts.append(c + Rm @ Vector((r * math.cos(a), -h / 2, r * math.sin(a))))
    for i in range(seg):
        a = 2 * math.pi * i / seg
        pts.append(c + Rm @ Vector((r2 * math.cos(a), h / 2, r2 * math.sin(a))))
    faces = [(i, seg + i, seg + (i + 1) % seg, (i + 1) % seg) for i in range(seg)]
    add(g, m, pts, faces, smooth=smooth)
    if caps:
        add(g, m, pts, [list(range(seg)), list(range(2 * seg - 1, seg - 1, -1))])

def seg_rot(p1, p2):
    d = (Vector(p2) - Vector(p1))
    return d.length, Vector((0, 1, 0)).rotation_difference(d.normalized()).to_matrix()

def beam(g, m, p1, p2, t, t2=None):
    L, Rm = seg_rot(p1, p2)
    box(g, m, (Vector(p1) + Vector(p2)) / 2, (t, L, t2 or t), Rm=Rm, bottom=True)

def tube(g, m, p1, p2, r, seg=10, caps=True):
    L, Rm = seg_rot(p1, p2)
    cyl(g, m, (Vector(p1) + Vector(p2)) / 2, r, L, seg, Rm=Rm, caps=caps)

def poly(g, m, pts, out, double=False):
    """planar polygon, flipped to face `out`."""
    p = [Vector(v) for v in pts]
    n = (p[1] - p[0]).cross(p[2] - p[0])
    if n.dot(Vector(out)) < 0: p = p[::-1]
    add(g, m, p, [list(range(len(p)))])
    if double:
        q = [v - Vector(out).normalized() * .03 for v in p[::-1]]
        add(g, m, q, [list(range(len(q)))])

# ---------------------------------------------------------------- the rooftop (group R)
UP = Vector((0, 1, 0))

def roof_floor():
    box(R, M['floor'], (0, -.15, 0), (13.4, .3, 37))
    # expansion joints / tar seams
    for x in (-4.4, -2.2, 2.2, 4.4):
        poly(R, M['tar'], [(x - .025, .008, -18.3), (x + .025, .008, -18.3), (x + .025, .008, 18.3), (x - .025, .008, 18.3)], UP)
    z = -17.6
    while z < 18:
        poly(R, M['tar'], [(-6.5, .009, z - .025), (6.5, .009, z - .025), (6.5, .009, z + .025), (-6.5, .009, z + .025)], UP)
        z += 2.2
    # tar patch repairs (off the lanes)
    for (x, z, w, d) in [(-3.4, -6.2, 1.1, .7), (3.1, 7.8, .9, 1.3), (-2.6, 15.4, 1.6, .6), (2.4, -15.9, 1.2, .8), (-5.6, 3.9, .7, .9)]:
        poly(R, M['tar'], [(x - w / 2, .011, z - d / 2), (x + w / 2, .011, z - d / 2), (x + w / 2, .011, z + d / 2), (x - w / 2, .011, z + d / 2)], UP)
    # drains
    for (x, z) in [(-6.2, -17.9), (6.2, 17.9), (6.2, -17.9), (-6.2, 17.9)]:
        box(R, M['iron'], (x, .01, z), (.3, .02, .3))

def railing(p1, p2, h0=1.08, g=N):
    p1, p2 = Vector(p1), Vector(p2)
    L = (p2 - p1).length; d = (p2 - p1).normalized()
    n = max(1, int(L / 1.85))
    for i in range(n + 1):
        p = p1 + d * (L * i / n)
        box(g, M['iron'], (p.x, h0 + .45, p.z), (.05, .9, .05), bottom=True)
    tube(g, M['iron'], (p1.x, h0 + .9, p1.z), (p2.x, h0 + .9, p2.z), .026, 8)
    tube(g, M['iron'], (p1.x, h0 + .12, p1.z), (p2.x, h0 + .12, p2.z), .018, 6)
    nb = int(L / .16)
    for i in range(1, nb):
        p = p1 + d * (L * i / nb)
        box(g, M['iron'], (p.x, h0 + .51, p.z), (.018, .78, .018), bottom=True)

def parapets():
    for sx in (-1, 1):
        box(R, M['plaster'], (sx * 6.7, .5, 0), (.35, 1, 37.35))
        box(R, M['conc'], (sx * 6.7, 1.04, 0), (.5, .08, 37.4))
        box(R, M['conc'], (sx * 6.83, -.12, 0), (.2, .24, 37.6))       # cornice lip
        railing((sx * 6.7, 0, -18.45), (sx * 6.7, 0, 18.45))
    for sz in (-1, 1):
        box(R, M['plaster'], (0, .5, sz * 18.5), (13.4, 1, .35))
        box(R, M['conc'], (0, 1.045, sz * 18.5), (13.8, .09, .5))
        box(R, M['conc'], (0, -.12, sz * 18.63), (13.8, .24, .2))
        railing((-6.6, 0, sz * 18.5), (6.6, 0, sz * 18.5), h0=1.09)

def housing(hx, hz, s):
    box(R, M['plaster'], (hx, 1.35, hz), (3, 2.7, 3.2))
    box(R, M['conc'], (hx, 2.79, hz), (3.4, .18, 3.6))
    # door + frame on the x side, facing the middle
    box(R, M['door'], (hx + s * 1.53, 1.03, hz), (.05, 2.05, 1.05))
    box(R, M['conc'], (hx + s * 1.53, 2.12, hz), (.1, .14, 1.3))
    for k in (-1, 1):
        box(R, M['conc'], (hx + s * 1.53, 1.03, hz + k * .6), (.1, 2.06, .1))
    box(R, M['iron'], (hx + s * 1.57, 1.0, hz + .36), (.04, .04, .14))   # handle
    # small window on the long side
    box(R, M['glass'], (hx, 1.75, hz - s * 1.605), (.9, .6, .02))
    for k in (-1, 1):
        box(R, M['iron'], (hx + k * .2, 1.75, hz - s * 1.62), (.025, .6, .025))
    box(R, M['conc'], (hx, 1.42, hz - s * 1.66), (1.1, .06, .14))
    # vent unit on the roof (game has a collider here)
    box(R, M['paint'], (hx, 3.13, hz + .6), (.9, .5, .7))
    for i in range(6):
        box(R, M['dark'], (hx - .3 + i * .12, 3.13, hz + .6 + .36), (.05, .38, .02))
    # pergola watch-post on top
    y0, y1 = 2.88, 5.0
    posts = [(hx + a * 1.5, hz + b * 1.6) for a in (-1, 1) for b in (-1, 1)]
    for (x, z) in posts:
        box(R, M['wood'], (x, (y0 + y1) / 2, z), (.14, y1 - y0, .14))
    for (a, b) in [(0, 1), (2, 3), (0, 2), (1, 3)]:
        p, q = posts[a], posts[b]
        beam(R, M['wood'], (p[0], y1 + .07, p[1]), (q[0], y1 + .07, q[1]), .16)
    # hip roof (corrugated) with eaves
    ex, ez, ye, ya = 2.0, 2.1, 5.12, 5.85
    E = [(hx - ex, ye, hz - ez), (hx + ex, ye, hz - ez), (hx + ex, ye, hz + ez), (hx - ex, ye, hz + ez)]
    apex = (hx, ya, hz)
    for i in range(4):
        a, b = E[i], E[(i + 1) % 4]
        mid = Vector(((a[0] + b[0]) / 2 - hx, .6, (a[2] + b[2]) / 2 - hz))
        poly(R, M['corr'], [a, b, apex], mid, double=True)
    # waist-high plank wall around the platform, opening at the stair corner
    for (a, b) in [(0, 1), (2, 3), (0, 2), (1, 3)]:
        p, q = Vector((posts[a][0], 0, posts[a][1])), Vector((posts[b][0], 0, posts[b][1]))
        L = (q - p).length; d = (q - p).normalized()
        for row in range(4):
            y = y0 + .2 + row * .18
            s0, s1 = .08, L - .08
            # leave the stair opening on the side facing the stair (z side, outer x end)
            if abs(d.x) > .5 and abs(p.z - (hz + s * 1.6)) < .01:
                if s < 0: s0 = max(s0, 1.05)
                else: s1 = min(s1, L - 1.05)
            a3 = p + d * s0; b3 = p + d * s1
            beam(R, M['wood'], (a3.x, y, a3.z), (b3.x, y, b3.z), .03, .15)
    # external steel stair along the z face
    fz = hz + s * 1.6; cz = fz + s * .47
    x0, x1 = hx + s * 1.45, hx - s * 1.25
    steps = 10
    for i in range(steps):
        t = (i + .5) / steps
        box(R, M['iron'], (x0 + (x1 - x0) * t, y0 * (i + 1) / steps - .02, cz), (.28, .04, .8), bottom=True)
    for k in (-.42, .42):
        beam(R, M['iron'], (x0 + s * .15, 0, cz + k), (x1, y0, cz + k), .05, .18)
    tube(R, M['iron'], (x0, .95, cz + s * .44), (x1, y0 + .95, cz + s * .44), .022, 8)
    for t in (0., .5, 1.):
        x = x0 + (x1 - x0) * t; y = y0 * t
        box(R, M['iron'], (x, y + .47, cz + s * .44), (.03, .95, .03), bottom=True)

def ac_unit(x, z):
    box(R, M['paint'], (x, .58, z), (1.3, .95, 1.1))
    for k in (-1, 1):          # louvres on both long faces
        for i in range(7):
            box(R, M['dark'], (x, .25 + i * .1, z + k * .56), (1.18, .025, .03))
    cyl(R, M['dark'], (x, 1.07, z), .44, .04, 24)
    for a in range(4):
        box(R, M['iron'], (x, 1.1, z), (.9, .02, .02), ry=a * math.pi / 4)
    cyl(R, M['iron'], (x, 1.1, z), .07, .05, 10)
    for k in (-.4, .4):        # feet rails
        box(R, M['iron'], (x, .05, z + k), (1.4, .1, .08))
    side = 1 if x > 0 else -1  # refrigerant lines into the parapet
    tube(R, M['iron'], (x + side * .66, .4, z + .3), (side * 6.5, .4, z + .3), .03, 8)
    tube(R, M['paint'], (x + side * .66, .3, z + .4), (side * 6.5, .3, z + .4), .02, 6)

def water_tank(x, z):
    cyl(R, M['rust'], (x, 2.0, z), .75, 1.6, 28)
    cyl(R, M['rust'], (x, 2.9, z), .75, .2, 28, r2=.2)
    for y in (1.35, 2.0, 2.65):
        cyl(R, M['iron'], (x, y, z), .77, .05, 28, caps=False)
    for a, b in [(-.5, -.5), (.5, -.5), (-.5, .5), (.5, .5)]:
        box(R, M['iron'], (x + a, .6, z + b), (.08, 1.2, .08))
    for a in (-.5, .5):
        beam(R, M['iron'], (x + a, .1, z - .5), (x + a, 1.1, z + .5), .04)
        beam(R, M['iron'], (x - .5, .1, z + a), (x + .5, 1.1, z + a), .04)
    box(R, M['iron'], (x, 1.22, z), (1.15, .06, 1.15))
    tube(R, M['iron'], (x + .3, 1.2, z + .3), (x + .3, .05, z + .3), .04, 8)
    tube(R, M['iron'], (x + .3, .1, z + .3), (x + .3, .1, z + 2.0 * (1 if z > 0 else -1)), .04, 8)

def lattice_tower(x, z, h=10.):
    legs = []
    for i in range(3):
        a = math.radians(90 + i * 120)
        legs.append((math.cos(a), math.sin(a)))
    def P(i, y):
        r = .9 + (.22 - .9) * (y / h)
        return (x + legs[i][0] * r, y, z + legs[i][1] * r)
    for i in range(3):
        beam(R, M['rust'], P(i, 0), P(i, h), .07)
    lv = 0.
    while lv < h - .01:
        nx = min(h, lv + 1.0)
        for i in range(3):
            j = (i + 1) % 3
            beam(R, M['rust'], P(i, nx), P(j, nx), .035)
            beam(R, M['rust'], P(i, lv), P(j, nx), .03)
        lv = nx
    tube(R, M['iron'], (x, h, z), (x, h + 2.4, z), .04, 8)
    for i in range(3):
        px, _, pz = P(i, h - .6)
        box(R, M['dish'], (px * 1.0 + legs[i][0] * .18, h - .6, pz + legs[i][1] * .18), (.25, 1.2, .08),
            ry=-math.atan2(legs[i][1], legs[i][0]) + math.pi / 2)
    cyl(R, M['dish'], (x - .35, h - 2.2, z + .35), .32, .08, 18, Rm=rot(rx=math.pi / 2 - .2))
    cyl(R, M['beacon'], (x, h + 2.45, z), .06, .1, 10)
    for i in range(3):     # feet on concrete pads
        px, _, pz = P(i, 0)
        box(R, M['conc'], (px, .08, pz), (.35, .16, .35))

def dish(x, y, z):
    tube(R, M['iron'], (x, 0, z), (x, y, z), .04, 8)
    seg = 18; pts = [(x, y + .15, z + .12)]
    rim = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        rim.append((x + .55 * math.cos(a), y + .15 + .55 * math.sin(a) * .94, z - .1 + .55 * math.sin(a) * .34))
    verts = pts + rim
    add(R, M['dish'], verts, [(0, i + 1, (i + 1) % seg + 1) for i in range(seg)])
    add(R, M['dish'], verts, [(0, (i + 1) % seg + 1, i + 1) for i in range(seg)])
    beam(R, M['iron'], (x, y, z + .05), (x, y + .2, z + .75), .025)
    box(R, M['dark'], (x, y + .2, z + .78), (.08, .08, .12))

def pipes():
    for sx in (-1, 1):
        x = sx * 6.25
        tube(R, M['rust'], (x, .25, -15), (x, .25, 15), .09, 12)
        tube(R, M['rust'], (x, .25, -15), (x, 1.3, -15), .09, 12)
        tube(R, M['rust'], (x, .25, 15), (x, 1.3, 15), .09, 12)
        for z in range(-14, 15, 3):
            box(R, M['conc'], (x, .07, z), (.24, .14, .28))
            box(R, M['iron'], (x, .2, z), (.22, .04, .06))

def skylight():
    box(R, M['conc'], (0, .22, 0), (1.6, .45, 1.2))
    box(R, M['glass'], (0, .465, 0), (1.4, .03, 1.0), bottom=True)
    for k in (-.47, 0, .47):
        box(R, M['iron'], (k, .49, 0), (.04, .03, 1.02), bottom=True)

def pallet(x, z, ry=0., y=0., lean=0.):
    Rm = rot(ry=ry) @ rot(rx=lean)
    o = Vector((x, y, z))
    for k in (-.45, 0, .45):
        box(R, M['wood'], o + Rm @ Vector((0, .045, k)), (1.6, .09, .1), Rm=Rm)
    for i in range(7):
        box(R, M['wood'], o + Rm @ Vector((-.7 + i * .2333, .105, 0)), (.14, .025, 1.1), Rm=Rm)

def barrel(x, z):
    cyl(R, M['rust'], (x, .45, z), .3, .9, 20)
    for y in (.15, .75):
        cyl(R, M['iron'], (x, y, z), .31, .04, 20, caps=False)

def cinder_stack(x, z):
    for row in range(3):
        for i in range(3 - row):
            box(R, M['conc'], (x - .2 * (2 - row) + i * .41, .1 + row * .2, z + (row % 2) * .03), (.39, .19, .19))

def build_rooftop():
    roof_floor(); parapets()
    housing(-4.6, 1.6, 1); housing(4.6, -1.6, -1)
    for (x, z) in [(5, 9.2), (-5, -9.2), (5, -11.4), (-5, 11.4)]: ac_unit(x, z)
    water_tank(5.2, 4.6); water_tank(-5.2, -4.6)
    lattice_tower(5.8, -15.8)
    dish(-5.4, 1.2, 15.8)
    pipes(); skylight()
    pallet(-5.3, 7.5); pallet(5.3, -7.5)
    pallet(6.25, 2.0, ry=math.pi / 2, y=0, lean=.0)
    barrel(-6.0, -7.0); barrel(6.0, 7.0); barrel(-5.95, -6.3)
    cinder_stack(6.0, 13.9); cinder_stack(-6.0, -14.0)

# ---------------------------------------------------------------- city (group C)
PALETTE = [(1, 1, 1), (.98, .9, .78), (.95, .84, .76), (.86, .86, .86), (1, .93, .8), (.82, .8, .76), (.93, .88, .82)]

def facade_windows(cx, cz, w, d, top, own, lit_p):
    hw, hd = w / 2, d / 2
    sides = [((cx, cz + hd), (0, 0, 1), w), ((cx, cz - hd), (0, 0, -1), w),
             ((cx + hw, cz), (1, 0, 0), d), ((cx - hw, cz), (-1, 0, 0), d)]
    for (ox, oz), n, L in sides:
        n = Vector(n)
        if not own:
            to_c = Vector((-cx, 0, -cz)).normalized()
            if n.dot(to_c) < -.2: continue
        t = UP.cross(n)                         # along-wall tangent
        cols = max(1, int(L / 3.3)); sp = L / cols
        y = top - 2.1 if not own else -1.6
        rows = 0
        while y > -26 and rows < 8:
            for i in range(cols):
                u = -L / 2 + sp * (i + .5)
                c = Vector((ox, 0, oz)) + t * u
                ww, wh = 1.3, 1.45
                base = c + n * .015
                p = [base + t * (-ww / 2) + UP * (y - wh / 2), base + t * (ww / 2) + UP * (y - wh / 2),
                     base + t * (ww / 2) + UP * (y + wh / 2), base + t * (-ww / 2) + UP * (y + wh / 2)]
                mat = M['winlit'] if random.random() < lit_p else M['glass']
                fr = [base - n * .007 + t * (sx * (ww / 2 + .1)) + UP * (y + sy * (wh / 2 + .1))
                      for sx, sy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
                poly(C, M['iron'], fr, n)          # dark frame / reveal
                poly(C, mat, p, n)
                sc = c + n * .07 + UP * (y - wh / 2 - .05)
                if own: box(C, M['conc'], sc, (abs(t.x) * 1.5 + abs(t.z) * .14, .08, abs(t.z) * 1.5 + abs(t.x) * .14))
                if not own and random.random() < .07:     # window AC box
                    ac = c + n * .3 + UP * (y - wh / 2 + .3)
                    box(C, M['paint'], ac, (abs(t.x) * .8 + abs(t.z) * .55, .5, abs(t.z) * .8 + abs(t.x) * .55))
            # floor band
            bc = Vector((ox, y + 1.55, oz)) + n * .04
            box(C, M['conc'] if own else M['facade2'], bc, (abs(t.x) * (L + .1) + abs(t.z) * .1, .22, abs(t.z) * (L + .1) + abs(t.x) * .1))
            y -= 3.2; rows += 1

def building(cx, cz, w, d, top, mat, own=False, lit_p=.08):
    TINT.append(random.choice(PALETTE) if not own else (.93, .9, .86))
    box(C, mat, (cx, (top - 45) / 2, cz), (w, top + 45, d), top=not own, bottom=False)
    facade_windows(cx, cz, w, d, top, own, lit_p)
    if not own:
        hw, hd = w / 2, d / 2
        for (x, z, ww, dd) in [(cx, cz + hd - .1, w, .2), (cx, cz - hd + .1, w, .2), (cx + hw - .1, cz, .2, d), (cx - hw + .1, cz, .2, d)]:
            box(C, mat, (x, top + .45, z), (ww, .9, dd))
        TINT.append((1, 1, 1))
        if random.random() < .55:
            sx, sz = cx + random.uniform(-hw + 2, hw - 2), cz + random.uniform(-hd + 2, hd - 2)
            box(C, mat, (sx, top + 1.2, sz), (2.4, 2.4, 2.6))
            box(C, M['conc'], (sx, top + 2.46, sz), (2.7, .12, 2.9))
        for _ in range(random.randint(1, 3)):     # black plastic water tanks
            tx, tz = cx + random.uniform(-hw + 1.2, hw - 1.2), cz + random.uniform(-hd + 1.2, hd - 1.2)
            box(C, M['iron'], (tx, top + .35, tz), (1.3, .7, 1.3))
            cyl(C, M['tank'], (tx, top + 1.3, tz), .6, 1.2, 14)
        if random.random() < .5:
            box(C, M['paint'], (cx + random.uniform(-hw + 1, hw - 1), top + .45, cz + random.uniform(-hd + 1, hd - 1)), (1.0, .8, .8))
        TINT.pop()
    TINT.pop()

def build_city():
    building(0, 0, 13.4, 37, 0, M['plaster'], own=True)
    cell = 18
    for gx in range(-5, 6):
        for gz in range(-6, 7):
            cx, cz = gx * cell + random.uniform(-1.5, 1.5), gz * cell + random.uniform(-1.5, 1.5)
            if abs(cx) < 18 and abs(cz) < 30: continue
            dist = math.hypot(cx, cz)
            if dist > 100 or random.random() < .18: continue
            w, d = random.uniform(9, 14.5), random.uniform(9, 14.5)
            top = random.uniform(-15, -1)
            if abs(cx) > 26 and random.random() < .25: top = random.uniform(1, 7)      # a few taller blocks on the flanks
            if cz < -30 and abs(cx) < 40:      # skyline behind the rival: just under the low sun
                top = random.uniform(-1, 3) + max(0., (dist - 50) * .05)
            mat = M['facade1'] if random.random() < .6 else M['facade2']
            building(cx, cz, w, d, top, mat, lit_p=.1)

# ---------------------------------------------------------------- finalize meshes
def finalize():
    objs = {R: [], C: [], N: []}
    for (g, mname), (bm, m) in GROUPS.items():
        bm.normal_update()
        uvl = bm.loops.layers.uv.new('UVMap')
        tile = m.get('tile', 2.)
        for f in bm.faces:
            n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                co = l.vert.co
                if ax == 2: u, v = co.x, co.y
                elif ax == 0: u, v = co.y, co.z
                else: u, v = co.x, co.z
                l[uvl].uv = (u / tile, v / tile)
        me = bpy.data.meshes.new(f'{g}_{mname}')
        bm.to_mesh(me); bm.free()
        me.materials.append(m)
        if me.color_attributes:
            me.color_attributes.active_color_index = 0
            me.color_attributes.render_color_index = 0
        ob = bpy.data.objects.new(f'{g}_{mname}', me)
        scene.collection.objects.link(ob)
        objs[g].append(ob)
    return objs

def bake_ao(objs):
    size = 512 if FAST else 2048
    im = bpy.data.images.new('rooftop_ao', size, size, alpha=False)
    im.colorspace_settings.name = 'Non-Color'
    for ob in objs:
        lm = ob.data.uv_layers.new(name='lm')
        ob.data.uv_layers.active = lm
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objs: ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=.003, area_weight=0.)
    bpy.ops.object.mode_set(mode='OBJECT')
    scene.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'; prefs.get_devices()
        for dv in prefs.devices: dv.use = True
        scene.cycles.device = 'GPU'
    except Exception as e:
        print('GPU not available', e)
    scene.cycles.samples = 16 if FAST else 128
    w = bpy.data.worlds.new('W'); scene.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (.6, .6, .65, 1)
    w.light_settings.distance = 2.5
    nodes = []
    for ob in objs:
        m = ob.data.materials[0]
        n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = im
        m.node_tree.nodes.active = n; nodes.append((m, n))
    scene.render.bake.margin = 6
    bpy.ops.object.bake(type='AO')
    for m, n in nodes: m.node_tree.nodes.remove(n)
    for ob in objs:
        ob.data.uv_layers.active = ob.data.uv_layers['UVMap']
        ob.data.uv_layers['UVMap'].active_render = True
    if not FAST: im.scale(1024, 1024)   # bake big, ship small: averaging also removes the sampling noise
    im.filepath_raw = os.path.join(OUT, 'rooftop_ao.jpg'); im.file_format = 'JPEG'
    im.save()
    try:   # re-encode smaller (macOS sips); AO is soft, so quality 80 is plenty
        import subprocess
        subprocess.run(['sips', '-s', 'formatOptions', '80', im.filepath_raw], check=True, capture_output=True)
    except Exception as e:
        print('sips re-encode skipped', e)

def export():
    for name, im in IMG.items():
        if name.endswith(('_nor.jpg', '_arm.jpg')): im.scale(512, 512)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(OUT, 'rooftop_arena.glb'), export_format='GLB',
        export_image_format='JPEG', export_jpeg_quality=76, export_texcoords=True,
        # Draco cuts the geometry ~10x; the game loads THREE.DRACOLoader for it
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
        export_draco_position_quantization=16, export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=12, export_draco_color_quantization=8,
        export_normals=True, export_vertex_color='ACTIVE', export_all_vertex_colors=False,
        export_lights=False, export_cameras=False, export_apply=True, export_yup=True)

def sky():
    hdr = bpy.data.images.load(os.path.join(TEXD, 'sky_sunset.hdr'))
    hdr.scale(512, 256)     # only feeds the blurred image-based lighting, so small is enough
    hdr.filepath_raw = os.path.join(OUT, 'sky_sunset.hdr'); hdr.file_format = 'HDR'
    hdr.save()

build_rooftop()
build_city()
objs = finalize()
print('RESULT objects', {k: len(v) for k, v in objs.items()},
      'tris', sum(len(o.data.polygons) for v in objs.values() for o in v))
bake_ao(objs[R])
export()
sky()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'rooftop_arena.blend'))
print('RESULT done')
