"""Is the off (left) fist on the weapon at all in the clip itself, before any lift? Its distance off the weapon's line
through the right fist (line "hand": the aim rides the right hand), plain and lifted, frame by frame. The game's own test
for a two-handed hold (SupportHand.cs, SupportOnLine) is 0.08 model units, made on a stance's first frame. Leaves out
the hold's drop, its at and the player's own grip settings, so a guide."""
from lift import *
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts/night_weights'))
from animread import ANIM, G
hold = {}; grip = {}
for l in open(ANIM):
    w = l.split()
    if l.startswith('weapon ') and w[3] == 'hand': hold[w[1]] = (w[2], G.T @ np.array(list(map(float, w[7:10]))))
    if l.startswith('weapon_grip '): grip[w[1]] = G.T @ np.array(list(map(float, w[2:5])))
b = body(); R, ci, fi, names, bones = clips(); R = R.astype(float); ix = {n: k for k, n in enumerate(bones)}
U = 1.25 / 29.65   # model units (cells) a body unit
for c, kind in (('drafted_rifle', 'rifle'), ('drafted_heavy', 'heavy'), ('melee_down_butt_rifle', 'rifle'), ('melee_down_butt_heavy', 'heavy'), ('melee_down_butt_Gun_BeamGraser', 'Gun_BeamGraser'),
                ('melee_down_butt_CE_DisposableRocketLauncher', 'CE_DisposableRocketLauncher'), ('melee_down_jab_heavy', 'heavy'), ('melee_jab_heavy', 'heavy')):
    if c not in names or kind not in hold: print(c, kind, 'not found', c in names, kind in hold); continue
    h, aim = hold[kind]; assert h == 'R'; m = np.where(ci == names.index(c))[0]; Rk = R[m]; off = []
    Rl, inf = lift(b, Rk, bones)
    for RR in (Rk, Rl):
        p = Pose(b, RR, bones); f = {s: p.x['hand.' + s] + np.einsum('pij,j->pi', RR[:, ix['hand.' + s]], unit(grip[s])) * 0.03 / U for s in 'LR'}
        a = unit(np.einsum('pij,j->pi', RR[:, ix['hand.R']], aim)); v = f['L'] - f['R']
        off.append(np.linalg.norm(v - (v * a).sum(1, keepdims=True) * a, axis=1) * U)
    j = int(np.argmax(np.linalg.norm(inf['L']['drift'], axis=1)))
    print('%-46s off the line, cells: first frame %.3f, least %.3f, most %.3f | frame %d (most lift): %.3f -> %.3f' % (c, off[0][0], off[0].min(), off[0].max(), fi[m[j]], off[0][j], off[1][j]))
