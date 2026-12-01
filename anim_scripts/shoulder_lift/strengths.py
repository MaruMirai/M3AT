"""How much to lift: the plain body, the steady share (RHYTHM) and only the excess past 120 degrees (EXCESS), bare body."""
import sys; sys.argv = ['x', 'none']
src = open('render_sheets.py').read().split("for shape in (sys.argv")[0]; exec(src)
X0, p0 = posed(b0, R); V = [('plain', X0, T)]; I = [None]
for l, p in (('steady share from 80 (RHYTHM)', RHYTHM), ('only the excess past 120 (EXCESS)', EXCESS)):
    RR, i = lift(b0, R, bones, p); V.append((l, posed(b0, RR)[0], T)); I.append(i)
def note(k, i):
    return 'arm %.0f up' % lift_e[i] if k == 0 else 'collar up %.0f: own joint %.0f; hand moved %.2f' % (I[k]['L']['up'][i], lift_e[i] - I[k]['L']['up'][i], np.linalg.norm(I[k]['L']['drift'][i]))
lift_e = I[1]['L']['e']
S.sheet(os.path.join(PREV, 'strengths.png'), [(n, 'arm1', i) for i, n in enumerate(names[:ntest]) if any(x in n for x in ('120', '150', '170')) and 'both' not in n], V, S.centre_of(p0), note, 230)
