"""One sheet of an afu_genes_run.sh "variants" run: python3 anim_scripts/afu_variants_sheet.py <run folder> <out.png>

Two pawns a row, each from the front, side and back, close on the head and lying downed. PIL only.
"""
import glob
import os
import re
import sys

from PIL import Image, ImageDraw

W = 300


def main():
    folder, out = sys.argv[1:3]
    report = open(os.path.join(folder, 'report.md')).read()
    names = dict((int(a), b) for a, b in re.findall(r'pawn (\d+) \([^)]*\) mapped: ([^\n]*)', report))
    sheet = Image.new('RGB', (W * 10, (W + 20) * -(-len(names) // 2)), (25, 25, 28))
    pen = ImageDraw.Draw(sheet)
    for k in names:
        x, y = (k % 2) * W * 5, (k // 2) * (W + 20)
        pen.text((x + 3, y + 4), '%d %s' % (k, names[k][:190]), fill='white')
        for j, view in enumerate(('front', 'side', 'back', 'head', 'downed')):
            found = glob.glob(os.path.join(folder, 'modgenes_*_%d_%s_a.png' % (k, view)))
            if found:
                im = Image.open(found[0]).convert('RGB')
                left = (im.width - im.height) // 2
                sheet.paste(im.crop((left, 0, left + im.height, im.height)).resize((W, W)), (x + j * W, y + 20))
    sheet.save(out)
    print(out, sheet.size)


if __name__ == '__main__':
    main()
