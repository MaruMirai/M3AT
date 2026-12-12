# Lowers the Humanoid head and narrows the neck's top under it (2026-12-12, Maru: the head a little high on the
# Humanoid body after the neck was lowered; "0.6 seems good"; the top neck ring narrowed to 80% and brought down a
# little; on Hulk "as wide as it is now"). dev_notes/body_v2.md, "The Humanoid head's height".
#   blender -b Models/v2body.blend --python anim_scripts/stylized/head_drop.py -- <out.blend> [drop] [width] [hulk_cap]
# drop (rig units, 0.6): Head's Humanoid key and spine.006's style move (all three copies, as head_tweak.py's apply)
# go down by it. Body's Humanoid key: the neck's cap ring and cap (inside the head) down by drop, the ring under it
# (the neck column's top, under the jaw) by drop/2, both narrowed toward each ring's middle to width (0.8).
# Humanoid_Hulk: put back so Hulk + Humanoid keeps today's visible width (the column's top ring as wide as before)
# with the hidden cap ring at hulk_cap (0.7) of today's, which keeps it inside the head.
import bpy, sys, json
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
OUT = argv[0]
DROP = float(argv[1]) if len(argv) > 1 else 0.6
WIDTH = float(argv[2]) if len(argv) > 2 else 0.8
HULK_CAP = float(argv[3]) if len(argv) > 3 else 0.7
STYLE, STYLE_TEXT, JOINTS_TEXT, HEAD_JOINT = 'Humanoid', 'M3AT body styles (json)', 'Humanoid joints (json)', 'spine.006'
# Body vertex numbers (2026-12-12 rig): the neck's top ring and cap, and the ring under it, both sides.
CAP = [22, 23, 24, 88, 89, 90, 91, 227, 228, 229, 230]
CAP_CENTRE = 24
UPPER = [20, 21, 84, 85, 86, 87, 223, 224, 225, 226]
body, head = bpy.data.objects['Body'], bpy.data.objects['Head']

def kc(ob, name):
    return np.array([d.co[:] for d in ob.data.shape_keys.key_blocks[name].data])

def put(ob, name, arr):
    kd = ob.data.shape_keys.key_blocks[name].data
    for i, p in enumerate(arr):
        kd[i].co = p

def middle(P, ring):
    return P[[i for i in ring if i != CAP_CENTRE], :2].mean(0)

B = kc(body, 'Basis'); Hum = kc(body, STYLE); HH = kc(body, STYLE + '_Hulk'); Hk = kc(body, 'Hulk')
hulk_before = B + (Hum - B) + (Hk - B) + (HH - B)

# Head and its turning point.
hh = kc(head, STYLE); hh[:, 2] -= DROP; put(head, STYLE, hh)
s = json.loads(bpy.data.texts[STYLE_TEXT].as_string())
jm = list(s[STYLE]['moves'][HEAD_JOINT]); jm[2] = round(jm[2] - DROP, 5)
s[STYLE]['moves'][HEAD_JOINT] = jm
bpy.data.texts[STYLE_TEXT].clear(); bpy.data.texts[STYLE_TEXT].write(json.dumps(s))
j = json.loads(bpy.data.texts[JOINTS_TEXT].as_string()); j['moves'][HEAD_JOINT] = jm
bpy.data.texts[JOINTS_TEXT].clear(); bpy.data.texts[JOINTS_TEXT].write(json.dumps(j, indent=1))
p = json.loads(body['humanoid_joint_moves']); p[HEAD_JOINT] = jm; body['humanoid_joint_moves'] = json.dumps(p)

# The neck in the Humanoid key.
N = Hum.copy()
for ring, down in ((CAP, DROP), (UPPER, DROP / 2)):
    c = middle(Hum, ring)
    N[ring, :2] = c + (Hum[ring, :2] - c) * WIDTH
    N[ring, 2] -= down
put(body, STYLE, N)

# Hulk: today's width about the new middle, at the new heights.
hulk_now = B + (N - B) + (Hk - B) + (HH - B)
target = hulk_now.copy()
for ring, k in ((UPPER, 1.0), (CAP, HULK_CAP)):
    c0, c1 = middle(hulk_before, ring), middle(hulk_now, ring)
    target[ring, :2] = c1 + (hulk_before[ring, :2] - c0) * k
put(body, STYLE + '_Hulk', HH + (target - hulk_now))

def width(P, ring):
    c = middle(P, ring); return np.linalg.norm(P[[i for i in ring if i != CAP_CENTRE], :2] - c, axis=1).mean()
print('HEADDROP head and %s down %.2f; %s move %s' % (HEAD_JOINT, DROP, HEAD_JOINT, jm))
for nm, ring in (('cap', CAP), ('upper', UPPER)):
    print('HEADDROP %s ring width: plain %.3f -> %.3f, Hulk %.3f -> %.3f' % (nm, width(Hum, ring), width(N, ring),
          width(hulk_before, ring), width(target, ring)))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('HEADDROP saved', OUT)
