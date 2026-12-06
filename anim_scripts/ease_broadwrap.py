"""Gives the broadwrap (Models/garments/broadwrap.glb, hand-edited, not remade by make_hats.py) room over the shoulders:
its lower part pushed out along its normals by up to EASE cells at the hem, nothing from the chin up. Its hem lay
0.007-0.013 cells over the shirt's shoulders, and is weighted to the collarbone where the shirt under it goes with the
upper arm, so a raised arm (aiming) put the shirt's shoulder through it (2026-12-05).
   python3 anim_scripts/ease_broadwrap.py <in.glb> <out.glb> [ease cells]"""
import json, struct, sys
import numpy as np

FIGURE_HEIGHT = 1.25
EASE = float(sys.argv[3]) if len(sys.argv) > 3 else 0.025
FULL, NONE = 0.80, 0.90      # game heights (cells): the full push at and below FULL, none at and above NONE

b = open(sys.argv[1], 'rb').read()
n = struct.unpack('<I', b[12:16])[0]
j = json.loads(b[20:20 + n])
bin_at = 20 + n + 8
prim = j['meshes'][0]['primitives'][0]
def view(acc):
    a = j['accessors'][acc]; v = j['bufferViews'][a['bufferView']]
    at = bin_at + v.get('byteOffset', 0) + a.get('byteOffset', 0)
    return at, a['count']
pat, pc = view(prim['attributes']['POSITION'])
P = np.frombuffer(b, np.float32, pc * 3, pat).reshape(-1, 3).copy()
iat, ic = view(prim['indices'])
ct = j['accessors'][prim['indices']]['componentType']
F = np.frombuffer(b, np.uint16 if ct == 5123 else np.uint32, ic, iat).reshape(-1, 3)
# glTF is y up, as the game: the scale to cells from the height of the head's top, read off skin.txt's own export
# (the garment's game y range over its glTF y range).
lo, hi = 0.75106, 1.26989     # garment_Broadwrap.txt's y range, cells
k = (hi - lo) / (P[:, 1].max() - P[:, 1].min())
y = (P[:, 1] - P[:, 1].min()) * k + lo
# normals by place (UV or flat-shading copies share one), area weighted
key = [tuple(np.round(p, 5)) for p in P]
ids = {}; group = np.array([ids.setdefault(t, len(ids)) for t in key])
N = np.zeros((len(ids), 3))
fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
for c in range(3):
    np.add.at(N, group[F[:, c]], fn)
N /= np.linalg.norm(N, axis=1, keepdims=True)
# outward: away from the head's axis, as the cloth's own winding may not say
centre = P.mean(0)
out = P - centre; out[:, 1] = 0
flip = (N[group] * out).sum(1) < 0
t = np.clip((NONE - y) / (NONE - FULL), 0, 1); t = t * t * (3 - 2 * t)
push = N[group] * np.where(flip, -1, 1)[:, None] * (t * EASE / k)[:, None]
P2 = (P + push).astype(np.float32)
print('moved %d of %d, most %.4f cells, %d normals flipped' % ((t > 0).sum(), len(P), (np.linalg.norm(push, axis=1) * k).max(), flip.sum()))
a = j['accessors'][prim['attributes']['POSITION']]; a['min'] = P2.min(0).tolist(); a['max'] = P2.max(0).tolist()
js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
rest = bytearray(b[20 + n:]); rest[pat - (20 + n):pat - (20 + n) + P2.nbytes] = P2.tobytes()
body = struct.pack('<II', len(js), 0x4E4F534A) + js + bytes(rest)
open(sys.argv[2], 'wb').write(struct.pack('<III', 0x46546C67, 2, 12 + len(body)) + body)
