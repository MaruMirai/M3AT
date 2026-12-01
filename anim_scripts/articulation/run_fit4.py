"""The fit chosen: normals count 2 on the hips and waist (below z 15.9, off the hands), 1 elsewhere. -> f4.npz"""
from run_fit2_data import *
low = (b.V[:, 2] < 15.9) & (np.abs(b.V[:, 0]) < 4.0)
W, names, push = fit_push(b, Rt, rb, Xt, mi, EX, 8, quiet=False, nk=np.where(low, 2.0, 1.0)); rig = Rig(b, EX + (push,), True); report('chosen', W, names, rig)
np.savez(DATA + '/f4.npz', W=W, names=np.array(names), push=np.array(push.names), **{'th_' + n: push.theta[n] for n in push.names})
