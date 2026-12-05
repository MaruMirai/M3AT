"""Cylinder armour onto the V2 body.  blender -b Models/v2body.blend --python build.py -- <orig.blend> <old_bones.json> <out.blend> [opts json]
Plates (every island but the zero-offset body copy) moved from the old rig's bones onto V2's (each bone's head, aim and
length); the body copy replaced by V2's own Body faces pushed out (bulkier on the limbs), with faces the plates hide
taken out."""
import bpy, bmesh, json, math, sys
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index('--') + 1:]
ORIG, OLDB, OUT = a[:3]
OPT = json.loads(a[3]) if len(a) > 3 else {}
S = 0.50559 / 11.9392          # rig units -> cells (spine's head)
# Underlayer push-out, rig units, by the vertex's leading bone family (Shell is 0.30).
OFF = OPT.get('off', {'torso': 0.30, 'neck': 0.40, 'upper_arm': 0.80, 'forearm': 0.75, 'hand': 0.20,
                      'thigh': 0.80, 'shin': 0.75, 'foot': 0.15, 'toe': 0.12})
CLEAR = OPT.get('clear', 0.20)   # least gap from the underlayer to a limb plate's inside, rig units
COVER_REACH = OPT.get('cover_reach', 3.0)
FALL = OPT.get('fall', 0.8)

rig = bpy.data.objects['metarig']
body = bpy.data.objects['Body']
for o in bpy.context.view_layer.objects:
    o.select_set(False)
for pb in rig.pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
bpy.context.view_layer.update()

# ------------------------------------------------------------------ plates
with bpy.data.libraries.load(ORIG, link=False) as (src, dst):
    dst.objects = ['Cylinder']
arm = dst.objects[0]
arm.name = 'Cylinder_old'
me = arm.data
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
lab = [-1] * len(bm.faces); isl = []
for f in bm.faces:
    if lab[f.index] >= 0: continue
    st = [f]; lab[f.index] = len(isl); comp = []
    while st:
        g = st.pop(); comp.append(g.index)
        for e in g.edges:
            for h in e.link_faces:
                if lab[h.index] < 0: lab[h.index] = len(isl); st.append(h)
    isl.append(comp)
big = max(range(len(isl)), key=lambda k: len(isl[k]))
assert len(isl[big]) == 770, len(isl[big])
gname = {g.index: g.name for g in arm.vertex_groups}
oldb = json.load(open(OLDB))
newb = {b.name: rig.matrix_world @ b.matrix_local for b in rig.data.bones}
newlen = {b.name: b.length for b in rig.data.bones}


def bone_map(n):
    m0 = Matrix(oldb[n]['m']); l0 = oldb[n]['len']
    m1 = newb[n]; l1 = newlen[n]
    h0, h1 = m0.translation, m1.translation
    d0 = m0.col[1].xyz.normalized(); d1 = m1.col[1].xyz.normalized()
    if n.startswith('pelvis'):
        return Matrix.Translation(h1 - h0)   # V2 turned the pelvis bones right round
    r = (l1 / l0)
    R = d0.rotation_difference(d1).to_matrix().to_4x4()
    Sc = Matrix.Identity(4) + (r - 1) * (Matrix.outer_product(d1, d1) if hasattr(Matrix, 'outer_product') else Matrix([[d1[i] * d1[j] for j in range(3)] for i in range(3)])).to_4x4()
    Sc[3][3] = 1.0
    return Matrix.Translation(h1) @ Sc @ R @ Matrix.Translation(-h0)


maps = {}
keepv = sorted({v.index for k, c in enumerate(isl) if k != big for fi in c for v in bm.faces[fi].verts})
plates_bm = bmesh.new()
vmap = {}
pw = {}
for i in keepv:
    v = me.vertices[i]
    ws = [(gname[g.group], g.weight) for g in v.groups if g.weight > 0]
    tot = sum(w for _, w in ws)
    M = Matrix(((0,) * 4,) * 4)
    for n, w in ws:
        if n not in maps: maps[n] = bone_map(n)
        M = M + maps[n] * (w / tot)
    p = M @ (v.co / S)
    vmap[i] = plates_bm.verts.new(p)
    pw[vmap[i]] = [(n, w / tot) for n, w in ws]
plate_of = {}
for k, c in enumerate(isl):
    if k == big: continue
    for fi in c:
        f = bm.faces[fi]
        nf = plates_bm.faces.new([vmap[v.index] for v in f.verts])
        plate_of[nf] = k
plates_bm.verts.index_update(); plates_bm.faces.index_update()
pmesh = bpy.data.meshes.new('Plates')
plates_bm.to_mesh(pmesh)
plates = bpy.data.objects.new('Plates', pmesh)
bpy.context.collection.objects.link(plates)
pisl = pmesh.attributes.new('plate', 'INT', 'FACE')
for f, k in plate_of.items(): pisl.data[f.index].value = k
groups = {}
for v in plates_bm.verts:
    for n, w in pw[v]:
        if n not in groups: groups[n] = plates.vertex_groups.new(name=n)
        groups[n].add([v.index], w, 'REPLACE')
for p in pmesh.polygons: p.use_smooth = False
bpy.data.objects.remove(arm)


# ------------------------------------------------------------------ designed shape changes (variants)
def smooth(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


pa_ = pmesh.attributes['plate']
pv = {}
for p in pmesh.polygons: pv.setdefault(pa_.data[p.index].value, set()).update(p.vertices)
SH = OPT.get('arm_clamp')
if SH:   # armholes: below the shoulder the plates' sides come in to x_in (a chamfer, eased over z_low..z_high)
    n = 0
    for k in SH['plates']:
        for i in pv[k]:
            v = pmesh.vertices[i].co
            f = 1.0 - smooth(SH['z_low'], SH['z_high'], v.z)
            ax = abs(v.x)
            if f > 0 and ax > SH['x_in']:
                v.x = math.copysign(ax + f * (SH['x_in'] - ax), v.x); n += 1
    print('SHAPE armholes: vertices moved', n)
NO = OPT.get('neck_open')
if NO:   # the neck hole opened: plate vertices above z_from within radius of the neck's line pushed out to it
    h4 = newb['spine.004'].translation; h6 = newb['spine.006'].translation
    ax_ = (h6 - h4).normalized(); n = 0
    for k in NO['plates']:
        for i in pv[k]:
            v = pmesh.vertices[i].co
            f = smooth(NO['z_from'], NO['z_from'] + NO.get('ease', 1.0), v.z)
            if f <= 0: continue
            q = v - h4; r = q - ax_ * q.dot(ax_)
            if r.length < NO['radius']:
                v += r.normalized() * (NO['radius'] - r.length) * f; n += 1
    print('SHAPE neck opened: vertices moved', n)
CL = OPT.get('collar_lower')
if CL:   # the collar's front lowered (the chin drops into it): front vertices above z_max, within x_half of the middle
    n = 0
    for k in CL['plates']:
        for i in pv[k]:
            v = pmesh.vertices[i].co
            if v.y < CL.get('y_front', 0.0) and v.z > CL['z_max']:
                f = 1.0 - smooth(CL['x_half'], CL['x_half'] + CL.get('ease', 1.0), abs(v.x))
                v.z = v.z + f * (CL['z_max'] + (v.z - CL['z_max']) * CL.get('keep', 0.25) - v.z); n += 1
    print('SHAPE collar lowered: vertices moved', n)
pmesh.update()

# ------------------------------------------------------------------ underlayer from V2's Body
under = body.copy(); under.data = body.data.copy(); under.name = 'Undersuit'; under.data.name = 'Undersuit'
bpy.context.collection.objects.link(under)
for m in under.modifiers:
    if m.type == 'ARMATURE': m.object = rig
um = under.data
for g in list(under.vertex_groups):
    if g.name not in rig.data.bones: under.vertex_groups.remove(g)   # the old body's dashed garment groups
ugn = {g.index: g.name for g in under.vertex_groups}


def family(n):
    if n.startswith(('spine.005', 'spine.006')): return 'head'
    if n.startswith('spine.004'): return 'neck'
    for f in ('upper_arm', 'arm_', 'elbow', 'forearm', 'fore_', 'wrist', 'hand', 'thumb', 'thigh', 'knee', 'shin', 'foot', 'toe', 'hip_'):
        if n.startswith(f):
            return {'arm_': 'upper_arm', 'elbow': 'forearm', 'fore_': 'forearm', 'wrist': 'hand', 'thumb': 'hand',
                    'knee': 'shin', 'hip_': 'thigh'}.get(f, f)
    return 'torso'


fam = []
headw = np.zeros(len(um.vertices))
for v in um.vertices:
    s = {}
    for g in v.groups:
        f = family(ugn[g.group]); s[f] = s.get(f, 0) + g.weight
        if f == 'head': headw[v.index] += g.weight
    tot = sum(s.values()) or 1
    headw[v.index] /= tot
    fam.append(max(s, key=s.get) if s else 'torso')
# neck up out (the plates' collar stands round the neck; the old copy stopped at the neck's foot too)
ubm = bmesh.new(); ubm.from_mesh(um); ubm.verts.ensure_lookup_table(); ubm.faces.ensure_lookup_table()
NECK_CUT = OPT.get('neck_cut', 0.35)
gone = [f for f in ubm.faces if max(headw[v.index] for v in f.verts) > NECK_CUT]
print('UNDER neck faces out', len(gone))
off = np.array([OFF.get(f, OFF['torso']) if f != 'head' else OFF['neck'] for f in fam])
# smooth the push-out over the mesh so families blend (8 passes over the edges)
nb = [[e.other_vert(v).index for e in v.link_edges] for v in ubm.verts]
for _ in range(8):
    off = np.array([(off[i] + sum(off[j] for j in nb[i])) / (1 + len(nb[i])) for i in range(len(off))])
tris = np.array([[l.vert.index for l in lt] for lt in ubm.calc_loop_triangles()])


def normals(P):
    fn = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    n = np.zeros_like(P)
    for c in range(3): np.add.at(n, tris[:, c], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


# Under a plate the bulk can't be seen and only shoves the plate out: there the suit stays thin (UNDER_PLATE), eased
# over a few rings to the full bulk where it shows.
UNDER_PLATE = OPT.get('under_plate', 0.12)
if UNDER_PLATE is not None:
    pbvh = BVHTree.FromObject(plates, bpy.context.evaluated_depsgraph_get())
    B = np.array([v.co for v in um.vertices]); N = normals(B)
    hid = np.zeros(len(B), bool)
    for i in range(len(B)):
        p, n = Vector(B[i]), Vector(N[i])
        hit = pbvh.ray_cast(p + n * 0.01, n, off[i] + OPT.get('under_reach', 1.6))
        hid[i] = hit[0] is not None
    low = np.where(hid, np.minimum(off, UNDER_PLATE), off)
    for _ in range(OPT.get('under_ease', 2)):
        low = np.array([min(low[i], (low[i] + sum(low[j] for j in nb[i])) / (1 + len(nb[i]))) if not hid[i] else low[i] for i in range(len(low))])
    print('UNDER thin under plates:', int(hid.sum()), 'vertices')
    off = low
keys = um.shape_keys.key_blocks if um.shape_keys else None
if keys:
    base = np.array([v.co for v in keys[0].data])
    for kb in keys:
        P = np.array([v.co for v in kb.data])
        Q = P + normals(P) * off[:, None]
        for i, v in enumerate(kb.data): v.co = Vector(Q[i])
else:
    base = np.array([v.co for v in um.vertices])
B0 = np.array([v.co for v in um.vertices]) if not keys else None
P0 = base + normals(base) * off[:, None]
for i, v in enumerate(um.vertices): v.co = Vector(P0[i])
ubm.free()

# ------------------------------------------------------------------ plates clear the underlayer (limb plates pushed out round their bone)
def bvh_of(o):
    b = bmesh.new(); b.from_mesh(o.data); b.transform(o.matrix_world)
    return BVHTree.FromBMesh(b), b


ubvh, ub = bvh_of(under)
pm = plates.data
pm.update()
pk = np.array([p.value for p in pm.attributes['plate'].data])
pverts_of = {}
for p in pm.polygons:
    pverts_of.setdefault(int(pk[p.index]), set()).update(p.vertices)
push_log = []
for k, vs in pverts_of.items():
    vs = sorted(vs)
    # its leading bone
    s = {}
    for i in vs:
        for g in pm.vertices[i].groups:
            n = plates.vertex_groups[g.group].name; s[n] = s.get(n, 0) + g.weight
    lead = max(s, key=s.get)
    tot = sum(s.values())
    for n in list(s):
        if n.startswith('upper_arm') and s[n] / tot >= 0.3: lead = n   # the pauldron: round the arm, not the spine
    if lead in OPT.get('no_push', []):
        continue
    m = newb[lead]; h = m.translation; d = m.col[1].xyz.normalized()
    # each outer vertex's own shortfall, then spread over the plate (falling off FALL a ring) so it bulges smoothly
    want = {}
    worst = None
    for i in vs:
        p = pm.vertices[i].co
        r = (p - h) - d * (p - h).dot(d)
        if pm.vertices[i].normal.dot(r.normalized()) < OPT.get('outward', 0.3):
            continue   # a plate's inner side may sit in the suit; only its outer side must clear it
        loc, nrm, fi, dist = ubvh.find_nearest(p)
        if dist > OPT.get('near', 1.2):
            continue   # (far from the suit: the sign of a far nearest point means nothing at its open neck)
        sd = dist if (p - loc).dot(nrm) > 0 else -dist
        if CLEAR - sd > 0:
            want[i] = CLEAR - sd
            if worst is None or want[i] > worst[1]: worst = (tuple(round(x, 2) for x in p), round(want[i], 3))
    disp = {i: want.get(i, 0.0) for i in vs}
    for _ in range(12):
        nxt = dict(disp)
        for e in pm.edges:
            i, j = e.vertices
            if i in disp and j in disp:
                nxt[i] = max(nxt[i], disp[j] * FALL); nxt[j] = max(nxt[j], disp[i] * FALL)
        disp = nxt
    for i in vs:
        if disp[i] > 0:
            p = pm.vertices[i].co
            r = (p - h) - d * (p - h).dot(d)
            pm.vertices[i].co = p + r.normalized() * disp[i]
    need = max(disp.values())
    push_log.append((k, lead, round(need, 3), worst if need > 0 else None))
print('PLATES pushed out', push_log)

# ------------------------------------------------------------------ underlayer faces the plates hide, out
pb_, pbm = bvh_of(plates)
ub.verts.ensure_lookup_table(); ub.faces.ensure_lookup_table(); ub.normal_update()
dirs_tilt = OPT.get('tilt', 35)


def covered(v):
    n = v.normal
    t = n.orthogonal().normalized(); u = n.cross(t)
    if OPT.get('rays', 9) == 1:
        return pb_.ray_cast(v.co + n * 0.01, n, COVER_REACH)[0] is not None
    ways = [n] + [(n * math.cos(math.radians(dirs_tilt)) + (t * math.cos(a) + u * math.sin(a)) * math.sin(math.radians(dirs_tilt))).normalized()
                  for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
    for w in ways:
        hit = pb_.ray_cast(v.co + w * 0.01, w, COVER_REACH)
        if hit[0] is None: return False
    return True


cov = [covered(v) for v in ub.verts]
# one ring of slack round the shown edge (the plates are rigid, the underlayer bends at the joints)
cov2 = [cov[v.index] and all(cov[e.other_vert(v).index] for e in v.link_edges) for v in ub.verts] if OPT.get('erode', 1) else cov
um_faces_out = {f.index for f in ub.faces if all(cov2[v.index] for v in f.verts)}
neck_out = set()
hb = bmesh.new(); hb.from_mesh(um); hb.faces.ensure_lookup_table()
for f in hb.faces:
    if max(headw[v.index] for v in f.verts) > NECK_CUT: neck_out.add(f.index)
dele = [hb.faces[i] for i in sorted(um_faces_out | neck_out)]
print('UNDER faces', len(hb.faces), 'hidden by plates', len(um_faces_out), 'neck', len(neck_out))
bmesh.ops.delete(hb, geom=dele, context='FACES')
loose = [v for v in hb.verts if not v.link_faces]
bmesh.ops.delete(hb, geom=loose, context='VERTS')
# bmesh.to_mesh on a keyed mesh: keys follow through the bmesh's shape layers
hb.to_mesh(um); hb.free()
um.update()
print('UNDER left', len(um.polygons), 'faces', len(um.vertices), 'verts')

# ------------------------------------------------------------------ rig the plates
plates.parent = rig
mod = plates.modifiers.new('Armature', 'ARMATURE'); mod.object = rig
for o in (plates, under):
    o['m3at_note'] = 'Cylinder armour on V2 (cataphract stand-in): plates moved from the old rig, underlayer V2 body pushed out'
under.color = (0.32, 0.33, 0.36, 1)
plates.color = (0.62, 0.66, 0.72, 1)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('SAVED', OUT)
