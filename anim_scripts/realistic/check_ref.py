"""The reference check_blend.py compares with.  python check_ref.py <out.npz>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stack import *
b, s, hd, r = bodies(); L, G = frame(b, s); RPose.girth = GIRTH; out = dict(chibi=b.V, chibihead=hd['V'], rest=s.V, head=r['HV'])
for k in ('Fat', 'Hulk', 'Thin', 'Female', 'Pregnant'): out['mix_' + k] = stacked(b, s, L, [(k, 1)], 'chosen').V
out['nose'] = r['HV'] + hd['key_Nose_Pig']; out['shrunk'] = r['HV'] + hd['key_ShrinkHead']
fore = b.head['hand.L'] - b.head['forearm.L']; z = b.M[b.bi['elbow_crease.L']][:3, 2]
turns = {'forearm.L': axm(np.cross(fore, z), 90), 'shin.L': axm([1, 0, 0], 90), 'thigh.L': axm([1, 0, 0], -90), 'upper_arm.L': axm([0, 1, 0], 45)}
base = [n for n in b.bones if not is_helper(n)]
for bone, M in turns.items():
    R = np.repeat(np.eye(3)[None], len(base), 0)
    for i, n in enumerate(base):
        k = n
        while k:
            if k == bone: R[i] = M; break
            k = b.bones[b.parent[b.bi[k]]] if b.parent[b.bi[k]] >= 0 else None
    out['turn_' + bone] = M; out['pose_' + bone] = skin(s, RPose(s, R[None], base))[0]
np.savez(sys.argv[1], **out)
