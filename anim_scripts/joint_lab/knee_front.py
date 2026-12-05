"""Knee front weights for a round knee (2026-12-02): ring A's front three (376-378, left) take A_HALF of knee_half and
the rest thigh; ring B's front three (441-443) take B_SHIN of the shin and the rest knee_half. Both knees, the right by
mirror. blender -b <in> --python knee_front.py -- <out> <A_HALF> <B_SHIN>"""
import bpy, sys
a=sys.argv[sys.argv.index('--')+1:]; out, AH, BS = a[0], float(a[1]), float(a[2])
body=bpy.data.objects['Body']; me=body.data; rig=bpy.data.objects['metarig']
deform={b.name for b in rig.data.bones if b.use_deform}; G=body.vertex_groups; gn=[g.name for g in G]
def mir(i):
    c=me.vertices[i].co; return min(range(len(me.vertices)),key=lambda j:(me.vertices[j].co.x+c.x)**2+(me.vertices[j].co.y-c.y)**2+(me.vertices[j].co.z-c.z)**2)
SET={376:{'thigh':1-AH,'knee_half':AH},377:{'thigh':1-AH,'knee_half':AH},378:{'thigh':1-AH,'knee_half':AH},
     441:{'knee_half':1-BS,'shin':BS},442:{'knee_half':1-BS,'shin':BS},443:{'knee_half':1-BS,'shin':BS}}
for s in 'LR':
    for v,ws in SET.items():
        vv=v if s=='L' else mir(v)
        assert (me.vertices[vv].co.x>0)==(s=='L')
        for g in me.vertices[vv].groups:
            if gn[g.group] in deform: G[gn[g.group]].remove([vv])
        for b,w in ws.items():
            if w>0: G[b+'.'+s].add([vv],w,'REPLACE')
        print('SET',vv,{b+'.'+s:round(w,2) for b,w in ws.items()})
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED',out)
