"""What learn_loops.py and loop_cut.py share: the body at rest, bone frames, and a loop laid on the body.

A loop is stored as control points, each in one bone's rest frame (`bone`, `at`: the point in the bone's local space, in
the rig's units across the bone and as a share of the bone's length along it), so it follows the skeleton, not the body's vertex numbers: the same loop cuts any body made on these
bones. To lay it on a body, each control point is put in the world by its bone, then cast out from its bone's axis onto
the skin (so it keeps its angle round the limb or the trunk however thick the new body is there), and a closed
Catmull-Rom curve through them is sampled and laid on the skin.

A loop with `"mirror": true` is drawn on the figure's left (+x, the .L bones) and its mirror on the right is made by
flipping the laid curve's x (the body is exactly mirror symmetric).

Units: the rig's (the figure is about 21.9 tall; one map cell is about 17.5 of them, CELL below).
"""
import bpy, math, os, re
from collections import defaultdict
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

# Where the library is: loops.json and garments.json in this folder, or in the folder LOOP_LIB names (a copy to try
# changes in, or one an agent works on, without touching the real one). Every tool reads them from here.
LIB = os.path.abspath(os.environ.get('LOOP_LIB') or os.path.dirname(os.path.abspath(__file__)))
LOOPS_JSON = os.path.join(LIB, 'loops.json')
GARMENTS_JSON = os.path.join(LIB, 'garments.json')

HELPER_BONES = ('elbow_crease', 'elbow_half')   # the V2 body's driven helper bones: never a loop's bone
SAMPLES_PER_SPAN = 24   # curve samples between two control points
CORNER = 'corner'      # a control point with this flag has no tangent: the curve turns sharply there


def object_mode():
    """Every object out of its mode: a mesh saved in Edit Mode has its edits outside its data, and the exporter's
    operators refuse to run in Pose Mode (Maru saves the rig posed or in Pose Mode after trying a joint)."""
    for o in bpy.data.objects:
        if o.mode != 'OBJECT':
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode='OBJECT')


class Body:
    """The rig's Body at rest, in world space, as the triangles the export takes (loop_triangles)."""

    def __init__(self, name='Body'):
        object_mode()
        self.obj = bpy.data.objects[name]
        self.rig = self.obj.find_armature()
        self.me = self.obj.data
        self.me.calc_loop_triangles()
        self.M = self.obj.matrix_world.copy()
        self.co = [self.M @ v.co for v in self.me.vertices]
        self.tris = [tuple(t.vertices) for t in self.me.loop_triangles]
        self.tri_loops = [tuple(t.loops) for t in self.me.loop_triangles]
        self.bvh = BVHTree.FromPolygons(self.co, self.tris)
        self.groups = {g.index: g.name for g in self.obj.vertex_groups}
        self.deform = {b.name for b in self.rig.data.bones if b.use_deform}
        self.normals = self.vertex_normals(self.co)
        top = max(c.z for c in self.co)
        head = bpy.data.objects.get('Head')
        if head is not None:
            top = max(top, max((head.matrix_world @ v.co).z for v in head.data.vertices))
        self.cell = top / 1.25   # rig units per map cell (export_frames.py scales the standing figure to 1.25 cells)

    def vertex_normals(self, pos):
        """Area-weighted vertex normals over the triangles, as the game works them out."""
        n = [Vector() for _ in pos]
        for a, b, c in self.tris:
            f = (pos[b] - pos[a]).cross(pos[c] - pos[a])
            n[a] += f
            n[b] += f
            n[c] += f
        return [x.normalized() for x in n]

    def weights(self, i):
        ws = {self.groups[g.group]: g.weight for g in self.me.vertices[i].groups
              if self.groups[g.group] in self.deform and g.weight > 0}
        total = sum(ws.values()) or 1.0
        return {b: w / total for b, w in ws.items()}

    def weights_at(self, tri, bary):
        mixed = {}
        for i, x in zip(self.tris[tri], bary):
            for b, w in self.weights(i).items():
                mixed[b] = mixed.get(b, 0.0) + w * x
        return mixed

    def nearest(self, p):
        """The skin's nearest point to p: (point, normal, triangle, barycentric)."""
        at, no, k, _ = self.bvh.find_nearest(p)
        return at, no, k, bary(at, [self.co[i] for i in self.tris[k]])

    def bone_frame(self, name):
        return self.rig.matrix_world @ self.rig.data.bones[name].matrix_local

    def bone_line(self, name):
        b = self.rig.data.bones[name]
        W = self.rig.matrix_world
        return W @ b.head_local, W @ b.tail_local

    def mirror_map(self, tol=1e-3):
        """Each vertex's mirror across x = 0 (the body is exactly symmetric), or None where it has none."""
        kd = KDTree(len(self.co))
        for i, c in enumerate(self.co):
            kd.insert(c, i)
        kd.balance()
        out = []
        for c in self.co:
            m, j, d = kd.find(Vector((-c.x, c.y, c.z)))
            out.append(j if d < tol else None)
        return out


def bary(p, abc):
    a, b, c = abc
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
    d20, d21 = v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-20:
        return (1.0, 0.0, 0.0)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return (1.0 - v - w, v, w)


def main_bone(name, rig=None):
    """Finger and thumb bones fold into their hand (rigs differ in them: the V2 rig has no thumb bones). Given the rig,
    a helper bone folds into the limb bone it hangs from: the V2 body's arm_mid, arm_roll, elbow_half and fore_roll
    lead most of the arm's vertices and knee_half the knee's, and counted as no limb, a sleeve's points there were hung
    on the spine (2026-12-03, the loop editor). Helpers hanging from the shoulder or the spine (the arm ring's, blade,
    hip_half) stay what they are: the trunk's."""
    m = re.match(r'(thumb|hand)\.([LR])', name)
    if m:
        return 'hand.' + m.group(2)
    if rig is not None and name.split('.')[0] not in LIMBS:
        b = rig.data.bones.get(name)
        up = b.parent if b is not None else None
        while up is not None and up.name not in SPINE and not up.name.startswith('shoulder'):
            if up.name.split('.')[0] in LIMBS:
                # Hung from a limb: the limb bone of its side passing nearest its middle (fore_roll hangs from the
                # upper arm's hinge but lies along the forearm).
                mid = (b.head_local + b.tail_local) * 0.5
                side = name[name.rfind('.'):] if name.endswith(('.L', '.R')) else ''
                best, bd = up.name, None
                for c in rig.data.bones:
                    if c.name.split('.')[0] in LIMBS and c.name.endswith(side) and c.name.count('.') == 1:
                        ax = c.tail_local - c.head_local
                        t = max(0.0, min(1.0, (mid - c.head_local).dot(ax) / max(ax.length_squared, 1e-12)))
                        d = (c.head_local + ax * t - mid).length
                        if bd is None or d < bd:
                            best, bd = c.name, d
                return main_bone(best)
            up = up.parent
    return name


# Bones a loop may hang on. Learnt the hard way (2026-11-30): the V2 rig turned pelvis.L right round (its tail from
# 1.7 above its head to 0.4) and moved the hip joint, so a hem held on the pelvis and thigh bones fell into the crotch.
# The helper bones (pelvis, shoulder) get reworked with the body; the spine and the limbs keep their meaning.
SPINE = ('spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005', 'spine.006')
LIMBS = ('upper_arm', 'forearm', 'hand', 'thigh', 'shin', 'foot', 'toe')


def nearest_spine(body, p):
    """The spine bone whose segment passes nearest p."""
    def d(name):
        h, t = body.bone_line(name)
        ax = t - h
        s = max(0.0, min(1.0, (p - h).dot(ax) / ax.length_squared))
        return (h + ax * s - p).length
    return min((b for b in SPINE if b in body.rig.data.bones), key=d)


def anchor_bone(body, tri, b, p, trunk):
    """The bone a control point at p hangs on: the nearest spine bone for a loop round the trunk, else the limb bone
    leading the weights there (the spine where the limbs have under half of them)."""
    if trunk:
        return nearest_spine(body, p)
    ws = defaultdict(float)
    for k, v in body.weights_at(tri, b).items():
        k = main_bone(k, body.rig)
        if k.split('.')[0] in LIMBS:
            ws[k] += v
    # Only where a limb leads the weights: an armhole's points over the chest and back belong to the trunk (cast from
    # the upper arm's axis they landed on the wrong side of the shoulder).
    if not ws or sum(ws.values()) < 0.5:
        return nearest_spine(body, p)
    return max(ws, key=ws.get)


def to_bone(body, bone, p):
    """p in bone's rest frame, its distance along the bone as a share of the bone's length."""
    l = body.bone_frame(bone).inverted() @ p
    return [round(l.x, 4), round(l.y / body.rig.data.bones[bone].length, 5), round(l.z, 4)]


def from_bone(body, bone, at):
    return body.bone_frame(bone) @ Vector((at[0], at[1] * body.rig.data.bones[bone].length, at[2]))


def onto_skin_from_axis(body, bone, q):
    """q cast out from the nearest point of bone's line onto the skin (the hit nearest q), or the skin's nearest
    point where the cast misses or lands far off (a point on the bone's line, or a bone near the skin)."""
    head, tail = body.bone_line(bone)
    axis = tail - head
    t = (q - head).dot(axis) / axis.length_squared
    a = head + axis * t
    way = q - a
    near = body.nearest(q)[0]
    if way.length < 1e-6:
        return near
    way.normalize()
    best = None
    # From the axis outward, and from just outside q inward: whichever lands nearer q.
    for start, d in ((a, way), (q + way * 3.0, -way)):
        hit = body.bvh.ray_cast(start, d, 40.0)
        if hit[0] is not None and (best is None or (hit[0] - q).length < (best - q).length):
            best = hit[0]
    if best is None or (best - q).length > 3.0 * max((near - q).length, 0.2):
        return near
    return best


def catmull_rom_closed(pts, corners, per=SAMPLES_PER_SPAN):
    """A closed centripetal-ish (uniform) Catmull-Rom curve through pts, per samples a span; a corner point's tangent
    is zero, so the curve comes to a point there."""
    n = len(pts)
    tang = []
    for i in range(n):
        if corners[i]:
            tang.append(Vector())
        else:
            tang.append((pts[(i + 1) % n] - pts[i - 1]) * 0.5)
    out = []
    for i in range(n):
        p0, p1 = pts[i], pts[(i + 1) % n]
        m0, m1 = tang[i], tang[(i + 1) % n]
        for k in range(per):
            s = k / per
            h00 = 2 * s ** 3 - 3 * s ** 2 + 1
            h10 = s ** 3 - 2 * s ** 2 + s
            h01 = -2 * s ** 3 + 3 * s ** 2
            h11 = s ** 3 - s ** 2
            out.append(p0 * h00 + m0 * h10 + p1 * h01 + m1 * h11)
    return out


def lay_loop(body, loop, mirror=False):
    """The loop as a dense closed polyline on body's skin (world space): its samples, and their skin normals."""
    pts, corners = [], []
    # "path": {"slide": share}: the whole loop moved this share of each point's bone along it (toward its tail, down a
    # leg), the learnt points left as they are: to choose which of the body's rings a hem goes to.
    slide = loop.get('path', {}).get('slide', 0.0)
    for cp in loop['points']:
        q = from_bone(body, cp['bone'], [cp['at'][0], cp['at'][1] + slide, cp['at'][2]])
        pts.append(onto_skin_from_axis(body, cp['bone'], q))
        corners.append(bool(cp.get(CORNER)))
    curve = catmull_rom_closed(pts, corners)
    samples, normals = [], []
    for c in curve:
        at, no, k, b = body.nearest(c)
        samples.append(at)
        normals.append(no)
    if mirror:
        samples = [Vector((-p.x, p.y, p.z)) for p in reversed(samples)]
        normals = [Vector((-n.x, n.y, n.z)) for n in reversed(normals)]
    return samples, normals


# ------------------------------------------------------------------------------------------------------------- snapping
# How hard a hem is drawn onto one of the body's own rings of edges, as one number from 0 to 1 (loops.json: a loop's
# "path": {"snap": s}, or a control point's own "snap", blended along the curve to the next point's). Each stop is
# choose_path's costs (loop_cut.py): off, the cost of running off the drawn curve; cut, of crossing a triangle; turn, of
# zigzagging; reach, how far off the curve (rig units) a body vertex may carry the hem. Between stops the costs are
# blended in log (reach plainly). The stops are settings that were in use: 0.3 is the cutter's defaults (a loop with no
# snap anywhere gets exactly those), 0.7 the T-shirt sleeve's old ring setting and 1 the shorts' leg's.
SNAP_STOPS = (
    (0.0, dict(off=200.0, cut=0.05, turn=16.0, reach=1.0)),   # on the drawn line: cut triangles rather than stray off it
    # (at off 20 and cut 0.3, an agent found a ring 0.13 off the line still taken: 2026-12-03)
    (0.3, dict(off=8.0, cut=1.0, turn=16.0, reach=1.0)),    # the default: near the line, onto edges it runs beside
    (0.7, dict(off=1.0, cut=1.0, turn=2.0, reach=2.0)),     # onto a ring up to about 2 units off
    (1.0, dict(off=0.3, cut=1.0, turn=2.0, reach=2.6)),     # onto the nearest ring, up to about 2.6 units off
)
SNAP_DEFAULT = 0.3


def snap_costs(s):
    """choose_path's costs for snap s (0 to 1)."""
    s = max(0.0, min(1.0, s))
    for (a, A), (b, B) in zip(SNAP_STOPS, SNAP_STOPS[1:]):
        if s <= b:
            t = (s - a) / (b - a)
            out = {k: math.exp(math.log(A[k]) * (1 - t) + math.log(B[k]) * t) for k in ('off', 'cut', 'turn')}
            out['reach'] = A['reach'] * (1 - t) + B['reach'] * t
            return out
    return dict(SNAP_STOPS[-1][1])


def along_curve(values, per=SAMPLES_PER_SPAN):
    """Per-point values as per-sample ones on the closed curve lay_loop samples (per samples a span, each span from a
    point to the next), blended in a straight line between points."""
    n = len(values)
    out = []
    for i in range(n):
        a, b = values[i], values[(i + 1) % n]
        for k in range(per):
            s = k / per
            out.append(a * (1 - s) + b * s)
    return out


def loop_snaps(loop):
    """The loop's snap at each curve sample (lay_loop's order, the left side for a mirrored loop), or None where neither
    the loop nor any of its points gives one (then the cutter's own defaults apply, as before snap existed)."""
    whole = loop.get('path', {}).get('snap')
    own = [cp.get('snap') for cp in loop['points']]
    if whole is None and loop.get('path', {}).get('each'):
        whole = 0.0   # each vertex snapped on its own (loop_cut.snap_each): from the drawn line, not a hem already on a ring
    if whole is None and all(s is None for s in own):
        return None
    base = SNAP_DEFAULT if whole is None else whole
    return along_curve([base if s is None else s for s in own])


def resolved(garments, name, _seen=()):
    """garments.json's entry for name with its "like" filled in: an entry {"like": "Jacket", ...} takes the named
    garment's entry (itself resolved) and changes only what it gives, so a garment cut on another's loops (a dress on
    the dress top's) needn't repeat them. "for" (a note) and "like" aren't inherited."""
    spec = garments[name]
    base = spec.get('like')
    if not base:
        return dict(spec)
    if base in _seen or base not in garments:
        raise KeyError('%s: "like" names %s, %s' % (name, base, 'a loop of likes' if base in _seen else 'no garment'))
    out = {k: v for k, v in resolved(garments, base, _seen + (name,)).items() if k not in ('for', 'top_only')}
    out.update({k: v for k, v in spec.items() if k != 'like'})
    return out
