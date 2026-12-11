"""Corrections for the body types stacked on the Humanoid key ('Humanoid_<key>' on Body, driven by Humanoid x <key> as
build_blend.py drives its own; the game adds one at the other key's amount wherever the style is mixed with it,
BodyStyles.AddStyle).

The neck's top: build_key.py draws the neck's closed top in toward its axis (NECK_TOP: from old height 20.6 to 21.7, the
girth down to 0.70) so it stays inside the stylized body's smaller head. A body type that thickens the neck (Hulk, Fat)
pushes it out again on top of that, and from behind the flat top showed under the head as a collar (2026-12-09 night,
previews/night_2026-12-09/1_style_integration/bodytypes/). The correction draws the key's own move across the neck in
by the same amount there (and NECK_EXTRA more, toward the top, for a key that widens it a lot), so the stacked neck's
top keeps the style's proportion.

  blender -b <stylized .blend> --python type_fixes.py -- <out.blend>   (never writes over its input)
The Hulk's neck (2026-12-10, Maru: "a little more natural"): the Hulk key nearly doubles the neck's girth at its base
(half width 1.11 -> 2.17 at old height 19.9, the head's own half width 2.31 at ShrinkHead 1.2), which the chibi's big head
hides; on the style it read as a column as wide as the head. Humanoid_Hulk also keeps only HULK_NECK of the Hulk's move
across the neck, by old height (linear between the table's rows, whole below the first and the top term above 20.6), on
the neck's own vertices (within NECK_REACH of its axis), so the neck stays thick and runs into the traps.

Env: STYLIZED_FIX_KEYS (Fat,Hulk,Male,Female,Thin,Pregnant), STYLIZED_NECK_EXTRA (0.15),
STYLIZED_HULK_NECK ('19.45:1,19.6:0.6,19.9:0.35,20.5:0.4,20.6:1'; '' for none; variant C of 2026-12-10, A was
0.75/0.5/0.5 and B C's without the rise),
STYLIZED_HULK_RISE (0.4: the share of the Hulk's lift kept on the traps where they meet the neck, old heights 19.1-19.75 within
HULK_RISE_REACH of its axis; the lift ran the traps straight up into the small skull from the side)."""
import bpy, sys, os, numpy as np
out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
if os.path.abspath(bpy.data.filepath) == out:
    raise SystemExit('type_fixes.py: give a new file to write, not its input')
KEYS = os.environ.get('STYLIZED_FIX_KEYS', 'Fat,Hulk,Male,Female,Thin,Pregnant').split(',')
NECK_TOP = (20.6, 21.7, 0.70)   # build_key.py's
EXTRA = float(os.environ.get('STYLIZED_NECK_EXTRA', 0.15))
HULK_NECK = [tuple(float(x) for x in r.split(':')) for r in os.environ.get('STYLIZED_HULK_NECK', '19.45:1,19.6:0.6,19.9:0.35,20.5:0.4,20.6:1').split(',') if r]
HULK_RISE = float(os.environ.get('STYLIZED_HULK_RISE', 0.4))
HULK_RISE_REACH = 2.2
NECK_REACH = 1.6   # Blender units from the neck's axis (its rings are about 0.9 round at rest, the traps' 1.4-1.6)
def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def driver(me, key, terms):
    f = me.shape_keys.key_blocks[key].driver_add('value'); f.driver.type = 'SCRIPTED'; f.driver.expression = '*'.join('abcd'[:len(terms)])
    for n, (data, k) in zip('abcd', terms):
        v = f.driver.variables.new(); v.name = n; v.type = 'SINGLE_PROP'; t = v.targets[0]
        t.id_type = 'KEY'; t.id = data.shape_keys; t.data_path = 'key_blocks["%s"].value' % k
def corrections(o):
    """Each key's correction in o's own axes, worked out on Body (the posable copy is scaled and moved, its own axes the same)."""
    kbs = o.data.shape_keys.key_blocks
    M = np.array(o.matrix_world.to_3x3()); inv = np.linalg.inv(M)
    basis = np.array([tuple(p.co) for p in kbs[0].data])
    V = basis @ M.T + np.array(o.matrix_world.translation)   # the chibi's rest, world (build_key's heights)
    top = V[:, 2] > NECK_TOP[0]
    s = smooth(V[:, 2], NECK_TOP[0], NECK_TOP[1])
    k = 1 - (1 - NECK_TOP[2]) * s - EXTRA * s   # the share of a key's move across the neck kept at this height
    found = {}
    for name in KEYS:
        if name not in kbs:
            continue
        move = (np.array([tuple(p.co) for p in kbs[name].data]) - basis) @ M.T
        c = np.zeros_like(move)
        c[top, :2] = move[top, :2] * (k[top, None] - 1)
        if name == 'Hulk' and HULK_NECK:
            zs, keeps = [r[0] for r in HULK_NECK], [r[1] for r in HULK_NECK]
            axis_y = V[(V[:, 2] > 19.8) & (V[:, 2] < 20.6) & (np.abs(V[:, 0]) < 1.5), 1].mean()
            reach = np.hypot(V[:, 0], V[:, 1] - axis_y)
            neck = (V[:, 2] > zs[0]) & (V[:, 2] < zs[-1]) & (reach < NECK_REACH) & ~top
            keep = np.interp(V[:, 2], zs, keeps)
            c[neck, :2] += move[neck, :2] * (keep[neck, None] - 1)
            print('FIX Humanoid_Hulk neck: %d vertices' % int(neck.sum()))
            if HULK_RISE != 1.0:
                rise = (V[:, 2] > 19.1) & (V[:, 2] < 19.75) & (reach < HULK_RISE_REACH)
                c[rise, 2] += move[rise, 2] * (HULK_RISE - 1)
                print('FIX Humanoid_Hulk rise: %d vertices kept %.2f of their lift' % (int(rise.sum()), HULK_RISE))
        found[name] = c @ inv.T
        print('FIX Humanoid_%s: %d vertices, at most %.3f' % (name, int((np.linalg.norm(c, axis=1) > 1e-6).sum()), np.linalg.norm(c, axis=1).max()))
    return found
def put(o, found):
    kbs = o.data.shape_keys.key_blocks
    basis = np.array([tuple(p.co) for p in kbs[0].data])
    for name, c in found.items():
        key = 'Humanoid_' + name
        kb = kbs.get(key) or o.shape_key_add(name=key, from_mix=False)
        kb.relative_key = kbs[0]; kb.slider_min, kb.slider_max, kb.value = 0, 1, 0
        kb.data.foreach_set('co', (basis + c).astype(np.float32).ravel())
        ad = o.data.shape_keys.animation_data
        if ad is None or not any(d.data_path == 'key_blocks["%s"].value' % key for d in ad.drivers):
            driver(o.data, key, [(o.data, 'Humanoid'), (o.data, name)])
found = corrections(bpy.data.objects['Body'])
for n in ('Body', 'Body_stylized'):
    if n in bpy.data.objects:
        put(bpy.data.objects[n], found)
bpy.ops.wm.save_as_mainfile(filepath=out, copy=False)
print('FIX wrote', out)
