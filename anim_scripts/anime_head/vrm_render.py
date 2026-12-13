"""Blender: import VRMs (as glTF) and render each face from the front, IsoRim's 35 degrees,
three-quarter and the side, with its own textures shown flat (unlit), for comparing VRoid
faces (dev_notes/anime_faces.md, "VRoid"). Run: blender -b --factory-startup -P vrm_render.py -- <out dir> <vrm> ..."""
import bpy, sys, os, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
out, files = argv[0], argv[1:]
scn = bpy.context.scene
scn.render.engine = "BLENDER_EEVEE"; scn.render.resolution_x = scn.render.resolution_y = 420
scn.view_settings.view_transform = "Standard"
scn.world = bpy.data.worlds.new("w"); scn.world.use_nodes = True
scn.world.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.35, 0.40, 1)
for f in files:
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    bpy.ops.import_scene.gltf(filepath=f)
    # unlit: each material's base colour texture straight to emission (MToon is not imported)
    for m in bpy.data.materials:
        if not m.use_nodes: continue
        nt = m.node_tree
        tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        outn = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not (tex and outn): continue
        em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(tex.outputs[0], em.inputs[0])
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(tex.outputs[1], mix.inputs[0]); nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], outn.inputs[0])
        if hasattr(m, "surface_render_method"): m.surface_render_method = "DITHERED"
    face = next(o for o in bpy.data.objects if o.type == "MESH" and "Face" in o.name)
    for o in bpy.data.objects:
        if o.type == "MESH" and o is not face: o.hide_render = True
    bb = [face.matrix_world @ Vector(c) for c in face.bound_box]
    ctr = sum(bb, Vector()) / 8
    cam = bpy.data.cameras.new("c"); cam.type = "ORTHO"; cam.ortho_scale = 0.26
    co = bpy.data.objects.new("c", cam); scn.collection.objects.link(co); scn.camera = co
    tag = os.path.splitext(os.path.basename(f))[0]
    for yaw, pitch in ((0, 0), (0, 35), (35, 15), (90, 0)):
        y, pt = math.radians(yaw), math.radians(pitch)
        # glTF import: the face looks down -Y in Blender
        d = Vector((math.sin(y) * math.cos(pt), -math.cos(y) * math.cos(pt), math.sin(pt)))
        co.location = ctr + d * 3; co.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        scn.render.filepath = os.path.join(out, f"{tag}_{yaw}_{pitch}.png"); bpy.ops.render.render(write_still=True)
    print("RENDERED", tag)
