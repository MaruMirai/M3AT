"""Checks a built rig against the lab: Blender's own posed body in the battery, vertex by vertex.  <fit npz name> <b_check out.npz> [poses.npz]"""
import sys
from push import *
b = Body('nwfix.npz'); f = np.load(DATA + '/%s.npz' % sys.argv[1]); push = Push(list(f['push']))
for k in push.names: push.theta[k] = f['th_' + k]
rig = Rig(b, (h_twist, h_spine, h_ends, push), True); d = np.load(sys.argv[3] if len(sys.argv) > 3 else DATA + '/battery.npz')
p = rig.pose(d['R'], list(d['bones'])); X = lbs(b.V, f['W'], *p.arrays(rig.names)); e = np.abs(X - np.load(sys.argv[2])['X']).max((1, 2))
print('worst difference from Blender %.5f over %d poses; worst ones %s' % (e.max(), len(e), [(str(d['names'][i]), round(float(e[i]), 4)) for i in np.argsort(-e)[:6]]))
