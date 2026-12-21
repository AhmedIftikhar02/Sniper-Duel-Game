"""
Builds a Sniper Duel operator (Ghost or Ranger) with its rifle in Blender and exports
models/<key>.glb.

The character is a set of rigid segments (seg_hips, seg_spine, seg_neck, seg_head, seg_upL,
seg_foreL, seg_upR, seg_foreR, seg_thighL, seg_shinL, seg_thighR, seg_shinR, seg_gun). Each
segment's origin sits on the matching joint of the game's procedural rig, so index.html parents
it to that bone group and keeps the existing poses, arm IK and hit zones.

Detail comes from procedural Cycles materials (fabric weave, wrinkles, leather, skin pores,
hair strands, wood grain) that are baked into one texture atlas per character:
  colour x ambient occlusion (2048), normal map (2048), roughness/metal (1024).

  Blender --background --factory-startup --python art/build_characters.py        (CHAR=ghost)
  CHAR=ranger ...   FAST=1 for a quick small bake   PREVIEW=/path/prefix renders preview PNGs
"""
import bpy, bmesh, math, os, subprocess
import numpy as np
from math import sin, cos, pi, copysign, exp, atan2
from mathutils import Vector, Matrix, noise

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'models')
TEXD = os.path.join(HERE, 'textures')
WORK = os.environ.get('WORK') or os.path.join(HERE, '_build')
os.makedirs(WORK, exist_ok=True); os.makedirs(OUT, exist_ok=True)
FAST = os.environ.get('FAST') == '1'
KEY = os.environ.get('CHAR', 'ghost')
PREVIEW = os.environ.get('PREVIEW')
KIT = os.environ.get('KIT') == '1'   # only the rifle and gloved hands, for art/rig_meshy.py

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ------------------------------------------------------------------ utils (game/Three.js space)
def T(x, y, z):                     # Three.js (y up, +z forward) -> Blender
    return Vector((x, -z, y))
C3 = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))

def lin(h):
    c = [((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255]
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)
def mix(a, b, t):
    t = max(0., min(1., t)); return tuple(x + (y - x) * t for x, y in zip(a, b))
def mul(a, k): return tuple(x * k for x in a)
def sstep(a, b, x):
    t = max(0., min(1., (x - a) / (b - a))); return t * t * (3 - 2 * t)
def gauss(x, y, x0, y0, sx, sy): return exp(-(((x - x0) / sx) ** 2 + ((y - y0) / sy) ** 2))
def interp(tab, x):
    if x <= tab[0][0]: return tab[0][1]
    for (a, va), (b, vb) in zip(tab, tab[1:]):
        if x <= b: return va + (vb - va) * (x - a) / (b - a)
    return tab[-1][1]

def MX(pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    R = Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X')
    return Matrix.Translation(pos) @ R @ Matrix.Diagonal((*scale, 1))
def MXdir(pos, d, scale=(1, 1, 1)):  # local +y along d
    R = Vector((0, 1, 0)).rotation_difference(Vector(d).normalized()).to_matrix().to_4x4()
    return Matrix.Translation(pos) @ R @ Matrix.Diagonal((*scale, 1))

# ------------------------------------------------------------------ palettes
PAL = {
    'ghost': dict(shirt=0x232528, vest=0x18191b, pants=0x4a443c, pad=0x151617, boots=0x3e2e20, sole=0x151311,
                  gloves=0x1b1b1c, palm=0x2c2925, web=0x141516, pouch=0x1d1e20, skin=0xb88566, hair=0x18120d,
                  beard=0x1f160f, holster=0x5e432b, strap=0x121212, patch=0x34373a,
                  hood=True, scarf=None, glasses=True, beard_t=.0032, rifle='black', iris=0x3b2817),
    'ranger': dict(shirt=0x605c3e, vest=0x4c4b31, pants=0x6f5f48, pad=0x1c1c1a, boots=0x3a2a1c, sole=0x171411,
                   gloves=0x2f2c23, palm=0x3c352a, web=0x3d3c28, pouch=0x56553b, skin=0xa06e4f, hair=0x1f160f,
                   beard=0x241910, holster=0x5c4028, strap=0x1d1c17, patch=0x4c4b31,
                   hood=False, scarf=(0xd4cdbb, 0x46433b), glasses=False, beard_t=.0072, rifle='wood', iris=0x4a3020),
}
P = PAL[KEY]

# ------------------------------------------------------------------ procedural materials (baked later)
MATS = []
def mi(m):
    if m not in MATS: MATS.append(m)
    return MATS.index(m)

def newmat(name):
    m = bpy.data.materials.new(KEY + '_' + name); m.use_nodes = True
    nt = m.node_tree; return m, nt.nodes, nt.links, nt.nodes['Principled BSDF']
def ocoord(N, L, scale=(1, 1, 1)):
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = scale
    L.new(tc.outputs['Object'], mp.inputs['Vector']); return mp.outputs['Vector']
def tnoise(N, L, vec, scale, detail=4., rough=.5, dist=0.):
    n = N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough
    n.inputs['Distortion'].default_value = dist
    L.new(vec, n.inputs['Vector']); return n.outputs['Fac']
def ramp(N, L, fac, c0, c1, p0=0., p1=1.):
    r = N.new('ShaderNodeValToRGB'); e = r.color_ramp.elements
    e[0].position = p0; e[0].color = (*c0, 1); e[1].position = p1; e[1].color = (*c1, 1)
    L.new(fac, r.inputs['Fac']); return r.outputs['Color']
def bump(N, L, h, strength, dist=.001, nrm=None):
    b = N.new('ShaderNodeBump'); b.inputs['Strength'].default_value = strength; b.inputs['Distance'].default_value = dist
    L.new(h, b.inputs['Height'])
    if nrm is not None: L.new(nrm, b.inputs['Normal'])
    return b.outputs['Normal']
def wave(N, L, vec, scale, direction, dist=1.5):
    w = N.new('ShaderNodeTexWave'); w.wave_type = 'BANDS'; w.bands_direction = direction
    w.inputs['Scale'].default_value = scale; w.inputs['Distortion'].default_value = dist; w.inputs['Detail'].default_value = 1.5
    L.new(vec, w.inputs['Vector']); return w.outputs['Fac']
def mathn(N, L, op, a, b):
    m = N.new('ShaderNodeMath'); m.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)): m.inputs[i].default_value = v
        else: L.new(v, m.inputs[i])
    return m.outputs[0]
def vmul(N, L, a, b):
    m = N.new('ShaderNodeVectorMath'); m.operation = 'MULTIPLY'; L.new(a, m.inputs[0]); L.new(b, m.inputs[1]); return m.outputs[0]

def cloth(name, hexc, rough=.88, weave=130, wr=.6, ws=.35):
    m, N, L, b = newmat(name); c = lin(hexc); v = ocoord(N, L)
    fac = mathn(N, L, 'ADD', mathn(N, L, 'MULTIPLY', tnoise(N, L, v, 5, 6, .6), .7), mathn(N, L, 'MULTIPLY', tnoise(N, L, v, 60, 3), .3))
    L.new(ramp(N, L, fac, mul(c, .82), mul(c, 1.12), .3, .72), b.inputs['Base Color'])
    h = mathn(N, L, 'ADD', mathn(N, L, 'ADD', wave(N, L, v, weave, 'X'), wave(N, L, v, weave, 'Y')), wave(N, L, v, weave, 'Z'))
    n1 = bump(N, L, h, ws, .0004)
    n2 = bump(N, L, tnoise(N, L, v, 24, 3, .5, .5), wr, .004, n1)
    L.new(n2, b.inputs['Normal']); b.inputs['Roughness'].default_value = rough
    return m
def leather(name, hexc, rough=.55):
    m, N, L, b = newmat(name); c = lin(hexc); v = ocoord(N, L)
    L.new(ramp(N, L, tnoise(N, L, v, 28, 5, .6), mul(c, .7), mul(c, 1.35), .35, .75), b.inputs['Base Color'])
    n1 = bump(N, L, tnoise(N, L, v, 420, 2), .22, .0003)
    n2 = bump(N, L, tnoise(N, L, v, 55, 4, .6, .8), .35, .002, n1)
    L.new(n2, b.inputs['Normal'])
    L.new(ramp(N, L, tnoise(N, L, v, 40, 3), (rough - .12,) * 3, (rough + .15,) * 3), b.inputs['Roughness'])
    return m
def plastic(name, hexc, rough=.45):
    m, N, L, b = newmat(name); c = lin(hexc); v = ocoord(N, L)
    L.new(ramp(N, L, tnoise(N, L, v, 30, 4), mul(c, .85), mul(c, 1.25), .3, .7), b.inputs['Base Color'])
    L.new(bump(N, L, tnoise(N, L, v, 350, 2), .12, .0003), b.inputs['Normal'])
    b.inputs['Roughness'].default_value = rough
    return m
def rubber(name, hexc):
    m = plastic(name, hexc, .9); return m
def metal(name, hexc, rough=.38, met=.85):
    m, N, L, b = newmat(name); c = lin(hexc); v = ocoord(N, L)
    L.new(ramp(N, L, tnoise(N, L, v, 45, 5), mul(c, .8), mul(c, 1.6), .45, .8), b.inputs['Base Color'])
    sc = tnoise(N, L, ocoord(N, L, (1, 1, 14)), 90, 2)
    L.new(ramp(N, L, sc, (rough - .1,) * 3, (rough + .18,) * 3, .3, .7), b.inputs['Roughness'])
    L.new(bump(N, L, tnoise(N, L, v, 300, 2), .06, .0002), b.inputs['Normal'])
    b.inputs['Metallic'].default_value = met
    return m
def wood(name):
    m, N, L, b = newmat(name); v = ocoord(N, L, (1, 1, .15))
    w = N.new('ShaderNodeTexWave'); w.wave_type = 'BANDS'; w.bands_direction = 'X'
    w.inputs['Scale'].default_value = 9; w.inputs['Distortion'].default_value = 7; w.inputs['Detail'].default_value = 3
    L.new(v, w.inputs['Vector'])
    L.new(ramp(N, L, w.outputs['Fac'], lin(0x4a2a16), lin(0x93603a), .15, .85), b.inputs['Base Color'])
    L.new(bump(N, L, w.outputs['Fac'], .08, .0006), b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .42
    return m
def skinmat(name):
    m, N, L, b = newmat(name); v = ocoord(N, L)
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'
    var = ramp(N, L, tnoise(N, L, v, 140, 4, .55), (.9, .87, .86), (1.05, 1.02, 1.0), .3, .7)
    L.new(vmul(N, L, vc.outputs['Color'], var), b.inputs['Base Color'])
    n1 = bump(N, L, tnoise(N, L, v, 1100, 2), .12, .00025)
    L.new(n1, b.inputs['Normal'])
    L.new(ramp(N, L, tnoise(N, L, v, 60, 3), (.42,) * 3, (.62,) * 3), b.inputs['Roughness'])
    return m
def hairmat(name, hexc):
    m, N, L, b = newmat(name); c = lin(hexc); v = ocoord(N, L, (1, 1, .08))
    f = tnoise(N, L, v, 420, 3, .6)
    L.new(ramp(N, L, f, mul(c, .55), mul(c, 1.9), .3, .75), b.inputs['Base Color'])
    L.new(bump(N, L, f, .7, .0012), b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .58
    return m
def colmat(name, rough):
    m, N, L, b = newmat(name)
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'; L.new(vc.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    return m
def lensmat(name):
    m, N, L, b = newmat(name); b.inputs['Base Color'].default_value = (*lin(0x0b1622), 1)
    b.inputs['Roughness'].default_value = .06; b.inputs['Metallic'].default_value = .9
    return m
def shemagh(name, c0, c1):
    m, N, L, b = newmat(name); v = ocoord(N, L)
    ck = N.new('ShaderNodeTexChecker'); ck.inputs['Scale'].default_value = 120
    ck.inputs['Color1'].default_value = (*lin(c0), 1); ck.inputs['Color2'].default_value = (*mix(lin(c0), lin(c1), .38), 1)
    L.new(v, ck.inputs['Vector'])
    L.new(ck.outputs['Color'], b.inputs['Base Color'])
    h = mathn(N, L, 'ADD', wave(N, L, v, 160, 'X'), wave(N, L, v, 160, 'Z'))
    L.new(bump(N, L, tnoise(N, L, v, 30, 3, .5, .6), .9, .004, bump(N, L, h, .4, .0004)), b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .95
    return m

M = dict(
    shirt=cloth('shirt', P['shirt'], wr=.7), vest=cloth('vest', P['vest'], .8, 90, .35),
    pants=cloth('pants', P['pants'], wr=.8), pouch=cloth('pouch', P['pouch'], .82, 90, .3),
    web=cloth('web', P['web'], .8, 55, .12, .5), strap=cloth('strap', P['strap'], .75, 55, .1, .5),
    gloves=cloth('gloves', P['gloves'], .7, 220, .3), palm=leather('palm', P['palm'], .6),
    knuckle=plastic('knuckle', 0x111111, .4), pad=plastic('pad', P['pad'], .5),
    boots=leather('boots', P['boots'], .55), sole=rubber('sole', P['sole']), holster=leather('holster', P['holster'], .5),
    buckle=metal('buckle', 0x2c2c2c, .4, .8), radio=plastic('radio', 0x1f211e, .5),
    skin=skinmat('skin'), hair=hairmat('hair', P['hair']), beard=hairmat('beard', P['beard']),
    eye=colmat('eye', .08), lens=lensmat('lens'), frame=plastic('frame', 0x101010, .3), patch=cloth('patch', P['patch'], .8, 250, .1),
    metal=metal('metal', 0x1c1f21, .38, .8), blued=metal('blued', 0x272b2f, .3, .85), rubber=rubber('rubber', 0x0e0e0e),
    furn=wood('furn') if P['rifle'] == 'wood' else plastic('furn', 0x24282c, .62),
)
if P['scarf']: M['scarf'] = shemagh('scarf', *P['scarf'])

# ------------------------------------------------------------------ geometry
class Seg:
    def __init__(s, name):
        s.name = name; s.bm = bmesh.new(); s.col = s.bm.loops.layers.float_color.new('Col')
SEG = {}
def sg(name):
    if name not in SEG: SEG[name] = Seg(name)
    return SEG[name]
DEFCOL = {}

def put(seg, mat, VFO, Mx=None, smooth=True, colfn=None, flip=False):
    V, F, O = VFO
    Mx = Mx or Matrix.Identity(4); R = Mx.to_3x3()
    bm = seg.bm; idx = mi(mat)
    vs = [bm.verts.new(T(*(Mx @ Vector(p)))) for p in V]
    colfn = colfn or DEFCOL.get(mat)
    for f, o in zip(F, O):
        if len(set(f)) < 3: continue
        try: fc = bm.faces.new([vs[i] for i in f])
        except ValueError: continue
        fc.material_index = idx; fc.smooth = smooth; fc.normal_update()
        d = fc.normal.dot(T(*(R @ Vector(o))))
        if (d < 0) != flip: fc.normal_flip()
        for l in fc.loops:
            if colfn:
                co = l.vert.co; l[seg.col] = (*colfn(co.x, co.z, -co.y), 1)
            else: l[seg.col] = (1, 1, 1, 1)

def loft(rings, n=24, cap0=True, cap1=True, disp=None, phase=0., arc=None):
    V, F, O = [], [], []
    cnt = n + 1 if arc else n
    for r in rings:
        y, cx, cz, rx, rz = r[:5]; e = r[5] if len(r) > 5 else 2.
        for i in range(cnt):
            a = arc[0] + (arc[1] - arc[0]) * i / n if arc else phase + 2 * pi * i / n
            c, s = cos(a), sin(a)
            fx = copysign(abs(c) ** (2 / e), c); fz = copysign(abs(s) ** (2 / e), s)
            x, z = rx * fx, rz * fz
            d = disp(a, y, cx + x, cz + z) if disp else 1.
            V.append((cx + x * d, y, cz + z * d))
    m = len(rings)
    for k in range(m - 1):
        r0, r1 = rings[k], rings[k + 1]; dy = r1[0] - r0[0]; dr = (r1[3] + r1[4] - r0[3] - r0[4]) * .5
        for i in range(n):
            j = i + 1 if arc else (i + 1) % n
            a = arc[0] + (arc[1] - arc[0]) * (i + .5) / n if arc else phase + 2 * pi * (i + .5) / n
            F.append((k * cnt + i, k * cnt + j, (k + 1) * cnt + j, (k + 1) * cnt + i)); O.append((cos(a) * dy, -dr, sin(a) * dy))
    if cap0 is not False and not arc:
        r = rings[0]; c = len(V); V.append((r[1], r[0] if cap0 is True else cap0, r[2]))
        for i in range(n): F.append((i, c, (i + 1) % n)); O.append((0, -1, 0))
    if cap1 is not False and not arc:
        r = rings[-1]; c = len(V); V.append((r[1], r[0] if cap1 is True else cap1, r[2])); b = (m - 1) * n
        for i in range(n): F.append((b + i, b + (i + 1) % n, c)); O.append((0, 1, 0))
    return V, F, O

def sphere(r, n=20, m=12, ry=None, rz=None):
    ry = ry or r; rz = rz or r
    rings = [(ry * cos(pi - pi * k / m), 0, 0, r * sin(pi * k / m), rz * sin(pi * k / m)) for k in range(1, m)]
    return loft(rings, n, -ry, ry)
def capsule(r, l, n=12, m=3):
    rings = []
    for k in range(1, m + 1):
        a = pi / 2 * k / m; rings.append((-l / 2 - r * cos(a), 0, 0, r * sin(a), r * sin(a)))
    for k in range(m - 1, 0, -1):
        a = pi / 2 * k / m; rings.append((l / 2 + r * cos(a), 0, 0, r * sin(a), r * sin(a)))
    return loft(rings, n, -l / 2 - r, l / 2 + r)
def rbox(w, h, d, r=.006, e=7, st=3, n=24):
    r = min(r, w * .45, h * .45, d * .45); rings = []
    for k in range(st + 1):
        a = pi / 2 * k / st; rings.append((-h / 2 + r - r * cos(a), 0, 0, w / 2 - r + r * sin(a), d / 2 - r + r * sin(a), e))
    for k in range(st, -1, -1):
        a = pi / 2 * k / st; rings.append((h / 2 - r + r * cos(a), 0, 0, w / 2 - r + r * sin(a), d / 2 - r + r * sin(a), e))
    return loft(rings, n)
def cyl(r, h, n=16, b=.0015, r2=None):
    r2 = r if r2 is None else r2; b = min(b, r * .3, r2 * .3)
    return loft([(-h / 2, 0, 0, r - b, r - b), (-h / 2 + b, 0, 0, r, r), (h / 2 - b, 0, 0, r2, r2), (h / 2, 0, 0, r2 - b, r2 - b)], n)

def wr(amp=.035, fa=9., fy=28., seed=0., amp2=.012):
    def f(a, y, x, z):
        p = Vector((x * fa + seed, y * fy + seed * .7, z * fa - seed))
        q = Vector((x * 45 + seed, y * 45, z * 45))
        return 1 + amp * noise.noise(p) + amp2 * noise.noise(q)
    return f

def prism(seg, mat, outline, w, bevel=.005):
    bm2 = bmesh.new(); col = bm2.loops.layers.float_color.new('Col')
    Lv = [bm2.verts.new(T(-w, y, z)) for z, y in outline]; Rv = [bm2.verts.new(T(w, y, z)) for z, y in outline]
    n = len(outline)
    bm2.faces.new(Lv); bm2.faces.new(Rv[::-1])
    for i in range(n):
        j = (i + 1) % n; bm2.faces.new((Lv[i], Lv[j], Rv[j], Rv[i]))
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    bmesh.ops.bevel(bm2, geom=list(bm2.edges), offset=bevel, segments=2, profile=.5, affect='EDGES', clamp_overlap=True)
    for f in bm2.faces:
        f.material_index = mi(mat); f.smooth = False
        for l in f.loops: l[col] = (1, 1, 1, 1)
    me = bpy.data.meshes.new('tmp'); bm2.to_mesh(me); bm2.free()
    seg.bm.from_mesh(me); bpy.data.meshes.remove(me)

# ------------------------------------------------------------------ skin colouring
SKIN = lin(P['skin']); HAIR = lin(P['hair']); BEARD = lin(P['beard'])
HL = [(0, .066), (.5, .058), (.9, .04), (1.25, .032), (1.6, .038), (2.0, .0), (2.4, -.05), (3.15, -.068)]
BL = [(0, -.042), (.22, -.046), (.45, -.042), (.75, -.032), (1.1, -.014), (1.4, .008), (1.62, .026), (1.8, .03)]
def hairw(x, y, z):
    h = interp(HL, abs(atan2(x, z))); return sstep(h - .004, h + .008, y)
def beardw(x, y, z):
    ph = abs(atan2(x, z))
    if ph > 1.8: return 0.
    b = interp(BL, ph); w = sstep(b + .006, b - .006, y) * sstep(1.8, 1.6, ph)
    ax = abs(x)
    if z > .04 and ax < .026 and -.073 < y < -.0525: w *= sstep(.02, .026, ax)   # keep the lips clear
    return w
def head_col(x, y, z):
    c = SKIN; ax = abs(x)
    red = mix(SKIN, (.55, .2, .16), .35)
    c = mix(c, red, .45 * gauss(ax, y, .046, -.02, .018, .016) + .35 * gauss(ax, y, 0, -.026, .01, .012))
    c = mix(c, mul(SKIN, .72), .45 * gauss(ax, y, .033, .0, .014, .005))
    if z > .045:
        lip = mix(SKIN, (.3, .09, .08), .62)
        c = mix(c, lip, min(1., 1.4 * (gauss(ax, y, 0, -.0555, .021, .0045) + gauss(ax, y, 0, -.068, .019, .0055))))
        c = mix(c, (.03, .012, .01), .85 * gauss(ax, y, 0, -.0615, .021, .0016))
        if .008 < ax < .06:
            yb = .031 + .0045 * (1 - ((ax - .032) / .027) ** 2)
            c = mix(c, HAIR, .92 * sstep(.0065, .0025, abs(y - yb)) * sstep(.06, .05, ax) * sstep(.006, .014, ax))
    c = mix(c, HAIR, .85 * hairw(x, y, z))
    c = mix(c, BEARD, .75 * beardw(x, y, z))
    return c
DEFCOL[M['skin']] = lambda x, y, z: SKIN

# ------------------------------------------------------------------ body segments (game joint space)
def build_hips():
    s = sg('seg_hips')
    put(s, M['pants'], loft([(-.135, 0, 0, .11, .085), (-.10, 0, 0, .15, .108), (-.05, 0, 0, .168, .12), (.01, 0, 0, .175, .124),
                             (.07, 0, 0, .17, .12), (.13, 0, 0, .158, .112)], 36, disp=wr(.02, 8, 20, 1)))
    put(s, M['web'], loft([(.045, 0, 0, .17, .121, 2.2), (.05, 0, 0, .18, .131, 2.2), (.10, 0, 0, .18, .131, 2.2), (.105, 0, 0, .17, .121, 2.2)], 44, False, False))
    put(s, M['buckle'], rbox(.058, .046, .012, .004), MX((0, .075, .134)))
    put(s, M['pouch'], rbox(.09, .1, .05, .012), MX((.12, .03, -.11), (0, .7, 0)))
    put(s, M['pouch'], rbox(.06, .08, .045, .01), MX((-.17, .045, .035), (0, -1.3, 0)))

def build_spine():
    s = sg('seg_spine')
    put(s, M['shirt'], loft([(-.03, 0, 0, .15, .106, 2.2), (.06, 0, 0, .156, .11, 2.2), (.14, 0, .004, .163, .114, 2.3), (.22, 0, .01, .172, .118, 2.4),
                             (.30, 0, .014, .18, .119, 2.4), (.37, 0, .01, .183, .114, 2.3), (.42, 0, 0, .172, .104, 2.2), (.46, 0, -.005, .145, .092),
                             (.495, 0, -.005, .10, .074), (.525, 0, -.005, .064, .058)], 40, disp=wr(.025, 7, 18, 3)))
    # plate carrier
    put(s, M['vest'], rbox(.30, .31, .04, .016, 6, 3, 32), MX((0, .31, .152), (-.04, 0, 0)))
    put(s, M['vest'], rbox(.30, .32, .04, .016, 6, 3, 32), MX((0, .31, -.122), (.03, 0, 0)))
    put(s, M['vest'], loft([(.115, 0, .004, .168, .116, 2.6), (.125, 0, .005, .181, .128, 2.6), (.255, 0, .011, .19, .131, 2.6), (.265, 0, .011, .18, .121, 2.6)],
                           48, False, False, disp=wr(.012, 10, 30, 5)))
    for sd in (1, -1):
        put(s, M['vest'], rbox(.072, .022, .15, .008), MX((sd * .105, .487, -.005), (0, 0, -sd * .32)))
        put(s, M['vest'], rbox(.064, .08, .022, .008), MX((sd * .1, .445, .118), (.55, 0, 0)))
        put(s, M['vest'], rbox(.064, .08, .022, .008), MX((sd * .1, .445, -.098), (-.5, 0, 0)))
        put(s, M['pouch'], rbox(.04, .09, .08, .01), MX((sd * .192, .19, .0)))
    # magazine pouches, flaps, buckles
    for i in (-1, 0, 1):
        put(s, M['pouch'], rbox(.076, .12, .05, .01), MX((i * .083, .215, .195)))
        put(s, M['pouch'], rbox(.081, .036, .057, .008), MX((i * .083, .28, .197)))
        put(s, M['buckle'], rbox(.022, .022, .006, .002), MX((i * .083, .268, .227)))
    for r in range(3):
        put(s, M['web'], rbox(.28, .012, .006, .002, n=16), MX((0, .315 + r * .026, .174)))
    if not P['scarf']:
        put(s, M['pouch'], rbox(.15, .072, .034, .01), MX((0, .405, .186)))
    # back: assault pack + radio + antenna
    put(s, M['pouch'], rbox(.25, .3, .08, .022, 5, 3, 32), MX((0, .3, -.18)))
    put(s, M['radio'], rbox(.06, .13, .04, .008), MX((.14, .37, -.17)))
    put(s, M['strap'], cyl(.0045, .3, 8), MX((.15, .58, -.17)))
    # collar / hood / scarf
    if P['hood']:
        put(s, M['shirt'], loft([(.455, 0, -.03, .125, .104), (.49, 0, -.04, .13, .11), (.53, 0, -.052, .12, .1), (.56, 0, -.062, .1, .08), (.575, 0, -.066, .075, .06)],
                                28, arc=(.78 * pi, 2.22 * pi), disp=wr(.09, 14, 30, 9, .03)))
        put(s, M['shirt'], loft([(.455, 0, -.03, .112, .092), (.49, 0, -.04, .117, .098), (.53, 0, -.052, .107, .088), (.56, 0, -.062, .088, .068), (.575, 0, -.066, .065, .05)],
                                28, arc=(.78 * pi, 2.22 * pi), disp=wr(.09, 14, 30, 9, .03)), flip=True)
        put(s, M['shirt'], loft([(.47, 0, -.003, .07, .066), (.48, 0, -.003, .074, .07), (.55, 0, .0, .072, .068), (.555, 0, 0, .066, .062)], 28, False, False, disp=wr(.03, 12, 20, 2)))
    if P['scarf']:
        put(s, M['scarf'], loft([(.44, 0, .0, .1, .1), (.47, 0, .006, .118, .112), (.51, 0, .012, .118, .11), (.55, 0, .012, .1, .092), (.575, 0, .01, .072, .066)],
                                36, False, False, disp=wr(.11, 13, 26, 4, .04)))
        put(s, M['scarf'], loft([(.33, 0, .184, .012, .006), (.37, 0, .184, .05, .012), (.43, 0, .17, .085, .016), (.47, 0, .14, .1, .02)], 20, disp=wr(.08, 15, 30, 6)))

def build_neck():
    s = sg('seg_neck')
    def col(x, y, z):
        c = SKIN
        if P['beard_t'] > .005 and z > 0: c = mix(c, BEARD, .6 * sstep(.04, .09, y))
        return c
    put(s, M['skin'], loft([(-.03, 0, 0, .062, .064), (.03, 0, .004, .057, .059), (.08, 0, .008, .055, .055), (.13, 0, .006, .05, .05)], 28,
                           disp=lambda a, y, x, z: 1 + .07 * gauss(x, y, 0, .06, .012, .02) * (z > 0)), colfn=col)

FEAT = [(.03, .031, .006, .03, .01), (0, .026, .004, .012, .012), (.033, .012, -.012, .017, .011),
        (0, .010, .005, .007, .012), (0, -.008, .011, .008, .012), (0, -.024, .018, .010, .010), (0, -.031, .006, .012, .007),
        (0, -.044, -.004, .012, .005), (.016, -.033, .006, .007, .007), (.03, -.046, -.002, .006, .012),
        (.052, -.004, .008, .02, .016), (.058, -.06, .004, .015, .02), (.045, -.05, -.003, .012, .015),
        (0, -.055, .005, .02, .006), (0, -.069, .006, .018, .006), (0, -.0615, -.004, .022, .0022), (.024, -.062, -.003, .004, .004),
        (0, -.097, .009, .022, .013), (0, -.081, -.003, .015, .005)]
def head_pt(th, ph, feat=True):
    d = Vector((sin(th) * sin(ph), cos(th), sin(th) * cos(ph)))
    rx = .075 + .004 * max(0., d.y); ry = .106 if d.y > 0 else .116; rz = .095 if d.z > 0 else .103
    x, y, z = d.x * rx, d.y * ry + .004, d.z * rz - .004
    if y < -.005:
        t = min(1., (-y - .005) / .105); fr = sstep(-.03, .06, z)
        x *= 1 - .24 * t ** 1.6 * (.4 + .6 * fr)
        if z < 0: z *= 1 - .32 * t
    if z > 0: z *= 1 - .12 * (abs(x) / .075) ** 2
    p = Vector((x, y, z))
    if feat:
        w = sstep(.03, .07, z); h = 0.
        for x0, y0, a, sx, sy in FEAT: h += a * gauss(abs(x), y, x0, y0, sx, sy)
        p += p.normalized() * h * w
    return p

def build_head():
    s = sg('seg_head')
    nt, nph = (40, 48) if FAST else (64, 80)
    G = [[head_pt(pi * k / nt, 2 * pi * j / nph) for j in range(nph)] for k in range(1, nt)]
    top, bot = Vector((0, .116, -.004)), head_pt(pi - 1e-4, 0)
    V = [tuple(p) for row in G for p in row] + [tuple(top), tuple(bot)]
    F, O = [], []
    R = len(G)
    for k in range(R - 1):
        for j in range(nph):
            jj = (j + 1) % nph; F.append((k * nph + j, k * nph + jj, (k + 1) * nph + jj, (k + 1) * nph + j))
            O.append(tuple(G[k][j] + G[k + 1][jj]))
    it, ib = len(V) - 2, len(V) - 1
    for j in range(nph):
        F.append((j, (j + 1) % nph, it)); O.append((0, 1, 0))
        F.append(((R - 1) * nph + j, (R - 1) * nph + (j + 1) % nph, ib)); O.append((0, -1, 0))
    put(s, M['skin'], (V, F, O), colfn=head_col)

    # grid normals for the hair / beard shells
    def nrm(k, j):
        a = G[min(k + 1, R - 1)][j] - G[max(k - 1, 0)][j]; b = G[k][(j + 1) % nph] - G[k][j - 1]
        n = b.cross(a).normalized()
        return n if n.dot(G[k][j]) > 0 else -n
    def shell(mat, wfn, thick, seed):
        W = [[wfn(p.x, p.y, p.z) for p in row] for row in G]
        quads = []
        for k in range(R - 1):
            for j in range(nph):
                q = [(k, j), (k, (j + 1) % nph), (k + 1, (j + 1) % nph), (k + 1, j)]
                if max(W[a][b] for a, b in q) > .02: quads.append(q)
        idx = {}; V2 = []; F2 = []; O2 = []
        for q in quads:
            for v in q:
                if v in idx: continue
                p = G[v[0]][v[1]]; w = W[v[0]][v[1]]
                # edge vertices dip just under the skin so the shell's border follows a smooth line
                t = thick(p, w) * (1 + .18 * noise.noise(p * 160 + Vector((seed, 0, 0)))) + .0006 if w > .02 else -.0015
                idx[v] = len(V2); V2.append(tuple(p + nrm(*v) * t))
            F2.append(tuple(idx[v] for v in q)); O2.append(tuple(G[q[0][0]][q[0][1]]))
        put(s, mat, (V2, F2, O2))
    shell(M['hair'], hairw, lambda p, w: w * (.0035 + .0075 * sstep(.02, .1, p.y) * (1 - .4 * abs(p.x) / .075)), 3)
    bt = P['beard_t']
    shell(M['beard'], beardw, lambda p, w: w * bt * (1 + .6 * gauss(abs(p.x), p.y, 0, -.1, .03, .02)), 7)

    # eyes + lids
    zs = max((p.z for row in [[head_pt(pi * k / 200, 2 * pi * j / 400, False) for j in range(-20, 21)] for k in range(80, 110)] for p in row
              if abs(p.x - .033) < .003 and abs(p.y - .012) < .003), default=.085)
    iris = lin(P['iris'])
    for sd in (1, -1):
        c = Vector((sd * .033, .0125, zs - .0165))
        def ecol(x, y, z, c=c):
            v = (Vector((x, y, z)) - c).normalized(); dz = v.z
            if dz > .965: return (.01, .01, .01)
            if dz > .83: return mix(iris, mul(iris, .45), sstep(.9, .84, dz))
            return mix((.78, .72, .68), (.6, .45, .42), sstep(.6, .2, dz))
        put(s, M['eye'], sphere(.0125, 28, 24), MX(c, (pi / 2, 0, 0)), colfn=ecol)
        lidc = lambda x, y, z: mul(SKIN, .9)
        put(s, M['skin'], loft([(.0137 * cos(a), 0, 0, .0137 * sin(a), .0137 * sin(a)) for a in [1.42 - 1.42 * i / 9 for i in range(9)]], 24, False, .0137),
            MX(c, (-.25, 0, 0)), colfn=lidc)
        put(s, M['skin'], loft([(-.0134 * cos(a), 0, 0, .0134 * sin(a), .0134 * sin(a)) for a in [.12 + 1.1 * i / 7 for i in range(8)]], 24, -.0134, False),
            MX(c, (.2, 0, 0)), colfn=lidc)
    # ears
    for sd in (1, -1):
        rings = [(y, 0, 0, .0185 * max(.15, 1 - (y / .032) ** 2) ** .5 + .003, .0065) for y in [-.03 + .06 * i / 9 for i in range(10)]]
        put(s, M['skin'], loft(rings, 16, -.032, .031), MX((sd * .073, -.004, -.014), (.18, sd * 1.32, 0)))
    if P['glasses']:
        for sd in (1, -1):
            put(s, M['lens'], rbox(.046, .004, .031, .0018, 2.5, 2, 32), MX((sd * .031, .015, zs + .009), (pi / 2, sd * .22, 0)))
            put(s, M['frame'], rbox(.044, .0035, .005, .0015, n=12), MX((sd * .031, .029, zs + .0095), (0, sd * .22, 0)))
            put(s, M['frame'], rbox(.0035, .005, .085, .0012, n=12), MX((sd * .074, .025, .035), (0, -sd * .1, 0)))
        put(s, M['frame'], rbox(.016, .004, .004, .0015, n=12), MX((0, .026, zs + .013)))

def build_arm(sd, k):
    s = sg('seg_up' + k)
    put(s, M['shirt'], sphere(.063, 24, 14), MX((0, -.02, 0), (0, 0, 0), (1, 1.12, .95)))
    put(s, M['shirt'], loft([(-.31, 0, 0, .047, .048), (-.26, 0, 0, .05, .051), (-.19, 0, 0, .055, .057), (-.11, 0, 0, .06, .062), (-.05, 0, 0, .064, .066), (0, 0, 0, .066, .068)],
                            26, disp=wr(.05, 10, 30, 11 + sd)))
    put(s, M['patch'], rbox(.006, .055, .052, .002, n=16), MX((sd * .061, -.09, 0), (0, 0, sd * .05)))
    f = sg('seg_fore' + k)
    put(f, M['shirt'], sphere(.051, 20, 12))
    put(f, M['shirt'], loft([(-.235, 0, 0, .041, .038), (-.21, 0, 0, .04, .037), (-.15, 0, .002, .044, .041), (-.07, 0, .004, .05, .047), (-.01, 0, 0, .052, .05)],
                            24, disp=wr(.06, 12, 34, 21 + sd)))
    build_hand(sd, f)

def build_hand(sd, f):
    put(f, M['gloves'], loft([(-.27, 0, 0, .036, .031), (-.255, 0, 0, .04, .035), (-.225, 0, 0, .043, .039), (-.212, 0, 0, .04, .036)], 22))
    put(f, M['gloves'], rbox(.078, .085, .034, .013, 4), MX((0, -.295, 0)))
    put(f, M['knuckle'], rbox(.07, .024, .01, .004), MX((0, -.316, -.019)))
    put(f, M['palm'], rbox(.064, .07, .006, .003), MX((0, -.297, .016)))
    for i, (fl, fr) in enumerate([(1, .0098), (1.1, .0098), (1.04, .0094), (.85, .0085)]):
        p = Vector((sd * (-.027 + i * .018), -.334, .003)); ang = .2
        for j, l in enumerate([.028, .022, .019]):
            l *= fl; d = Vector((0, -cos(ang), sin(ang)))
            put(f, M['gloves'], capsule(fr * (1 - .08 * j), max(.003, l - fr * .5), 10, 3), MXdir(p + d * (l / 2), d))
            p = p + d * l; ang += .38
    p = Vector((sd * -.036, -.272, .012)); d = Vector((sd * -.35, -.8, .5)).normalized()
    for j, l in enumerate([.03, .026]):
        put(f, M['gloves'], capsule(.0112 - .001 * j, l - .006, 10, 3), MXdir(p + d * (l / 2), d))
        p = p + d * l; d = (d + Vector((0, -.2, .25))).normalized()

def build_leg(sd, k):
    t = sg('seg_thigh' + k)
    put(t, M['pants'], loft([(-.45, 0, 0, .058, .062), (-.40, 0, .002, .062, .066), (-.32, 0, .004, .068, .073), (-.22, 0, .008, .078, .083),
                             (-.12, sd * .004, .01, .088, .092), (-.03, sd * .004, .006, .092, .096), (.05, 0, 0, .088, .092)], 30, disp=wr(.045, 9, 26, 31 + sd)))
    put(t, M['pants'], rbox(.03, .14, .12, .01), MX((sd * .082, -.21, .005)))
    put(t, M['pants'], rbox(.034, .04, .128, .008), MX((sd * .086, -.135, .005)))
    if sd < 0:
        put(t, M['holster'], rbox(.032, .17, .1, .01), MX((-.104, -.19, .028)))
        put(t, M['radio'], rbox(.03, .06, .035, .008), MX((-.108, -.085, .004), (.3, 0, 0)))
        for y, r in ((-.12, .094), (-.25, .082)):
            put(t, M['strap'], loft([(y - .012, 0, .008, r, r + .004), (y + .012, 0, .008, r, r + .004)], 26, False, False))
    s = sg('seg_shin' + k)
    put(s, M['pants'], loft([(-.32, 0, 0, .05, .053), (-.25, 0, -.004, .053, .057), (-.15, 0, -.01, .062, .068), (-.07, 0, -.006, .063, .066),
                             (0, 0, 0, .06, .063), (.05, 0, 0, .058, .06)], 28, disp=wr(.045, 10, 28, 41 + sd)))
    put(s, M['pad'], rbox(.105, .13, .046, .022, 3, 3, 28), MX((0, -.03, .062), (-.1, 0, 0)))
    put(s, M['strap'], loft([(-.08, 0, -.005, .067, .069), (-.062, 0, -.005, .067, .069)], 26, False, False))
    put(s, M['boots'], loft([(-.41, 0, .01, .062, .068), (-.37, 0, .006, .062, .066), (-.33, 0, 0, .057, .06), (-.29, 0, 0, .054, .057), (-.285, 0, 0, .05, .053)], 28))
    foot = [(-.085, 0, -.005, .03, .03, 2.4), (-.075, 0, 0, .048, .045, 2.4), (-.04, 0, 0, .054, .05, 2.4), (.02, 0, .004, .052, .046, 2.4),
            (.08, 0, .012, .05, .036, 2.4), (.13, 0, .016, .045, .028, 2.4), (.16, 0, .02, .034, .02, 2.4), (.172, 0, .022, .018, .01, 2.4)]
    put(s, M['boots'], loft(foot, 28), MX((0, -.405, 0), (pi / 2, 0, 0)))
    put(s, M['sole'], rbox(.114, .028, .276, .008, 5), MX((0, -.446, .045)))
    for i in range(5):
        z = -.01 + i * .02; put(s, M['strap'], rbox(.036, .004, .007, .0015, n=12), MX((0, -.363 - (z - .02) * .3 + .002, z)))
    for i in range(3):
        put(s, M['strap'], rbox(.034, .004, .007, .0015, n=12), MX((0, -.35 + i * .022, .067)))

def build_gun():
    g = sg('seg_gun'); X = pi / 2; sy = .098
    def zc(r, l, pos, r2=None, mat=M['metal'], n=20): put(g, mat, cyl(r, l, n, .0015, r2), MX(pos, (X, 0, 0)))
    if P['rifle'] == 'wood':
        st = [(.56, -.006), (.56, -.046), (.13, -.05), (.07, -.058), (-.02, -.066), (-.065, -.15), (-.11, -.14), (-.1, -.075), (-.2, -.088), (-.47, -.118), (-.47, .05), (-.33, .046), (-.16, .022), (-.1, 0)]
    else:
        st = [(.56, -.004), (.56, -.05), (.12, -.052), (.06, -.06), (-.02, -.066), (-.06, -.155), (-.105, -.15), (-.1, -.08), (-.18, -.07), (-.24, -.07), (-.24, -.11), (-.47, -.13), (-.47, .03), (-.3, .03), (-.27, 0), (-.12, 0)]
    prism(g, M['furn'], st, .025, .006)
    put(g, M['rubber'], rbox(.056, .15 if P['rifle'] == 'wood' else .16, .03, .008), MX((0, -.035, -.485)))
    if P['rifle'] != 'wood':
        put(g, M['furn'], rbox(.04, .03, .17, .008), MX((0, .05, -.33)))
        put(g, M['metal'], cyl(.006, .05, 10), MX((0, .025, -.3)))
        put(g, M['metal'], rbox(.03, .07, .03, .006), MX((0, -.15, -.42)))
    zc(.028, .36, (0, .012, .04), mat=M['blued'], n=28)
    put(g, M['metal'], rbox(.032, .012, .34, .002), MX((0, .045, .04)))
    for i in range(14): put(g, M['metal'], rbox(.036, .007, .009, .0015, 4, 1, 8), MX((0, .053, -.12 + i * .024)))
    put(g, M['blued'], cyl(.008, .075, 12), MX((-.045, .018, -.04), (0, 0, X)))
    put(g, M['blued'], sphere(.016, 14, 10), MX((-.083, .018, -.04)))
    zc(.012, .06, (0, .012, -.15), mat=M['blued'])
    for i in range(9):
        a = pi * i / 8; a2 = pi * (i + 1) / 8
        p0 = Vector((0, -.06 - .03 * sin(a), -.02 + .03 * cos(a))); p1 = Vector((0, -.06 - .03 * sin(a2), -.02 + .03 * cos(a2)))
        if i < 8: put(g, M['metal'], capsule(.005, (p1 - p0).length, 8, 2), MXdir((p0 + p1) / 2, p1 - p0))
    put(g, M['metal'], rbox(.006, .03, .008, .002, n=12), MX((0, -.065, -.02), (.3, 0, 0)))
    put(g, M['metal'], rbox(.036, .075, .09, .005), MX((0, -.07, .08)))
    put(g, M['blued'], rbox(.04, .012, .095, .003), MX((0, -.11, .08)))
    zc(.017, .66, (0, .012, .88), r2=.0125, mat=M['blued'], n=24)
    zc(.022, .1, (0, .012, 1.24), n=24)
    for sd in (1, -1):
        for z in (1.225, 1.26): put(g, M['rubber'], rbox(.006, .026, .02, .002, n=12), MX((sd * .02, .012, z)))
    zc(.019, .3, (0, sy, .04), n=28); zc(.019, .09, (0, sy, .235), r2=.031, n=28); zc(.032, .07, (0, sy, .31), n=28)
    zc(.027, .08, (0, sy, -.15), r2=.019, n=28); zc(.028, .04, (0, sy, -.205), mat=M['rubber'], n=28)
    put(g, M['metal'], cyl(.016, .04, 18), MX((0, sy + .035, .05))); put(g, M['blued'], cyl(.018, .012, 18), MX((0, sy + .058, .05)))
    put(g, M['metal'], cyl(.016, .04, 18), MX((-.035, sy, .05), (0, 0, X))); put(g, M['metal'], cyl(.014, .035, 18), MX((.033, sy, .05), (0, 0, X)))
    for z in (-.06, .15):
        zc(.024, .022, (0, sy, z), n=24); put(g, M['metal'], rbox(.03, .04, .025, .004), MX((0, .07, z)))
    zc(.029, .003, (0, sy, .346), mat=M['lens'], n=28); zc(.024, .003, (0, sy, -.226), mat=M['lens'], n=24)
    put(g, M['metal'], rbox(.03, .025, .04, .005), MX((0, -.06, .5)))
    for sd in (1, -1):
        put(g, M['metal'], cyl(.006, .2, 10), MX((sd * .016, -.07, .6), (X - .08, 0, 0)))
        put(g, M['rubber'], sphere(.009, 10, 8), MX((sd * .016, -.078, .7)))

if KIT:
    build_hand(1, sg('seg_handL')); build_hand(-1, sg('seg_handR')); build_gun()
else:
    build_hips(); build_spine(); build_neck(); build_head()
    build_arm(1, 'L'); build_arm(-1, 'R'); build_leg(1, 'L'); build_leg(-1, 'R'); build_gun()

# ------------------------------------------------------------------ objects, rest pose (for AO), UVs
OBJ = {}
for name, s in SEG.items():
    me = bpy.data.meshes.new(name); s.bm.to_mesh(me); s.bm.free()
    for m in MATS: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob); OBJ[name] = ob
objs = list(OBJ.values())
print('RESULT tris', {n: sum(len(p.vertices) - 2 for p in o.data.polygons) for n, o in OBJ.items()},
      'total', sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons))

def place(name, pos, rz=0., sc=1.):
    m3 = Matrix.Translation(pos) @ Matrix.Rotation(rz, 4, 'Z') @ Matrix.Diagonal((sc, sc, sc, 1))
    OBJ[name].matrix_world = C3 @ m3 @ C3.inverted()
REST = {'seg_hips': (0, .95, 0), 'seg_spine': (0, 1.01, 0), 'seg_neck': (0, 1.51, 0), 'seg_head': (0, 1.675, 0),
        'seg_thighL': (.1, .89, 0), 'seg_thighR': (-.1, .89, 0), 'seg_shinL': (.1, .46, 0), 'seg_shinR': (-.1, .46, 0)}
def rest_pose(gun_pos=(.85, 1.0, .2)):
    if KIT:
        place('seg_handL', Vector((.5, 1, 0))); place('seg_handR', Vector((-.5, 1, 0))); place('seg_gun', Vector((0, 1, .3)), 0, .8); return
    for n, p in REST.items(): place(n, Vector(p))
    for k, sd in (('L', 1), ('R', -1)):
        a = sd * .32; sh = Vector((sd * .21, 1.46, 0))
        place('seg_up' + k, sh, a); place('seg_fore' + k, sh + Matrix.Rotation(a, 3, 'Z') @ Vector((0, -.3, 0)), a)
    place('seg_gun', Vector(gun_pos), 0, .8)
rest_pose()

def sel(obs, active=None):
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = active or obs[0]

for ob in objs:
    ob.data.uv_layers.new(name='UVMap')
    sel([ob]); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=.002)
    bpy.ops.object.mode_set(mode='OBJECT')
sel(objs); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.average_islands_scale()
bpy.ops.object.mode_set(mode='OBJECT')
for name, f in (() if KIT else (('seg_head', 1.9), ('seg_gun', 1.15))):   # more texels for the face and the rifle
    uv = OBJ[name].data.uv_layers['UVMap'].data; a = np.empty(len(uv) * 2, 'f'); uv.foreach_get('uv', a); uv.foreach_set('uv', a * f)
sel(objs); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(margin=.002, rotate=True)
bpy.ops.object.mode_set(mode='OBJECT')

# ------------------------------------------------------------------ bake
scene.render.engine = 'CYCLES'
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'METAL'; prefs.get_devices()
    for dv in prefs.devices: dv.use = True
    scene.cycles.device = 'GPU'
except Exception as e:
    print('GPU not available', e)
w = bpy.data.worlds.new('W'); scene.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1)
w.light_settings.distance = .09
SZ = 512 if FAST else (1024 if KIT else 2048)
scene.render.bake.margin = 4 if FAST else 10
scene.render.bake.use_clear = True

def newimg(name, size, noncolor):
    im = bpy.data.images.new(name, size, size, alpha=False)
    if noncolor: im.colorspace_settings.name = 'Non-Color'
    return im
def bake(img, typ, samples, **kw):
    scene.cycles.samples = samples
    nodes = []
    for m in MATS:
        n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = img; m.node_tree.nodes.active = n; nodes.append((m, n))
    sel(objs); bpy.ops.object.bake(type=typ, **kw)
    for m, n in nodes: m.node_tree.nodes.remove(n)
def px(im):
    a = np.empty(im.size[0] * im.size[1] * 4, 'f'); im.pixels.foreach_get(a); return a.reshape(-1, 4)

i_col = newimg('col', SZ, False); bake(i_col, 'DIFFUSE', 1, pass_filter={'COLOR'})
i_ao = newimg('ao', SZ, True); bake(i_ao, 'AO', 16 if FAST else 96)
i_rough = newimg('rough', SZ, True); bake(i_rough, 'ROUGHNESS', 1)
for m in MATS:
    b = m.node_tree.nodes['Principled BSDF']; v = b.inputs['Metallic'].default_value
    b.inputs['Emission Color'].default_value = (v, v, v, 1); b.inputs['Emission Strength'].default_value = 1
i_met = newimg('met', SZ, True); bake(i_met, 'EMIT', 1)
for m in MATS: m.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0
i_nrm = newimg('nrm', SZ, True); bake(i_nrm, 'NORMAL', 1 if FAST else 4)

col, ao = px(i_col), px(i_ao)
k = (.3 + .7 * ao[:, :1]) ** (1 / 2.2)
alb = col.copy(); alb[:, :3] = np.clip(col[:, :3] * k, 0, 1)
orm = np.ones_like(col); orm[:, 1] = px(i_rough)[:, 0]; orm[:, 2] = px(i_met)[:, 0]

def save_jpg(arr, size, name, noncolor, q, out=None):
    im = newimg('f_' + name, size, noncolor); im.pixels.foreach_set(arr.ravel())
    if out and out != size: im.scale(out, out)
    png = os.path.join(WORK, f"{'kit_' if KIT else ''}{KEY}_{name}.png"); im.filepath_raw = png; im.file_format = 'PNG'; im.save()
    jpg = png[:-4] + '.jpg'
    subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', str(q), png, '--out', jpg], check=True, capture_output=True)
    im2 = bpy.data.images.load(jpg)
    if noncolor: im2.colorspace_settings.name = 'Non-Color'
    return im2
f_alb = save_jpg(alb, SZ, 'albedo', False, 84)
f_nrm = save_jpg(px(i_nrm), SZ, 'normal', True, 80)
f_orm = save_jpg(orm, SZ, 'orm', True, 82, SZ // 4)

fm = bpy.data.materials.new(KEY); fm.use_nodes = True
N, L = fm.node_tree.nodes, fm.node_tree.links; b = N['Principled BSDF']
def tex(im):
    n = N.new('ShaderNodeTexImage'); n.image = im; return n
L.new(tex(f_alb).outputs['Color'], b.inputs['Base Color'])
sc_ = N.new('ShaderNodeSeparateColor'); L.new(tex(f_orm).outputs['Color'], sc_.inputs[0])
L.new(sc_.outputs['Green'], b.inputs['Roughness']); L.new(sc_.outputs['Blue'], b.inputs['Metallic'])
nm = N.new('ShaderNodeNormalMap'); L.new(tex(f_nrm).outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], b.inputs['Normal'])
for ob in objs:
    ob.data.materials.clear(); ob.data.materials.append(fm)
    for p in ob.data.polygons: p.material_index = 0
    while ob.data.color_attributes: ob.data.color_attributes.remove(ob.data.color_attributes[0])

# ------------------------------------------------------------------ preview renders
if PREVIEW and not KIT:
    w.light_settings.distance = 10
    nt = w.node_tree; env = nt.nodes.new('ShaderNodeTexEnvironment')
    env.image = bpy.data.images.load(os.path.join(TEXD, 'sky_midday.hdr'))
    nt.links.new(env.outputs['Color'], nt.nodes['Background'].inputs['Color']); nt.nodes['Background'].inputs['Strength'].default_value = .8
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 3.2
    sun.rotation_euler = (math.radians(50), 0, math.radians(35)); scene.collection.objects.link(sun)
    fl = bpy.data.objects.new('floor', bpy.data.meshes.new('floor')); scene.collection.objects.link(fl)
    bmf = bmesh.new(); bmesh.ops.create_grid(bmf, x_segments=1, y_segments=1, size=4); bmf.to_mesh(fl.data); bmf.free()
    fm2 = bpy.data.materials.new('floor'); fm2.use_nodes = True
    fm2.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.25, .25, .26, 1); fl.data.materials.append(fm2)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); scene.collection.objects.link(cam); scene.camera = cam
    scene.cycles.samples = 24 if FAST else 96; scene.cycles.use_denoising = True
    scene.view_settings.view_transform = 'AgX'
    rest_pose((.55, 1.05, .25))
    def shot(path, eye, tgt, lens, res):
        cam.location = T(*eye); d = T(*tgt) - T(*eye)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler(); cam.data.lens = lens
        scene.render.resolution_x, scene.render.resolution_y = res
        scene.render.filepath = path; bpy.ops.render.render(write_still=True)
    shot(PREVIEW + '_full.png', (1.3, 1.25, 3.6), (0.1, .92, 0), 50, (720, 1000))
    shot(PREVIEW + '_face.png', (.0, 1.68, .55), (0, 1.66, 0), 70, (700, 700))
    for o in (sun, fl, cam): bpy.data.objects.remove(o)

# ------------------------------------------------------------------ export
for ob in objs: ob.matrix_world = Matrix.Identity(4)
sel(objs)
bpy.ops.export_scene.gltf(
    filepath=os.path.join(WORK, 'kit_' + KEY + '.glb') if KIT else os.path.join(OUT, KEY + '.glb'), export_format='GLB', use_selection=True,
    export_image_format='AUTO', export_texcoords=True, export_normals=True, export_tangents=False,
    export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
    export_draco_position_quantization=14, export_draco_normal_quantization=10, export_draco_texcoord_quantization=12,
    export_vertex_color='NONE', export_lights=False, export_cameras=False, export_apply=True, export_yup=True, export_animations=False)
print('RESULT done')
