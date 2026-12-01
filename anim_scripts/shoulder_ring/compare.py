from ring import *
import itertools, sys
b = body(); s = Score(b); B4 = ['upper_arm.L', 'shoulder.L', 'spine.003', 'spine.002']
fwd = [i for i, n in enumerate(s.names) if n.startswith(('forward', 'across'))]; oth = [i for i, n in enumerate(s.names) if i not in fwd and n != 'rest']
print('samples', len(s.S)); print('%-34s rest  fwd   other | ' % '' + ' '.join(n.replace('forward', 'f')[:9].rjust(9) for n in s.names))
def show(lab, V, T, W, at):
    e = s.score(V, T, W, at); print('%-34s %.3f %.3f %.3f | ' % (lab, e[0], e[fwd].mean(), e[oth].mean()) + ' '.join('%9.3f' % x for x in e), flush=True); return e
def run(lab, V, T, W, ring):
    at = s.near(V, T); show(lab + ' / carried', V, T, W, at)
    for what, vs in (('ring', ring), ('ring+armhole', sorted(set(ring) | set(ARMHOLE)))):
        W2 = s.fit(V, T, W, vs, B4, at); show(lab + ' / fit ' + what, V, T, W2, at)
run('fan (now)', b.V, b.T, b.W, FAN)
# order: 26 front-low, 27 armpit, 28 back-low, 29 back, 30 back-top, 31 top, 32 front-top, 33 front
L = {'even 0.45': [.45] * 8, 'full 0.25 armpit': [.3, .25, .3, .45, .6, .65, .6, .45], 'full 0.4 armpit': [.5, .4, .45, .55, .7, .75, .7, .55],
     'wide front/back': [.5, .3, .5, .75, .75, .65, .75, .75], 'far': [.7, .6, .7, .9, 1.1, 1.2, 1.1, .9]}
for k, v in L.items(): V, T, W, ring = lay(b, v); run(k, V, T, W, ring)
V, T, W, ring = lay(b, L['full 0.4 armpit'], share=(27,)); run('0.4, armpit shared', V, T, W, [r for r in ring if r != 27])
