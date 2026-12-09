"""Extracts a reference head's skin from a VRoid (VRM 0.x) model as triangles, turned to face -y as our figure does:
the Face mesh's skin and eye whites (filling the eyes), and the Body mesh's skin and hair cap above the neck.
Also writes the landmarks fit_head.py aligns by: chin, eye line (eye whites' middle), crown, skull width at the eyes.
  blender -b --disable-autoexec --python ref_head.py -- <model .vrm/.glb> <out.npz>
VRoid's sample models (Base_Female, Base_Male, AvatarSample_*) are CC0: the licence is in each file's VRM meta."""
import bpy, sys, numpy as np
src, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
P, T, eyes = [], [], []
def take(o, keep):
    me = o.data; me.calc_loop_triangles(); mw = o.matrix_world
    V = np.array([tuple(mw @ v.co) for v in me.vertices])
    used = {}
    for t in me.loop_triangles:
        mat = me.materials[t.material_index].name if me.materials else ''
        if not keep(mat, V[list(t.vertices)]): continue
        if 'EyeWhite' in mat: eyes.extend(V[list(t.vertices)])
        tri = []
        for i in t.vertices:
            if i not in used: used[i] = len(P); P.append(V[i])
            tri.append(used[i])
        T.append(tri)
face = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Face'))
body = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Body'))
fz = np.array([tuple(face.matrix_world @ v.co) for v in face.data.vertices])[:, 2].min()   # the chin
take(face, lambda m, v: m.endswith(('Face_00_SKIN', 'EyeWhite_00_EYE')))
take(body, lambda m, v: ('SKIN' in m or 'HairBack' in m) and v[:, 2].min() > fz - 0.005)
P = np.array(P) * [-1, -1, 1]   # turned half round about z: VRoid faces +y, our figure -y
eyes = np.array(eyes) * [-1, -1, 1]
eye = eyes[:, 2].mean(); chin = P[:, 2].min(); top = P[:, 2].max()
band = P[np.abs(P[:, 2] - eye) < 0.01]
np.savez(out, P=P, T=np.array(T), chin=chin, eye=eye, top=top, half_w=np.abs(band[:, 0]).max(), front=P[:, 1].min(), back=P[:, 1].max(), eyes=eyes)
print('REF', len(P), len(T), 'chin %.4f eye %.4f top %.4f (eye at %.3f of the height) half width %.4f depth %.4f' %
      (chin, eye, top, (eye - chin) / (top - chin), np.abs(band[:, 0]).max(), np.ptp(P[:, 1])))
