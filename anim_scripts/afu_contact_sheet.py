"""Before and after pictures of AFU Cosmetic Gene Expanded's parts in one sheet, from two afu_genes_run.sh runs:

    python3 anim_scripts/afu_contact_sheet.py <before run folder> <after run folder> <out.png> [first last]

A row a pawn (a head part and a tail): its genes, then the front, side, back and head stills before and after. first and
last: only those rows. The stills are the modgenes autotest's (modgenes_<n>_<pawn>_<view>_a.png). PIL only.
"""
import glob
import os
import re
import sys

from PIL import Image, ImageDraw

VIEWS = ('three_quarter', 'side', 'back', 'head')
W, H = 300, 300


def still(folder, pawn, view):
    found = glob.glob(os.path.join(folder, 'modgenes_*_%d_%s_a.png' % (pawn, view)))
    if not found:
        return None
    im = Image.open(found[0]).convert('RGB')
    s = min(im.width, im.height)
    left, top = (im.width - s) // 2, (im.height - s) // 2
    return im.crop((left, top, left + s, top + s)).resize((W, H))


def main():
    before, after, out = sys.argv[1:4]
    names = {}
    for m in re.finditer(r'pawn (\d+) \(([^)]*)\) mapped: ([^\n]*)', open(os.path.join(after, 'report.md')).read()):
        names[int(m[1])] = (m[2], m[3])
    rows = sorted(names)
    if len(sys.argv) > 5:
        rows = [r for r in rows if int(sys.argv[4]) <= r <= int(sys.argv[5])]
    sheet = Image.new('RGB', (W * 8 + 20, (H + 22) * len(rows)), (25, 25, 28))
    pen = ImageDraw.Draw(sheet)
    for k, pawn in enumerate(rows):
        y = k * (H + 22)
        pen.text((4, y + 5), '%d  %s   before (left), after (right): %s' % ((pawn,) + names[pawn]), fill='white')
        for side, folder in enumerate((before, after)):
            for j, view in enumerate(VIEWS):
                im = still(folder, pawn, view)
                if im is not None:
                    sheet.paste(im, (side * (W * 4 + 20) + j * W, y + 22))
    sheet.save(out)
    print(out, sheet.size)


if __name__ == '__main__':
    main()
