"""The realistic body at 5, 6 and 7 heads (by the ShrinkHead key) beside the chibi, all at the chibi's height as the
game's kept-height rule makes them: at rest, in clip frames, the body types at 6, the neck close up, the head keys.
  python heads_sheet.py <out prefix> [rest clips types neck keys]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stack import *
from stride import clip, to_blender
b, s, hd, r = bodies(); L, G = frame(b, s); T = np.concatenate([b.T, hd['T'] + len(b.V)]); SH = hd['key_ShrinkHead']
def tall(body, HV): return max(HV[:, 2].max(), body.V[:, 2].max()) - body.V[:, 2].min()
FULL = tall(b, hd['V'])
def heads(sh): HV = r['HV'] + sh * SH; return tall(s, HV) / np.ptp(HV[:, 2])
def shrink_for(n):
    """The ShrinkHead amount that makes the realistic body n heads tall."""
    a, c = 0.0, 1.5
    for _ in range(50):
        m = (a + c) / 2; a, c = (m, c) if heads(m) < n else (a, m)
    return a
def kept(sh, body=s): return FULL / tall(body, r['HV'] + sh * SH)   # what the game would grow (shrink) the figure by
ONE = {'elbow_half': 1.0, 'knee_half': 1.0}
def posed(body, R, bones, HV, girth): RPose.girth = girth; return skin(body, RPose(body, R, bones), hd, HV)
def level(X):
    X = X.copy(); X[..., 2] -= X[..., 2].min(1)[:, None]; X[..., :2] -= (X[..., :2].min(1) + X[..., :2].max(1))[:, None] / 2; return X
if __name__ == '__main__':
    out = os.path.abspath(sys.argv[1]); want = sys.argv[2:] or ['rest', 'clips', 'types', 'neck', 'keys']
    AM = {n: shrink_for(n) for n in (5, 6, 7)}
    for n, a in AM.items(): print('%d heads: shrink %.3f, figure x%.3f, head %.3f cells high of 1.25' % (n, a, kept(a), 1.25 * np.ptp((r['HV'] + a * SH)[:, 2]) * kept(a) / FULL))
    size = {'rest': 420, 'clips': 300, 'types': 270}
    cols = [('chibi', b, hd['V'], ONE, 1.0)] + [('%d heads (ShrinkHead %.2f, figure x%.2f)' % (n, a, kept(a)), s, r['HV'] + a * SH, GIRTH, kept(a)) for n, a in AM.items()]
    VIEW.update({'whole': ('', 31.5, [(0, 1, 0), (-1, 0, 0)]), 'back': ('', 31.5, [(0, -1, 0), (-0.7, 0.7, -0.1)]), 'c': ('', 33, [(-1, 0.35, -0.1), (0, 1, -0.1)]),
                 'n': ('', 9, [(-0.45, 1, 0.12), (-1, 0, 0)]), 'nb': ('', 9, [(0, 1, 0.3), (-0.5, -1, 0)]), 'k': ('', 9, [(0, 1, 0), (-1, 0.4, 0)])})
    if 'rest' in want:
        # (the head's height marked by its own share: the figures stand on one floor at one height)
        sheet(out + '_1_rest.png', [('rest', 'whole', 0), ('', 'back', 0)], [(n, level(np.concatenate([x.V, HV])[None] * k), T) for n, x, HV, g, k in cols], lambda k, i: np.array([0, 0, 14.9]), None, size['rest'])
    FR = (('idle', 0), ('walk', 6), ('run6', 4), ('drafted_rifle', 0), ('aim_rifle', 0), ('sit', 0), ('work_crouch', 10), ('eat_sit', 8), ('melee_jab_heavy', 8))
    rows, Rs = [], []; bones = None
    for name, fr in FR:
        bn, K = clip(name)
        if len(K): bones = bn; rows.append('%s, frame %d' % (name, min(fr, len(K) - 1))); Rs.append(to_blender(qmat(K[min(fr, len(K) - 1), :, :4])))
        else: print('no clip', name)
    Rs = np.array(Rs)
    if 'clips' in want:
        for part, sel in ((1, range(0, 5)), (2, range(5, len(rows)))):
            sel = list(sel)
            sheet(out + '_2_clips_%d.png' % part, [(rows[i], 'c', k) for k, i in enumerate(sel)], [(n, level(posed(x, Rs[sel], bones, HV, g) * k), T) for n, x, HV, g, k in cols], lambda k, i: np.array([0, 0, 14.5]), None, size['clips'])
    six = AM[6]; H6 = r['HV'] + six * SH; k6 = kept(six)
    if 'types' in want:
        ty = [('realistic', [])] + [(k, [(k, 1)]) for k in ('Fat', 'Hulk', 'Female', 'Thin')]
        bodies_ = [(n, stacked(b, s, L, m, 'chosen')) for n, m in ty]
        sheet(out + '_3_types_rest.png', [('6 heads', 'whole', 0), ('', 'back', 0)], [(n, level(np.concatenate([x.V, H6])[None] * k6), T) for n, x in bodies_], lambda k, i: np.array([0, 0, 14.9]), None, 300)
        sel = [i for i, n in enumerate(rows) if n.split(',')[0] in ('walk', 'run6', 'aim_rifle', 'sit', 'work_crouch')]
        sheet(out + '_4_types_clips.png', [(rows[i], 'c', k) for k, i in enumerate(sel)], [(n, level(posed(x, Rs[sel], bones, H6, GIRTH) * k6), T) for n, x in bodies_], lambda k, i: np.array([0, 0, 14.5]), None, 250)
    if 'neck' in want:
        turns = [('rest', None), ('head turned 60', ('spine.006', [0, 0, 1], 60)), ('head down 35', ('spine.006', [1, 0, 0], 35)), ('head up 35', ('spine.006', [1, 0, 0], -35)), ('head tilted 25', ('spine.006', [0, 1, 0], 25))]
        base = [n for n in b.bones if not is_helper(n)]; R = np.repeat(np.eye(3)[None, None], len(turns), 0).repeat(len(base), 1)
        for i, (_, t) in enumerate(turns):
            if t: R[i, base.index(t[0])] = axm(t[1], t[2])
        sh = [('chibi', b, hd['V'], ONE, 1.0), ('chibi, ShrinkHead 1', b, hd['V'] + SH, ONE, 1.0)] + cols[1:]
        v = []
        for n, x, HV, g, k in sh: v.append((n, (posed(x, R, base, HV, g) - x.head['spine.006']) * k, T))
        sheet(out + '_5_neck.png', [(n, 'n', i) for i, (n, _) in enumerate(turns)], v, lambda k, i: np.array([0, 0, 0.6]), None, 250)
    if 'keys' in want:
        ks = [k for k in hd.files if k.startswith('key_') and k != 'key_ShrinkHead']
        v = [('chibi, ShrinkHead %.2f' % six, np.array([hd['V'] + six * SH + hd[k] for k in ks]) - hd['V'].mean(0) - six * SH.mean(0), hd['T']),
             ('realistic, ShrinkHead %.2f' % six, np.array([H6 + hd[k] for k in ks]) - r['HV'].mean(0) - six * SH.mean(0), hd['T'])]
        X, Y = hd['V'], hd['V'] + SH; small = 1 + six * (((X - X.mean(0)) * (Y - Y.mean(0))).sum() / ((X - X.mean(0)) ** 2).sum() - 1)   # the head's size at this shrink
        v.insert(0, ('chibi, full head (drawn at x%.2f)' % small, np.array([hd['V'] + hd[k] for k in ks]) * small - hd['V'].mean(0) * small, hd['T']))
        v.append(('realistic, the key scaled by the head (x%.2f)' % small, np.array([H6 + small * hd[k] for k in ks]) - r['HV'].mean(0) - six * SH.mean(0), hd['T']))
        print('head keys: most difference between the two heads %.6f' % np.abs(v[1][1] - v[2][1]).max())
        sheet(out + '_6_head_keys.png', [(k[4:], 'k', i) for i, k in enumerate(ks)], v, lambda k, i: np.zeros(3), None, 220)
