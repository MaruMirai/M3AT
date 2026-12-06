"""Makes the Parka garment: a puffy quilted winter coat.

Pushing the body's own faces out (make_from_groups.py, make_duster.py's top) doesn't do for this: the body's faces are as big
as a baffle and uneven, and all that unevenness comes through as lumps when pushed this far, with flaps in the armpits. So
the coat is built of rings, as make_duster.py's skirt is, each ring set out by how far the body reaches each way:

- The trunk is one barrel from the hem to the neck, round the trunk and hips only, not the arms. A ring takes the body
  vertices at its height (within TRUNK_WINDOW; below HEM_CUT, everything from there up to HEM_CUT, so it hangs clear of both
  legs), chosen once at rest, and its middle is theirs.
- Each sleeve is a tube of the same kind round the arm, along the line from the shoulder to the wrist. It starts inside the
  barrel and isn't joined to it, so an arm can go anywhere without tearing anything: it comes out of the coat's side as
  the two surfaces meet, and the outline goes round both. Its cuff is drawn in to the skin (CUFF_OFFSET).
- Round the neck is a stand collar, one fat roll (COLLAR), the barrel's last rings.

Each ring stands OFFSET off the body's reach, plus its baffle's profile (PUFF, PROFILE: none on a seam, all of it midway). There
are no UVs and no image: the quilting is all in the shape, which the game's smooth shading picks out. A zip down the front
(ZIP) is the same again, less stand-off toward the figure's middle. Weights come from the nearest body vertices at rest of the
part the ring goes round; below HEM_CUT they go over to the thigh on that side, the front more than the back, so a raised thigh lifts
the skirt. Every body key's shape is built the same way from the keyed body, with the same vertices in each ring, and goes in
as the garment's own key.

One surface, no UVs: drawn in the apparel's colour, both sides, as the game's garments don't cull.

Written to <out.glb> as export_frames.py's import_garments takes it (Models/garments/Parka.glb is the garment Parka, for
Apparel_Parka; the game's AdultOf gives Apparel_KidParka the same): the mesh at rest with its keys, its weights and
own_weights. out.blend also saves the .blend with it on the rig; it never saves over the .blend it opened.

blender -b Models/v2body.blend --python anim_scripts/make_parka.py -- <out.glb> [out.blend] [--columns N] [--sleeve-columns N]
    [--lines N] [--sleeve-lines N]
--set NAME=value sets any of the numbers below (OFFSET, PUFF, BRIDGE, SHOULDER_IN...). The flags set how dense it is, for a lower-poly coat than decimating the full one gives (every ring still on a seam or a
baffle, weights and keys exact): TRUNK_COLUMNS, SLEEVE_COLUMNS, and LINES for the barrel and the sleeves apart. 20/10/4/4
is 1400 triangles; 16/8/2/2 about 670 (each baffle one ridge); 14/6/3/3 about 740.
--joined makes it one surface (join_sleeves(): an armhole cut where each sleeve comes out of the barrel, the sleeve stitched
to it), and --shoulder-in X sets SHOULDER_IN (0 suits a joined coat: the barrel round the trunk only). Maru's pick,
2026-12-05: --columns 12 --sleeve-columns 6 --lines 3 --sleeve-lines 3 --set BRIDGE=0.5 --set SHOULDER_IN=0.5
--set SHOULDER_TAKE=0.5 (672 triangles, sleeves separate, fitted at the waist and shoulders); the joined one was tried
and set aside. Then paint_cloth.py --kind wrap and the tailor (dev_notes/garment_scripts.md).
"""
import bpy, math, os, sys
from mathutils import Vector

NAME = 'Parka'
TRUNK_SEAMS = (10.9, 13.0, 15.1, 17.1, 19.5)   # heights of the barrel's seams, from the hem up (the thigh runs from 12.5 to 6.3)
HEM_CUT = 13.0          # below this the barrel hangs clear of the body as a skirt
TRUNK_COLUMNS = 20      # vertices round the barrel (even, so one is on the figure's middle at the front and back)
TRUNK_WINDOW = 0.9      # Blender units either side of a ring's height that its body vertices lie within
TOP_WINDOW = 0.45       # and from TOP_FROM up, so the shoulders slope in to the neck rather than standing out as a shelf
TOP_FROM = 18.0
SHOULDER_IN = 1.0       # the arm's vertices up to this far along it count as the trunk's too, so the barrel covers the shoulder
SLEEVE_SEAMS = (0.2, 2.0, 3.9, 5.8)   # Blender units along the arm from the upper arm's head; the first is inside the barrel
CUFF_END = 6.7          # where the sleeve stops, at the wrist
ARM_LENGTH = 6.37       # the arm (upper arm's head to the hand's) these places along it were set on, the v1 body's; on
                        # another they are scaled to its arm, or on v2's (5.61) the sleeve ran 1.1 onto the hand
WRIST_LOOK = 0.2        # how far past the wrist a ring there looks for the arm's reach (the hand's back stood the cuff 0.3 out)
CUFF_RINGS = (6.1,)     # the rings between the last seam and that
SLEEVE_COLUMNS = 10     # vertices round a sleeve (these three can be given on the command line)
SLEEVE_WINDOW = 1.0     # as TRUNK_WINDOW, along the arm
LINES = 4               # rings per baffle, so 3 between its seams to make it round
OFFSET = 0.55           # Blender units the coat stands off the body's reach at the seams (make_from_groups.py's Shell layer is 0.3)
PUFF = 0.55             # and how much further at a baffle's middle
SLEEVE_PUFF = 0.42      # on a sleeve, whose baffles are narrower
PROFILE = 0.7           # a baffle's shape: sine to this power, so below 1 it is full across and pinched at the seams
CUFF_OFFSET = 0.2       # the cuff's stand-off, as it is drawn in
TRUNK_PASSES = 2        # passes evening out the barrel's rings over their neighbours, as few body vertices set each
SLEEVE_PASSES = 5       # and a sleeve's: an arm has fewer still, and it saws to and fro without
SMOOTH = 0.5            # how far each pulls toward them
ZIP = 1.0               # how far to each side of the middle the zip's dip reaches, front only
ZIP_DEPTH = 0.2         # how much less the coat stands off at the zip itself
BRIDGE = 1.0            # how much of the body's hollows up the barrel (the small of the back) it spans, 1 hanging straight across
SKIRT_EASE = 0.25       # extra room over the body's reach at the hem, growing from none at HEM_CUT
FRONT_THIGH = 0.9       # the legs' share of the weights at the hem, at the front
BACK_THIGH = 0.35       # and at the back
FRONT_REACH = 1.2       # the front's share holds this much further round, so the sides lift with a raised thigh
SIDE_BLEND = 0.6        # across the front and back (as a share of the way round to the side) the two legs are blended
COLLAR = ((0.95, -0.5), (1.5, -0.1), (1.6, 0.35), (1.1, 0.7), (0.35, 0.65))   # the roll's rings: out from the neck, up from the neck edge's mean height
CHIN_GAP = 0.35        # Blender units the roll keeps under the head's underside at rest, for a nod
SQUASH_MIN = 0.15       # the least of its height the roll keeps where the chin overhangs it
SQUASH_SPREAD = 3       # columns over which the squash eases back to the full roll
NECK_GROUP = '-CollarShirt -Jacket'   # the collar stands on this group's edge round the neck
NEAREST = 4             # body vertices a ring vertex takes its weights from
INFLUENCES = 4          # the most bones a vertex takes, as a .glb carries no more
SHOULDER_TAKE = 0.0     # Blender units the barrel's sides are drawn in round the shoulders (shoulder_ramp), for a fitted,
SHOULDER_TAKE_FROM = 17.1   # sloping shoulder: the sleeve's root covers the shoulder's cap, so the barrel needn't reach over it
SMEAR_PASSES = 12       # --smear's passes, and how far each moves a vertex toward its neighbours' mean
SMEAR_SHARE = 0.5
LIMB_BONES = ('upper_arm', 'forearm', 'hand', 'thumb', 'f_', 'arm_ring')   # the bones of an arm, and any bone under one
                        # (the v2 body's helpers, arm_mid, fore_roll, elbow_crease...; arm_ring_* is its shoulder ring)

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
if not argv:
    sys.exit('make_parka.py: give an out .glb')
while '--set' in argv:   # --set NAME=value: any number above (OFFSET, PUFF, BRIDGE...), for trying a shape without editing
    i = argv.index('--set')
    k, v = argv[i + 1].split('=')
    if k not in globals() or not isinstance(globals()[k], (int, float)):
        sys.exit('make_parka.py: --set %s: no such number' % k)
    globals()[k] = type(globals()[k])(float(v))
    del argv[i:i + 2]
def flag(name, default):
    if name in argv:
        i = argv.index(name)
        value = int(argv[i + 1])
        del argv[i:i + 2]
        return value
    return default
TRUNK_COLUMNS = flag('--columns', TRUNK_COLUMNS)
if TRUNK_COLUMNS % 2:
    sys.exit('make_parka.py: --columns must be even, so one is on the figure\'s middle at the front and back')
SLEEVE_COLUMNS = flag('--sleeve-columns', SLEEVE_COLUMNS)
if '--shoulder-in' in argv:   # SHOULDER_IN: a joined coat's barrel needn't take in the arm's top for a sleeve to hide in
    i = argv.index('--shoulder-in')
    SHOULDER_IN = float(argv[i + 1])
    del argv[i:i + 2]
SMEAR = 0   # --smear N: with --joined, the weights smoothed over the vertices within N edges of each armhole (smear_seams())
if '--smear' in argv:
    i = argv.index('--smear')
    SMEAR = int(argv[i + 1])
    del argv[i:i + 2]
JOINED = '--joined' in argv   # one surface: an armhole cut in the barrel and the sleeve stitched to it (join_sleeves())
if JOINED:
    argv.remove('--joined')
SLEEVE_LINES = flag('--sleeve-lines', LINES)
LINES = flag('--lines', LINES)
out = os.path.abspath(argv[0])
blend = argv[1] if len(argv) > 1 else None

for o in bpy.data.objects:   # a mesh saved in Edit Mode has its edits outside its data, and skips its Armature modifier
    if o.type == 'MESH' and o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode='OBJECT')
body = bpy.data.objects['Body']
rig = body.find_armature()
me = body.data
names = {g.index: g.name for g in body.vertex_groups}
bones = {b.name for b in rig.data.bones if b.use_deform}

def weights_of(i):
    ws = {names[g.group]: g.weight for g in me.vertices[i].groups if names[g.group] in bones and g.weight > 0}
    total = sum(ws.values())
    return {b: w / total for b, w in ws.items()} if total else {}

def strongest_bone(i):
    return max(weights_of(i).items(), key=lambda bw: bw[1], default=('', 0))[0]

def body_point(bone):
    return body.matrix_world.inverted() @ rig.matrix_world @ rig.data.bones[bone].head_local

def smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)

def lines_of(seams, lines=None):
    """The rings' places for a run of seams, in order: each seam and LINES - 1 between it and the next, and how full the
    baffle is there, 0 on a seam."""
    out_ = []
    for a, b in zip(seams, seams[1:]):
        n = lines or LINES
        for k in range(n):
            out_.append((a + (b - a) * k / n, math.sin(math.pi * k / n) ** PROFILE if k else 0.0))
    out_.append((seams[-1], 0.0))
    return out_

class Part:
    """A run of rings round a part of the body: each ring a set of body vertices chosen at rest, its plane at `level` along
    `axis`, its columns going round by `ways`, each a unit vector across the axis. keep_out: the evening out may raise a
    ring's reach but not lower it, so the body can't come through (the trunk's breastbone stands out from its neighbours)."""
    def __init__(self, axis, ways, levels, sets, passes, keep_out):
        self.axis, self.ways, self.levels, self.sets, self.passes, self.keep_out = axis, ways, levels, sets, passes, keep_out

    def reach(self, pos):
        """Each ring's middle and how far the body reaches each way from it, evened out over its neighbours."""
        n = len(self.levels)
        mids = []
        for k, s in enumerate(self.sets):
            at = sum((pos[v] for v in s), Vector()) / len(s)
            mids.append(at)
        rest_along = [sum((me.vertices[v].co for v in s), Vector()).dot(self.axis) / len(s) for s in self.sets]
        for _ in range(self.passes):   # the middles first, or the reach measured from them saws as they do
            mids = [mids[k] + (((mids[k - 1] if k else mids[k]) + (mids[k + 1] if k < n - 1 else mids[k])) / 2 - mids[k]) * SMOOTH
                    for k in range(n)]
        # Along the axis each stays at its level, moved only as its vertices have moved.
        moved = [sum((pos[v] for v in s), Vector()).dot(self.axis) / len(s) - rest_along[k] for k, s in enumerate(self.sets)]
        mids = [mids[k] + self.axis * (self.levels[k][0] + moved[k] - mids[k].dot(self.axis)) for k in range(n)]
        raw = [[max((pos[v] - mids[k]).dot(w) for v in self.sets[k]) for w in self.ways] for k in range(n)]
        rs = raw
        m = len(self.ways)
        for _ in range(self.passes):
            new = []
            for k in range(n):
                row = []
                for j in range(m):
                    near = [rs[k][(j - 1) % m], rs[k][(j + 1) % m]] + [rs[x][j] for x in (k - 1, k + 1) if 0 <= x < n]
                    r = rs[k][j] + (sum(near) / len(near) - rs[k][j]) * SMOOTH
                    row.append(max(r, raw[k][j]) if self.keep_out else r)
                new.append(row)
            rs = new
        return mids, rs

def bands(faces, base, n_rings, n_columns, closed=True):
    """The quads between a part's rings, whose first vertex is base."""
    for k in range(n_rings - 1):
        for j in range(n_columns if closed else n_columns - 1):
            j2 = (j + 1) % n_columns
            faces.append([base + k * n_columns + j, base + k * n_columns + j2,
                          base + (k + 1) * n_columns + j2, base + (k + 1) * n_columns + j])

limb_bones = {b.name for b in rig.data.bones
              if b.name.startswith(LIMB_BONES) or any(p.name.startswith(LIMB_BONES) for p in b.parent_recursive)}
limb = {v.index for v in me.vertices if strongest_bone(v.index) in limb_bones}
core = [v.index for v in me.vertices if v.index not in limb]

# The collar stands on the group's edge round the neck.
group = next(g.index for g in body.vertex_groups if g.name.startswith(NECK_GROUP))   # v2 names it '-CollarShirt -Jacket -FlakJacket'
inside = {v.index for v in me.vertices if any(g.group == group and g.weight > 0 for g in v.groups)}
counts = {}
for p in me.polygons:
    if all(i in inside for i in p.vertices):
        vs = list(p.vertices)
        for k, a in enumerate(vs):
            e = tuple(sorted((a, vs[(k + 1) % len(vs)])))
            counts[e] = counts.get(e, 0) + 1
neck_edge = [i for i in {i for e, c in counts.items() if c == 1 for i in e}
             if abs(me.vertices[i].co.x) < 2 and me.vertices[i].co.z > TRUNK_SEAMS[-1] - 0.5]

# The sleeves, from inside the barrel to the wrist, by the side each is on (+1 is +x).
sleeves = {}
shoulders = []
for suffix in ('L', 'R'):
    start = body_point('upper_arm.' + suffix)
    sign = 1 if start.x > 0 else -1
    axis = (body_point('hand.' + suffix) - start).normalized()
    up = (Vector((0, 0, 1)) - axis * axis.z).normalized()
    across = axis.cross(up)
    ways = [(up * math.cos(2 * math.pi * j / SLEEVE_COLUMNS) + across * math.sin(2 * math.pi * j / SLEEVE_COLUMNS))
            for j in range(SLEEVE_COLUMNS)]
    wrist = (body_point('hand.' + suffix) - start).length
    fit = wrist / ARM_LENGTH   # the places along the arm were set on an arm ARM_LENGTH long
    levels = [(t * fit, f) for t, f in lines_of(SLEEVE_SEAMS, SLEEVE_LINES) + [(t, 0.0) for t in CUFF_RINGS] + [(CUFF_END, 0.0)]]
    arm = [v for v in limb if me.vertices[v].co.x * sign > 0]
    shoulders += [v for v in arm if (me.vertices[v].co - start).dot(axis) < SHOULDER_IN]
    def sleeve_set(t):
        ahead = min(SLEEVE_WINDOW, max(WRIST_LOOK, wrist - t))   # not on past the wrist, or the hand swells the cuff
        here = [v for v in arm if -SLEEVE_WINDOW <= (me.vertices[v].co - start).dot(axis) - t <= ahead]
        return here or sorted(arm, key=lambda v: abs((me.vertices[v].co - start).dot(axis) - t))[:6]
    part = Part(axis, ways, [(start.dot(axis) + t, f) for t, f in levels], [sleeve_set(t) for t, _ in levels], SLEEVE_PASSES, False)
    part.along = [t / fit for t, _ in levels]   # unscaled, as CUFF_END and SLEEVE_SEAMS are
    part.arm = arm
    sleeves[sign] = part

# The barrel, the hem first.
trunk_ways = [Vector((math.sin(2 * math.pi * j / TRUNK_COLUMNS), -math.cos(2 * math.pi * j / TRUNK_COLUMNS), 0))
              for j in range(TRUNK_COLUMNS)]   # column 0 is the middle of the front (-y)
trunk_levels = lines_of(TRUNK_SEAMS)
def trunk_set(z):
    if z < HEM_CUT:
        return [v for v in core if z - 0.3 <= me.vertices[v].co.z <= HEM_CUT + 0.5]
    window = TOP_WINDOW if z >= TOP_FROM else TRUNK_WINDOW
    return [v for v in core + shoulders if abs(me.vertices[v].co.z - z) <= window]
barrel = Part(Vector((0, 0, 1)), trunk_ways, trunk_levels, [trunk_set(z) for z, _ in trunk_levels], TRUNK_PASSES, True)

LOW_UP = min(up for _, up in COLLAR)
_squash = []
def collar_squash(mid, reach):
    """How much of its height the roll keeps in each column, worked out once at rest (the first build) and kept for every
    key: the chibi's head overhangs the neck, and a roll standing up all round went 0.8 into the chin and jaw. Each column
    is squashed down from its lowest ring until every ring stays CHIN_GAP under the head's underside straight above it,
    no less than SQUASH_MIN, then spread to its neighbours so it tapers round to the back rather than stepping."""
    if _squash:
        return _squash
    from mathutils.bvhtree import BVHTree
    head = bpy.data.objects['Head']   # in the body's space, as the rig's other meshes
    hv = head.data.vertices
    bvh = BVHTree.FromPolygons([body.matrix_world.inverted() @ head.matrix_world @ v.co for v in hv],
                               [list(p.vertices) for p in head.data.polygons])
    raw = []
    for j, w in enumerate(trunk_ways):
        keep = 1.0
        for out_, up in COLLAR:
            p = mid + w * (reach[j] + out_)
            hit = bvh.ray_cast(Vector((p.x, p.y, mid.z + LOW_UP - 1.0)), Vector((0, 0, 1)))
            if hit[0] is not None and up > LOW_UP:
                room = hit[0].z - CHIN_GAP - (mid.z + LOW_UP)
                keep = min(keep, room / (up - LOW_UP))
        raw.append(max(SQUASH_MIN, min(1.0, keep)))
    n = len(raw)
    for j in range(n):   # each column no higher than its neighbours allow, eased over SQUASH_SPREAD columns
        _squash.append(min(raw[(j + d) % n] + (1 - raw[(j + d) % n]) * abs(d) / (SQUASH_SPREAD + 1)
                           for d in range(-SQUASH_SPREAD, SQUASH_SPREAD + 1)))
    print('COLLAR keeps', ' '.join('%.2f' % f for f in _squash))
    return _squash

def shoulder_ramp(z):
    """How much of SHOULDER_TAKE a barrel ring at height z takes: none at the chest, all of it round the shoulders,
    none again at the seam under the collar (whose ring is the neck's)."""
    return smoothstep((z - SHOULDER_TAKE_FROM) / 1.2) * (1 - smoothstep((z - TRUNK_SEAMS[-1] + 0.6) / 0.6))

def bridged(mids, rs):
    """The barrel's reach with the body's hollows along its height spanned, as the padding hangs across them: each column
    out to its outer hull over the rings (BRIDGE of the way). On the v2 body the small of the back is 0.8 in from the seat
    and 0.3 from the shoulder blades, and the baffle there, following it in, hardly stood out from its seams."""
    out_ = [row[:] for row in rs]
    for j, w in enumerate(trunk_ways):
        pts = [(trunk_levels[k][0], mids[k].dot(w) + rs[k][j]) for k in range(len(rs))]
        hull = []
        for p in pts:   # the upper hull of the profile, as a monotone chain over height
            while len(hull) >= 2 and (hull[-1][0] - hull[-2][0]) * (p[1] - hull[-2][1]) - (hull[-1][1] - hull[-2][1]) * (p[0] - hull[-2][0]) >= 0:
                hull.pop()
            hull.append(p)
        for k, (z, d) in enumerate(pts):
            for a, b in zip(hull, hull[1:]):
                if a[0] <= z <= b[0]:
                    top = a[1] + (b[1] - a[1]) * ((z - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0)
                    out_[k][j] += max(0.0, top - d) * BRIDGE
                    break
    return out_

def build(pos):
    """All the garment's vertices for the body's vertices at pos: the barrel's and collar's rings, then each sleeve's."""
    mids, rs = barrel.reach(pos)
    rs = bridged(mids, rs)
    pts = []
    for k, (z, full) in enumerate(trunk_levels):
        ease = SKIRT_EASE * smoothstep((HEM_CUT - z) / (HEM_CUT - TRUNK_SEAMS[0]))
        for j, w in enumerate(trunk_ways):
            near_zip = smoothstep(abs(w.x) * rs[k][j] / ZIP) if w.y < 0 else 1.0
            r = rs[k][j] + ease + OFFSET - ZIP_DEPTH * (1 - near_zip) + PUFF * full * near_zip
            r -= SHOULDER_TAKE * w.x * w.x * shoulder_ramp(z)
            pts.append(mids[k] + w * r)
    bare = [pos[v] for v in neck_edge]
    mid = sum(bare, Vector()) / len(bare)
    reach = [max((b - mid).dot(w) for b in bare) for w in trunk_ways]
    squash = collar_squash(mid, reach)
    for out_, up in COLLAR:
        for j, w in enumerate(trunk_ways):
            pts.append(mid + w * (reach[j] + out_) + Vector((0, 0, LOW_UP + (up - LOW_UP) * squash[j])))
    for sign in (1, -1):
        part = sleeves[sign]
        mids, rs = part.reach(pos)
        for k, t in enumerate(part.along):
            stand = CUFF_OFFSET + (OFFSET - CUFF_OFFSET) * smoothstep((CUFF_END - t) / (CUFF_END - SLEEVE_SEAMS[-1]) * 0.5 if t > SLEEVE_SEAMS[-1] else 1.0)
            for j, w in enumerate(part.ways):
                pts.append(mids[k] + w * (rs[k][j] + stand + SLEEVE_PUFF * part.levels[k][1]))
    return pts

verts = build([v.co.copy() for v in me.vertices])
n_barrel = len(trunk_levels) + len(COLLAR)
polys = []
bands(polys, 0, n_barrel, TRUNK_COLUMNS)
n_trunk_faces = len(polys)
base = n_barrel * TRUNK_COLUMNS
sleeve_base = {}
for sign in (1, -1):
    sleeve_base[sign] = base
    bands(polys, base, len(sleeves[sign].levels), SLEEVE_COLUMNS)
    base += len(sleeves[sign].levels) * SLEEVE_COLUMNS

def join_sleeves(mesh):
    """Makes the coat one surface (--joined): for each sleeve, the first ring whose middle is outside the barrel (where the
    sleeve comes out of it; inside, its rings were only there to hide in it) is the armhole's seam. The barrel's faces
    inside the sleeve's tube carried back along the arm from that ring are taken out, the sleeve's rings before it dropped,
    and the hole's edge stitched to the ring by angle round the arm, a triangle at a time. Only faces change: every vertex
    is one the build makes, so the keys and weights need nothing new; the vertices left loose go at the end. Gives each
    armhole's edge."""
    import bmesh
    from mathutils.bvhtree import BVHTree
    barrel_bvh = BVHTree.FromPolygons([Vector(v) for v in verts], polys[:n_trunk_faces])
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    edges_of = {}
    for sign in (1, -1):
        part = sleeves[sign]
        base = sleeve_base[sign]
        def middle(k):
            return sum((Vector(verts[base + k * SLEEVE_COLUMNS + j]) for j in range(SLEEVE_COLUMNS)), Vector()) / SLEEVE_COLUMNS
        join = next(k for k in range(len(part.levels)) if barrel_bvh.ray_cast(middle(k), part.axis)[0] is None)
        ring = [base + join * SLEEVE_COLUMNS + j for j in range(SLEEVE_COLUMNS)]
        centre = sum((Vector(verts[i]) for i in ring), Vector()) / len(ring)
        up = part.ways[0]
        across = part.axis.cross(up)
        def flat(p):
            d = Vector(p) - centre
            return (d.dot(up), d.dot(across))
        poly = [flat(verts[i]) for i in ring]
        def within(q):
            x, y = q
            hit = False
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    hit = not hit
            return hit
        reach = max((Vector(verts[i]) - centre).length for i in ring)
        hole = [f for f in bm.faces[:n_trunk_faces] if f.is_valid
                and -2 * reach < (f.calc_center_median() - centre).dot(part.axis) < reach   # not the barrel's far side
                and f.calc_center_median().x * sign > 0
                and within(flat(f.calc_center_median()))]
        if not hole:
            sys.exit('make_parka.py: no barrel faces inside the %s sleeve\'s root' % ('+x' if sign > 0 else '-x'))
        drop = [f for f in bm.faces if f.is_valid and all(base <= v.index < base + (join + 1) * SLEEVE_COLUMNS for v in f.verts)
                and min(v.index for v in f.verts) < base + join * SLEEVE_COLUMNS]   # the bands before the ring
        bmesh.ops.delete(bm, geom=hole + drop, context='FACES_ONLY')
        # The hole's edge, in order round it.
        boundary = [e for e in bm.edges if e.is_boundary and all(v.index < n_barrel * TRUNK_COLUMNS for v in e.verts)]
        links = {}
        for e in boundary:
            a, b = e.verts
            links.setdefault(a.index, []).append(b.index)
            links.setdefault(b.index, []).append(a.index)
        hem_and_neck = {i for i in links if i < TRUNK_COLUMNS or i >= (n_barrel - 1) * TRUNK_COLUMNS}
        start = next(i for i in links if i not in hem_and_neck and len(links[i]) == 2)
        loop = [start]
        while True:
            nxt = [i for i in links[loop[-1]] if i not in loop]
            if not nxt:
                break
            loop.append(nxt[0])
        if len(loop) < 3 or loop[0] not in links[loop[-1]] or any(i in hem_and_neck for i in loop):
            sys.exit('make_parka.py: the %s armhole is not one closed edge (%d vertices)' % ('+x' if sign > 0 else '-x', len(loop)))
        # Stitch by angle round the arm: both loops the same way round, from the hole vertex nearest the ring's first.
        def angle(i):
            x, y = flat(verts[i])
            return math.atan2(y, x)
        def turning(seq):
            total = 0.0
            for a, b in zip(seq, seq[1:] + seq[:1]):
                d = angle(b) - angle(a)
                total += (d + math.pi) % (2 * math.pi) - math.pi
            return total
        if (turning(loop) > 0) != (turning(ring) > 0):
            loop.reverse()
        first = min(range(len(loop)), key=lambda k: abs((angle(loop[k]) - angle(ring[0]) + math.pi) % (2 * math.pi) - math.pi))
        loop = loop[first:] + loop[:first]
        way = 1 if turning(ring) > 0 else -1
        def unwrapped(seq):
            out_, last = [], None
            for i in seq + seq[:1]:
                a = angle(i) * way
                if last is not None:
                    while a < last - 1e-6:
                        a += 2 * math.pi
                out_.append(a)
                last = a
            base_a = out_[0]
            return [x - base_a for x in out_]
        la, ra = unwrapped(loop), unwrapped(ring)
        la[-1], ra[-1] = 2 * math.pi, 2 * math.pi
        a_i, r_i = 0, 0
        V = bm.verts
        while a_i < len(loop) or r_i < len(ring):
            if r_i < len(ring) and (a_i >= len(loop) or ra[r_i + 1] <= la[a_i + 1]):
                tri = (loop[a_i % len(loop)], ring[r_i % len(ring)], ring[(r_i + 1) % len(ring)])
                r_i += 1
            else:
                tri = (loop[a_i % len(loop)], ring[r_i % len(ring)], loop[(a_i + 1) % len(loop)])
                a_i += 1
            bm.faces.new([V[i] for i in tri])
        edges_of[sign] = loop
        print('JOINED %s sleeve: at its ring %d (%.2f along the arm), %d barrel faces out, armhole of %d vertices to a ring of %d'
              % ('+x' if sign > 0 else '-x', join, part.along[join], len(hole), len(loop), len(ring)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.faces.ensure_lookup_table()
    front = min((f for f in bm.faces if f.calc_center_median().z > TRUNK_SEAMS[1] and f.calc_center_median().z < TRUNK_SEAMS[2]),
                key=lambda f: f.calc_center_median().y)   # the barrel's front: its normal must face -y
    if front.normal.y > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return edges_of

old = bpy.data.objects.get(NAME)
if old is not None:
    bpy.data.objects.remove(old)
mesh = bpy.data.meshes.new(NAME)
mesh.from_pydata([tuple(v) for v in verts], [], polys)
mesh.update()
# A part's rings are one grid, so one winding does for all of it, the collar's doubling back too: tried on its first rings,
# which go straight round the middle.
parts = [(0, n_trunk_faces, Vector((0, sum(v.co.y for v in me.vertices) / len(me.vertices), 0)), Vector((0, 0, 1)))]
at = n_trunk_faces
for sign in (1, -1):
    part = sleeves[sign]
    count = (len(part.levels) - 1) * SLEEVE_COLUMNS
    parts.append((at, at + count, sum((me.vertices[v].co for v in part.arm), Vector()) / len(part.arm), part.axis))
    at += count
for first, last, centre, axis in parts:
    faces = mesh.polygons[first:first + 2 * TRUNK_COLUMNS if first == 0 else first + 2 * SLEEVE_COLUMNS]
    turned = sum(p.normal.dot((p.center - centre) - axis * (p.center - centre).dot(axis)) for p in faces) < 0
    for p in mesh.polygons[first:last]:
        p.use_smooth = True
        if turned:
            p.flip()
mesh.update()
seams = join_sleeves(mesh) if JOINED else {}
g = bpy.data.objects.new(NAME, mesh)
body.users_collection[0].objects.link(g)
g.parent = rig
g.matrix_world = body.matrix_world.copy()
g.modifiers.new('Armature', 'ARMATURE').object = rig
g['own_weights'] = True
# Where the quilting is, for the tailor (anim_scripts/tailor/patterns_more.py's Parka) to stitch its lines in the pinches
# the mesh has rather than its own spacing: the barrel's seam heights, and each sleeve's start, axis and rings (place
# along the axis, radius, whether a seam), all at rest in Blender units.
import json
quilt = {'trunk_seams': list(TRUNK_SEAMS), 'collar_z': TRUNK_SEAMS[-1], 'sleeves': []}
for sign in (1, -1):
    part = sleeves[sign]
    start = body_point('upper_arm.' + ('L' if body_point('upper_arm.L').x * sign > 0 else 'R'))
    rings = []
    for k, (level, full) in enumerate(part.levels):
        pts = [Vector(verts[sleeve_base[sign] + k * SLEEVE_COLUMNS + j]) for j in range(SLEEVE_COLUMNS)]
        mid = sum(pts, Vector()) / len(pts)
        t = (mid - start).dot(part.axis)
        radius = max(((q - start) - part.axis * (q - start).dot(part.axis) - ((mid - start) - part.axis * t)).length
                     for q in pts)
        rings.append([t, radius, full == 0.0])
    quilt['sleeves'].append({'start': list(start), 'axis': list(part.axis), 'rings': rings})
g['quilt'] = json.dumps(quilt)

def put(vi, ws):
    strongest = sorted(ws.items(), key=lambda bw: -bw[1])[:INFLUENCES]
    total = sum(w for _, w in strongest)
    for b, w in strongest:
        if w / total > 1e-4:
            (g.vertex_groups.get(b) or g.vertex_groups.new(name=b)).add([vi], w / total, 'REPLACE')

def nearest_weights(p, among, leave_out=()):
    """Weights mixed from the NEAREST body vertices of `among` to p, by inverse square distance, without the bones named."""
    near = sorted(among, key=lambda v: (me.vertices[v].co - p).length_squared)[:NEAREST]
    ws = {}
    for v in near:
        d = 1.0 / max(1e-4, (me.vertices[v].co - p).length_squared)
        for b, w in weights_of(v).items():
            if b not in leave_out:
                ws[b] = ws.get(b, 0.0) + w * d
    return ws

def plus_first(a, b):
    """Which leg is on the +x side, as the body's own weights have it."""
    side = {a: 0.0, b: 0.0}
    for v in me.vertices:
        for x, w in weights_of(v.index).items():
            if x in side:
                side[x] += w * v.co.x
    return sorted(side, key=side.get, reverse=True)
plus_thigh, minus_thigh = plus_first('thigh.L', 'thigh.R')

above_hem = [v for v in core if me.vertices[v].co.z >= HEM_CUT - 0.5]
hem_ring = next(k for k, (z, _) in enumerate(trunk_levels) if z >= HEM_CUT)
neck_core = [v for v in core if me.vertices[v].co.z >= TRUNK_SEAMS[-1] - 0.5]
for k, (z, _) in enumerate(trunk_levels):
    for j, w in enumerate(trunk_ways):
        vi = k * TRUNK_COLUMNS + j
        if z >= HEM_CUT:
            put(vi, nearest_weights(Vector(verts[vi]) - w * OFFSET, above_hem, limb_bones))
        else:
            top = nearest_weights(Vector(verts[hem_ring * TRUNK_COLUMNS + j]) - w * OFFSET, above_hem, limb_bones)
            total = sum(top.values())
            t = (HEM_CUT - z) / (HEM_CUT - TRUNK_SEAMS[0])
            left = smoothstep(0.5 + w.x / (2 * SIDE_BLEND))
            front = min(1.0, (0.5 - 0.5 * w.y) * FRONT_REACH)   # -y is the front
            share = (BACK_THIGH + (FRONT_THIGH - BACK_THIGH) * front) * t
            ws = {b: x / total * (1 - share) for b, x in top.items()}
            ws[plus_thigh] = ws.get(plus_thigh, 0.0) + share * left
            ws[minus_thigh] = ws.get(minus_thigh, 0.0) + share * (1 - left)
            put(vi, ws)
for k in range(len(COLLAR)):
    for j in range(TRUNK_COLUMNS):
        vi = (len(trunk_levels) + k) * TRUNK_COLUMNS + j
        put(vi, nearest_weights(Vector(verts[vi]), neck_core, limb_bones))
for sign in (1, -1):
    part = sleeves[sign]
    for k in range(len(part.levels)):
        for j, w in enumerate(part.ways):
            vi = sleeve_base[sign] + k * SLEEVE_COLUMNS + j
            put(vi, nearest_weights(Vector(verts[vi]) - w * OFFSET, part.arm))

for sign, edge in seams.items():   # the armhole's edge moves as the body does there, arm and all, as a shoulder
    part = sleeves[sign]
    for vi in edge:
        for vg in g.vertex_groups:
            vg.remove([vi])
        put(vi, nearest_weights(Vector(verts[vi]), core + part.arm))

def smear_seams(rings, passes=SMEAR_PASSES, share=SMEAR_SHARE):
    """Spreads the change from trunk to arm weights over the vertices within `rings` edges of each armhole (--smear):
    joined as built, the barrel's vertices follow only the trunk and the sleeve's only the arm, so a raised arm's whole
    stretch fell on the one row of stitched triangles and came out as a flat web down the coat's side. Each pass moves
    every vertex in the band `share` of the way to its neighbours' mean, the band's outer edge held; then each keeps
    its INFLUENCES strongest, summing to 1."""
    me_ = g.data
    nbr = {v.index: set() for v in me_.vertices}
    for p in me_.polygons:   # by faces: the sleeve rings dropped inside the barrel keep their edges until the end
        for a, b in p.edge_keys:
            nbr[a].add(b)
            nbr[b].add(a)
    names_ = {vg.index: vg.name for vg in g.vertex_groups}
    ws = {v.index: {names_[x.group]: x.weight for x in v.groups} for v in me_.vertices}
    band = set()
    for edge in seams.values():
        front = set(edge)
        seen = set(front)
        for _ in range(rings):
            front = {n for v in front for n in nbr[v] if n not in seen}
            seen |= front
        band |= seen
    held = {v for v in band if any(n not in band for n in nbr[v])}
    for _ in range(passes):
        new = {}
        for v in band:
            if v in held or not nbr[v]:
                continue
            mean = {}
            for n in nbr[v]:
                for b, w in ws[n].items():
                    mean[b] = mean.get(b, 0.0) + w / len(nbr[v])
            mixed = {b: ws[v].get(b, 0.0) * (1 - share) + mean.get(b, 0.0) * share for b in set(ws[v]) | set(mean)}
            new[v] = mixed
        ws.update(new)
    for v in band:
        for vg in g.vertex_groups:
            vg.remove([v])
        put(v, ws[v])
    print('SMEARED %d vertices round the armholes (%d rings, %d passes)' % (len(band), rings, passes))

if SMEAR:
    smear_seams(SMEAR)

# The body's keys, built from the keyed body.
g.shape_key_add(name='Basis', from_mix=False)
for kb in me.shape_keys.key_blocks[1:]:
    moved = build([Vector(d.co) for d in kb.data])
    key = g.shape_key_add(name=kb.name, from_mix=False)
    key.value = 0.0
    for k, p in enumerate(moved):
        key.data[k].co = p

print('PARKA %d vertices, %d triangles (barrel and collar %d, sleeves %d), keys %s'
      % (len(verts), 2 * len(polys), 2 * n_trunk_faces, 2 * (len(polys) - n_trunk_faces),
         ', '.join(k.name for k in me.shape_keys.key_blocks[1:])))

if JOINED:   # the sleeves' rings inside the barrel, now part of no face (bmesh keeps the keys and weights of the rest)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(g.data)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    bm.to_mesh(g.data)
    bm.free()
    g.data.update()
    edges = {}
    for e in g.data.edges:
        edges[e.key] = 0
    for p in g.data.polygons:
        for k in p.edge_keys:
            edges[k] += 1
    print('JOINED %d vertices, %d triangles; %d edges on more than two faces, %d open edges (hem, neck, cuffs)'
          % (len(g.data.vertices), sum(len(p.vertices) - 2 for p in g.data.polygons),
             sum(1 for c in edges.values() if c > 2), sum(1 for c in edges.values() if c == 1)))

rig.hide_set(False)   # a hidden rig can't be selected, and without it the file has no skin: every vertex would ride the hips
rig.hide_viewport = False
rig.hide_select = False
bpy.ops.object.select_all(action='DESELECT')
g.select_set(True)
rig.select_set(True)
if not rig.select_get():
    sys.exit('make_parka.py: the rig can\'t be selected, so the .glb would have no weights')
bpy.context.view_layer.objects.active = g
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_format='GLB', export_extras=True,
                          export_skins=True, export_morph=True, export_morph_normal=False,
                          export_animations=False, export_apply=False, export_materials='NONE')
before = set(bpy.data.objects)   # read it back: the weights are what this file is for
bpy.ops.import_scene.gltf(filepath=out, disable_bone_shape=True)
back_in = [o for o in bpy.data.objects if o not in before]
weighted = sum(1 for o in back_in if o.type == 'MESH' for v in o.data.vertices if v.groups)
for o in back_in:
    bpy.data.objects.remove(o)
if weighted != len(g.data.vertices):
    sys.exit('make_parka.py: %d of %d vertices have weights in the .glb' % (weighted, len(g.data.vertices)))
print('GLB %s' % out)
if blend:
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
