"""Reads every clip of anim.txt into one array of Blender-space world turns per bone (animread.py), for the shoulder lift's
measures: Models/unused/shoulder_lift_data/clips.npz: R [frames, bones, 3, 3] float32, clip [frames] (index into names),
frame [frames], names, bones."""
import numpy as np, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '../night_weights'))
from animread import read
clips, bones, parents, rest = read()
names = sorted(clips); R, ci, fi = [], [], []
for k, c in enumerate(names):
    r = clips[c][0]; R.append(r.astype(np.float32)); ci += [k] * len(r); fi += list(range(len(r)))
out = os.path.join(HERE, '../../Models/unused/shoulder_lift_data/clips.npz')
np.savez_compressed(out, R=np.concatenate(R), clip=np.array(ci), frame=np.array(fi), names=np.array(names), bones=np.array(bones))
print('cached', len(names), 'clips', len(ci), 'frames')
