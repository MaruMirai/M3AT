"""Writes the body's texture places beside an export's skin.txt, as body_uv.txt, for the modders' loop tool
(modding/m3at_loops.py, which builds the body from the mod's own files). export_model.sh and export_v2.sh run it:

    blender -b Models/v2body.blend --python anim_scripts/loop_garments/write_body_uv.py -- [<export folder>]

(the export folder: by default the mod's Models/chibi). skin.txt has no texture places (the body is drawn in skin
colour), but a loop-cut garment takes its places from the body's, so they are written here: per skin.txt triangle, its
corners' places in its own corner order, with skin.txt's hash so the tool can tell they belong together. It ships with the
mod beside skin.txt, so a modder's loop tool always has the places of the body they have installed (the repository's main
can be ahead of the release). The game doesn't read it."""
import bpy, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PARTS = ('Body', 'Head')   # walk.join_body's order: the bigger first (skin.txt's vertices and triangles)


def stamp(path):
    """skin.txt's hash as M3AT and the garment kit name it (FNV-1a, 64 bits, hex)."""
    h = 14695981039346656037
    with open(path, 'rb') as f:
        for b in f.read():
            h ^= b
            h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return '%016x' % h


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    folder = os.path.abspath(argv[0]) if argv else os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'Models', 'chibi')
    skin = os.path.join(folder, 'skin.txt')
    want = [tuple(int(x) for x in l.split()[1:4]) for l in open(skin) if l.startswith('f ')]
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.mode != 'OBJECT':
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode='OBJECT')
    lines, start, k = [], 0, 0
    for name in PARTS:
        me = bpy.data.objects[name].data
        me.calc_loop_triangles()
        uv = me.uv_layers.active.data
        for t in me.loop_triangles:
            a, b, c = (v + start for v in t.vertices)
            la, lb, lc = t.loops
            if k >= len(want) or want[k] != (a, c, b):
                sys.exit('write_body_uv.py: %s triangle %d is not skin.txt\'s triangle %d: export the body first' % (name, t.index, k))
            lines.append('uvt %.6f %.6f %.6f %.6f %.6f %.6f' % (tuple(uv[la].uv) + tuple(uv[lc].uv) + tuple(uv[lb].uv)))
            k += 1
        start += len(me.vertices)
    if k != len(want):
        sys.exit('write_body_uv.py: %d triangles here, %d in skin.txt' % (k, len(want)))
    with open(os.path.join(folder, 'body_uv.txt'), 'w') as f:
        f.write('# M3AT: the body\'s texture places, for the modders\' loop tool (modding/m3at_loops.py on M3AT\'s GitHub;\n')
        f.write('# anim_scripts/loop_garments/write_body_uv.py): per skin.txt triangle, its corners\' places (u v) in skin.txt\'s\n')
        f.write('# corner order. The game doesn\'t read it.\n')
        f.write('body %s\n' % stamp(skin))
        f.write('\n'.join(lines) + '\n')
    print('BODY_UV %d triangles\' places -> %s' % (k, os.path.join(folder, 'body_uv.txt')))


main()
