"""Takes out the Furskin tufts beside the eyes' outer corners (2026-12-07, Maru: seen from the side they lay across the
eyes, and the cheek below has no room for them): the pair that sat there (vertices 616-619, 620-623) and the pair moved
down from over the eyes by move_fur_eye_tufts.py (816-823). Their triangles are dropped from Models/garments/Furskin.glb
and the exported garment_Furskin.txt alike; their vertices stay, unused, so no numbering changes.
Usage (from the repository root): python3 anim_scripts/remove_fur_eye_tufts.py [--write]"""
import sys
import numpy as np
sys.path.insert(0, 'anim_scripts')
import glb_edit as G
GONE = set(range(616, 624)) | set(range(816, 824))
TXT = "M3AT: Maru's 3D Animated Toons/Models/chibi/garment_Furskin.txt"
GLB = 'Models/garments/Furskin.glb'
L = open(TXT).read().split('\n')
v = np.array([[float(x) for x in l.split()[1:4]] for l in L if l.startswith('v ')])
for a in range(616, 824, 4):
    if a in GONE:
        print(a, np.round(v[a:a + 4].mean(0), 3).tolist())
kept = [l for l in L if not (l.startswith('f ') and any(int(x) in GONE for x in l.split()[1:4]))]
print('txt triangles dropped', len(L) - len(kept))
j, binary = G.read_glb(GLB)
pr = G.Prim(j, binary, 0, j['meshes'][0]['primitives'][0])
keep = ~np.isin(pr.tri, list(GONE)).any(1)
print('glb triangles dropped', int((~keep).sum()))
if '--write' in sys.argv:
    open(TXT, 'w').write('\n'.join(kept))
    pr.tri = pr.tri[keep]
    G.write(j, binary, pr, GLB)
    print('written')
