# Lays out another mod's M3AThair styles (a hair pack) on M3AT's body in Blender, to look them over.
#
#   blender --python anim_scripts/view_hair_pack.py -- <the pack's M3AThair/Hair folder> [out.blend]
#
# Each style is a figure: the shipped body (Models/chibi/skin.txt, its rest pose) and the style's mesh with its
# strand texture, tinted a hair colour. Men's styles (AFUm*) on the first rows, the rest after, labelled by name.
# Both the body and the hair carry their keys as shape keys, all driven by the sliders on the "Keys" empty (Object
# properties, Custom Properties), so ShrinkHead and the head genes move every head and its hair at once.
#
# Files are in game rest space (one unit a cell, +Y up, facing -Z, z mirrored by IsoRim's loader): game (X, Y, Z) is
# Blender (X, -Z, Y), facing -Y, with the triangle winding reversed back.
import bpy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIN = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", "Models", "chibi", "skin.txt")
SPACING = 0.75       # cells between figures
COLUMNS = 10
HAIR_COLOURS = [(0.45, 0.25, 0.10), (0.55, 0.15, 0.08), (0.85, 0.78, 0.55), (0.08, 0.45, 0.45)]
SKIN_COLOUR = (0.85, 0.62, 0.48)


def to_blender(x, y, z):
    return (float(x), -float(z), float(y))


def read_mesh(path, body):
    # Vertices, UVs, triangles and keys ({name: {vertex: move}}) of a skin.txt (body) or an M3AThair file.
    verts, uvs, tris, keys = [], [], [], {}
    key = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            if p[0] == "v":
                verts.append(to_blender(*p[1:4]))
            elif p[0] == "t":
                uvs.append((float(p[1]), float(p[2])))
            elif p[0] == "f":
                tris.append((int(p[1]), int(p[3]), int(p[2])))
            elif p[0] == "key":
                key = {}
                keys[p[1]] = key
            elif p[0] == "d" and key is not None:
                key[int(p[1])] = to_blender(*p[2:5])
            elif body and p[0] == "garment":
                break
    return verts, uvs, tris, keys


def make_mesh(name, verts, uvs, tris, keys):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], tris)
    me.update()
    if uvs:
        layer = me.uv_layers.new(name="UV")
        for poly in me.polygons:
            for li in poly.loop_indices:
                layer.data[li].uv = uvs[me.loops[li].vertex_index]
    for poly in me.polygons:
        poly.use_smooth = True
    return me


def add_keys(ob, keys, verts):
    if not keys:
        return
    ob.shape_key_add(name="Basis")
    for name, moves in keys.items():
        kb = ob.shape_key_add(name=name, from_mix=False)
        for i, d in moves.items():
            v = verts[i]
            kb.data[i].co = (v[0] + d[0], v[1] + d[1], v[2] + d[2])


def drive_keys(ob, controls):
    sk = ob.data.shape_keys
    if sk is None:
        return
    for kb in sk.key_blocks[1:]:
        if kb.name not in controls:
            controls[kb.name] = 0.0
            controls.id_properties_ui(kb.name).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0)
        fc = kb.driver_add("value")
        fc.driver.type = 'AVERAGE'
        var = fc.driver.variables.new()
        var.targets[0].id = controls
        var.targets[0].data_path = '["%s"]' % kb.name


def colour_material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1.0)
    return mat


def hair_material(name, png, rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.8
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs["B"].default_value = (*rgb, 1.0)
    if os.path.exists(png):
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(png, check_existing=True)
        nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    else:
        mix.inputs["A"].default_value = (1, 1, 1, 1)
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return mat


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    folder = argv[0]
    out = argv[1] if len(argv) > 1 else None

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    controls = bpy.data.objects.new("Keys", None)
    controls.empty_display_size = 0.2
    controls.location = (-SPACING, 0, 1.5)
    scene.collection.objects.link(controls)

    bverts, buvs, btris, bkeys = read_mesh(SKIN, True)
    body_mesh = make_mesh("Body", bverts, [], btris, {})
    body_mesh.materials.append(colour_material("Skin", SKIN_COLOUR))
    # Shape keys live on the mesh, so one keyed body is shared (linked) by every figure.
    body_proto = bpy.data.objects.new("BodyProto", body_mesh)
    scene.collection.objects.link(body_proto)
    add_keys(body_proto, bkeys, bverts)
    drive_keys(body_proto, controls)
    scene.collection.objects.unlink(body_proto)

    names = sorted({os.path.splitext(n)[0] for n in os.listdir(folder) if n.endswith(".txt")})
    men = [n for n in names if n.startswith("AFUm")]
    rest = [n for n in names if n not in men]
    slots = []
    for row_start, group in ((0, men), (None, rest)):
        if row_start is None:
            row_start = (len(slots) + COLUMNS - 1) // COLUMNS + 1   # a blank row between the groups
        for i, n in enumerate(group):
            slots.append((n, row_start + i // COLUMNS, i % COLUMNS))

    for k, (name, row, col) in enumerate(slots):
        coll = bpy.data.collections.new(name)
        scene.collection.children.link(coll)
        at = (col * SPACING, 0.0, -row * 1.8)
        body = bpy.data.objects.new(name + "_body", body_mesh)
        body.location = at
        coll.objects.link(body)

        verts, uvs, tris, keys = read_mesh(os.path.join(folder, name + ".txt"), False)
        me = make_mesh(name, verts, uvs, tris, {})
        me.materials.append(hair_material(name, os.path.join(folder, name + ".png"),
                                          HAIR_COLOURS[k % len(HAIR_COLOURS)]))
        hair = bpy.data.objects.new(name, me)
        hair.location = at
        coll.objects.link(hair)
        add_keys(hair, keys, verts)
        drive_keys(hair, controls)
        hair["triangles"] = len(tris)

        label = bpy.data.curves.new(name + "_label", 'FONT')
        label.body = name.replace("AFU", "") + "  %d" % len(tris)
        label.size = 0.07
        label.align_x = 'CENTER'
        lo = bpy.data.objects.new(name + "_label", label)
        lo.location = (at[0], at[1], at[2] - 0.12)
        lo.rotation_euler = (1.5708, 0, 0)
        coll.objects.link(lo)

    # A light and a camera on the first row; the figures face -Y.
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
    sun.rotation_euler = (0.9, 0.0, 0.5)
    scene.collection.objects.link(sun)
    scene.world = bpy.data.worlds.new("World")
    scene.world.color = (0.35, 0.35, 0.38)

    if out:
        bpy.ops.wm.save_as_mainfile(filepath=out)
    print("hair pack: %d styles from %s" % (len(slots), folder))


main()
