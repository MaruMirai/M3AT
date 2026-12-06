"""Picks the most different corpse poses from run.sh's rests, for walk.py (anim_scripts/dead_dolls.json).

    python3 anim_scripts/deaddolls/pick_dolls.py <rests.json> <count> [out.json]

Each rest is compared by its joints in the body's own frame (from the hips, turned about the vertical so the way from
the hips to the neck points one way along the ground; heights kept), a pose and its mirror counted as the same (walk.py
adds every pose mirrored too). The first kept is the rest nearest the middle of them all, then each next the one
furthest from those kept (farthest-point sampling), so the set spreads over every way of lying the drops gave. Rests that
did not come to rest are left out. Writes out.json (default anim_scripts/dead_dolls.json) and prints what it kept."""
import json, math, os, sys

JOINTS = 20
# The joints' mirrored counterparts (Ragdoll.cs's order: trunk 0-3, arm L 4-7, arm R 8-11, leg L 12-15, leg R 16-19).
MIRROR = [0, 1, 2, 3] + list(range(8, 12)) + list(range(4, 8)) + list(range(16, 20)) + list(range(12, 16))


def frame_of(joints):
    """The joints from the hips, turned about y so the hips-to-neck way along the ground is +z."""
    hx, hy, hz = joints[0]
    nx, nz = joints[2][0] - hx, joints[2][2] - hz
    a = math.atan2(nx, nz)
    c, s = math.cos(-a), math.sin(-a)
    out = []
    for x, y, z in joints:
        x, z = x - hx, z - hz
        out.append((x * c + z * s, y, -x * s + z * c))
    return out


def mirrored(f):
    return [(-f[MIRROR[j]][0], f[MIRROR[j]][1], f[MIRROR[j]][2]) for j in range(JOINTS)]


def apart(a, b):
    return math.sqrt(sum((p - q) ** 2 for u, v in zip(a, b) for p, q in zip(u, v)))


def main():
    rests = [r for r in json.load(open(sys.argv[1])) if r['settled']]
    count = int(sys.argv[2])
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dead_dolls.json')
    frames = [frame_of(r['joints']) for r in rests]
    mirrors = [mirrored(f) for f in frames]

    def dist(i, k):
        return min(apart(frames[i], frames[k]), apart(frames[i], mirrors[k]))

    n = len(rests)
    middle = min(range(n), key=lambda i: sum(dist(i, k) for k in range(n)))
    kept = [middle]
    nearest = [dist(i, middle) for i in range(n)]
    while len(kept) < min(count, n):
        far = max(range(n), key=lambda i: nearest[i])
        kept.append(far)
        nearest = [min(nearest[i], dist(i, far)) for i in range(n)]
    picked = []
    for i in kept:
        r = dict(rests[i])
        up = frames[i]
        # Which way the chest faces, from the shoulders' cross from the hips (checked against renders).
        a, b = up[4], up[8]
        ny = a[2] * b[0] - a[0] * b[2]
        r['lies'] = 'back' if ny < 0 else 'front'
        picked.append(r)
        print('%-6s way %5.1f speed %.2f  %s  (%d ticks)' % (r['fall'], r['way'], r['speed'], r['lies'], r['ticks']))
    with open(out, 'w') as f:
        json.dump(picked, f, indent=1)
    print('kept %d of %d in %s' % (len(picked), n, os.path.normpath(out)))


if __name__ == '__main__':
    main()
