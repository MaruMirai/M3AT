#!/bin/bash
# The tailor's comparison sheets: for each garment, the game's current image above and the tailor's below, four views,
# tinted, one sheet a garment (cmp_<name>.png), and an overview of fronts and backs (overview_<n>.png).
#
#     anim_scripts/tailor/compare.sh <tailor image folder> <out folder> [r,g,b tint] <garment> ...
#
# Garments come from Models/garments; the tailor's image is <folder>/<garment>.png. Run from the repository's root.
set -e
IMG=$1; OUT=$2; shift 2
TINT=0.55,0.6,0.75
if [[ $1 =~ ^[0-9.]+,[0-9.]+,[0-9.]+$ ]]; then TINT=$1; shift; fi
BLENDER=/home/t/Programs/blender-5.2.3-linux-x64/blender
mkdir -p "$OUT/rows"
for n in "$@"; do
    "$BLENDER" -b Models/v2body.blend --python anim_scripts/tailor/render.py -- "$OUT/rows/$n" --px 420 \
        "Models/garments/$n.glb@$TINT" --row "Models/garments/$n.glb=$IMG/$n.png@$TINT" > /dev/null 2>&1
    python3 anim_scripts/tailor/sheet.py "$OUT/cmp_$n.png" "$OUT/rows/$n" "$n: as the game has it now" \
        "$n: the tailor's" > /dev/null
done
python3 - "$OUT" "$@" <<'EOF'
import sys
from PIL import Image, ImageDraw, ImageFont
out, names = sys.argv[1], sys.argv[2:]
font = ImageFont.truetype('DejaVuSans-Bold.ttf', 18)
cells = []
for n in names:
    ims = [Image.open('%s/rows/%s_1_%s.png' % (out, n, v)).convert('RGB') for v in ('front', 'back')]
    w, h = ims[0].size
    cell = Image.new('RGB', (2 * w, h + 26), 'white')
    for k, im in enumerate(ims):
        cell.paste(im, (k * w, 26))
    ImageDraw.Draw(cell).text((6, 3), n, fill='black', font=font)
    cells.append(cell)
per, cols = 12, 4
cw, ch = cells[0].size
for p in range(0, len(cells), per):
    cs = cells[p:p + per]
    rows = (len(cs) + cols - 1) // cols
    sheet = Image.new('RGB', (cw * cols, ch * rows), 'white')
    for k, c in enumerate(cs):
        sheet.paste(c, ((k % cols) * cw, (k // cols) * ch))
    sheet.save('%s/overview_%d.png' % (out, p // per))
EOF
echo "$OUT"
