"""Makes Models/v2body.blend the main rig (2026-12-04): gives it the old main rig's animal parts and puts back the Scalp group.

    blender -b Models/v2body.blend --python anim_scripts/v2_main/transplant_parts.py -- <the old rig .blend> <out.blend>

v2body.blend was split off before the animal parts were given one structure (2026-12-01, animal_parts.py) and before the AFU
gene parts were modelled and resized (2026-12-01 to 12-03), so its parts were old copies under old names. This deletes them
(and the stray 33-bone metarig.001 an import left behind) and copies in the old rig's whole AnimalParts collection (Ears,
Tails, Wings, Horns: 34 parts, their rigs, keys, properties and hidden flags), each parented to the same bone of v2's
metarig with the same parent inverse and local matrix. The bones they hang on (spine for tails and wings, spine.006 for ears
and horns) rest at the same places in both rigs (checked here: the script stops if they don't), so every part sits exactly
where it did.

The Scalp group (the scalp drawn in the hair colour under hair) lost its 68 Head vertices in both files on 2026-12-03; the
Head's vertices are numbered the same in every file, so they are put back by number from the old rig file named by --scalp
(default Models/unused/pawnHumanRig_before_rim_depth_2026-12-03.blend), with the weight they had (0: any weight counts).
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index('--') + 1:]
scalp_from = 'Models/unused/pawnHumanRig_before_rim_depth_2026-12-03.blend'
if '--scalp' in argv:
    i = argv.index('--scalp')
    scalp_from = argv[i + 1]
    del argv[i:i + 2]
old_path, out = (os.path.abspath(a) for a in argv[:2])

rig = bpy.data.objects['metarig']
OLD = ['Cat_Ears_Gene', 'Floppy_Ears_Gene', 'Pig_Ears_Gene', 'Tail', 'Milira_Wing_L_Race', 'Milira_Wing_R_Race',
       'Ratkin_Ears_Race', 'Ratkin_Tail_Race', 'Wolfein_Ears_Race', 'Wolfein_Tail_Race', 'Cat_Ears_Rig', 'Cat_Tail_Rig',
       'Floppy_Ears_Rig', 'Pig_Ears_Rig', 'Milira_Wing_L_Rig', 'Milira_Wing_R_Rig', 'Ratkin_Ears_Rig', 'Ratkin_Tail_Rig',
       'Wolfein_Ears_Rig', 'Wolfein_Tail_Rig', 'metarig.001']
for n in OLD:
    o = bpy.data.objects.get(n)
    if o is not None:
        data = o.data
        bpy.data.objects.remove(o)
        if data is not None and data.users == 0:
            (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.armatures).remove(data)
        print('PARTS removed %s' % n)
rp = bpy.data.collections.get('RaceParts')
if rp is not None and not rp.all_objects:
    bpy.data.collections.remove(rp)

# The old rig file's AnimalParts collection, appended: its objects come with it, and their parent (the old metarig) is pulled
# in as a dependency under another name, to be swapped for v2's.
with bpy.data.libraries.load(old_path, link=False) as (src, dst):
    dst.collections = ['AnimalParts']
parts = dst.collections[0]
bpy.context.scene.collection.children.link(parts)
old_rig = None
for o in parts.all_objects:
    if o.parent is not None and o.parent.type == 'ARMATURE' and o.parent.name.startswith('metarig') and o.parent is not rig:
        old_rig = o.parent
for o in parts.all_objects:
    if o.parent is old_rig:
        bone = o.parent_bone
        a, b = old_rig.data.bones[bone], rig.data.bones[bone]
        if (a.head_local - b.head_local).length > 1e-5 or (a.tail_local - b.tail_local).length > 1e-5 \
                or (a.matrix_local.to_3x3() - b.matrix_local.to_3x3()).median_scale > 1e-5:
            raise SystemExit('PARTS %s hangs on %s, which rests elsewhere in v2: not copied as it is' % (o.name, bone))
        pi, local, ptype = o.matrix_parent_inverse.copy(), o.matrix_basis.copy(), o.parent_type
        o.parent = rig
        o.parent_type = ptype
        o.parent_bone = bone
        o.matrix_parent_inverse = pi
        o.matrix_basis = local
    for m in o.modifiers:
        if m.type == 'ARMATURE' and m.object is old_rig:
            m.object = rig
if old_rig is not None:
    data = old_rig.data
    bpy.data.objects.remove(old_rig)
    bpy.data.armatures.remove(data)
print('PARTS copied %d objects' % len(parts.all_objects))

# The Scalp group, back on the Head by vertex number.
with bpy.data.libraries.load(os.path.abspath(scalp_from), link=False) as (src, dst):
    dst.objects = ['Head']
donor = dst.objects[0]
dg = donor.vertex_groups['Scalp']
members = [(v.index, x.weight) for v in donor.data.vertices for x in v.groups if x.group == dg.index]
head = bpy.data.objects['Head']
if len(head.data.vertices) != len(donor.data.vertices):
    raise SystemExit('SCALP the Head has %d vertices, the donor %d' % (len(head.data.vertices), len(donor.data.vertices)))
g = head.vertex_groups.get('Scalp') or head.vertex_groups.new(name='Scalp')
for i, w in members:
    g.add([i], w, 'REPLACE')
mesh = donor.data
bpy.data.objects.remove(donor)
bpy.data.meshes.remove(mesh)
print('SCALP %d Head vertices' % len(members))

for block in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images):
    for d in list(block):
        if d.users == 0:
            block.remove(d)
bpy.ops.wm.save_as_mainfile(filepath=out)
print('SAVED %s' % out)
