# Blender: every frame of an exported anim.txt posed again through walk.limit_arms with the shoulder map on, against the
# map before and after: how far past, how far the elbow swung, and what is left (the hand where no swing will do).
#   blender -b Models/v2body.blend --python anim_scripts/reach/check_map.py -- [--clip PREFIX] [--anim path]
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk, anim_pose, survey

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
only = args[args.index('--clip') + 1] if '--clip' in args else ''
src = anim_pose.Clips(args[args.index('--anim') + 1] if '--anim' in args else survey.DEFAULT)
rows = []
for clip in sorted(src.clips):
    if not clip.startswith(only):
        continue
    worst = {}
    for f in range(len(src.clips[clip])):
        X = src.pose(clip, f)
        for side in ('L', 'R'):
            ua, fa = 'upper_arm.' + side, 'forearm.' + side
            if ua not in X:
                continue
            du = X[fa] @ walk.head[fa] - X[ua] @ walk.head[ua]
            before = walk.shoulder_over(X, side, du)
            if before <= 0.0:
                continue
            Y = dict(X)
            res = walk.limit_arms(Y, held=walk.hands_held(clip))
            after = walk.SHOULDER_PAST.get(side, 0.0)
            w = worst.get(side)
            if w is None or before > w[0]:
                worst[side] = (before, after, f, res[side][0])
    for side, (b, a, f, sw) in worst.items():
        rows.append((b, clip, side, f, a, sw))
rows.sort(reverse=True)
print('MAP %d clip arms past the map; after the swing %d still past' % (len(rows), sum(r[4] > 0 for r in rows)))
for b, clip, side, f, a, sw in rows:
    print('MAP  %-42s %s frame %3d: %5.1f past -> %5.1f (elbow swung %6.1f)' % (clip, side, f, b, a, sw))
