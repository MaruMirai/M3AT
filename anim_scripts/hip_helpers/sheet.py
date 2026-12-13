"""Side-by-side sheet of render_hips.py pictures: rows are poses, and for each view one column per tag.
  python3 anim_scripts/hip_helpers/sheet.py <folder> <out.png> <key> <tag1,tag2,...> [poses] [views] [wire]"""
import sys, os
from PIL import Image, ImageDraw, ImageFont
d, out, key, tags = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(',')
poses = (sys.argv[5] if len(sys.argv) > 5 else 'rest,flex45,sit,sitwide,flex120').split(',')
views = (sys.argv[6] if len(sys.argv) > 6 else 'side,back,under,front').split(',')
wire = '_wire' if len(sys.argv) > 7 and sys.argv[7] == 'wire' else ''
C, L, T = 300, 90, 30; F = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 17)
W = L + len(views) * len(tags) * C + (len(views) - 1) * 8; im = Image.new('RGB', (W, T + len(poses) * C), (22, 22, 24)); g = ImageDraw.Draw(im)
for r, p in enumerate(poses):
    g.text((8, T + r * C + C // 2 - 10), p, font=F, fill=(240, 240, 240))
    for vi, v in enumerate(views):
        for ti, t in enumerate(tags):
            x = L + vi * (len(tags) * C + 8) + ti * C
            if r == 0: g.text((x + 6, 6), '%s: %s' % (v, t), font=F, fill=(255, 220, 90) if ti else (240, 240, 240))
            f = os.path.join(d, '%s_%s_%s_%s%s.png' % (t, key, p, v, wire))
            if not os.path.exists(f): continue
            a = Image.open(f).convert('RGBA').resize((C, C), Image.LANCZOS); bg = Image.new('RGBA', (C, C), (62, 62, 66, 255)); bg.alpha_composite(a)
            im.paste(bg.convert('RGB'), (x, T + r * C))
im.save(out); print('saved', out)
