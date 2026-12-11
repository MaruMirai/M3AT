"""Extracts the reference character (Maru's download, 'Character Export.blend', 2026-12-09) as triangles: the bare body
(the biggest loose part of Character_001: neck down, no hands, a T-pose) and the head (the second biggest: a skull with
eye holes), with the eye line from the eyeballs (the two loose parts in front, 0.04-0.17 off the middle). The hair cards,
glasses and the Cloth object are left out. Already facing -y, z up, as our figure.
  blender -b --disable-autoexec <Character Export.blend> --python ref_character.py -- <out.npz>"""
import bpy, bmesh, sys, numpy as np
out = sys.argv[sys.argv.index('--') + 1]
o = bpy.data.objects['Character_001']; mw = o.matrix_world
bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(mw); bmesh.ops.triangulate(bm, faces=bm.faces[:])
bm.verts.ensure_lookup_table()
seen = set(); comps = []
for v in bm.verts:
    if v.index in seen: continue
    st = [v]; comp = []; seen.add(v.index)
    while st:
        x = st.pop(); comp.append(x.index)
        for e in x.link_edges:
            y = e.other_vert(x)
            if y.index not in seen: seen.add(y.index); st.append(y)
    comps.append(comp)
comps.sort(key=len, reverse=True)
V = np.array([tuple(v.co) for v in bm.verts]); F = np.array([[v.index for v in f.verts] for f in bm.faces])
def part(ids):
    ids = np.array(sorted(ids)); remap = -np.ones(len(V), int); remap[ids] = np.arange(len(ids))
    keep = np.all(remap[F] >= 0, axis=1); return V[ids], remap[F[keep]]
PB, TB = part(comps[0]); PH, TH = part(comps[1])
eyes = [c for c in comps[2:] if len(c) == len(comps[2]) or len(c) == len(comps[3])][:2]
E = V[np.concatenate(eyes)]
np.savez(out, PB=PB, TB=TB, PH=PH, TH=TH, eye=E[:, 2].mean(), eyes=E)
print('REF body %d verts %d tris z %.3f-%.3f; head %d verts z %.3f-%.3f; eye line %.3f' % (len(PB), len(TB), PB[:, 2].min(), PB[:, 2].max(),
      len(PH), PH[:, 2].min(), PH[:, 2].max(), E[:, 2].mean()))
