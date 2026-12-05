"""What each way of weighting a garment's hem points (hem_weights.py) shows on the figure, outside Blender.

  python3 hem_check.py scores <test.npz> <cut folder> <weights folder> <out.json> [garment ...]
      per garment and method: the skin coming through and the holes, as qa.py measures them (whole faces, 13 views,
      covered skin left out as the game does), over every 5th clip frame of test and all of qa_dump.py's bends; then the
      same, and the hem points' height over the skin, in each body shape over fewer poses.
  python3 hem_check.py pictures <test.npz> <cut folder> <weights folder> <out.png> <garment:pose:bone:half ...>
      a row for each, a column for each method: the garment from the front and the side, red where it is sunk in. A bone
      to look at, and half the width shown (rig units)."""
import json, os, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from qa_lib import *
from qa import drawn_parts, measure
from hem_weights import Hem, METHODS, skins, score

KEYS = ('Fat', 'Hulk', 'Thin', 'Female', 'Male')


def load(body, cut, weights, n):
    g = Hem(os.path.join(cut, n + '.places.npz'), body)
    d = np.load(os.path.join(weights, n + '.hemw.npz'))
    assert [str(x) for x in d['deform']] == body.deform
    sets = {'blended': g.blended, 'cut-off': g.ends('cut-off'), 'kept': g.ends('kept'), 'bone': d['single'],
            'fitted': d['fitted'], 'pinned': g.blended}
    return g, sets


def job(a):
    npz, cut, weights, n = a
    body = Body(npz)
    g, sets = load(body, cut, weights, n)
    bends = [k for k, x in enumerate(body.names) if x.startswith('bend:') or x == 'rest']
    clips = [k for k in range(len(body.names)) if k not in bends]
    few = bends[::3] + clips[::24]
    parts = drawn_parts(body, [g])
    r = {}
    for m in METHODS:
        g.W, g.method = sets[m], m
        runs = {}
        for label, poses in (('clips', clips[::5]), ('bends', bends)):
            got = [measure(body, parts, k) for k in poses]
            t, h = [x[0]['body'][0] for x in got], [x[1][0] for x in got]
            runs[label] = [float(np.mean(t)), float(max(t)), body.names[poses[int(np.argmax(t))]], float(np.mean(h)), float(max(h))]
        r[m] = runs
    K = body.K
    for key in KEYS:
        body.K = K
        res = {}
        for m in METHODS:
            g.W, g.method = sets[m], m
            res[m] = [float(max(measure(body, parts, k, key)[0]['body'][0] for k in few))]
        body.K = K[few]
        on, nrm = skins(g, body, key)
        for m in METHODS:
            g.W, g.method = sets[m], m
            up, off = score(g, body, on, nrm, key)
            res[m] += [float(up.min()), float((up < 0).mean())]
        for m in METHODS:
            r[m][key] = res[m]
    return n, r


if __name__ == '__main__':
    what, npz, cut, weights, out = sys.argv[1:6]
    if what == 'scores':
        names = sys.argv[6:] or sorted(f[:-len('.hemw.npz')] for f in os.listdir(weights) if f.endswith('.hemw.npz'))
        with ProcessPoolExecutor(10) as ex:
            res = dict(ex.map(job, [(npz, cut, weights, n) for n in names]))
        json.dump(res, open(out, 'w'), indent=1)
        for n, r in res.items():
            for label in ('clips', 'bends'):
                print('%-19s %s through, mean/most: ' % (n, label) + ' | '.join('%s %.2f/%.2f' % (m, *r[m][label][:2]) for m in METHODS))
            print('%-19s shapes, most through (deepest hem point): ' % '' + ' | '.join(
                '%s %.2f (%.2f)' % (m, max(r[m][k][0] for k in KEYS), min(r[m][k][1] for k in KEYS)) for m in METHODS))
    else:
        body, rows = Body(npz), []
        for spec in sys.argv[6:]:
            n, pose, bone, half = spec.split('|')
            half = float(half)
            key = None
            if '+' in pose:
                pose, key = pose.split('+')
            i = next(k for k, x in enumerate(body.names) if x.startswith(pose))
            K = body.K[i]
            g, sets = load(body, cut, weights, n)
            parts = drawn_parts(body, [g])
            (_, bk, bc, bg), (_, gk, _, _) = parts
            c = skin(body.heads[body.bi[bone]][None], np.eye(len(body.deform))[[body.bi[bone]]], K)[0]
            row = []
            for m in METHODS:
                g.W, g.method = sets[m], m
                shown = [(skin(shaped(body, key), body.W, K), body.T[bk], (225, 190, 165), (bc[bk], bg)),
                         (g.posed(K, key), g.T[gk], (120, 160, 212)),
                         (skin(body.HV, body.HW, K), body.HT, (205, 170, 148))]
                for v in ('front', 'left'):
                    q = look_along(VIEWS[v]) @ c
                    row.append(label(draw(shown, VIEWS[v], 210, (q[0] - half, q[0] + half, q[1] - half, q[1] + half),
                                          wire={1}), '%s %s %s' % (n[:10], (key or pose[-12:]), m)))
            rows.append(row)
        grid(rows).save(out)
