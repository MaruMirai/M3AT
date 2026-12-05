"""Every clip frame posed on a v2 file: X, K and the clips' names kept in <out.npz>.  python3 base_run.py <file> <out.npz>"""
import sys, time, numpy as np, os
import pose_all
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..'))
D = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); t = time.time()
X, K, n = pose_all.run(sys.argv[1], D['R'], D['bones'])
np.savez(sys.argv[2], X=X, K=K, bones=np.array(n), clip=D['clip'], frame=D['frame'], clips=D['names']); print(X.shape, K.shape, round(time.time() - t))
