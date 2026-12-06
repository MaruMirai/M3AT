import bpy, sys
g = bpy.app.driver_namespace['maru_gait_unregister'].__globals__
walk, Vector = g['walk'], g['Vector']
p = bpy.context.window_manager.maru_gait
kind = sys.argv[sys.argv.index('--') + 1]
p.clip = 'drafted:' + kind
p.weapon = True
p.weapon_models = True
g['repose'](); bpy.context.view_layer.update()
me = bpy.data.objects[g['SLAB']].data
allv = [v.co.copy() for v in me.vertices]
c = allv[:4]
o, xv, yv = c[0], c[1] - c[0], c[3] - c[0]
middle = sum(allv, Vector()) / len(allv)
o = middle - (xv + yv) / 2
k = 1.0 / g['model_scale']()
size = getattr(p, 'wp_%s_size' % kind)
img = g['sprite'](getattr(p, 'wp_%s_image' % kind))[0]
rel = g['isorim_models']().get(g['KIND_LOOK'].get(kind, kind))
scale = walk.weapon_scale(kind) / g['ground_ratio'](kind, rel, img, tuple(size), getattr(p, 'wp_%s_offset' % kind)) / walk.GAME_SCALE
cell = scale * k
zn = -xv.normalized().cross(yv.normalized()).normalized()
w = walk.WEAPONS[kind]
for side in (w['hand'], 'L' if w['hand'] == 'R' else 'R'):
    f = g['hand_fist'](side) + (g['weapon_shift'](w['hand']) if side == w['hand'] else Vector())
    rel_ = f - o
    u, v = rel_.dot(xv) / xv.length_squared, rel_.dot(yv) / yv.length_squared
    z = (f - middle).dot(zn) / cell
    print('DEPTH', kind, side, 'at (%.3f, %.3f)' % (u, v), 'fist z %.4f' % z, 'model middle there %.4f' % g['spot_depth'](p, kind, (u, v)), 'error', g['state'].get('error'))

import numpy as np
vals = [(u, v, g['spot_depth'](p, kind, (u, v))) for u in np.linspace(0.05, 0.95, 19) for v in np.linspace(0.05, 0.95, 19)]
nz = [x for x in vals if abs(x[2]) > 1e-4]
print('SPAN', kind, 'spots with a non-zero middle: %d of %d' % (len(nz), len(vals)), 'e.g.', [(round(a,2), round(b,2), round(c_,4)) for a, b, c_ in nz[:4]])
print('HOLLOW R', tuple(round(x, 4) for x in g['grip_hollow']('R')), 'L', tuple(round(x, 4) for x in g['grip_hollow']('L')))
mw0 = walk.arm.matrix_world.to_quaternion()
for side in (w['hand'], 'L' if w['hand'] == 'R' else 'R'):
    f = g['hand_fist'](side) + (g['weapon_shift'](w['hand']) if side == w['hand'] else Vector())
    hw = f + mw0 @ g['hand_turn'](side) @ g['grip_hollow'](side) * k
    rel_ = hw - o
    print('HOLLOWAT', side, 'on art (%.3f, %.3f)' % (rel_.dot(xv) / xv.length_squared, rel_.dot(yv) / yv.length_squared), 'z %.4f cells' % ((hw - middle).dot(zn) / cell), 'fist-to-hollow %.3f (blender units), slab thick %.3f' % ((hw - f).length, cell * 0.07))
