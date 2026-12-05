# Gives a rig .blend's animal parts (ears, tails, wings, horns) the one structure animal_parts.py describes: renamed for
# their look (Cat_Ears_Gene -> Cat_Ears, Ratkin_Ears_Race -> Rat_Ears, Gene_Rabbit_Ears_Race -> Rabbit_Ears, Gene_Horns_Demon
# -> Demon_Horns, each rig <mesh>_Rig), moved into AnimalParts > Ears / Tails / Wings / Horns, each with m3at_file (in place
# of m3at_race_file, m3at_horns_file or nothing) and m3at_used_by. Only names, collections and properties change: no
# vertex, bone or weight moves, so a full export writes the same files. Safe to run again. --hide also hides every part
# and its rig (each one's eye in the Outliner), so the figure is clear to work on: click a part's eye
# to see it. The export shows them to itself while it reads them (export_cat.py's write).
#   blender -b Models/v2body.blend --python anim_scripts/tidy_animal_parts.py -- [--hide] [--over | out.blend]
# or the Text Editor's Run Script in an open session (then save it yourself).
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(bpy.data.filepath))) if bpy.data.filepath else os.getcwd()
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts'))
if '__file__' in globals() and os.path.exists(__file__):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animal_parts as ap

OLD_COLLECTIONS = ('RaceParts', 'GeneParts')


def collection(name, parent):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
    if c.name not in parent.children:
        parent.children.link(c)
    return c


def move_to(o, coll):
    for c in list(o.users_collection):
        if c != coll:
            c.objects.unlink(o)
    if o.name not in coll.objects:
        coll.objects.link(o)


def rename(o, name):
    if o.name == name:
        return
    if bpy.data.objects.get(name) is not None:
        raise SystemExit('ANIMAL %s: an object named %s is in the way' % (o.name, name))
    o.name = name
    if o.data is not None and o.data.users == 1:
        o.data.name = name


def hide_parts():
    n = 0
    for c in bpy.data.collections[ap.COLLECTION].children_recursive:
        for o in c.objects:
            o.select_set(False)
            o.hide_set(True)
            n += 1
    active = bpy.context.view_layer.objects.active
    if active is None or active.hide_get():
        bpy.context.view_layer.objects.active = bpy.data.objects.get('metarig')
    print('ANIMAL hid %d objects' % n)


def main():
    top = collection(ap.COLLECTION, bpy.context.scene.collection)
    kinds = {k: collection(n, top) for k, n in ap.KIND_COLLECTIONS.items()}
    done, missing = [], []
    for name, kind, file, old, old_rig, used in ap.PARTS:
        o = ap.find(bpy.data.objects, name)
        if o is None:
            missing.append(name)
            continue
        rename(o, name)
        # Its own rig: the armature it is skinned to. Horns have none (their parent is the metarig's head bone).
        rig = o.parent if kind != 'horns' and o.parent is not None and o.parent.type == 'ARMATURE' and o.parent.name != 'metarig' else None
        if rig is not None:
            rename(rig, ap.rig_name(name))
            move_to(rig, kinds[kind])
        move_to(o, kinds[kind])
        for prop in ('m3at_race_file', 'm3at_horns_file'):
            if prop in o:
                del o[prop]
        o['m3at_file'] = file
        if 'm3at_texture' in o:
            o['m3at_texture'] = ap.current_file(o['m3at_texture'])
        o['m3at_used_by'] = used
        done.append(name)
    for n in OLD_COLLECTIONS:
        c = bpy.data.collections.get(n)
        if c is not None and not c.objects and not c.children:
            bpy.data.collections.remove(c)
    print('ANIMAL tidied %d parts: %s' % (len(done), ', '.join(done)))
    if missing:
        print('ANIMAL not in this .blend (import_race_parts.py puts them in): %s' % ', '.join(missing))


if __name__ == '__main__':
    main()
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv and bpy.app.background else []
    if '--hide' in args:
        hide_parts()
    out = next((a for a in args if a.endswith('.blend')), None)
    if '--over' in args:
        bpy.ops.wm.save_mainfile()
    elif out:
        bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
