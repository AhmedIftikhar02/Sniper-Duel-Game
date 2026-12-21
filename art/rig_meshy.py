"""
Turns a Meshy image-to-3D character (one fused mesh, rifle in hand) into a Sniper Duel operator.

  1. cuts the held rifle and the hands out of the mesh
  2. scales and places the body on the game's skeleton (head joint at 1.675 m)
  3. adds the gloved hands and the rifle from art/build_characters.py (KIT=1 build)
  4. weights every vertex to the game's bones (seg_hips, seg_spine, seg_neck, seg_head,
     seg_upL/R, seg_foreL/R, seg_thighL/R, seg_shinL/R) and stores, per bone, the bind
     matrix that maps the mesh into that bone's space (node extras "bind")
  5. shrinks it (decimate, smaller textures, Draco) and exports models/<key>.glb

The game skins the mesh with its own procedural bone groups, so poses, arm IK and hit zones
keep working. Usage:
  Blender --background --factory-startup --python art/rig_meshy.py -- SRC.glb KIT.glb OUT.glb [PREVIEW_PREFIX]
"""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix

A = sys.argv[sys.argv.index('--') + 1:]
SRC, KITF, OUTF = A[:3]
PREVIEW = A[3] if len(A) > 3 else None
TARGET_TRIS = 36000

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def import_glb(p):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=p)
    return [o for o in bpy.data.objects if o not in before]

body = [o for o in import_glb(SRC) if o.type == 'MESH'][0]
body.data.transform(body.matrix_world); body.matrix_world = Matrix.Identity(4)
body.name = 'operator'

# ------------------------------------------------------------------ source-space guesses (Blender coords of the Meshy file)
# Both Meshy files share the reference image's framing: body centred at x=-0.12, height 1.9 m.
G = dict(shR=(-.357, .14, .60), elR=(-.49, .12, .38), wrR=(-.33, -.10, .36),
         shL=(.105, .15, .60), elL=(.126, .08, .23), wrL=(.09, -.084, .12),
         hipR=(-.215, .13, -.03), knR=(-.31, .06, -.40), anR=(-.36, .14, -.80),
         hipL=(-.015, .13, -.03), knL=(.06, .06, -.40), anL=(.11, .14, -.80))
# held rifle as capsules (a, b, radius at a, radius at b): barrel, receiver, stock, scope, mounts
RIFLE = [((.53, -.287, -.275), (.12, -.21, .075), .03, .045), ((.12, -.21, .075), (-.12, -.145, .27), .055, .065),
         ((-.12, -.145, .27), (-.49, -.06, .58), .065, .06), ((-.2, -.11, .36), (-.48, -.06, .48), .055, .055),
         ((.22, -.21, .12), (-.16, -.10, .445), .045, .045), ((.15, -.21, .07), (-.13, -.13, .36), .05, .05)]
CX, CY, S = -.12, .12, 1.675 / (.81 + .95)

def verts_np(me):
    a = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', a); return a.reshape(-1, 3)
def seg_dist(P, a, b):
    a = np.asarray(a, 'f'); b = np.asarray(b, 'f'); ab = b - a
    t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1), t
def delete_where(mask):
    bm = bmesh.new(); bm.from_mesh(body.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(mask)[0]], context='VERTS')
    bm.to_mesh(body.data); bm.free()

# merge UV-seam duplicates so the skin weights stay continuous
bm = bmesh.new(); bm.from_mesh(body.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.to_mesh(body.data); bm.free()

# 1. rifle: everything within a tapered tube around its axis (scope/magazine make it fatter mid-way)
V = verts_np(body.data)
# per-model nudge: the Desert/Ranger file holds the rifle ~4 cm closer to the body
DY, DR = (float(x) for x in os.environ.get('RIFLE_ADJ', '0,0').split(','))
RIFLE = [((a[0], a[1] + DY, a[2]), (b[0], b[1] + DY, b[2]), ra + (DR if i != 1 else 0), rb + (DR if i != 1 else 0))
         for i, (a, b, ra, rb) in enumerate(RIFLE)]
kill = np.zeros(len(V), bool)
for a, b, ra, rb in RIFLE:
    d, t = seg_dist(V, a, b); kill |= d < ra + (rb - ra) * t
delete_where(kill)

def refine(g, rads=(.07, .06, .05)):
    V = verts_np(body.data); c = np.array(g, 'f')
    for rr in rads:
        m = np.linalg.norm(V - c, axis=1) < rr
        if m.sum() < 30: break
        c = V[m].mean(0)
    return c
J = {k: np.array(v, 'f') for k, v in G.items()}
for k in ('elR', 'elL', 'knR', 'knL', 'anR', 'anL'): J[k] = refine(G[k])

# 2. hands: beyond the wrist along the forearm
V = verts_np(body.data); kill = np.zeros(len(V), bool)
for s in 'RL':
    el, wr = J['el' + s], J['wr' + s]; dv = (wr - el) / np.linalg.norm(wr - el)
    along = (V - wr) @ dv; perp = np.linalg.norm((V - wr) - along[:, None] * dv, axis=1)
    kill |= (along > -.005) & (along < .2) & (perp < .065)
delete_where(kill)

# drop loose bits left by the cuts
bm = bmesh.new(); bm.from_mesh(body.data); bm.verts.ensure_lookup_table(); seen = set(); small = []
for v in bm.verts:
    if v.index in seen: continue
    st = [v]; seen.add(v.index); comp = []
    while st:
        x = st.pop(); comp.append(x)
        for e in x.link_edges:
            o = e.other_vert(x)
            if o.index not in seen: seen.add(o.index); st.append(o)
    if len(comp) < 400: small += comp
bmesh.ops.delete(bm, geom=small, context='VERTS'); bm.to_mesh(body.data); bm.free()

# 3. into game space (Blender coords whose glTF export is the game's Three.js space)
MS = Matrix.Diagonal((S, S, S, 1)) @ Matrix.Translation((-CX, -CY, .95))
body.data.transform(MS)
def three(v):
    b = MS @ Vector(v); return Vector((b.x, b.z, -b.y))
def blender(p): return Vector((p.x, -p.z, p.y))
JT = {k: three(v) for k, v in J.items()}

# decimate
tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
if tris > TARGET_TRIS:
    md = body.modifiers.new('dec', 'DECIMATE'); md.ratio = TARGET_TRIS / tris; md.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = body; bpy.ops.object.modifier_apply(modifier='dec')

# ------------------------------------------------------------------ bones (Three.js space)
def rot_to(d):   # rotation taking the bone's rest axis (-y) onto d
    return Vector((0, -1, 0)).rotation_difference(d.normalized()).to_matrix().to_4x4()
B = {}   # name -> (joint, R, axis scale, weight segment a, b, radius, penalty)
for n, y in (('seg_hips', .95), ('seg_spine', 1.01), ('seg_neck', 1.51), ('seg_head', 1.675)):
    B[n] = [Vector((0, y, 0)), Matrix.Identity(4), 1.]
seg = dict(seg_hips=((0, .84, 0), (0, 1.0, 0), .14, 0), seg_spine=((0, 1.03, .0), (0, 1.43, 0), .15, 0),
           seg_neck=((0, 1.49, .01), (0, 1.6, .02), .045, 0), seg_head=((0, 1.63, .03), (0, 1.76, .01), .08, 0))
legs = {}
for s, k in (('L', 'L'), ('R', 'R')):
    sh, el, wr = three(G['sh' + s]), JT['el' + s], JT['wr' + s]
    B['seg_up' + k] = [sh, rot_to(el - sh), (el - sh).length / .3]
    B['seg_fore' + k] = [el, rot_to(wr - el), (wr - el).length / .215]
    seg['seg_up' + k] = (sh, el, .05, .025); seg['seg_fore' + k] = (el, wr, .04, .025)
    hp, kn, an = three(G['hip' + s]), JT['kn' + s], JT['an' + s]
    B['seg_thigh' + k] = [hp, rot_to(kn - hp), 1.]; B['seg_shin' + k] = [kn, rot_to(an - kn), 1.]
    seg['seg_thigh' + k] = (hp, kn, .075, .01); seg['seg_shin' + k] = (kn, an + Vector((0, -.06, .06)), .06, .01)
    legs[k] = round((kn - hp).length, 4)
NAMES = list(B)
def bone_mat(n):
    j, R, k = B[n]; return Matrix.Translation(j) @ R @ Matrix.Diagonal((1, k, 1, 1))

# ------------------------------------------------------------------ kit: gloved hands (forearm space) + rifle
kit = import_glb(KITF)
kobj = {o.name.split('.')[0]: o for o in kit if o.type == 'MESH'}
C3 = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
for k in 'LR':
    h = kobj['seg_hand' + k]; h.data.transform(h.matrix_world); h.matrix_world = Matrix.Identity(4)
    h.data.transform(C3 @ bone_mat('seg_fore' + k) @ C3.inverted())
    vg = h.vertex_groups.new(name='seg_fore' + k); vg.add(range(len(h.data.vertices)), 1., 'REPLACE')
gun = kobj['seg_gun']; gun.data.transform(gun.matrix_world); gun.matrix_world = Matrix.Identity(4); gun.parent = None

# ------------------------------------------------------------------ skin weights
V = verts_np(body.data); P = np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1)
D = np.stack([np.maximum(0, seg_dist(P, tuple(a), tuple(b))[0] - r) + pen for (a, b, r, pen) in (seg[n] for n in NAMES)], 1)
W = np.exp(-((D - D.min(1, keepdims=True)) / .028) ** 2)
W[W < np.sort(W, 1)[:, -3:-2]] = 0
W /= W.sum(1, keepdims=True)
for i, n in enumerate(NAMES):
    vg = body.vertex_groups.new(name=n); idx = np.nonzero(W[:, i] > .01)[0]
    for v in idx: vg.add([int(v)], float(W[v, i]), 'REPLACE')

# join hands into the body (second material = kit atlas)
extra = [o.name for o in kit if o.type != 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in (body, kobj['seg_handL'], kobj['seg_handR']): o.select_set(True)
bpy.context.view_layer.objects.active = body; bpy.ops.object.join()
for nm in extra:
    if nm in bpy.data.objects: bpy.data.objects.remove(bpy.data.objects[nm])

# armature (bone orientation is irrelevant: the game uses the "bind" matrices below)
arm = bpy.data.armatures.new('rig'); rig = bpy.data.objects.new('rig', arm); scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
for n in NAMES:
    j, R, _ = B[n]; e = arm.edit_bones.new(n); e.head = blender(j); e.tail = blender(j + (R.to_3x3() @ Vector((0, -.1, 0))))
bpy.ops.object.mode_set(mode='OBJECT')
body.parent = rig; md = body.modifiers.new('rig', 'ARMATURE'); md.object = rig

def col_major(M): return [round(M[r][c], 6) for c in range(4) for r in range(4)]
body['bind'] = json.dumps({n: col_major(bone_mat(n).inverted()) for n in NAMES})
body['legs'] = json.dumps(legs)

# textures: keep colour at 2048, shrink normal and roughness/metal
for im in bpy.data.images:
    if im.size[0] == 0: continue
    users = [n for m in bpy.data.materials if m.use_nodes for n in m.node_tree.nodes if getattr(n, 'image', None) == im]
    if not users: continue
    if im.size[0] >= 2048:
        isnorm = any(l.to_node.type == 'NORMAL_MAP' for n in users for l in n.outputs['Color'].links)
        isbase = any(l.to_socket.name == 'Base Color' for n in users for l in n.outputs['Color'].links)
        if not isbase: im.scale(1024, 1024) if isnorm else im.scale(512, 512)
        else: im.scale(*im.size)   # force a JPEG re-encode at the export quality

if PREVIEW:
    sc = scene; cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2.0
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[1].default_value = 4
    sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = sc.render.resolution_y = 800
    for name, loc, rot in (('front', (0, -4, .95), (math.pi / 2, 0, 0)), ('side', (4, 0, .95), (math.pi / 2, 0, math.pi / 2))):
        cam.location = loc; cam.rotation_euler = rot; sc.render.filepath = f'{PREVIEW}_{name}.png'; bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)

bpy.ops.object.select_all(action='DESELECT')
for o in (rig, body, gun): o.select_set(True)
bpy.ops.export_scene.gltf(
    filepath=OUTF, export_format='GLB', use_selection=True, export_extras=True, export_skins=True,
    export_image_format='JPEG', export_jpeg_quality=80, export_texcoords=True, export_normals=True, export_tangents=False,
    export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
    export_draco_position_quantization=14, export_draco_normal_quantization=10, export_draco_texcoord_quantization=12,
    export_vertex_color='NONE', export_lights=False, export_cameras=False, export_apply=False, export_yup=True, export_animations=False)
print('RESULT', OUTF, os.path.getsize(OUTF), 'tris', sum(len(p.vertices) - 2 for p in body.data.polygons), 'legs', legs,
      'joints', {k: [round(x, 3) for x in v] for k, v in JT.items()})
