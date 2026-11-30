import bpy, numpy as np, sys
o=bpy.data.objects['Body']; kb=o.data.shape_keys.key_blocks
B=np.array([tuple(v.co) for v in kb[0].data])
np.savez(sys.argv[-1], **{k.name: np.array([tuple(v.co) for v in k.data])-B for k in kb[1:]}, uv=np.array([tuple(l.uv) for l in o.data.uv_layers.active.data]))
