import bpy, numpy as np, re, sys
for o in bpy.data.objects:
    if o.mode!='OBJECT': bpy.context.view_layer.objects.active=o; bpy.ops.object.mode_set(mode='OBJECT')
body=bpy.data.objects['Body']; me=body.data
B=np.array([v.co[:] for v in me.vertices]); N=len(B)
D=np.linalg.norm((B*[-1,1,1])[:,None]-B[None],axis=2); mir=D.argmin(1); dist=D.min(1)
print('one-to-one', len(set(mir))==N, 'involution', all(mir[mir]==np.arange(N)))
# topological check: neighbours of i map to neighbours of mir[i]
adj=[set() for _ in range(N)]
for e in me.edges: a,b=e.vertices; adj[a].add(b); adj[b].add(a)
badtopo=[i for i in range(N) if {mir[j] for j in adj[i]}!=adj[mir[i]]]
print('topology mismatches', badtopo[:30], len(badtopo))
off=np.where(dist>1e-4)[0]
print('basis off mirror (>1e-4):', len(off)); 
for i in off: print('  ',i,mir[i],B[i].round(3),'off %.4f'%dist[i])
SIDE=re.compile(r'(?<=[._])([LR])(?=$|[._])'); flip=lambda n: SIDE.sub(lambda m:{'L':'R','R':'L'}[m.group(1)],n)
gn=[g.name for g in body.vertex_groups]; W=np.zeros((N,len(gn)))
for v in me.vertices:
    for g in v.groups: W[v.index,g.group]=g.weight
perm=[gn.index(flip(n)) if flip(n) in gn else -1 for n in gn]
print('groups without a pair', [n for n,p in zip(gn,perm) if p<0])
Wf=W[:,perm]; wd=np.abs(W-Wf[mir]).max(1); bad=np.where(wd>2e-3)[0]
print('weights off mirror:',len(bad))
for i in bad[:40]:
    k=np.argmax(np.abs(W[i]-Wf[mir[i]])); print('  ',i,mir[i],B[i].round(2),gn[k],round(W[i,k],3),'vs',round(Wf[mir[i],k],3))
kb=me.shape_keys.key_blocks
for k in kb[1:]:
    K=np.array([p.co[:] for p in k.data])-B; e=np.linalg.norm(K-K[mir]*[-1,1,1],axis=1); w=np.where(e>1e-3)[0]
    print('key',k.name,'max %.4f'%e.max(),'n',len(w), list(w[np.argsort(-e[w])][:8]))
uv=me.uv_layers.active; print('uv', uv.name if uv else None)
