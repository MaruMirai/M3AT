"""Each upper-arm middle-ring vertex (454-461, mirrored 470-477) takes K of its shoulder-ring neighbour's weights, the rest arm_mid."""
import bpy, sys
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; K=float(a[1])
body=bpy.data.objects['Body']; me=body.data; rig=bpy.data.objects['metarig']
deform={b.name for b in rig.data.bones if b.use_deform}; G=body.vertex_groups; gn=[g.name for g in G]
pairs={454:434,455:409,456:413,457:429,458:430,459:431,460:432,461:433}
def mir(i):
    c=me.vertices[i].co; return min(range(len(me.vertices)),key=lambda j:(me.vertices[j].co-type(c)((-c.x,c.y,c.z))).length)
def bw(i): return {gn[g.group]:g.weight for g in me.vertices[i].groups if gn[g.group] in deform and g.weight>0}
for s in 'LR':
    for v,n in pairs.items():
        vv,nn=(v,n) if s=='L' else (mir(v),mir(n))
        old=bw(vv); assert set(old)=={'arm_mid.'+s}, (vv,old)
        new={'arm_mid.'+s:1-K}
        for b,w in bw(nn).items(): new[b]=new.get(b,0)+K*w
        for b in old: G[b].remove([vv])
        for b,w in new.items(): G[b].add([vv],w,'REPLACE')
        print('SET',vv,{b:round(w,3) for b,w in new.items()})
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED',out)
