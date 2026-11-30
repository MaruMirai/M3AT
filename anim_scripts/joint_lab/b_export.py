import bpy, numpy as np, sys
out=sys.argv[sys.argv.index('--')+1]
body=bpy.data.objects['Body']; rig=bpy.data.objects['metarig']
me=body.data; me.calc_loop_triangles()
V=np.array([tuple(body.matrix_world@v.co) for v in me.vertices])
T=np.array([tuple(t.vertices) for t in me.loop_triangles])
P=[list(p.vertices) for p in me.polygons]
deform=[b.name for b in rig.data.bones if b.use_deform]
gi={g.index:g.name for g in body.vertex_groups}
W=np.zeros((len(V),len(deform)))
for v in me.vertices:
    for g in v.groups:
        n=gi[g.group]
        if n in deform: W[v.index,deform.index(n)]=g.weight
heads=np.array([tuple(rig.matrix_world@b.head_local) for b in rig.data.bones if b.use_deform])
tails=np.array([tuple(rig.matrix_world@b.tail_local) for b in rig.data.bones if b.use_deform])
parent=np.array([deform.index(b.parent.name) if b.parent and b.parent.name in deform else -1 for b in rig.data.bones if b.use_deform])
E=np.array([tuple(e.vertices) for e in me.edges])
np.savez(out,V=V,T=T,W=W,names=np.array(deform),heads=heads,tails=tails,parent=parent,E=E,
         P=np.array([len(p) for p in P]), Pv=np.concatenate(P))
print('EXPORTED',V.shape,T.shape,W.shape, 'rig matrix identity', rig.matrix_world==rig.matrix_world.Identity(4))
