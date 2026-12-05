"""A contact sheet of every loop (or those named): each loop's hem drawn on the body from a few angles, grouped by
where it goes (necklines, arms, hems and waists, legs and feet), with the garments using it.

    python3 anim_scripts/loop_garments/loop_sheet.py <out.png> [loop ...] [--views front,left,back,right]
        [--size px] [--columns n] [--body body.npz]

The hems are the cutter's own (loop_editor.py's compute_info: the path it picks, both sides of a mirrored loop),
found in Blender on the rig (RIG=, default Models/v2body.blend; LOOP_LIB= another library), then drawn outside it on
qa_dump.py's body file (--body: default the newest set's qa/body.npz; it must be the same body). Red where the hem
faces the camera, pale where it runs behind the body; a dot marks each control point. Each picture is cropped to
its loop (ROOM round it; a mirrored loop's to its left side), all at one scale, so loops can be compared. The head
is left out. Also run inside Blender by
itself (--dump <out.json>)."""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BLENDER = os.environ.get('BLENDER', '/home/t/Programs/blender-5.2.3-linux-x64/blender')
DEFAULT_BODY = os.path.join(ROOT, 'Models', 'unused', 'v2_loop_garments_2026-12-04', 'qa', 'body.npz')

GROUPS = (('Necklines and tops', ('neck', '_top', 'corset')),
          ('Sleeves, armholes and wrists', ('sleeve', 'armhole', 'wrist')),
          ('Bottom hems and waists', ('hem', 'waist', 'hip', 'band', 'bottom')),
          ('Legs and feet', ('leg', 'ankle', 'thigh', 'stocking', 'boot', 'sandal')))


def group_of(name):
    # (the leg words first: "stocking_top" and "thigh_top" are legs, not tops)
    for title, words in (GROUPS[3], GROUPS[0], GROUPS[1], GROUPS[2]):
        if any(w in name for w in words):
            return title
    return 'Other'


def dump(out, names):
    """In Blender: each loop's hems, control points and users, to out (json)."""
    import bpy
    sys.path.insert(0, HERE)
    import loop_cut as lc
    import loop_editor as ed
    ed.S.lc = lc
    ed.S.rig_name = os.path.basename(bpy.data.filepath)
    res = {}
    for n, e in lc.LOOPS.items():
        if names and n not in names:
            continue
        info = ed.quiet(ed.compute_info, n, e)[0] if hasattr(ed, 'quiet') else ed.compute_info(n, e)
        hems = [[tuple(p) for p in h] for h in getattr(info, 'hems', [])]
        ctrl = [tuple(p) for p in getattr(info, 'ctrl', [])]
        if e.get('mirror'):
            ctrl += [(-x, y, z) for x, y, z in ctrl]
        users = [g for g, s in lc.GARMENTS.items() if n in s.get('loops', [])]
        res[n] = dict(mirror=bool(e.get('mirror')), hems=hems, ctrl=ctrl, users=users, ok=bool(getattr(info, 'ok', False)),
                      leak=bool(getattr(info, 'leak', False)))
    json.dump(res, open(out, 'w'))
    print('DUMPED %d loops' % len(res))


def option(a, name, default=None):
    if name in a:
        k = a.index(name)
        v = a[k + 1]
        del a[k:k + 2]
        return v
    return default


def main():
    a = sys.argv[1:]
    out = os.path.abspath(a.pop(0))
    views = option(a, '--views', 'front,left,back,right').split(',')
    size = int(option(a, '--size', '220'))
    columns = int(option(a, '--columns', '3'))
    body_path = option(a, '--body', DEFAULT_BODY)
    names = a
    rig = os.environ.get('RIG', 'Models/v2body.blend')
    rig = rig if os.path.isabs(rig) else os.path.join(ROOT, rig)
    data = os.path.splitext(out)[0] + '_hems.json'
    r = subprocess.run([BLENDER, '-b', rig, '--python', os.path.abspath(__file__), '--', '--dump', data] + names,
                       cwd=ROOT, capture_output=True, text=True)
    if not os.path.exists(data) or 'DUMPED' not in r.stdout:
        sys.exit('loop_sheet.py: Blender failed:\n' + (r.stdout + r.stderr)[-3000:])
    loops = json.load(open(data))

    sys.path.insert(0, HERE)
    import numpy as np
    from PIL import Image, ImageDraw
    from qa_lib import Body, draw, raster, to_screen, look_along, label, VIEWS
    body = Body(body_path)
    # The head left out: no loop goes on it, and the chibi's big head hid the necklines from the front.
    parts = [(body.V, body.T, (225, 190, 165))]
    allV = body.V
    BIG = 1400   # each view drawn once this tall, then each loop's part of it cropped out at the same scale
    pics = {}
    for v in views:
        way = VIEWS[v]
        R = look_along(way)
        Q = allV @ R.T
        box = (Q[:, 0].min() - 0.4, Q[:, 0].max() + 0.4, Q[:, 1].min() - 0.4, Q[:, 1].max() + 0.4)
        im = draw(parts, way, size=BIG, box=box)
        px = BIG * 2 / (box[3] - box[2])
        w, h = int((box[1] - box[0]) * px), int((box[3] - box[2]) * px)
        V, T = body.V, body.T
        _, z, _, _ = raster(to_screen(V, R, box, px), T, w, h)
        pics[v] = (im, R, box, px, z, w, h)
    ROOM, LEAST = 2.0, 7.0   # rig units round each loop's hem in its pictures, and the least a picture spans

    def cell(name, d):
        row = []
        for v in views:
            im, R, box, px, z, w, h = pics[v]
            im = im.copy()
            dr = ImageDraw.Draw(im)

            def seen(p):
                x, y = int(p[0]), int(p[1])
                return not (0 <= x < w and 0 <= y < h) or p[2] >= z[y, x] - 0.25

            pts = []
            for k_hem, hem in enumerate(d['hems']):
                P = np.array(hem + hem[:1], float)
                S = to_screen(P, R, box, px)
                if k_hem == 0 or not d['mirror']:   # a mirrored loop's pictures cropped to its left side
                    pts.append(S)
                for p, q in zip(S, S[1:]):
                    front = seen((p + q) / 2)
                    dr.line([p[0] / 2, p[1] / 2, q[0] / 2, q[1] / 2], fill=(215, 30, 30) if front else (245, 175, 175),
                            width=5 if front else 2)
            if d['ctrl']:
                for p in to_screen(np.array(d['ctrl'], float), R, box, px):
                    if seen(p):
                        dr.ellipse([p[0] / 2 - 4, p[1] / 2 - 4, p[0] / 2 + 4, p[1] / 2 + 4], fill=(30, 30, 170))
            # the crop: the hem's extent in this view and ROOM round it, at least LEAST across, in the halved image
            if pts:
                A = np.concatenate(pts)[:, :2] / 2
                half = px / 2
                cx, cy = (A[:, 0].min() + A[:, 0].max()) / 2, (A[:, 1].min() + A[:, 1].max()) / 2
                sx = max(np.ptp(A[:, 0]) + 2 * ROOM * half, LEAST * half)
                sy = max(np.ptp(A[:, 1]) + 2 * ROOM * half, LEAST * half)
                x0, y0 = int(cx - sx / 2), int(cy - sy / 2)
                crop = Image.new('RGB', (int(sx), int(sy)), (74, 78, 84))   # (past the picture's edge: background)
                crop.paste(im, (-x0, -y0))
            else:
                crop = im
            k = size / max(crop.height, 1)
            row.append(crop.resize((max(1, int(crop.width * k)), size), Image.LANCZOS))
        wide = sum(i.width for i in row) + 2 * (len(row) - 1)
        strip = Image.new('RGB', (wide, max(i.height for i in row)), 'white')
        x = 0
        for i in row:
            strip.paste(i, (x, 0))
            x += i.width + 2
        users = ', '.join(d['users']) or 'nothing'
        title = '%s%s   used by: %s' % (name, '  (NO HEM)' if not d['ok'] else ('  (LEAK)' if d['leak'] else ''), users)
        per = max(20, strip.width // 6)   # the used-by list wrapped to the strip's width (about 6 px a character)
        lines = [title[i:i + per] for i in range(0, len(title), per)][:3]
        out_ = Image.new('RGB', (strip.width, strip.height + 14 * len(lines) + 4), 'white')
        out_.paste(strip, (0, 14 * len(lines) + 4))
        dd = ImageDraw.Draw(out_)
        for k_, l in enumerate(lines):
            dd.text((3, 2 + 14 * k_), l, fill=(0, 0, 0))
        return out_

    order = [t for t, _ in GROUPS] + ['Other']
    sheets = []
    for title in order:
        members = [n for n in loops if group_of(n) == title]
        if not members:
            continue
        cells = [cell(n, loops[n]) for n in members]
        cw = max(c.width for c in cells)
        ch = max(c.height for c in cells)
        rows = (len(cells) + columns - 1) // columns
        block = Image.new('RGB', (columns * (cw + 10), 26 + rows * (ch + 10)), 'white')
        ImageDraw.Draw(block).text((4, 6), '%s (%d)' % (title, len(members)), fill=(0, 0, 0))
        for k, c in enumerate(cells):
            block.paste(c, ((k % columns) * (cw + 10), 26 + (k // columns) * (ch + 10)))
        sheets.append(block)
    W = max(s.width for s in sheets)
    sheet = Image.new('RGB', (W, sum(s.height + 8 for s in sheets)), 'white')
    y = 0
    for s in sheets:
        sheet.paste(s, (0, y))
        y += s.height + 8
    sheet.save(out)
    print('SHEET %s (%d loops, %d x %d)' % (out, len(loops), sheet.width, sheet.height))


if __name__ == '__main__':
    if '--dump' in sys.argv:
        a = sys.argv[sys.argv.index('--') + 1:]
        k = a.index('--dump')
        dump(a[k + 1], a[k + 2:])
    else:
        main()
