"""Renders hats built by run.sh on the chibi's body, from four sides and the play camera's height, one picture per hat.
    blender -b --factory-startup --python anim_scripts/hatbuild/render.py -- <hat folder> [name ...]
Writes <hat folder>/render_<name>.png (five views side by side: front, three-quarter, side, back, from above at about
IsoRim's play camera). The OBJs are in the game's model space (+x the figure's right, +y up, +z its front), turned into
Blender's as (-x, -z, y), which also undoes the game's left-handedness."""
import bpy, os, sys, math, mathutils
import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SKIN_FILE = os.environ.get('M3AT_CHIBI', os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'Models', 'chibi')) + '/skin.txt'
FA = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/2581693737/Textures/Things/Pawn/FA-Experimentals/')
SKIN = (236 / 255, 200 / 255, 170 / 255)

# The body and its face patch from skin.txt, and Facial Animation's layers on the patch, as
# anim_scripts/generation/pigSnout/face_test.py draws them (copied: that script runs on import).
def read_skin():
    verts, tris, fv, ff = [], [], [], []
    for line in open(SKIN_FILE):
        t = line.split()
        if not t:
            continue
        if t[0] == 'garment':
            break
        if t[0] == 'v':
            verts.append(tuple(map(float, t[1:4])))
        elif t[0] == 'f':
            tris.append(tuple(map(int, t[1:4])))
        elif t[0] == 'fv':
            fv.append((int(t[1]), float(t[2]), float(t[3]), tuple(map(float, t[4:7]))))
        elif t[0] == 'ff':
            ff.append(tuple(map(int, t[1:4])))
    return verts, tris, fv, ff

def load_rgba(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    a = np.zeros(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)

def over(base, layer):
    a = layer[..., 3:]
    base[..., :3] = layer[..., :3] * a + base[..., :3] * (1 - a)

def holes_of(alpha):
    solid = alpha >= 0.5
    outside = np.zeros_like(solid)
    outside[0, :] = outside[-1, :] = outside[:, 0] = outside[:, -1] = True
    outside &= ~solid
    while True:
        grown = outside.copy()
        grown[1:] |= outside[:-1]
        grown[:-1] |= outside[1:]
        grown[:, 1:] |= outside[:, :-1]
        grown[:, :-1] |= outside[:, 1:]
        grown &= ~solid
        if (grown == outside).all():
            break
        outside = grown
    return (~solid & ~outside).astype(np.float32)

def face_image(gender='Male'):
    base = np.ones((512, 512, 4), np.float32)
    base[..., :3] = SKIN
    cover = load_rgba(FA + 'Lids/Normal/%s/normal_cover_south.png' % gender)
    eyes = base.copy()
    for p in ('Eyes/Common/%s/normal_L_south.png', 'Eyes/Common/%s/normal_R_south.png', 'Eyes/Normal/%s/normal_south.png'):
        if os.path.exists(FA + p % gender):
            over(eyes, load_rgba(FA + p % gender))
    holes = holes_of(cover[..., 3])
    base[..., :3] = eyes[..., :3] * holes[..., None] + base[..., :3] * (1 - holes[..., None])
    tinted = cover.copy()
    tinted[..., :3] = SKIN
    over(base, tinted)
    over(base, np.roll(load_rgba(FA + 'Mouth/Normal/%s/open_south.png' % gender), 6, axis=0))
    over(base, load_rgba(FA + 'Brows/Normal/%s/s-shaped_south.png' % gender))
    img = bpy.data.images.new('face', 512, 512, alpha=True)
    img.pixels.foreach_set(base.ravel())
    img.pack()
    return img

def solid_image(colour):
    img = bpy.data.images.new('c', 4, 4)
    img.pixels.foreach_set(np.tile(np.array((*colour, 1), np.float32), 16))
    return img

def textured(name, places, faces, uvs, image):
    me = bpy.data.meshes.new(name)
    me.from_pydata(places, [], faces)
    me.update()
    layer = me.uv_layers.new()
    for poly in me.polygons:
        for k, li in enumerate(poly.loop_indices):
            layer.data[li].uv = uvs[poly.index][k]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = image
    mat.node_tree.links.new(tex.outputs['Color'], mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

def chibi():
    verts, tris, fv, ff = read_skin()
    tb = lambda p: (-p[0], -p[2], p[1])
    textured('body', [tb(p) for p in verts], tris, [[(0.5, 0.5)] * 3 for _ in tris], solid_image(SKIN))
    at, places, uvs = {}, [], []
    for i, u, v, p in fv:
        at[i] = len(places)
        places.append(tb(p))
        uvs.append((u, v))
    faces = [tuple(at[i] for i in t) for t in ff]
    textured('face', places, faces, [[uvs[i] for i in t] for t in faces], face_image())

argv = sys.argv[sys.argv.index('--') + 1:]
folder = argv[0]
names = argv[1:] or sorted(f[:-4] for f in os.listdir(folder) if f.endswith('.obj') and f != 'body.obj')

def read_obj(path):
    v, vt, f, image = [], [], [], None
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == 'v':
            x, y, z = map(float, p[1:4]); v.append((-x, -z, y))
        elif p[0] == 'vt':
            vt.append((float(p[1]), float(p[2])))
        elif p[0] == 'f':
            f.append([tuple(int(a) - 1 for a in c.split('/')) for c in p[1:4]])
        elif p[0] == '#' and len(p) > 2 and p[1] == 'image':
            image = p[2]
    return v, vt, f, image

def make(name, path, colour=None):
    v, vt, f, image = read_obj(path)
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], [[c[0] for c in t] for t in f])
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes['Principled BSDF']
    if image and vt:
        uv = me.uv_layers.new()
        for poly in me.polygons:
            for k, li in enumerate(poly.loop_indices):
                uv.data[li].uv = vt[f[poly.index][k][1]]
        tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(os.path.join(os.path.dirname(path), image))
        tex.interpolation = 'Closest'
        mat.node_tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    else:
        bsdf.inputs['Base Color'].default_value = colour
    me.materials.append(mat)
    for poly in me.polygons:
        poly.use_smooth = False
    return ob

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'STUDIO'
sc.display.shading.color_type = 'TEXTURE'
sc.display.shading.show_backface_culling = False
sc.display.shading.show_object_outline = True
sc.render.resolution_x = 320
sc.render.resolution_y = 320
sc.render.film_transparent = False
sc.world = bpy.data.worlds.new('w')
sc.display.shading.background_type = 'VIEWPORT'
if not os.environ.get("NO_BODY"):
    chibi()
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = 'ORTHO'
views = [('front', 0, 5), ('34', 35, 12), ('side', 90, 5), ('back', 180, 5), ('above', 30, 50)]
for name in names:
    hat = make(name, os.path.join(folder, name + '.obj'))
    lo = mathutils.Vector((min(p.co[i] for p in hat.data.vertices) for i in range(3)))
    hi = mathutils.Vector((max(p.co[i] for p in hat.data.vertices) for i in range(3)))
    top = hi.z
    headlow = top - 0.62
    mid = mathutils.Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (top + headlow) / 2))
    cam.data.ortho_scale = max(hi.x - lo.x, hi.y - lo.y, top - headlow) * 1.15
    shots = []
    for tag, yaw, pitch in views:
        a, b = math.radians(yaw), math.radians(pitch)
        d = mathutils.Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)))
        cam.location = mid + d * 5
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        out = os.path.join(folder, '_%s_%s.png' % (name, tag))
        sc.render.filepath = out
        bpy.ops.render.render(write_still=True)
        shots.append(out)
    bpy.data.objects.remove(hat)
    # Side by side.
    imgs = [bpy.data.images.load(s) for s in shots]
    w, h = imgs[0].size
    sheet = bpy.data.images.new('sheet', w * len(imgs), h)
    px = [0.0] * (w * len(imgs) * h * 4)
    for k, im in enumerate(imgs):
        src = list(im.pixels)
        for y in range(h):
            row = (y * w * len(imgs) + k * w) * 4
            px[row:row + w * 4] = src[y * w * 4:(y + 1) * w * 4]
    sheet.pixels = px
    sheet.filepath_raw = os.path.join(folder, 'render_%s.png' % name)
    sheet.file_format = 'PNG'
    sheet.save()
    for s, im in zip(shots, imgs):
        bpy.data.images.remove(im)
        os.remove(s)
    bpy.data.images.remove(sheet)
    print('RENDERED', name)
