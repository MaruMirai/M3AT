"""Contact sheets for judging the hair kit: per style a row of its sprites (front, side, back: laid into the renders'
frame by HairBuilder's own map, frame.txt), the hair as the game builds it now, and the kit's.

    python3 anim_scripts/hair_kit/compare.py <build folder> <kit folder> <out folder> [--per 8] [--only id,...] [--no-hull]

<build folder> is build_hulls.sh's (frame.txt, <id>.txt/.png, sprites/<id>_*.rgba), <kit folder> kit.py's. Writes
<out>/sheet_NN.png (--per styles a sheet) and index.txt (which styles are on which sheet). Renders with Blender
(render.py, one run for all rows).
"""
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
CELL = 200
ORTHO = 0.78          # render.py's camera: cells across the picture
TARGET_Y = 1.06       # and the height at its middle
VIEWS = '0:0,45:0,270:0,180:0,35:55'
SIZE = 256


def read_frame(path):
    f = {}
    for line in open(path):
        s = line.split()
        if s and s[0] == 'frame':
            f.update(dict(zip(['cx', 'midX', 'sx', 'back', 'hz0', 'sz', 'top', 'chin', 'front', 'half'], map(float, s[1:]))))
        elif s and s[0] == 'rows':
            f['rows'] = np.array(list(map(float, s[1:])))
    return f


def sprite_tile(rgba_path, view, fr, bg):
    """A sprite laid into the render's frame: view 0 front, 1 side (face to the right), 2 back."""
    if not os.path.exists(rgba_path):
        return np.tile(bg, (CELL, CELL, 1))
    px = np.frombuffer(open(rgba_path, 'rb').read(), np.uint8).reshape(SIZE, SIZE, 4).astype(float) / 255
    k = ORTHO / CELL
    cols = np.arange(CELL) + 0.5
    rows = np.arange(CELL) + 0.5
    y = TARGET_Y + (CELL / 2 - rows) * k
    rt = fr['rows']
    # Rows: the table falls with the row; past its ends at its end's slope.
    Y = np.interp(-y, -rt, np.arange(SIZE).astype(float), left=np.nan, right=np.nan)
    slope = (SIZE - 1) / (rt[0] - rt[-1])
    Y = np.where(np.isnan(Y) & (y > rt[0]), (rt[0] - y) * slope, Y)
    Y = np.where(np.isnan(Y) & (y < rt[-1]), SIZE - 1 + (rt[-1] - y) * slope, Y)
    if view == 0:
        x = (CELL / 2 - cols) * k
        X = fr['midX'] + (fr['cx'] - x) / fr['sx']
    elif view == 2:
        # From behind the figure's left is on the left, as the north sprite is drawn (HairBuilder reads it mirrored
        # onto x the other way: ToGame's x = cx + (X - midX) sx for it).
        x = (cols - CELL / 2) * k
        X = fr['midX'] + (x - fr['cx']) / fr['sx']
    else:
        z = (cols - CELL / 2) * k
        X = fr['hz0'] + (z - fr['back']) / fr['sz']
    Xi = np.round(X).astype(int)
    Yi = np.round(Y).astype(int)
    ok = (Xi[None, :] >= 0) & (Xi[None, :] < SIZE) & (Yi[:, None] >= 0) & (Yi[:, None] < SIZE)
    s = px[np.clip(Yi, 0, SIZE - 1)][:, np.clip(Xi, 0, SIZE - 1)]
    a = np.where(ok, s[..., 3], 0)[..., None]
    out = s[..., :3] * a + bg[None, None, :3] * (1 - a)
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        raise SystemExit(__doc__)
    build, kitdir, out = a[0], a[1], a[2]
    per = int(a[a.index('--per') + 1]) if '--per' in a else 8
    only = a[a.index('--only') + 1].split(',') if '--only' in a else None
    hull = '--no-hull' not in a
    os.makedirs(out, exist_ok=True)
    rowsdir = os.path.join(out, 'rows')
    os.makedirs(rowsdir, exist_ok=True)
    ids = sorted(f[:-4] for f in os.listdir(kitdir) if f.endswith('.txt'))
    if only:
        ids = [i for i in ids if i in only]
    fr = read_frame(os.path.join(build, 'frame.txt'))
    todo = []
    for i in ids:
        if not os.path.exists(os.path.join(rowsdir, 'kit_' + i + '.png')):
            todo.append('kit_%s=%s' % (i, os.path.join(kitdir, i + '.txt')))
        if hull and os.path.exists(os.path.join(build, i + '.txt')) and not os.path.exists(os.path.join(rowsdir, 'hull_' + i + '.png')):
            todo.append('hull_%s=%s' % (i, os.path.join(build, i + '.txt')))
    env = dict(os.environ, ROWS_DIR=rowsdir, VIEWS=VIEWS, CELL=str(CELL))
    for s in range(0, len(todo), 60):
        subprocess.run([BLENDER, '-b', '--python', os.path.join(HERE, 'render.py'), '--', os.path.join(rowsdir, '_unused.png')] + todo[s:s + 60],
                       env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bg = np.array([0.55, 0.6, 0.68])
    index = []
    for n, s in enumerate(range(0, len(ids), per)):
        lines = []
        for i in ids[s:s + per]:
            tiles = [sprite_tile(os.path.join(build, 'sprites', i + '_' + v + '.rgba'), k, fr, bg) for k, v in enumerate(('south', 'east', 'north'))]
            parts = [np.concatenate(tiles, 1)]
            for kind in (('hull', 'kit') if hull else ('kit',)):
                p = os.path.join(rowsdir, kind + '_' + i + '.png')
                if os.path.exists(p):
                    im = np.asarray(Image.open(p).convert('RGB')).astype(float) / 255
                    if kind == 'hull':
                        im = im[:, :CELL * 4]   # front, 45, side, back
                else:
                    im = np.tile(bg, (CELL, CELL * (4 if kind == 'hull' else 5), 1))
                parts.append(np.full((CELL, 6, 3), 1.0))
                parts.append(im)
            row = (np.concatenate(parts, 1) * 255).astype(np.uint8)
            img = Image.fromarray(row)
            ImageDraw.Draw(img).text((4, 2), i, fill=(0, 0, 0))
            lines.append(np.asarray(img))
            index.append('%02d %s' % (n, i))
        if lines:
            Image.fromarray(np.concatenate(lines, 0)).save(os.path.join(out, 'sheet_%02d.png' % n))
    open(os.path.join(out, 'index.txt'), 'w').write('\n'.join(index) + '\n')
    print('compare: %d styles on %d sheets in %s' % (len(ids), (len(ids) + per - 1) // per, out))


if __name__ == '__main__':
    main()
