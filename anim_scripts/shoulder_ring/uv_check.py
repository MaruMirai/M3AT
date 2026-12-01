"""Blender: does any face's UVs lie over another's? Counts 2048-pixel centres covered by more than one face, for the
Body and the Head together, and writes the layout. Only the left half's (the right is laid over it on purpose).  blender -b <blend> --python uv_check.py -- <out.png>"""
import bpy, sys, numpy as np
N = 2048; cnt = np.zeros((N, N), np.int16); arm = np.zeros((N, N), bool); who = {}
for name in ('Body', 'Head'):
    me = bpy.data.objects[name].data; me.calc_loop_triangles(); uv = me.uv_layers.active.data
    for t in me.loop_triangles:
        if sum(me.vertices[i].co.x for i in t.vertices) < 0: continue
        p = np.array([tuple(uv[l].uv) for l in t.loops]) * N; a, b, c = p
        d = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
        if abs(d) < 1e-9: continue
        x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int), N)
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        u = ((b[0]-X)*(c[1]-Y) - (b[1]-Y)*(c[0]-X)) / d; v = ((c[0]-X)*(a[1]-Y) - (c[1]-Y)*(a[0]-X)) / d
        m = (u > 1e-3) & (v > 1e-3) & (1-u-v > 1e-3); s = cnt[y0:y1, x0:x1]
        over = m & (s > 0)
        if over.sum() > 2: who[(name, tuple(me.polygons[t.polygon_index].vertices))] = int(over.sum())
        s[m] += 1
print('UVCHECK covered %d, overlapped %d pixels; faces laid over earlier ones: %s' % ((cnt > 0).sum(), (cnt > 1).sum(), sorted(who.items(), key=lambda x: -x[1])[:12]))
im = bpy.data.images.new('o', N, N); px = np.zeros((N, N, 4), np.float32); px[..., 3] = 1; px[cnt == 1] = (.5, .6, .7, 1); px[cnt > 1] = (1, 0, 0, 1)
im.pixels.foreach_set(px.ravel()); im.filepath_raw = sys.argv[-1]; im.file_format = 'PNG'; im.save()
