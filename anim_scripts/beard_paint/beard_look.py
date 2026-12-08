"""Renders the chibi's head with a flat beard texture on the face patch, as the game lays it.
blender -b --python beard_look.py -- <sheet.png> <label=beard.flat.png> ...
The face patch's texture places are moved by FaceRaise as FaceLayers.Tuned does; the beard is texture * HAIR colour,
cut at alpha 0.1 (MarusFace mode 1), over a stand-in face (face_ctx.png). Last column: the front at game size."""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

ROOT = "/home/t/Programs/rimworld/M3AT"
HERE = os.path.dirname(os.path.abspath(__file__))
SKIN_FILE = os.environ.get("SKIN", os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", "Models", "chibi", "skin.txt"))
SKIN = (0.93, 0.80, 0.68)
HAIR = tuple(float(x) for x in os.environ.get("HAIR", "0.42,0.24,0.12").split(","))
CELL = int(os.environ.get("CELL", "300"))
FACE_RAISE = -0.006
VIEWS = [tuple(float(a) for a in v.split(":")) for v in os.environ.get("VIEWS", "0:0,35:0,70:0,25:40").split(",")]
SMALL = int(os.environ.get("SMALL", "56"))   # the game view's size in pixels (a head about this tall when zoomed in a fair way)


def bl(p):
    return (-p[0], -p[2], p[1])


def srgb_to_lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def read_skin(path):
    v, f, fv, ff = [], [], [], []
    for line in open(path):
        s = line.split()
        if not s:
            continue
        if s[0] == "key":
            break
        if s[0] == "v":
            v.append(tuple(map(float, s[1:4])))
        elif s[0] == "f":
            f.append(tuple(map(int, s[1:4])))
        elif s[0] == "fv":
            fv.append((float(s[2]), float(s[3]), tuple(map(float, s[4:7])), int(s[1])))
        elif s[0] == "ff":
            ff.append(tuple(map(int, s[1:4])))
    return v, f, fv, ff


def make_obj(name, v, f, uv=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([bl(p) for p in v], [], [tuple(reversed(x)) for x in f])
    if uv:
        lay = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                lay.data[li].uv = uv[me.loops[li].vertex_index]
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def toon(nt):
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    nt.links.new(d.outputs[0], s2r.inputs[0])
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(s2r.outputs[0], bw.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.78, 0.78, 0.78, 1)
    e[1].position, e[1].color = 0.12, (1, 1, 1, 1)
    nt.links.new(bw.outputs[0], ramp.inputs[0])
    return ramp.outputs[0]


def mix(nt, blend, fac, a, b):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend
    for sock, x in ((m.inputs[0], fac), (m.inputs[6], a), (m.inputs[7], b)):
        if isinstance(x, (int, float, tuple)):
            sock.default_value = x
        else:
            nt.links.new(x, sock)
    return m.outputs[2]


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    m.use_backface_culling = True
    return m, nt


def out_emit(nt, col):
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col, em.inputs[0])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs[0])


def tex_node(nt, path, closest=False):
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path)
    t.interpolation = "Closest" if closest else "Linear"
    t.extension = "CLIP"
    return t


def mat_skin():
    m, nt = new_mat("skin")
    out_emit(nt, mix(nt, "MULTIPLY", 1.0, toon(nt), (*srgb_to_lin(SKIN), 1)))
    return m


def mat_face(beard_png):
    """Face art, then the beard (texture * hair colour where its alpha passes 0.1), times the skin's light bands."""
    m, nt = new_mat("face")
    uv = nt.nodes.new("ShaderNodeUVMap")
    face = tex_node(nt, os.path.join(HERE, "face_ctx.png"))
    nt.links.new(uv.outputs[0], face.inputs[0])
    col = face.outputs["Color"]
    if beard_png:
        b = tex_node(nt, beard_png)
        nt.links.new(uv.outputs[0], b.inputs[0])
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.1
        nt.links.new(b.outputs["Alpha"], gt.inputs[0])
        tinted = mix(nt, "MULTIPLY", 1.0, b.outputs["Color"], (*srgb_to_lin(HAIR), 1))
        if os.environ.get("BLEND", "cut") == "alpha":
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            nt.links.new(gt.outputs[0], mul.inputs[0])
            nt.links.new(b.outputs["Alpha"], mul.inputs[1])
            fac = mul.outputs[0]
        else:
            fac = gt.outputs[0]
        col = mix(nt, "MIX", fac, col, tinted)
    out_emit(nt, mix(nt, "MULTIPLY", 1.0, toon(nt), col))
    return m


def mat_wrap(png, plain=False):
    """The beard alone, see-through where it isn't: texture * hair colour, alpha cut at 0.1."""
    m, nt = new_mat("wrap")
    m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
    uv = nt.nodes.new("ShaderNodeUVMap")
    b = tex_node(nt, png)
    nt.links.new(uv.outputs[0], b.inputs[0])
    if os.environ.get("SHOWUV") == "1" and not plain:
        chk = nt.nodes.new("ShaderNodeTexChecker")
        chk.inputs["Scale"].default_value = 24
        nt.links.new(uv.outputs[0], chk.inputs[0])
        col = chk.outputs[0]
        alpha = 0.6
    elif os.environ.get("MODE11") == "1" and not plain:
        # MarusFace.frag.glsl mode 11: red the tone (times the hair colour), green the sheen (toward a lighter tone of it).
        b.image.colorspace_settings.name = "Non-Color"
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(b.outputs["Color"], sep.inputs[0])
        dark = 1 - (0.299 * HAIR[0] + 0.587 * HAIR[1] + 0.114 * HAIR[2])
        lift = 0.18 + 0.22 * dark
        lighter = tuple(h + (1 - h) * lift for h in HAIR)
        base = nt.nodes.new("ShaderNodeMix")
        base.data_type = "RGBA"
        base.blend_type = "MULTIPLY"
        base.inputs[0].default_value = 1.0
        base.inputs[6].default_value = (*srgb_to_lin(HAIR), 1)
        nt.links.new(sep.outputs[0], base.inputs[7])
        col = mix(nt, "MIX", sep.outputs[1], base.outputs[2], (*srgb_to_lin(lighter), 1))
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.1
        nt.links.new(b.outputs["Alpha"], gt.inputs[0])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(gt.outputs[0], mul.inputs[0])
        nt.links.new(b.outputs["Alpha"], mul.inputs[1])
        alpha = mul.outputs[0]
    else:
        col = b.outputs["Color"] if plain else mix(nt, "MULTIPLY", 1.0, b.outputs["Color"], (*srgb_to_lin(HAIR), 1))
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.1
        nt.links.new(b.outputs["Alpha"], gt.inputs[0])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(gt.outputs[0], mul.inputs[0])
        nt.links.new(b.outputs["Alpha"], mul.inputs[1])
        alpha = mul.outputs[0]
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(mix(nt, "MULTIPLY", 1.0, toon(nt), col), em.inputs[0])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    ms = nt.nodes.new("ShaderNodeMixShader")
    if isinstance(alpha, float):
        ms.inputs[0].default_value = alpha
    else:
        nt.links.new(alpha, ms.inputs[0])
    nt.links.new(tr.outputs[0], ms.inputs[1])
    nt.links.new(em.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], nt.nodes["Material Output"].inputs[0])
    return m


def mat_ink():
    m, nt = new_mat("ink")
    rgb = nt.nodes.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = (0.03, 0.02, 0.02, 1)
    out_emit(nt, rgb.outputs[0])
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
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.36, 0.4, 0.46, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sc.view_settings.view_transform = "Standard"
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(35), 0, math.radians(-30))
    sc.collection.objects.link(sun)
    v, f, fv, ff = read_skin(SKIN_FILE)
    body = make_obj("body", v, f)
    body.data.materials.append(mat_skin())
    ink = mat_ink()
    body.data.materials.append(ink)
    sol = body.modifiers.new("outline", "SOLIDIFY")
    sol.thickness, sol.offset, sol.use_flip_normals, sol.material_offset = 0.004, 1, True, 1
    # The patch is lifted off the head already (FACE_LIFT); grown a touch more about the head's middle as DrawFlat does.
    cen = None
    for line in open(SKIN_FILE):
        if line.startswith("centre "):
            cen = tuple(map(float, line.split()[1:4]))
            break
    pv = [tuple(cen[k] + (p[2][k] - cen[k]) * 1.003 for k in range(3)) for p in fv]
    puv = [(p[0], p[1] - FACE_RAISE) for p in fv]
    at = {p[3]: k for k, p in enumerate(fv)}
    if max(max(t) for t in ff) >= len(fv) or any(i not in at for t in ff for i in t) is False:
        ff = [tuple(at[i] for i in t) for t in ff]
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = float(os.environ.get("ZOOM", "0.5"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    target = Vector(bl(cen)) + Vector((0, 0, -0.04))
    tiles = []
    wrap = os.environ.get("WRAP")
    for label, png in rows:
        patch = make_obj("patch", pv, ff, puv)
        patch.data.materials.append(mat_face(None if (png == "none" or wrap) else png))
        wob = None
        if wrap:
            import json
            j = json.load(open(wrap))
            # Stood off the head about its middle as the face patch is (FACE_LIFT and DrawFlat's growth).
            wv = [tuple(cen[k] + (p[k] - cen[k]) * float(os.environ.get("WGROW", "1.035")) for k in range(3)) for p in j["v"]]
            wob = make_obj("wrap", wv, [tuple(t) for t in j["f"]], [tuple(x) for x in j["uv"]])
            wob.data.materials.append(mat_wrap(png))
            # The mouth over the beard, as the beard would be queued under Facial Animation's mouth.
            mv = [tuple(cen[k] + (p[2][k] - cen[k]) * (float(os.environ.get("WGROW", "1.035")) + 0.01) for k in range(3)) for p in fv]
            mob = make_obj("mouth", mv, ff, puv)
            mob.data.materials.append(mat_wrap(os.path.join(HERE, "mouth_only.png"), plain=True))
        row = []
        views = VIEWS + [(15.0, 50.0, SMALL)]
        for view in views:
            yaw, pitch = view[0], view[1]
            size = int(view[2]) if len(view) > 2 else CELL
            sc.render.resolution_x = sc.render.resolution_y = size
            yr, pr = math.radians(yaw), math.radians(pitch)
            d = Vector((math.sin(yr) * math.cos(pr), -math.cos(yr) * math.cos(pr), math.sin(pr)))
            cam.location = target + d * 4
            cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
            out = os.path.join(HERE, "_tile%d.png" % os.getpid())
            sc.render.filepath = out
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(out)
            px = np.array(img.pixels[:]).reshape(size, size, 4)[::-1]
            bpy.data.images.remove(img)
            if size != CELL:
                # Shown at the game's size, blown up with nearest so its pixels can be seen.
                k = CELL // size
                px = np.repeat(np.repeat(px, k, axis=0), k, axis=1)
                pad = np.zeros((CELL, CELL, 4))
                pad[..., :3] = 0.2
                pad[..., 3] = 1
                pad[:px.shape[0], :px.shape[1]] = px
                px = pad
            row.append(px)
        tiles.append(np.concatenate(row, axis=1))
        bpy.data.objects.remove(patch)
        if wob:
            bpy.data.objects.remove(wob)
            bpy.data.objects.remove(mob)
        print("ROW", label)
    full = np.concatenate(tiles, axis=0)
    h, w = full.shape[:2]
    im = bpy.data.images.new("sheet", w, h, alpha=True)
    im.pixels = full[::-1].ravel()
    im.filepath_raw = sheet
    im.file_format = "PNG"
    im.save()


main()
