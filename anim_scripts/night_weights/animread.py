"""Reads anim.txt (the game's clips, game model space) into per-frame bone turns, in Blender's space.
anim.txt's k lines carry each deforming bone's turn from rest (a world-space quaternion, w x y z) and where its rest
head goes, in cells, in the game's space: Blender (x, y, z) -> (-x, z, -y) * scale (export_frames.GAME)."""
import numpy as np
ANIM = "/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/chibi/anim.txt"
G = np.array([[-1, 0, 0], [0, 0, 1], [0, -1, 0]], float)   # Blender -> game

def qmat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])

def read(path=ANIM, want=None):
    """{clip: (R [frames, bones, 3, 3] in Blender space, H [frames, bones, 3] game heads)}, bones, parents, rest heads."""
    bones, parents, rest = [], [], []
    clips = {}; cur = None
    with open(path) as f:
        for line in f:
            p = line.split()
            if not p or p[0][0] == '#': continue
            if p[0] == 'bone':
                bones.append(p[1]); rest.append(list(map(float, p[2:5]))); parents.append(int(p[5]))
            elif p[0] == 'clip':
                cur = p[1] if (want is None or p[1] in want) else None
                if cur: clips[cur] = []
            elif p[0] == 'k' and cur:
                clips[cur].append(list(map(float, p[1:8])))
    nb = len(bones); out = {}
    for c, ks in clips.items():
        a = np.array(ks).reshape(-1, nb, 7)
        R = np.array([[G.T @ qmat(k[:4]) @ G for k in fr] for fr in a])
        out[c] = (R, a[:, :, 4:7])
    return out, bones, parents, np.array(rest)
