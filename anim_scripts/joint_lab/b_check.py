import bpy, bmesh, numpy as np, sys, math
from mathutils import Matrix, Vector
out=sys.argv[sys.argv.index('--')+1]
body=bpy.data.objects['Body']; rig=bpy.data.objects['metarig']
bm=bmesh.new(); bm.from_mesh(body.data)
loose=[e for e in bm.edges if not e.link_faces]
print('LOOSE edges',len(loose),[tuple(v.index for v in e.verts) for e in loose][:20])
print('LOOSE verts',len([v for v in bm.verts if not v.link_faces]))
nonman=[e for e in bm.edges if len(e.link_faces)>2]; print('NONMANIFOLD',len(nonman))
# weight sums of deform groups
deform={b.name for b in rig.data.bones if b.use_deform}
names={g.index:g.name for g in body.vertex_groups}
sums=[sum(g.weight for g in v.groups if names[g.group] in deform) for v in body.data.vertices]
print('WEIGHT SUM min %.3f max %.3f; under 0.99: %s'%(min(sums),max(sums),[i for i,s in enumerate(sums) if s<0.99][:20]))
print('MODS',[(m.type,getattr(m,'use_deform_preserve_volume',None),getattr(m,'use_vertex_groups',None)) for m in body.modifiers], 'parent',body.parent and body.parent.name)
# pose the forearm by a world-axis turn about its head, as jointlab does
ax=Vector([float(x) for x in sys.argv[sys.argv.index('--')+2:sys.argv.index('--')+5]])
res={}
for deg in (90,145):
    for pb in rig.pose.bones: pb.matrix_basis=Matrix()
    pb=rig.pose.bones['forearm.L']
    bpy.context.view_layer.update()
    R=Matrix.Rotation(math.radians(deg),4,ax)
    M=rig.matrix_world.inverted() @ (Matrix.Translation(rig.matrix_world@pb.head) @ R @ Matrix.Translation(-(rig.matrix_world@pb.head))) @ rig.matrix_world @ pb.matrix
    pb.matrix=M
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get(); ev=body.evaluated_get(dg); me=ev.to_mesh()
    res['P%d'%deg]=np.array([tuple(body.matrix_world@v.co) for v in me.vertices]); ev.to_mesh_clear()
np.savez(out,**res)
