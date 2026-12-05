# Checks a remeshed Head: closed, winding, faces turned in (from the head's middle; the ear hollows are, on the old
# head too), symmetry, weight sums, each shape key's spread and symmetry, and the triangles' least angles.
#   blender -b <file.blend> --python anim_scripts/head_remesh/check_head.py
import bpy, bmesh, numpy as np
h=bpy.data.objects['Head']; m=h.data
bm=bmesh.new(); bm.from_mesh(m)
print('CHK boundary', sum(e.is_boundary for e in bm.edges), 'nonmanifold', sum(not e.is_manifold for e in bm.edges), 'tris', len(bm.faces), 'verts', len(bm.verts))
C=np.array([0,0.2,24.0-0.141])
bad=0
for f in bm.faces:
    c=np.array(f.calc_center_median()); n=np.array(f.normal)
    if n@(c-C)<0: bad+=1
print('CHK faces turned in (from the middle)', bad)
# consistent winding
inc=sum(1 for e in bm.edges if len(e.link_faces)==2 and e.link_loops[0].vert==e.link_loops[1].vert)
print('CHK edges with clashing winding', inc)
P=np.array([tuple(v.co) for v in m.vertices])
mir=np.array([np.linalg.norm(P-p*[-1,1,1],axis=1).min() for p in P]); print('CHK mirror err max %.2e'%mir.max())
W=np.zeros(len(P))
for v in m.vertices: W[v.index]=sum(g.weight for g in v.groups)
print('CHK weight sums', W.min().round(4), W.max().round(4))
kb=m.shape_keys.key_blocks
for k in kb[1:]:
    D=np.array([tuple(k.data[i].co) for i in range(len(P))])-P
    # mirror check of key
    err=0
    for i,p in enumerate(P):
        j=np.linalg.norm(P-p*[-1,1,1],axis=1).argmin(); err=max(err,np.abs(D[j]-D[i]*[-1,1,1]).max())
    print('CHK key %-14s moved %3d max %.3f mirror err %.1e'%(k.name,(np.linalg.norm(D,axis=1)>1e-4).sum(),np.linalg.norm(D,axis=1).max(),err))
# min edge, angle
angs=[]
for f in bm.faces:
    vs=[np.array(v.co) for v in f.verts]
    for k in range(3):
        a=vs[(k+1)%3]-vs[k]; b=vs[(k+2)%3]-vs[k]; angs.append(np.degrees(np.arccos(np.clip(a@b/np.linalg.norm(a)/np.linalg.norm(b),-1,1))))
angs=np.array(angs).reshape(-1,3).min(1); print('CHK whole head least angle min %.1f p10 %.1f median %.1f'%(angs.min(),np.percentile(angs,10),np.median(angs)))
