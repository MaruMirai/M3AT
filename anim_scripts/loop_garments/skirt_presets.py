"""make_duster.py's preset coats (Duster, Robe, Burka, LabCoat) as garments.json "skirt" blocks, their heights turned
into heights that follow the body (make_duster.py's skirt_spec: a share down the leg, or a share along a spine bone) on
the rig opened: run on the rig they were made on (Models/unused/pawnHumanRig_v1_body_2026-12-04.blend) to keep where they were drawn.

  blender -b <rig.blend> --python skirt_presets.py -- [out.json]

Prints (or writes) {garment: skirt block}."""
import bpy, json, os, sys, importlib.util
from mathutils import Vector

here = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
spec_ = importlib.util.spec_from_file_location('dm_presets', os.path.join(here, '..', 'make_duster.py'))
src = open(os.path.join(here, '..', 'make_duster.py')).read()
# Only the module's constants: run it up to its argument handling.
consts = {}
exec(src[:src.index("argv = sys.argv")], {'bpy': bpy, 'os': os, 'sys': sys, 'Vector': Vector,
                                          '__file__': os.path.join(here, '..', 'make_duster.py')}, consts)
body = bpy.data.objects['Body']
rig = body.find_armature()
Mi = body.matrix_world.inverted()


def bone_z(bone, at):
    b = rig.data.bones[bone]
    W = rig.matrix_world
    return (Mi @ (W @ b.head_local).lerp(W @ b.tail_local, at)).z


hip, knee, ankle = bone_z('thigh.L', 0.0), bone_z('shin.L', 0.0), bone_z('foot.L', 0.0)
SPINE = ('spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004')


def height(z):
    """z (the body mesh's frame) as skirt_spec takes it: a leg share at or below the hip, else a spine bone's share."""
    if z <= hip + 1e-6:
        x = 0.5 * (hip - z) / (hip - knee) if z >= knee else 0.5 + 0.5 * (knee - z) / (knee - ankle)
        return round(x, 4)
    for b in SPINE:
        lo, hi = bone_z(b, 0.0), bone_z(b, 1.0)
        if lo <= z <= hi:
            return {'bone': b, 'at': round((z - lo) / (hi - lo), 4)}
    return round(0.5 * (hip - z) / (hip - knee), 4)   # above the spine's reach: on up at the thigh's rate


D = consts   # the duster's numbers
out = {}
for name, over, opening in (('Duster', {}, 'open'), ('Robe', consts['ROBE'], 'v'), ('Burka', consts['BURKA'], 'v'),
                            ('LabCoat', consts['LABCOAT'], 'open')):
    c = dict(D)
    c.update(over)
    if name == 'Burka':
        opening = 'v'   # the robe's V of no width: closed to the neck (make_duster.py's BURKA)
    sk = {'opening': opening, 'open_width': c['OPEN_WIDTH'], 'open_low': height(c['OPEN_LOW']), 'hem': height(c['HEM']),
          'vents': {k: height(v) for k, v in c['VENTS'].items()}, 'ease': c['EASE'], 'flare': c['FLARE'],
          'rings': c['RINGS'], 'thigh': [c['FRONT_THIGH'], c['BACK_THIGH']], 'shin': [c['FRONT_SHIN'], c['BACK_SHIN']],
          'curve': [c['FRONT_CURVE'], c['BACK_CURVE']]}
    if c.get('HOOD'):
        sk['hood'] = c['HOOD']
    out[name] = sk
text = json.dumps(out, indent=1)
if argv:
    open(argv[0], 'w').write(text)
print('PRESETS on %s (hip %.2f, knee %.2f, ankle %.2f):\n%s' % (os.path.basename(bpy.data.filepath), hip, knee, ankle, text))
