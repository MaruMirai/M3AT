"""Render hair (.txt + .png: the kit's, anim_scripts/hair_kit/kit.py, or the builder's) on the chibi's rest mesh from
several angles into one contact sheet. Copied from previews/flare_hair/render_hair.py; smooth-shaded by the file's own
normals where it has them (the kit's), flat otherwise (the builder's, as the game's faceting draws it).

blender -b --python anim_scripts/hair_kit/render.py -- <sheet.png> <label=folder/style.txt> [...]
Each argument is one row. Views: front, 45, side, back 45, back, and IsoRim's 55 degree camera from 3/4.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = "/home/t/Programs/rimworld/M3AT"
SKIN_FILE = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", "Models", "chibi", "skin.txt")
SKIN = (236 / 255, 200 / 255, 170 / 255)
HAIR = tuple(float(x) for x in os.environ.get("HAIR", "0.55,0.3,0.16").split(","))
CELL = int(os.environ.get("CELL", "220"))
VIEWS = [tuple(float(a) for a in v.split(":")) for v in os.environ.get("VIEWS", "0:0,45:0,90:0,135:0,180:0,35:55").split(",")]   # yaw round the figure, pitch down


def bl(p):
    return (-p[0], -p[2], p[1])


def read_mesh(path, stop_at_garment=False):
    v, f, t, n = [], [], [], []
    for line in open(path):
        s = line.split()
        if not s:
            continue
        if stop_at_garment and s[0] == "garment":
            break
        if s[0] == "v":
            v.append(tuple(map(float, s[1:4])))
        elif s[0] == "t":
            t.append((float(s[1]), float(s[2])))
        elif s[0] == "n":
            n.append(tuple(map(float, s[1:4])))
        elif s[0] == "f":
            f.append(tuple(map(int, s[1:4])))
    if n and len(n) == len(v):
        READ_NORMALS[path] = n
    return v, f, t


READ_NORMALS = {}


def make_obj(name, v, f, t, mat, normals=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([bl(p) for p in v], [], [tuple(reversed(x)) for x in f])
    if t:
        uv = me.uv_layers.new()
        for poly in me.polygons:
            for li in poly.loop_indices:
                uv.data[li].uv = t[me.loops[li].vertex_index]
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = normals is not None
    if normals is not None:
        me.normals_split_custom_set_from_vertices([bl(x) for x in normals])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def mat_flat(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = 1.0
    return m


def mat_hair(name, png):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 1.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(png)
    tex.interpolation = "Closest"
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = (*HAIR, 1)
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    # Alpha cut at 0.5, as MarusSmoothTex.
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = 0.5
    nt.links.new(tex.outputs["Alpha"], gt.inputs[0])
    nt.links.new(gt.outputs[0], b.inputs["Alpha"])
    m.blend_method = "CLIP" if hasattr(m, "blend_method") else None
    try:
        m.surface_render_method = "DITHERED"
    except Exception:
        pass
    m.use_backface_culling = False
    return m


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    sheet, rows = a[0], [x.split("=", 1) for x in a[1:]]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = sc.render.resolution_y = CELL
    sc.render.film_transparent = False
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.68, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    sc.view_settings.view_transform = "Standard"
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 2.5
    sun.rotation_euler = (math.radians(40), 0, math.radians(30))
    sc.collection.objects.link(sun)

    sv, sf, _ = read_mesh(SKIN_FILE, True)
    make_obj("body", sv, sf, None, mat_flat("skin", SKIN))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.78
    sc.collection.objects.link(cam)
    sc.camera = cam
    target = Vector((0, 0, 1.06))

    import numpy as np
    tiles = []
    hair_objs = []
    for label, path in rows:
        for o in hair_objs:
            bpy.data.objects.remove(o)
        hair_objs = []
        for part in path.split("+"):
            v, f, t = read_mesh(part)
            m = mat_hair("hair_" + label, part[:-4].replace(".full", "").replace(".shell", "") + ".png")
            if "sheet" in part:
                m.use_backface_culling = True
                # Edge-on fade: a card turned more than about 70 degrees from the eye is cut away (as a shader would).
                nt = m.node_tree
                lw = nt.nodes.new("ShaderNodeLayerWeight")
                lt = nt.nodes.new("ShaderNodeMath")
                lt.operation = "LESS_THAN"
                lt.inputs[1].default_value = 0.75
                nt.links.new(lw.outputs["Facing"], lt.inputs[0])
                mul = nt.nodes.new("ShaderNodeMath")
                mul.operation = "MULTIPLY"
                b = nt.nodes["Principled BSDF"]
                src = b.inputs["Alpha"].links[0].from_socket
                nt.links.new(src, mul.inputs[0])
                nt.links.new(lt.outputs[0], mul.inputs[1])
                nt.links.new(mul.outputs[0], b.inputs["Alpha"])
            hair_objs.append(make_obj("hair", v, f, t, m, READ_NORMALS.get(part)))
        row = []
        for yaw, pitch in VIEWS:
            y, p = math.radians(yaw), math.radians(pitch)
            # The figure faces -Y in Blender (game -z is its front? game +z is the face: bl maps z to -y).
            d = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
            cam.location = target + d * 4
            cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
            out = os.path.join(os.path.dirname(sheet), "_tile%d.png" % os.getpid())
            sc.render.filepath = out
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(out)
            px = np.array(img.pixels[:]).reshape(CELL, CELL, 4)[::-1]
            bpy.data.images.remove(img)
            row.append(px)
        rowimg = np.concatenate(row, axis=1)
        if os.environ.get("ROWS_DIR"):
            im = bpy.data.images.new("row", rowimg.shape[1], rowimg.shape[0], alpha=True)
            im.pixels = rowimg[::-1].ravel()
            im.filepath_raw = os.path.join(os.environ["ROWS_DIR"], label + ".png")
            im.file_format = "PNG"
            im.save()
            bpy.data.images.remove(im)
        else:
            tiles.append(rowimg)
        print("ROW", label)
    if not tiles:
        return
    full = np.concatenate(tiles, axis=0)
    h, w = full.shape[:2]
    im = bpy.data.images.new("sheet", w, h, alpha=True)
    im.pixels = full[::-1].ravel()
    im.filepath_raw = sheet
    im.file_format = "PNG"
    im.save()
    print("SHEET", sheet, [r[0] for r in rows])


main()
