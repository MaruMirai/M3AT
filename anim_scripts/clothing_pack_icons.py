# Renders the M3AT Clothing Pack mod's item pictures from the shipped garment files (Models/chibi/garment_<name>.txt), so an
# item on the ground or in a menu looks like the garment drawn on the figure. Each garment is rendered alone at rest,
# front on and a little from above, in its image's colours (light grey for the tinted ones, which the game multiplies by
# the stuff's colour), then given RimWorld's dark outline by outline_icons() below.
#
#   blender -b -P anim_scripts/clothing_pack_icons.py -- <chibi folder> <out folder> Name [Name ...]
#
# Writes <out>/<Name>_raw.png (512 px, transparent); run `python3 anim_scripts/clothing_pack_icons.py outline <out folder>
# <textures folder>` after (outside Blender) to write the outlined 128 px item pictures, <textures>/<Name>.png.
import math
import os
import sys


def read_garment(path):
    # The garment's rest vertices, texture places and triangles, and its texture or flat colour. Game model space: one
    # unit a cell, +Y up, facing -Z; Blender's (x, y, z) is the game's (-x, z, y).
    verts, uvs, tris = [], [], []
    texture, colour = None, None
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            x, y, z = (float(c) for c in p[1:4])
            verts.append((-x, z, y))
        elif p[0] == "t":
            uvs.append((float(p[1]), float(p[2])))
        elif p[0] == "f":
            tris.append(tuple(int(i) for i in p[1:4]))
        elif p[0] == "texture":
            texture = p[1]
        elif p[0] == "colour":
            colour = tuple(float(c) for c in p[1:4])
    return verts, uvs, tris, texture, colour


def close_pair(verts, tris):
    # A pair worn apart (gloves on the A-posed hands, shoes, socks) would be two dots in the picture: when every piece
    # lies wholly on one side of the middle, each side is slid in until the gap between them is a fifth of one side's
    # width.
    parent = list(range(len(verts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b, c in tris:
        parent[find(b)] = find(a)
        parent[find(c)] = find(a)
    pieces = {}
    for i in range(len(verts)):
        pieces.setdefault(find(i), []).append(i)
    side = {}
    for members in pieces.values():
        xs = [verts[i][0] for i in members]
        if min(xs) < 0 < max(xs):
            return verts
        for i in members:
            side[i] = 1 if xs[0] > 0 else -1
    if len(set(side.values())) < 2:
        return verts
    inner = min(abs(v[0]) for v in verts)
    width = max(abs(v[0]) for v in verts) - inner
    shift = inner - width * 0.1
    if shift <= 0:
        return verts
    return [(v[0] - side[i] * shift, v[1], v[2]) for i, v in enumerate(verts)]


# Pitch and yaw (degrees) of the camera for garments the usual view (20 from above, 15 to the side) shows badly:
# footwear from above is all opening, so it is seen nearly level and more from the side to show the toe.
VIEWS = {"Boots": (6, 50), "Shoes": (6, 50), "Sandals": (14, 50), "Socks": (6, 50)}


def render(chibi, out, names):
    import bpy
    from mathutils import Vector

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "WORLD"
    scene.display.shading.show_backface_culling = False
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = 512
    scene.view_settings.view_transform = "Standard"

    for name in names:
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        verts, uvs, tris, texture, colour = read_garment(os.path.join(chibi, "garment_%s.txt" % name))
        verts = close_pair(verts, tris)
        mesh = bpy.data.meshes.new(name)
        # The exporter writes triangles reversed for IsoRim's mirrored loader; undo that so normals face out.
        mesh.from_pydata(verts, [], [(a, c, b) for a, b, c in tris])
        uv = mesh.uv_layers.new()
        for loop in mesh.loops:
            uv.data[loop.index].uv = uvs[loop.vertex_index] if loop.vertex_index < len(uvs) else (0, 0)
        for poly in mesh.polygons:
            poly.use_smooth = True
        ob = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(ob)

        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        if texture and os.path.exists(os.path.join(chibi, texture)):
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(os.path.join(chibi, texture))
            # Tiny strip images (glasses, goggles) are flat colour cells: keep their edges hard.
            if max(tex.image.size) <= 64:
                tex.interpolation = "Closest"
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            c = colour or (0.85, 0.85, 0.85)
            bsdf.inputs["Base Color"].default_value = (c[0], c[1], c[2], 1)
        mesh.materials.append(mat)

        # Frame it: an orthographic camera in front (Blender +Y), 20 degrees from above and 15 to the side.
        lo = Vector((min(v[i] for v in verts) for i in range(3)))
        hi = Vector((max(v[i] for v in verts) for i in range(3)))
        mid = (lo + hi) / 2
        cam_data = bpy.data.cameras.new("cam")
        cam_data.type = "ORTHO"
        cam = bpy.data.objects.new("cam", cam_data)
        scene.collection.objects.link(cam)
        # Read in as above, the garment's front faces Blender's +Y (checked by the jeans' fly and the dresses' back zip),
        # so the camera's yaw is turned half round from -Y.
        pitch, yaw = (math.radians(a) for a in VIEWS.get(name, (20, 15)))
        yaw += math.pi
        d = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        cam.location = mid + d * 5
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam
        # Fit the box's corners as the camera sees them.
        inv = cam.matrix_world.copy()
        bpy.context.view_layer.update()
        inv = cam.matrix_world.inverted()
        corners = [inv @ Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
        span = max(max(c.x for c in corners) - min(c.x for c in corners), max(c.y for c in corners) - min(c.y for c in corners))
        cam_data.ortho_scale = span * 1.08
        scene.render.filepath = os.path.join(out, "%s_raw.png" % name)
        bpy.ops.render.render(write_still=True)


def outline_icons(out, textures, size=128):
    # Crops each raw render to its content, fits it in seven eighths of a size-px square (128 for the item pictures,
    # larger for the preview), and draws a dark outline round it as the game's own apparel pictures have.
    from PIL import Image, ImageFilter, ImageChops
    os.makedirs(textures, exist_ok=True)
    inner = size * 7 // 8
    ring_px = max(5, round(size / 128 * 5)) | 1
    for f in sorted(os.listdir(out)):
        if not f.endswith("_raw.png"):
            continue
        im = Image.open(os.path.join(out, f)).convert("RGBA")
        bb = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
        im = im.crop(bb)
        s = inner / max(im.size)
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        c = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        c.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
        a = c.getchannel("A").point(lambda v: 255 if v > 100 else 0)
        ring = ImageChops.subtract(a.filter(ImageFilter.MaxFilter(ring_px)), a)
        line = Image.new("RGBA", c.size, (38, 32, 28, 0))
        line.putalpha(ring.filter(ImageFilter.GaussianBlur(0.5 * size / 128)))
        done = Image.alpha_composite(line, c)
        done.save(os.path.join(textures, f.replace("_raw.png", ".png")))

if __name__ == "__main__":
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1:]
        render(args[0], args[1], args[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "outline":
        outline_icons(sys.argv[2], sys.argv[3])
