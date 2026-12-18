"""
Builds models/rooftop_arena.glb (+ rooftop_ao.jpg, sky_sunset.hdr) for Sniper Duel.

Run headless from the repo root:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_rooftop.py
  (FAST=1 for a quick low-quality bake)

The layout mirrors buildRooftop() in index.html, so the visual meshes sit exactly on the
game's invisible colliders. Shared helpers live in common.py.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

# ---------------------------------------------------------------- the rooftop (group R)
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

# ---------------------------------------------------------------- surrounding city (group C)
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

build_rooftop()
build_city()
run('rooftop', 'sky_sunset.hdr')
