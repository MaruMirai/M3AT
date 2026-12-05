"""Blender: a blade file's demo frames posed with four settings of t0, t1, from and to, for blade_tune_report.py.
  blender -b <blade file> --python blade_tune.py -- <out.npz>"""
import bpy,sys,numpy as np
out=sys.argv[-1]; sc=bpy.context.scene; rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']; ms={m.frame:m.name for m in sc.timeline_markers}; r={}
for lab,(t0,t1,a,b) in {'now':(.3,.6,40,100),'30-80':(.3,.6,30,80),'20-70':(.3,.6,20,70),'t1 .7':(.3,.7,40,100)}.items():
    for k,v in zip(('t0','t1','from','to'),(t0,t1,a,b)): rig['arm_ring_'+k]=float(v)
    rig.update_tag(); X=[];M=[];C=[]
    for f in sorted(ms):
        sc.frame_set(f); bpy.context.view_layer.update(); e=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        X.append([tuple(e.matrix_world@v.co) for v in e.data.vertices]); d=lambda n: np.array(rig.matrix_world@rig.pose.bones[n].matrix@rig.data.bones[n].matrix_local.inverted())
        M.append(d('upper_arm.L')); C.append(d('spine.003'))
    r['X_'+lab]=np.array(X); r['M']=np.array(M); r['C']=np.array(C)
np.savez(out,names=[ms[f] for f in sorted(ms)],**r)
