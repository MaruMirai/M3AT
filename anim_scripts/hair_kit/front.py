"""Front views at a larger size beside each style's front sprite, old kit against new, for judging lock shapes:
    python3 anim_scripts/hair_kit/front.py <build folder> <out.png> <label=kit folder> [...] -- <style id> [...]"""
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare

CELL = 340


def main():
    a = sys.argv[1:]
    cut = a.index('--')
    build, out, kits, ids = a[0], a[1], [k.split('=', 1) for k in a[2:cut]], a[cut + 1:]
    compare.CELL = CELL
    fr = compare.read_frame(os.path.join(build, 'frame.txt'))
    rows = os.path.join(os.path.dirname(os.path.abspath(out)), '_front_rows')
    os.makedirs(rows, exist_ok=True)
    todo = ['%s__%s=%s' % (lab, i, os.path.join(k, i + '.txt')) for lab, k in kits for i in ids]
    env = dict(os.environ, ROWS_DIR=rows, VIEWS='0:0,35:55', CELL=str(CELL))
    subprocess.run([compare.BLENDER, '-b', '--python', os.path.join(compare.HERE, 'render.py'), '--', os.path.join(rows, '_.png')] + todo,
                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bg = np.array([0.55, 0.6, 0.68])
    lines = []
    for i in ids:
        parts = [compare.sprite_tile(os.path.join(build, 'sprites', i + '_south.rgba'), 0, fr, bg)]
        for lab, _ in kits:
            p = os.path.join(rows, '%s__%s.png' % (lab, i))
            parts.append(np.full((CELL, 4, 3), 1.0))
            parts.append(np.asarray(Image.open(p).convert('RGB')).astype(float) / 255 if os.path.exists(p) else np.tile(bg, (CELL, 2 * CELL, 1)))
        img = Image.fromarray((np.concatenate(parts, 1) * 255).astype(np.uint8))
        ImageDraw.Draw(img).text((4, 2), i + '   ' + '  |  '.join(l for l, _ in kits), fill=(0, 0, 0))
        lines.append(np.asarray(img))
    Image.fromarray(np.concatenate(lines, 0)).save(out)


if __name__ == '__main__':
    main()
