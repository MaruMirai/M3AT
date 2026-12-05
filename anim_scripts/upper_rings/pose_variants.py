"""Poses each variant's .blend in Blender on the shoulder test poses (shoulder_lift_data/demo_poses.npz) and every
third clip frame, and keeps the skinned Body and bones (Models/unused/upper_rings_data/posed_<name>.npz).
  python3 pose_variants.py <name> ...   (name.blend in the data folder; 'v2' is v2_obj.blend, the file as it is)"""
import numpy as np, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '../forearm_twist'))
import pose_all
ROOT = os.path.abspath(os.path.join(HERE, '../..')); D = os.path.join(ROOT, 'Models/unused/upper_rings_data')
def inputs():
    P = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/demo_poses.npz')); C = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz'))
    assert list(P['bones']) == list(C['bones']); ids = np.arange(0, len(C['R']), 3)
    names = [str(n) for n in P['names']] + ['%s@%d' % (C['names'][C['clip'][i]], C['frame'][i]) for i in ids]
    return np.concatenate([P['R'], C['R'][ids]]), list(P['bones']), names, len(P['R'])
if __name__ == '__main__':
    R, bones, names, nd = inputs()
    for n in sys.argv[1:]:
        f = os.path.join(D, ('v2_obj' if n == 'v2' else n) + '.blend'); X, K, kn = pose_all.run(f, R, bones, jobs=10)
        np.savez(os.path.join(D, 'posed_%s.npz' % n), X=X, K=K, bones=np.array(kn), names=np.array(names), ndemo=nd); print('posed', n, X.shape)
