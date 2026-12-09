"""Surveys every clip in an exported anim.txt against the shoulder map (shoulder_map.py): for each frame and arm, the
upper arm's elevation and plane against the chest, and how far past the map it is. Plain Python (numpy).
    python3 anim_scripts/reach/survey.py [anim.txt] [--worst N] [--clip PREFIX]
Prints the clips with arms past the map, worst first, and a count by clip family."""
import math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shoulder_map as sm

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT = os.path.join(HERE, "M3AT: Maru's 3D Animated Toons", 'Models', 'chibi', 'anim.txt')
CHEST = 'spine.003'   # the chest bone the arms hang from (shoulder.X's parent)

def qrot(q, v):
    w, x, y, z = q
    u = np.array([x, y, z]); v = np.asarray(v, float)
    return v + 2.0 * np.cross(u, np.cross(u, v) + w * v)

def qconj(q):
    return np.array([q[0], -q[1], -q[2], -q[3]])

def load(path):
    bones, heads, clips, keyed = [], {}, {}, None
    cur = None
    with open(path) as f:
        for line in f:
            p = line.split()
            if not p or p[0].startswith('#'):
                continue
            if p[0] == 'bone':
                bones.append(p[1]); heads[p[1]] = np.array([float(v) for v in p[2:5]])
            elif p[0] == 'keyed':
                keyed = int(p[1])
            elif p[0] == 'clip':
                cur = clips.setdefault(p[1], [])
            elif p[0] == 'k' and cur is not None:
                cur.append([float(v) for v in p[1:8]])
    n = keyed or len(bones)
    return bones[:n], heads, {c: np.array(v).reshape(-1, n, 7) for c, v in clips.items() if len(v) % n == 0 and v}

def main():
    args = sys.argv[1:]
    path = args.pop(0) if args and not args[0].startswith('--') else DEFAULT
    worst = int(args[args.index('--worst') + 1]) if '--worst' in args else 40
    only = args[args.index('--clip') + 1] if '--clip' in args else ''
    bones, heads, clips = load(path)
    ix = {b: i for i, b in enumerate(bones)}
    # anim.txt's space: x right of the figure (Blender's -x), y up, z forward (Blender's -y: IsoRim's loader mirrors z).
    check = []
    rows = []
    for clip, F in clips.items():
        if not clip.startswith(only):
            continue
        for side, sg in (('L', 1.0), ('R', -1.0)):
            ua, fa = 'upper_arm.' + side, 'forearm.' + side
            if ua not in ix or fa not in ix:
                continue
            rest = heads[fa] - heads[ua]
            worst_over, worst_f, worst_a = -999.0, 0, None
            for f in range(len(F)):
                qc, qu = F[f, ix[CHEST], :4], F[f, ix[ua], :4]
                d = qrot(qconj(qc), qrot(qu, rest))
                if f == 0 and len(check) < 3:   # the turns are whole (rest to posed in model space): the elbow follows
                    pe = F[f, ix[fa], 4:]; pu = F[f, ix[ua], 4:]
                    check.append(np.linalg.norm(pu + qrot(qu, rest) - pe))
                # the arm's own side: out is -x for the left in model space (Blender x left is model -x)
                e, pl = sm.angles(d, (-sg, 0, 0), (0, 0, 1), (0, 1, 0))
                o = sm.over(e, pl)
                if o > worst_over:
                    worst_over, worst_f, worst_a = o, f, (e, pl)
            rows.append((worst_over, clip, side, worst_f, len(F), worst_a))
    print('SURVEY whole-turn check (elbow off by, cells):', ['%.5f' % c for c in check])
    bad = sorted((r for r in rows if r[0] > 0), reverse=True)
    print('SURVEY %d clip arms of %d past the map (%d clips)' % (len(bad), len(rows), len({r[1] for r in bad})))
    fam = {}
    for r in bad:
        k = r[1].split('_')[0]
        fam[k] = fam.get(k, 0) + 1
    print('SURVEY by family:', ', '.join('%s %d' % kv for kv in sorted(fam.items(), key=lambda kv: -kv[1])))
    for o, clip, side, f, n, (e, pl) in bad[:worst]:
        print('  %6.1f past  %-40s %s frame %3d/%d  elevation %5.1f plane %6.1f (most %5.1f)' % (
            o, clip, side, f, n, e, pl, sm.most_elevation(pl)))

if __name__ == '__main__':
    main()
