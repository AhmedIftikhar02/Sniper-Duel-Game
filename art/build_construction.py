"""
Builds models/construction_arena.glb (+ construction_ao.jpg, sky_midday.hdr) for Sniper Duel.

Run headless from the repo root:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_construction.py
  (FAST=1 for a quick low-quality bake)

The layout mirrors buildConstruction() in index.html: every piece that has a collider in the
game (ground-floor columns and walls, containers, jersey barriers, block piles, barrels, beams)
sits exactly where the collider is. Everything else is visual dressing.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

GRIME[0] = 0.     # buildings stand on y=0 here, so the grime gradient starts at the ground

M.update(
    dirt=pbr('dirt', 'brown_mud_dry', tile=4.0),
    dirtfar=pbr('dirtfar', 'brown_mud_dry', tile=9.0),
    block=pbr('block', 'concrete_brick_wall_001', tile=1.6),
    plywood=pbr('plywood', 'plywood', tile=2.4),
    galv=pbr('galv', color=(.55, .57, .58), rough=.35, metal=.85, nor='rusty_metal_02', nor_strength=.3),
    crane=pbr('crane', color=(.86, .58, .04), rough=.5, metal=.3, nor='rusty_metal_02', nor_strength=.3),
    cont_blue=pbr('cont_blue', color=(.09, .23, .4), rough=.55, metal=.35, nor='corrugated_iron', tile=1.2),
    cont_red=pbr('cont_red', color=(.42, .11, .06), rough=.55, metal=.35, nor='corrugated_iron', tile=1.2),
    barrel=pbr('barrel', color=(.05, .18, .45), rough=.45, metal=.5, nor='rusty_metal_02', nor_strength=.5),
    leaves=pbr('leaves', color=(.2, .32, .11), rough=.85, nor='brown_mud_dry', nor_strength=.7, tile=1.5),
    bark=pbr('bark', color=(.24, .18, .12), rough=.9, nor='weathered_planks', tile=1.),
    hoarding=pbr('hoarding', color=(.5, .52, .5), rough=.45, metal=.6, nor='corrugated_iron', tile=1.5),
    orange=pbr('orange', color=(.8, .33, .05), rough=.5, metal=.2),
)
BZ = -27.          # unfinished building centre (z)

# ---------------------------------------------------------------- small helpers
def prism(g, m, cx, cz, profile, z0, z1):
    """extrude a (x, y) profile along z between z0 and z1."""
    n = len(profile)
    a = [(cx + x, y, cz + z0) for x, y in profile]
    b = [(cx + x, y, cz + z1) for x, y in profile]
    poly(g, m, a, (0, 0, -1)); poly(g, m, b, (0, 0, 1))
    mx = sum(p[0] for p in profile) / n; my = sum(p[1] for p in profile) / n
    for i in range(n):
        j = (i + 1) % n
        if profile[i][1] < .001 and profile[j][1] < .001: continue    # sits on the ground
        ex, ey = (profile[i][0] + profile[j][0]) / 2 - mx, (profile[i][1] + profile[j][1]) / 2 - my
        poly(g, m, [a[i], a[j], b[j], b[i]], (ex, ey, 0))

def blob(g, m, c, r, sy=1., jitter=.18, sub=1):
    """irregular ball (tree canopy, gravel)"""
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=sub, radius=1.)
    verts = []
    for v in tmp.verts:
        k = 1 + random.uniform(-jitter, jitter)
        verts.append((c[0] + v.co.x * r * k, c[1] + v.co.z * r * sy * k, c[2] + v.co.y * r * k))
    idx = {v: i for i, v in enumerate(tmp.verts)}
    faces = [[idx[v] for v in f.verts] for f in tmp.faces]
    tmp.free()
    add(g, m, verts, faces, smooth=True)

def mound(g, m, cx, cz, R, H, rings=6, seg=18):
    verts = [(cx, H, cz)]
    for i in range(1, rings + 1):
        r = R * i / rings
        h = H * (1 - (r / R) ** 2) ** .8
        for k in range(seg):
            a = 2 * math.pi * k / seg
            j = 1 + random.uniform(-.08, .08)
            verts.append((cx + math.cos(a) * r * j, h, cz + math.sin(a) * r * j))
    faces = [(0, 1 + (k + 1) % seg, 1 + k) for k in range(seg)]
    for i in range(rings - 1):
        o, p = 1 + i * seg, 1 + (i + 1) * seg
        for k in range(seg):
            faces.append((o + k, o + (k + 1) % seg, p + (k + 1) % seg, p + k))
    add(g, m, verts, faces, smooth=True)

def hip_roof(g, cx, cz, ex, ez, ye, ya):
    E = [(cx - ex, ye, cz - ez), (cx + ex, ye, cz - ez), (cx + ex, ye, cz + ez), (cx - ex, ye, cz + ez)]
    for i in range(4):
        a, b = E[i], E[(i + 1) % 4]
        mid = Vector(((a[0] + b[0]) / 2 - cx, .6, (a[2] + b[2]) / 2 - cz))
        poly(g, M['corr'], [a, b, (cx, ya, cz)], mid, double=True)

# ---------------------------------------------------------------- ground (R near, C far)
def ground():
    x0, x1, z0, z1 = -14, 14, -24, 22
    poly(R, M['dirt'], [(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)], UP)
    F = 220
    for (a, b, c, d) in [(-F, x0, -F, F), (x1, F, -F, F), (x0, x1, -F, z0), (x0, x1, z1, F)]:
        poly(C, M['dirt'], [(a, 0, c), (b, 0, c), (b, 0, d), (a, 0, d)], UP)
    # concrete slab strip along the lane
    box(R, M['floor'], (0, .03, 0), (8, .06, 32))
    # tyre ruts and darker damp patches
    for (x, z, w, d) in [(-10.5, 0, .45, 30), (-12.2, 0, .45, 30), (10.8, -2, .45, 26), (3.5, 18.5, 5, 2.2), (-3, -19.6, 4, 2.5)]:
        poly(R, M['tar'], [(x - w / 2, .004, z - d / 2), (x + w / 2, .004, z - d / 2), (x + w / 2, .004, z + d / 2), (x - w / 2, .004, z + d / 2)], UP) if w < 1 else None
    mound(R, M['dirt'], 10.5, -2.5, 2.3, 1.1)
    mound(R, M['dirt'], -11.6, 1.0, 1.9, .9)

# ---------------------------------------------------------------- unfinished concrete frame (R)
def rebar_cage(x, y, z, h=1.3):
    for a, b in [(-.15, -.15), (.15, -.15), (-.15, .15), (.15, .15)]:
        tube(R, M['rust'], (x + a, y, z + b), (x + a, y + h, z + b), .016, 5, caps=False)
    for k in range(3):
        yy = y + .25 + k * .4
        for (p, q) in [((-.17, -.17), (.17, -.17)), ((.17, -.17), (.17, .17)), ((.17, .17), (-.17, .17)), ((-.17, .17), (-.17, -.17))]:
            beam(R, M['rust'], (x + p[0], yy, z + p[1]), (x + q[0], yy, z + q[1]), .012)

def unfinished():
    xs, zs = [-8, -4, 0, 4, 8], [-4, 0, 4]
    for f in range(3):
        y = f * 3.4
        w, cx = (12, -2.5) if f == 2 else (17, 0)
        for ix, x in enumerate(xs):
            for z in zs:
                if f == 2 and ix == 4: continue
                box(R, M['conc'], (x, y + 1.55, BZ + z), (.5, 3.1, .5))
        box(R, M['conc'], (cx, y + 3.25, BZ), (w, .3, 9))
        for z in zs:            # drop beams
            box(R, M['conc'], (cx, y + 2.93, BZ + z), (w - .1, .35, .35))
        for x in xs:
            if cx - w / 2 < x < cx + w / 2:
                box(R, M['conc'], (x, y + 2.93, BZ), (.35, .35, 8.9))
    # block infill walls (the ground-floor ones are colliders in the game)
    box(R, M['block'], (-6, 1.55, BZ + 4), (4, 3.1, .25))
    box(R, M['block'], (6, .8, BZ + 4), (4, 1.6, .25))
    box(R, M['block'], (2, 4.95, BZ + 4), (4, 3.1, .25))
    box(R, M['block'], (-2, 1.55, BZ - 4), (4, 3.1, .25))
    box(R, M['block'], (-6, 4.95, BZ - 4), (4, 1.4, .25))
    # starter bars waiting for the next floor
    for x in (-8, -4, 0):
        for z in (-4, 0, 4):
            rebar_cage(x, 10.4, BZ + z)
    for z in (-4, 0, 4):
        rebar_cage(4, 9.9, BZ + z, 1.6)
        rebar_cage(8, 6.95, BZ + z)
    # column formwork on two of them
    for x, z in [(-8, -4), (-4, -4)]:
        for (a, b, ww, dd) in [(0, -.33, .72, .04), (0, .33, .72, .04), (-.33, 0, .04, .62), (.33, 0, .04, .62)]:
            box(R, M['plywood'], (x + a, 11.0, BZ + z + b), (ww, 1.2, dd))
    # stacked blocks and a cement bag pile on the slabs
    for i in range(3):
        for k in range(4 - i):
            box(R, M['block'], (-6 + k * .41 + i * .2, 3.6 + i * .2, BZ - 2), (.39, .19, .19))
    for i in range(5):
        box(R, M['plywood'], (1.5 + (i % 3) * .5, 7.05 + (i // 3) * .14, BZ + 2), (.45, .13, .65))

# ---------------------------------------------------------------- scaffold (tubes N, boards R)
def scaffold():
    G = M['galv']; za, zb = -21.2, -22.4
    for x in range(-9, 10, 2):
        for z in (za, zb):
            tube(N, G, (x, 0, z), (x, 10.5, z), .024, 6, caps=False)
            box(N, G, (x, .01, z), (.15, .02, .15))
    for y in (1, 4, 7, 10):
        for z in (za, zb):
            tube(N, G, (-9, y, z), (9, y, z), .024, 6, caps=False)
        for x in range(-9, 10, 2):
            tube(N, G, (x, y, za), (x, y, zb), .022, 6, caps=False)
    for lift, (y0, y1) in enumerate([(1, 4), (4, 7), (7, 10)]):
        for x in range(-9, 9, 2):
            if (x // 2 + lift) % 2: tube(N, G, (x, y0, za), (x + 2, y1, za), .02, 6, caps=False)
            else: tube(N, G, (x, y1, za), (x + 2, y0, za), .02, 6, caps=False)
    for y in (4, 7, 10):     # guard rails
        tube(N, G, (-9, y + 1, za), (9, y + 1, za), .022, 6, caps=False)
    for y in (1.05, 4.05, 7.05):
        for k in range(5):
            box(R, M['wood'], (0, y, -21.8 - .46 + k * .23), (18, .05, .21))
        box(R, M['wood'], (0, y + .1, za + .05), (18, .15, .03))     # toe board

# ---------------------------------------------------------------- tower crane (N)
def crane(cx, cz):
    Y = M['crane']
    box(C, M['conc'], (cx, .5, cz), (4.5, 1, 4.5))
    s, top = .8, 42.
    P = [(-s, -s), (s, -s), (s, s), (-s, s)]
    for a, b in P:
        beam(N, Y, (cx + a, 1, cz + b), (cx + a, top, cz + b), .14)
    y = 1.
    while y < top - .1:
        ny = min(top, y + 1.6)
        for i in range(4):
            a, b = P[i], P[(i + 1) % 4]
            beam(N, Y, (cx + a[0], ny, cz + a[1]), (cx + b[0], ny, cz + b[1]), .07)
            beam(N, Y, (cx + a[0], y, cz + a[1]), (cx + b[0], ny, cz + b[1]), .06)
        y = ny
    box(N, M['dark'], (cx, top + .5, cz), (2.2, 1, 2.2))
    box(N, Y, (cx + 1.6, top + .2, cz + 1.3), (1.4, 1.8, 1.3))             # cab
    box(N, M['glass'], (cx + 1.6, top + .5, cz + 1.96), (1.2, .9, .02))
    # jib (triangle lattice) towards -x, counter-jib towards +x
    yb, yt, hw = top + 1.1, top + 2.6, .6
    def lattice(x0, x1, tri=True):
        tops = [(yt, 0)] if tri else []
        for z in (-hw, hw): beam(N, Y, (cx + x0, yb, cz + z), (cx + x1, yb, cz + z), .1)
        if tri: beam(N, Y, (cx + x0, yt, cz), (cx + x1, yt, cz), .1)
        n = int(abs(x1 - x0) / 1.8)
        for i in range(n):
            xa = x0 + (x1 - x0) * i / n; xb = x0 + (x1 - x0) * (i + 1) / n
            beam(N, Y, (cx + xb, yb, cz - hw), (cx + xb, yb, cz + hw), .06)
            if tri:
                for z in (-hw, hw):
                    beam(N, Y, (cx + xa, yb, cz + z), (cx + xb, yt, cz), .05)
                    beam(N, Y, (cx + xb, yb, cz + z), (cx + xb, yt, cz), .05)
    lattice(-1, -29)
    lattice(1, 12, tri=False)
    box(N, M['galv'], (cx + 6.5, yb + .05, cz), (11, .05, 1.1))             # walkway
    for i in range(4):
        box(N, M['conc'], (cx + 10.2 + i * .55, yb - 1.2, cz), (.5, 2.2, 2.0))  # counterweights
    # A-frame and pendants
    for z in (-hw, hw):
        beam(N, Y, (cx - .8, yb, cz + z), (cx, top + 7.5, cz), .12)
        beam(N, Y, (cx + .8, yb, cz + z), (cx, top + 7.5, cz), .12)
    tube(N, M['dark'], (cx, top + 7.5, cz), (cx - 20, yt, cz), .03, 5)
    tube(N, M['dark'], (cx, top + 7.5, cz), (cx + 12, yb, cz), .03, 5)
    # trolley, cable and hook with a load of rebar
    box(N, M['dark'], (cx - 20, yb - .3, cz), (1.2, .5, 1.3))
    for z in (-.12, .12):
        tube(N, M['dark'], (cx - 20, yb - .5, cz + z), (cx - 20, 21.2, cz + z), .02, 4, caps=False)
    box(N, Y, (cx - 20, 20.7, cz), (.7, .9, .5))
    for i in range(5):
        tube(N, M['rust'], (cx - 22.5, 18.2 + i * .05, cz - .2 + i * .1), (cx - 17.5, 18.2 + i * .05, cz - .2 + i * .1), .03, 5)
    for x in (-21.5, -18.5):
        tube(N, M['dark'], (cx - 20, 20.3, cz), (cx + x, 18.3, cz), .012, 4, caps=False)

# ---------------------------------------------------------------- containers, barriers, props (R)
def container(cx, y0, cz, mat, door=1):
    W, H, D = 2.45, 2.6, 6.
    box(R, mat, (cx, y0 + H / 2, cz), (W - .04, H - .06, D - .04))
    for sx in (-1, 1):
        for i in range(19):
            box(R, mat, (cx + sx * (W / 2 - .005), y0 + H / 2, cz - 2.7 + i * .3), (.05, H - .3, .13))
        for y in (y0 + .08, y0 + H - .08):
            box(R, mat, (cx + sx * (W / 2 - .06), y, cz), (.12, .16, D))
    for sz in (-1, 1):
        for y in (y0 + .08, y0 + H - .08):
            box(R, mat, (cx, y, cz + sz * (D / 2 - .06)), (W, .16, .12))
        for sx in (-1, 1):
            box(R, mat, (cx + sx * (W / 2 - .08), y0 + H / 2, cz + sz * (D / 2 - .08)), (.16, H, .16))
            for y in (y0 + .09, y0 + H - .09):
                box(R, M['dark'], (cx + sx * (W / 2 - .09), y, cz + sz * (D / 2 - .09)), (.19, .19, .19))
    zd = cz + door * (D / 2 + .01)
    box(R, M['dark'], (cx, y0 + H / 2, zd), (.03, H - .4, .02))       # door gap
    for x in (-.85, -.35, .35, .85):
        tube(R, M['galv'], (cx + x, y0 + .25, zd + door * .04), (cx + x, y0 + H - .25, zd + door * .04), .02, 6)
        box(R, M['galv'], (cx + x + .08, y0 + 1.25, zd + door * .06), (.18, .04, .04))

def jersey(x, z):
    prof = [(-.3, 0), (.3, 0), (.12, .3), (.1, .8), (-.1, .8), (-.12, .3)]
    prism(R, M['conc'], x, z, prof, -1, 1)

def block_pile(x, z):
    for i in range(3):
        for k in range(3 - i):
            box(R, M['block'], (x + (k - 1 + i * .5) * .82, .2 + i * .4, z), (.8, .4, .4))

def barrel(x, z):
    cyl(R, M['barrel'], (x, .45, z), .3, .9, 20)
    for y in (.3, .6):
        cyl(R, M['barrel'], (x, y, z), .31, .035, 20, caps=False)
    cyl(R, M['dark'], (x, .905, z), .26, .01, 16)

def watchpost(x, z, s):
    box(R, M['block'], (x, 1.3, z), (2.8, 2.6, 2.8))
    box(R, M['conc'], (x, 2.69, z), (3.2, .18, 3.2))
    box(R, M['door'], (x + s * 1.405, 1.05, z), (.04, 2.0, .95))
    y0, y1 = 2.78, 4.9
    posts = [(x + a * 1.4, z + b * 1.4) for a in (-1, 1) for b in (-1, 1)]
    for (px, pz) in posts:
        box(R, M['wood'], (px, (y0 + y1) / 2, pz), (.14, y1 - y0, .14))
    for (a, b) in [(0, 1), (2, 3), (0, 2), (1, 3)]:
        p, q = posts[a], posts[b]
        beam(R, M['wood'], (p[0], y1 + .07, p[1]), (q[0], y1 + .07, q[1]), .16)
        for row in range(3):
            beam(R, M['wood'], (p[0], y0 + .25 + row * .2, p[1]), (q[0], y0 + .25 + row * .2, q[1]), .03, .16)
    hip_roof(R, x, z, 1.9, 1.9, y1 + .15, y1 + .85)
    lx = x - s * 1.55       # ladder
    for k in (-.25, .25):
        beam(R, M['iron'], (lx, 0, z + k), (lx, y0 + 1, z + k), .05)
    for i in range(1, 11):
        tube(R, M['iron'], (lx, i * .3, z - .25), (lx, i * .3, z + .25), .015, 5)

def mixer(x, z):
    box(R, M['iron'], (x, .45, z), (1.6, .1, .8))
    for k in (-.5, .5):
        cyl(R, M['dark'], (x + k, .3, z + .45), .3, .12, 14, Rm=rot(rx=math.pi / 2))
    cyl(R, M['orange'], (x, 1.15, z), .55, 1.0, 18, Rm=rot(rz=-.6), r2=.32)
    box(R, M['orange'], (x + .55, .85, z), (.35, .6, .5))

def rebar_bundle():
    for i in range(6):
        tube(R, M['rust'], (3.1, .05 + i * .03, 3.6 + i * .06), (8.1, .05 + i * .03, 3.6 + i * .06), .025, 6)

def beams():
    for i in range(4):
        box(R, M['wood'], (-5.4, .09 + (i >> 1) * .18, -3 + (i & 1) * .27), (3.6, .18, .25))

def pallet_blocks(x, z):
    box(R, M['wood'], (x, .07, z), (1.2, .14, 1.0))
    for row in range(4):
        for i in range(3):
            for k in range(2):
                box(R, M['block'], (x - .4 + i * .4, .24 + row * .2, z - .22 + k * .44), (.39, .19, .4))

def props():
    container(-7.4, 0, 7.5, M['cont_blue'], 1)
    container(7.4, 0, -7.5, M['cont_red'], -1)
    container(-7.6, 2.6, 7.2, M['cont_red'], 1)
    for x, z in [(-4.8, 2), (4.8, -2), (-4.8, -6), (4.8, 6)]: jersey(x, z)
    block_pile(5.2, 11.4); block_pile(-5.2, -11.4)
    for x, z in [(-5.6, -9), (-5, -9.6), (5.6, 9), (5, 9.6), (-6.2, 12.6)]: barrel(x, z)
    rebar_bundle(); beams()
    # outside the 19 m orbit of the menu camera so they never block the arena preview
    watchpost(-22, -12, 1); watchpost(22.5, 2, -1)
    mixer(-6.5, -18.8)
    pallet_blocks(5.8, -18.6); pallet_blocks(7.3, -18.6)

# ---------------------------------------------------------------- site fence, trees, town (C)
def fence():
    H = 2.4
    for (x0, z0, x1, z1) in [(-30, -40, 30, -40), (-30, 40, 30, 40), (-30, -40, -30, 40), (30, -40, 30, 40)]:
        a, b = Vector((x0, 0, z0)), Vector((x1, 0, z1))
        L = (b - a).length; d = (b - a).normalized(); n = UP.cross(d)
        mid = (a + b) / 2
        box(C, M['hoarding'], (mid.x, H / 2 + .05, mid.z), (abs(d.x) * L + abs(d.z) * .03, H, abs(d.z) * L + abs(d.x) * .03))
        k = 0.
        while k <= L:
            p = a + d * k
            box(C, M['galv'], (p.x, H / 2 + .1, p.z), (.08, H + .2, .08))
            k += 2.4
    # gate on the far side
    box(C, M['galv'], (14, 1.3, -40.05), (6, 2.6, .05))

def trees():
    n = 0
    for i in range(400):
        if n >= 34: break
        a = random.uniform(0, 2 * math.pi); r = random.uniform(33, 75)
        x, z = math.cos(a) * r, math.sin(a) * r
        if abs(x) < 33 and abs(z) < 43: continue
        if z < -30 and abs(x) < 40: continue      # keep the crane and building skyline clear
        h = random.uniform(4.5, 8.)
        TINT.append((random.uniform(.85, 1.1), random.uniform(.9, 1.1), random.uniform(.8, 1.)))
        cyl(C, M['bark'], (x, h / 2, z), .18, h, 7, r2=.1)
        for k in range(random.randint(4, 6)):
            blob(C, M['leaves'], (x + random.uniform(-1.3, 1.3), h + random.uniform(-.8, 1.4), z + random.uniform(-1.3, 1.3)),
                 random.uniform(1.4, 2.3), sy=.8)
        TINT.pop(); n += 1

def town():
    cell = 22
    for gx in range(-7, 8):
        for gz in range(-7, 8):
            cx, cz = gx * cell + random.uniform(-2, 2), gz * cell + random.uniform(-2, 2)
            dist = math.hypot(cx, cz)
            if dist < 80 or dist > 140 or random.random() < .25: continue
            w, d = random.uniform(10, 16), random.uniform(10, 16)
            top = random.uniform(7, 19)
            if random.random() < .15: top = random.uniform(22, 32)
            mat = M['facade1'] if random.random() < .6 else M['facade2']
            building(cx, cz, w, d, top, mat, lit_p=0., ground=0., win_min=1.)

ground(); unfinished(); scaffold(); crane(18, -46); props()
fence(); trees(); town()
run('construction', 'sky_midday.hdr')
