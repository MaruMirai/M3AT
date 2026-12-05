"""How much of the arms' motion the clips already put on the collar bone, and whether blade.py's turns stack on it (all clip
frames, both arms). Per clip: the clip's own collar turns up and forward, what the rule asks with and without them taken
off, the blade's forward turn and the total forward (own + collar + blade)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shoulder_lift'))
import blade as B
from common import *
import lift as L
b = body(); R, ci, fi, names, bones = clips()
R = R.astype(float)
rows = {}
for s in 'LR':
    d = arm_dir(b, R, bones, s); e = elevation(d)
    ou, of = collar_lift(b, R, bones, s)
    cu, cf, bu, bf, _ = B.angles(b, R, bones, s, own=True)
    cu0, cf0, bu0, bf0, _ = B.angles(b, R, bones, s, own=False)
    g = np.degrees(np.arcsin(np.clip(d @ B.REACH, -1, 1)))
    for k in range(len(names)):
        m = ci == k
        r = rows.setdefault(names[k], dict(n=m.sum(), e=0, ou=-1e9, oun=1e9, of=-1e9, ofn=1e9, ask=0, add=0, cov=0, fwask=0, fwadd=0, bf=0, totf=-1e9, totu=-1e9))
        r['e'] = max(r['e'], e[m].max()); r['ou'] = max(r['ou'], ou[m].max()); r['oun'] = min(r['oun'], ou[m].min())
        r['of'] = max(r['of'], of[m].max()); r['ofn'] = min(r['ofn'], of[m].min())
        r['ask'] = max(r['ask'], (cu0 + bu0)[m].max()); r['add'] = max(r['add'], (cu + bu)[m].max())
        r['fwask'] = max(r['fwask'], cf0[m].max()); r['fwadd'] = max(r['fwadd'], np.abs(cf[m]).max()); r['bf'] = max(r['bf'], bf[m].max())
        r['totf'] = max(r['totf'], (of + cf + bf)[m].max()); r['totu'] = max(r['totu'], (ou + cu)[m].max())
    # global
    print(s, 'frames rule asks up>1:', ((cu0 + bu0) > 1).sum(), ' of those clip already lifts collar >5:', (((cu0 + bu0) > 1) & (ou > 5)).sum(), ' lowered < -5:', (((cu0 + bu0) > 1) & (ou < -5)).sum())
    print(s, 'frames own fwd >10:', (of > 10).sum(), ' with blade fwd >5 on top:', ((of > 10) & (bf > 5)).sum(), ' own fwd + blade fwd + collar fwd max', (of + cf + bf).max().round(1))
    print(s, 'frames blade fwd >1:', (bf > 1).sum(), 'max', bf.max().round(1), '; collar fwd added >1:', (cf > 1).sum(), 'max', cf.max().round(1), '; back <-1:', (cf < -1).sum())
print('\nclips whose own collar bone moves (|up| or |fwd| > 8):')
print('%-44s %5s %6s %6s %6s %6s | %5s %5s | %5s %5s %5s %6s' % ('clip', 'e', 'ownU+', 'ownU-', 'ownF+', 'ownF-', 'ask', 'add', 'fAsk', 'fAdd', 'blF', 'totF'))
for c, r in sorted(rows.items(), key=lambda kv: -max(kv[1]['ou'], -kv[1]['oun'], kv[1]['of'], -kv[1]['ofn'])):
    if max(r['ou'], -r['oun'], r['of'], -r['ofn']) < 8: continue
    print('%-44s %5.0f %6.1f %6.1f %6.1f %6.1f | %5.1f %5.1f | %5.1f %5.1f %5.1f %6.1f' % (c[:44], r['e'], r['ou'], r['oun'], r['of'], r['ofn'], r['ask'], r['add'], r['fwask'], r['fwadd'], r['bf'], r['totf']))
n = sum(1 for r in rows.values() if max(r['ou'], -r['oun'], r['of'], -r['ofn']) < 2)
print('\nclips with collar bone essentially still (<2 deg):', n, 'of', len(rows))
