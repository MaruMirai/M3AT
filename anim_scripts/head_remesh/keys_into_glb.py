"""python3 anim_scripts/head_remesh/keys_into_glb.py <export folder> <garment .glb> ... [--style Humanoid]

Writes a body style's keys (the style's and its corrections, Humanoid_Fat...) from an export's garment files into the
.glb files as morph targets, without Blender: style_keys_to_glb.py does the same through Blender's glTF import and
export, which on three hats (eltexSkullcap, tailcap, tortureCrown, 2026-12-13) gave back more vertices than it read
and failed its check. Here the file's own accessors are kept and only targets added (one by that name already there is
replaced). Each .glb vertex is matched to the export's vertex at its place (within NEAR); one primitive a file."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from glb_edit import Prim, read_glb, to_blender, to_gltf, world_matrix, write

SCALE = 23.6143   # rig units a cell (style_keys_to_glb.py's): game = (-x, z, -y) / SCALE
NEAR = 0.002      # rig units

args = sys.argv[1:]
style = 'Humanoid'
if '--style' in args:
    i = args.index('--style'); style = args[i + 1]; del args[i:i + 2]
folder, glbs = args[0], args[1:]


def to_rig(v):
    return np.array([-SCALE * v[0], -SCALE * v[2], SCALE * v[1]])


def read_garment(path):
    verts, keys, cur = [], {}, None
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == 'v':
            verts.append(to_rig([float(x) for x in p[1:4]]))
        elif p[0] == 'key':
            cur = p[1]; keys[cur] = {}
        elif p[0] == 'd' and cur:
            keys[cur][int(p[1])] = to_rig([float(x) for x in p[2:5]])
        elif p[0] not in ('db', 'dc'):
            cur = None
    return np.array(verts), keys


for path in glbs:
    name = os.path.splitext(os.path.basename(path))[0]
    name = name[:1].upper() + name[1:]
    gv, gkeys = read_garment(os.path.join(folder, 'garment_%s.txt' % name))
    wanted = [k for k in gkeys if k == style or k.startswith(style + '_')]
    j, binary = read_glb(path)
    assert len(j['meshes']) == 1 and len(j['meshes'][0]['primitives']) == 1, path
    prim = j['meshes'][0]['primitives'][0]
    pr = Prim(j, binary, 0, prim)
    M = world_matrix(j, 0)
    m3 = np.linalg.inv(M[:3, :3])
    P = to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3])
    d = np.linalg.norm(P[:, None, :] - gv[None], axis=2)
    match = d.argmin(1)
    worst = d[np.arange(len(P)), match].max()
    assert worst < NEAR, '%s: a vertex is %.4f from the export\'s nearest' % (path, worst)
    names = j['meshes'][0].setdefault('extras', {}).setdefault('targetNames', [None] * len(prim.get('targets', [])))
    for k in wanted:
        moves = np.array([m3 @ to_gltf(gkeys[k].get(int(i), np.zeros(3))) for i in match])
        if k in names:
            t = names.index(k)
            pr.targets[t]['POSITION'] = moves
            continue
        j['accessors'].append({'componentType': 5126, 'count': int(len(moves)), 'type': 'VEC3'})
        prim.setdefault('targets', []).append({'POSITION': len(j['accessors']) - 1})
        pr.targets.append({'POSITION': moves})
        names.append(k)
    write(j, binary, pr, path)
    # read back: same places, the keys as given
    j2, b2 = read_glb(path)
    p2 = Prim(j2, b2, 0, j2['meshes'][0]['primitives'][0])
    n2 = j2['meshes'][0]['extras']['targetNames']
    err = max(np.abs(p2.targets[n2.index(k)]['POSITION'] - pr.targets[names.index(k)]['POSITION']).max() for k in wanted)
    same = np.abs(p2.attrs['POSITION'] - pr.attrs['POSITION']).max()
    print('KEYS %s: %d vertices (match within %.5f), places moved %.6f, keys %s written within %.6f'
          % (path, len(P), worst, same, ', '.join(wanted), err))
