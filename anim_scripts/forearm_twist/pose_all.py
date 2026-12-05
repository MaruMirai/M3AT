"""Blender: poses a v2 file's rig by world turns (npz: R [P, bones, 3, 3], bones) through arm_aim, and dumps the skinned
Body (X) and every bone's world turn and place against rest (K [P, bones, 3, 4], so X = the weights' sum of K v), a part
of the poses at a time.   blender -b <file> --python pose_all.py -- <in.npz> <out.npz> <part> <parts>
pose_all.run(file, R, bones) does all the parts side by side from Python."""
import sys, os, numpy as np
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
def run(file, R, bones, jobs=7, **props):
    import subprocess, tempfile, shutil, json
    tmp = tempfile.mkdtemp(); i = os.path.join(tmp, 'in.npz'); np.savez(i, R=np.asarray(R, np.float32), bones=np.array(bones))
    jobs = max(1, min(jobs, len(R) // 12 + 1))
    ps = [subprocess.Popen([BL, '-b', '-t', '1', file, '--python', os.path.abspath(__file__), '--', i, os.path.join(tmp, 'o%d.npz' % k), str(k), str(jobs), json.dumps(props)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for k in range(jobs)]
    for p in ps:
        o = p.communicate()[0]; assert 'DUMPED' in o, o[-2500:]
    d = [np.load(os.path.join(tmp, 'o%d.npz' % k)) for k in range(jobs)]
    out = np.concatenate([x['X'] for x in d]), np.concatenate([x['K'] for x in d]), list(d[0]['names'])
    shutil.rmtree(tmp); return out
def main():
    import bpy, json
    from mathutils import Matrix
    a = sys.argv[sys.argv.index('--') + 1:]; D = np.load(a[0]); gb = list(D['bones']); part, parts = int(a[2]), int(a[3])
    rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; arm = rig.data
    if rig.animation_data: rig.animation_data.action = None
    for k, v in (json.loads(a[4]) if len(a) > 4 else {}).items(): assert k in rig, k; rig[k] = float(v)
    for o in bpy.data.objects:
        if o.type == 'MESH' and o is not body:
            for m in o.modifiers: m.show_viewport = False
    order = sorted(arm.bones, key=lambda b: len(b.parent_recursive)); names = [b.name for b in order]
    src = {n: ('upper_arm' + n[7:] if n.startswith('arm_aim.') else n) for n in names}; live = 'arm_aim.L' in arm.bones
    rest = {n: (rig.matrix_world @ arm.bones[n].matrix_local).inverted() for n in names}
    N = len(D['R']); R = D['R'][part * N // parts:(part + 1) * N // parts]; X, KS = [], []
    if body.data.shape_keys:
        for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0
    for r in R:
        K = {}
        for b in order:
            pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
            if src[b.name] in gb:
                h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
                if live and b.name.startswith('upper_arm.'): continue
                pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
            else: K[b.name] = pk
        rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()
        ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = ev.data
        c = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', c)
        mw = np.array(ev.matrix_world); X.append((c.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]).astype(np.float32))
        KS.append(np.array([(rig.matrix_world @ rig.pose.bones[n].matrix @ rest[n])[:3] for n in names], np.float32))
    np.savez(a[1], X=np.array(X), K=np.array(KS), names=np.array(names)); print('DUMPED', len(X))
if '--' in sys.argv and 'bpy' in sys.modules: main()
