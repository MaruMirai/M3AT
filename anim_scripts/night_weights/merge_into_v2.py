# Puts task 1's cleaned weights (the no-helpers file) onto the key-fixed v2 body, without thumb bones
# (Maru, 2026-12-01): each thumb group's weight goes to that side's hand bone, so the thumb is rigid
# with the hand. Writes the weights of Body and Head; mesh, shape keys and rig are the keyfix file's.
#   blender -b Models/unused/v2body_night_keyfix.blend --python merge_into_v2.py -- <weights.blend> <out.blend>
import bpy, sys
args = sys.argv[sys.argv.index("--") + 1:]
src_path, out = args
with bpy.data.libraries.load(src_path, link=False) as (data_from, data_to):
    data_to.objects = ["Body", "Head"]
src = {o.name.split(".")[0] if False else o.name: o for o in data_to.objects}
bones = {b.name for b in bpy.data.objects["metarig"].data.bones}
def thumb_to(name):
    if name.startswith("thumb."):
        return "hand." + name.split(".")[1]
    return name
for name, s in zip(["Body", "Head"], data_to.objects):
    d = bpy.data.objects[name]
    assert len(d.data.vertices) == len(s.data.vertices), name
    sg = {g.index: g.name for g in s.vertex_groups}
    for g in d.vertex_groups:  # clear every weight, keep the groups
        g.remove(list(range(len(d.data.vertices))))
    moved = 0
    for v in s.data.vertices:
        w = {}
        for e in v.groups:
            if e.weight <= 0: continue
            n = thumb_to(sg[e.group])
            if n != sg[e.group]: moved += 1
            w[n] = w.get(n, 0) + e.weight
        for n, x in w.items():
            if n not in bones and n in sg.values() and not n.startswith("thumb."):
                pass  # a non-bone group (e.g. face, dashed): copied as it is
            g = d.vertex_groups.get(n) or d.vertex_groups.new(name=n)
            g.add([v.index], x, 'REPLACE')
    print("MERGED", name, "thumb weights moved to hand:", moved)
    bpy.data.objects.remove(s)
bpy.ops.wm.save_as_mainfile(filepath=out)
