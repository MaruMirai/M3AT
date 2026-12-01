"""What to do about both hands on one thing, in named clips (a list made by eye from their names, not a detector): the
off hand's slip against the holding hand with the lift left alone, at half strength, with both wrists put back, and with
only the off arm re-aimed to follow the holding hand (R; the tools' and these weapons' hand). Worst frame of each, and
how far an elbow has to move for it. The lift is EXCESS."""
from lift import *
import sys
b = body(); R, ci, fi, names, bones = clips(); R = R.astype(float)
C = [c for c in names if any(c.startswith(x) for x in ('melee_down_butt', 'melee_down_jab', 'melee_butt_heavy', 'melee_jab_heavy', 'aim_rifle', 'fire_rifle')) or c in
     ('work_axe', 'work_dig', 'work_pickaxe', 'work_scythe', 'work_broom', 'work_stir_campfire_sit', 'work_fish')]
print('%-44s %6s | slip: alone  half | both back: slip elbow | off arm follows: slip elbow' % ('clip', 'drift'))
best = {}
for c in C:
    m = np.where(ci == names.index(c))[0]; Rk = R[m]; on = np.ones(len(m), bool)
    res = [lift(b, Rk, bones)[1], lift(b, Rk, bones, scale=0.5)[1], lift(b, Rk, bones, reaim=on)[1], lift(b, Rk, bones, follow='R')[1]]
    sl = [np.linalg.norm(i['L']['drift'] - i['R']['drift'], axis=1) for i in res]; el = [max(i['L']['elbow'].max(), i['R']['elbow'].max()) for i in res]
    dr = max(np.linalg.norm(res[0][s]['drift'], axis=1).max() for s in 'LR'); best[c] = (sl[0].max(), int(m[sl[0].argmax()]))
    if dr > 0.05: print('%-44s %6.2f |      %5.2f %5.2f |          %5.2f %5.2f |                  %5.2f %5.2f' % (c, dr, sl[0].max(), sl[1].max(), sl[2].max(), el[2], sl[3].max(), el[3]))
print('drift 0.05 or less:', [str(c) for c in C if best[c][0] <= 0.05])
if '--sheet' in sys.argv:
    sys.argv = ['x']; exec(open('render_sheets.py').read().split("for shape in (sys.argv")[0])
    RA, ci2, fi2, nm, bones = clips(); pick = sorted(best, key=lambda c: -best[c][0])[:6]; Rk = np.array([RA[best[c][1]] for c in pick]).astype(float); on = np.ones(len(pick), bool)
    V, I = [], []; X0, p0 = posed(b0, Rk); V.append(('plain', X0, T)); I.append(None)
    for l, kw in (('lifted, hands left to drift', {}), ('lifted, both wrists put back', dict(reaim=on)), ('lifted, the off (left) arm follows the right hand', dict(follow='R'))):
        RR, i = lift(b0, Rk, bones, **kw); V.append((l, posed(b0, RR)[0], T)); I.append(i)
    def note(k, i): return '' if k == 0 else 'hands apart by %.2f; elbow moved %.2f' % (np.linalg.norm(I[k]['L']['drift'][i] - I[k]['R']['drift'][i]), max(I[k]['L']['elbow'][i], I[k]['R']['elbow'][i]))
    S.sheet(os.path.join(PREV, 'holds.png'), [('%s@%d' % (c, fi[best[c][1]]), 'arms', i) for i, c in enumerate(pick)], V, S.centre_of(p0), note, 230)
