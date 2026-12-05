"""One export's anim.txt as clips.npz's layout (Blender-space world turns per clip bone, as shoulder_lift/cache_clips.py
writes), reading a v2 export's `keyed N` line (each frame has k lines for the first N bones only).
   python3 cache_anim.py <anim.txt> <out.npz>"""
import numpy as np, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../night_weights'))
from animread import qmat, G
bones, keyed, clips, cur = [], None, {}, None
for line in open(sys.argv[1]):
    p = line.split()
    if not p or p[0][0] == '#': continue
    if p[0] == 'bone': bones.append(p[1])
    elif p[0] == 'keyed': keyed = int(p[1])
    elif p[0] == 'clip': cur = p[1]; clips[cur] = []
    elif p[0] == 'k' and cur: clips[cur].append(list(map(float, p[1:8])))
nb = keyed or len(bones); names = sorted(clips); R, ci, fi = [], [], []
for k, c in enumerate(names):
    a = np.array(clips[c]).reshape(-1, nb, 7)
    R.append(np.array([[G.T @ qmat(q[:4]) @ G for q in fr] for fr in a], np.float32)); ci += [k] * len(a); fi += list(range(len(a)))
np.savez_compressed(sys.argv[2], R=np.concatenate(R), clip=np.array(ci), frame=np.array(fi), names=np.array(names), bones=np.array(bones[:nb]))
print('cached', len(names), 'clips', len(ci), 'frames,', nb, 'bones')
