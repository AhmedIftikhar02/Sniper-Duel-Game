"""
Shared Blender helpers for the Sniper Duel arena builders (build_rooftop.py, build_construction.py).

Positions are written in the game's Three.js space (x right, y up, +z towards the player) and
converted to Blender space by T(). Geometry is merged per material into groups:
  R_*  arena props   -> second UV ("lm") + baked ambient-occlusion atlas
  N_*  arena detail that skips the bake (thin railings, scaffold tubes)
  C_*  city / far props -> per-building tint + height grime in vertex colours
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

M = dict(           # shared materials; arena scripts add their own with M.update(...)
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
R, C, N = 'R', 'C', 'N'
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
        f = .5 + .5 * max(0., min(1., (p.z - GRIME[0]) / 30.))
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


UP = Vector((0, 1, 0))
GRIME = [-32.]            # world height (three y) where facade grime is darkest

# ---------------------------------------------------------------- city blocks (group C)
PALETTE = [(1, 1, 1), (.98, .9, .78), (.95, .84, .76), (.86, .86, .86), (1, .93, .8), (.82, .8, .76), (.93, .88, .82)]

def facade_windows(cx, cz, w, d, top, own, lit_p, ground=-45., win_min=None):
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
        while y > (ground + 19 if win_min is None else win_min) and rows < 8:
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

def building(cx, cz, w, d, top, mat, own=False, lit_p=.08, ground=-45., win_min=None):
    TINT.append(random.choice(PALETTE) if not own else (.93, .9, .86))
    box(C, mat, (cx, (top + ground) / 2, cz), (w, top - ground, d), top=not own, bottom=False)
    facade_windows(cx, cz, w, d, top, own, lit_p, ground, win_min)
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

def bake_ao(objs, name):
    size = 512 if FAST else 2048
    im = bpy.data.images.new(name + '_ao', size, size, alpha=False)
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
    im.filepath_raw = os.path.join(OUT, name + '_ao.jpg'); im.file_format = 'JPEG'
    im.save()
    try:   # re-encode smaller (macOS sips); AO is soft, so quality 80 is plenty
        import subprocess
        subprocess.run(['sips', '-s', 'formatOptions', '80', im.filepath_raw], check=True, capture_output=True)
    except Exception as e:
        print('sips re-encode skipped', e)

def export(name):
    for fname, im in IMG.items():
        if fname.endswith(('_nor.jpg', '_arm.jpg')) and im.size[0] > 512: im.scale(512, 512)
        # touching the pixels makes the exporter re-encode at export_jpeg_quality instead of
        # copying the original (large) source JPEG
        elif fname.endswith('_diff.jpg'): im.scale(*im.size)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(OUT, name + '_arena.glb'), export_format='GLB',
        export_image_format='JPEG', export_jpeg_quality=76, export_texcoords=True,
        # Draco cuts the geometry ~10x; the game loads THREE.DRACOLoader for it
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
        export_draco_position_quantization=16, export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=12, export_draco_color_quantization=8,
        export_normals=True, export_vertex_color='ACTIVE', export_all_vertex_colors=False,
        export_lights=False, export_cameras=False, export_apply=True, export_yup=True)

def sky(fname):
    hdr = bpy.data.images.load(os.path.join(TEXD, fname))
    hdr.scale(512, 256)     # only feeds the blurred image-based lighting, so small is enough
    hdr.filepath_raw = os.path.join(OUT, fname); hdr.file_format = 'HDR'
    hdr.save()

def run(name, sky_src):
    """finalize, bake, export models/<name>_arena.glb, <name>_ao.jpg and <sky_src> (512x256)."""
    objs = finalize()
    print('RESULT objects', {k: len(v) for k, v in objs.items()},
          'tris', sum(len(o.data.polygons) for v in objs.values() for o in v))
    bake_ao(objs[R], name)
    export(name)
    sky(sky_src)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, name + '_arena.blend'))
    print('RESULT done')

