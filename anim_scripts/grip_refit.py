"""Moves every weapon held on the 'hand' line (walk.WEAPONS) from one body's hand onto another's, so a weapon placed by
hand against the old hand sits against the new one the same way. Made when the v2 body (2026-12-04) brought a smaller,
thinner, open hand: the old mitten reached 0.100 model units from the wrist and was about 0.045 thick across the palm,
the new one 0.088 and 0.030, so every weapon tuned to touch the old hand's skin was left floating just off the new
one's (Maru, 2026-12-05).

Each hold's aim and roll are kept. The weapon is moved as a whole: the point of its line nearest the old hand's middle
is put where that point sat in the old hand's extent, the same share of the way along, across the palm and across
the hand in the new hand's (and past an edge, as far past the new edge). Done in each hand's rest frame (along the hand
bone, out of the palm as walk.close_hand finds it, across), model units, as the hold's 'at' is.

  1. blender -b <old body .blend> --python anim_scripts/grip_refit.py -- measure <hands.json>
  2. blender -b Models/v2body.blend --python anim_scripts/grip_refit.py -- fit <hands.json> [--write] [--table T] [names...]
     prints each hold's move; --write puts the new 'at's into walk.py (names: only those). --table (repeatable) picks
     the tables: WEAPONS and SLAB_WEAPONS (the sprite slab's holds) by default. Run it once per hand change: a second
     run moves the holds again.
The old v1 body's hands (Models/unused/pawnHumanRig_v1_body_2026-12-04.blend) are kept in
anim_scripts/grip_refit_v1_hands.json."""
import bpy, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk
from mathutils import Vector

FIGURE_HEIGHT = 1.25   # export_frames.py's: the standing figure's height in model units
SHARE = 0.5            # a vertex counts as the hand's with this much of its weight on the hand or its fingers

def model_per_unit():
    """Model units per Blender unit, as export_frames.py scales the figure (the Head's pinned figure_top if it has one)."""
    for o in bpy.data.objects:
        if 'figure_top' in o.keys():
            return FIGURE_HEIGHT / o['figure_top']
    return FIGURE_HEIGHT / max((o.matrix_world @ v.co).z for o in walk.body_parts() for v in o.data.vertices)

def hand_of(side):
    """The hand's rest frame and extent: its axes (armature space), and the hand's skin (the hand bone and its fingers'
    vertices) from the wrist in them, model units: lowest, highest and middle along each."""
    sign = 1 if side == 'L' else -1
    hn = 'hand.' + side
    s = model_per_unit()
    d0 = (walk.tail[hn] - walk.head[hn]).normalized()
    n0 = Vector((sign * walk.HAND_PALM[0], walk.HAND_PALM[1], walk.HAND_PALM[2]))
    n0 = (n0 - n0.dot(d0) * d0).normalized()
    l0 = d0.cross(n0)
    names = {hn} | {c.name for c in walk.arm.data.bones[hn].children_recursive}
    pts = []
    for body in walk.body_parts():
        idx = {vg.index for vg in body.vertex_groups if vg.name in names}
        for v in body.data.vertices:
            if sum(g.weight for g in v.groups if g.group in idx) > SHARE:
                q = (body.matrix_world @ v.co - walk.head[hn]) * s
                pts.append((q.dot(d0), q.dot(n0), q.dot(l0)))
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    mid = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
    return dict(axes=[list(d0), list(n0), list(l0)], lo=lo, hi=hi, mid=mid, count=len(pts), hand_grip=walk.HAND_GRIP)

def mapped(x, lo1, hi1, lo2, hi2):
    """x's share of the way across [lo1, hi1] put across [lo2, hi2]; past an edge, as far past the new edge."""
    if x < lo1:
        return lo2 + (x - lo1)
    if x > hi1:
        return hi2 + (x - hi1)
    return lo2 + (x - lo1) / (hi1 - lo1) * (hi2 - lo2)

def refit(w, old, new):
    """The hold w's new 'at' (a tuple) moving it from the old hand to the new one."""
    def frame(h):
        return [Vector(a) for a in h['axes']]
    oa, na = frame(old), frame(new)
    a = (Vector(w.get('aim', (0.0, -1.0, 0.0))).normalized() + Vector((0, 0, -w['drop']))).normalized()
    at = Vector(w.get('at', (0.0, 0.0, 0.0)))
    # From the wrist: the fist (HAND_GRIP along the hand) and then 'at' (WalkFigures.PlaceWeapon, preview.weapon_frame).
    grip = oa[0] * old['hand_grip'] + at
    mid = sum((oa[i] * old['mid'][i] for i in range(3)), Vector())
    near = grip + a * (mid - grip).dot(a)
    u = [near.dot(oa[i]) for i in range(3)]
    u2 = [mapped(u[i], old['lo'][i], old['hi'][i], new['lo'][i], new['hi'][i]) for i in range(3)]
    near2 = sum((na[i] * u2[i] for i in range(3)), Vector())
    grip2 = grip + (near2 - near)
    at2 = grip2 - na[0] * new['hand_grip']
    return tuple(round(x, 4) for x in at2), (near2 - near).length

def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    if args[0] == 'measure':
        json.dump({s: hand_of(s) for s in 'LR'}, open(args[1], 'w'), indent=1)
        print('GRIP_REFIT measured', args[1])
        return
    old = json.load(open(args[1]))
    write = '--write' in args
    rest = args[2:]
    tables = [rest[i + 1] for i, a in enumerate(rest) if a == '--table'] or ['WEAPONS', 'SLAB_WEAPONS']
    only = [a for i, a in enumerate(rest) if a not in ('--write', '--table') and (i == 0 or rest[i - 1] != '--table')]
    new = {s: hand_of(s) for s in 'LR'}
    for s in 'LR':
        print('GRIP_REFIT hand %s: old along %.4f..%.4f palm %.4f..%.4f across %.4f..%.4f; new %.4f..%.4f, %.4f..%.4f, %.4f..%.4f'
              % ((s,) + tuple(x for i in range(3) for x in (old[s]['lo'][i], old[s]['hi'][i]))
                 + tuple(x for i in range(3) for x in (new[s]['lo'][i], new[s]['hi'][i]))))
    moved = {t: {} for t in tables}
    for table in tables:
        for kind, w in getattr(walk, table, {}).items():
            if w.get('line') != 'hand' or 'at' not in w or (only and kind not in only):
                continue
            at2, by = refit(w, old[w['hand']], new[w['hand']])
            moved[table][kind] = at2
            print('GRIP_REFIT %s %s: at %s -> %s (moved %.4f)' % (table, kind, tuple(w['at']), at2, by))
    if write:
        import preview
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'walk.py')
        src = open(path).read()
        changed = []
        for table in tables:
            for kind, at2 in moved[table].items():
                getattr(walk, table)[kind]['at'] = at2
            for kind, key, open_at, close_at in reversed(preview.entries(src, table, preview.WEAPON_IN)):
                if kind in moved[table]:
                    src = src[:open_at + 1] + preview.write_weapon(kind, src[open_at + 1:close_at], changed, table) + src[close_at:]
        open(path, 'w').write(src)
        print('GRIP_REFIT wrote %d holds into walk.py' % len(changed))

main()
