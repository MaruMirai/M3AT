import bpy, sys, numpy as np
out = sys.argv[sys.argv.index('--')+1]; o = bpy.data.objects['Body']; me=o.data; K={}
B=np.array([v.co for v in me.vertices])
for k in me.shape_keys.key_blocks[1:]: K[k.name]=np.array([p.co for p in k.data])
names=[g.name for g in o.vertex_groups]; W=np.zeros((len(B),len(names)))
for v in me.vertices:
    for g in v.groups: W[v.index,g.group]=g.weight
T=[]; 
for p in me.polygons:
    vs=list(p.vertices)
    for i in range(1,len(vs)-1): T.append((vs[0],vs[i],vs[i+1]))
np.savez(out,B=B,W=W,names=np.array(names),T=np.array(T),**{'k_'+n:x for n,x in K.items()}); print('DONE')
