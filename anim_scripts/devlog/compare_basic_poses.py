"""Plain test poses (knee bend, arms by the sides, elbow bend, arm lifted) on the old body (Models/unused/pawnHumanRig_v1_body_2026-12-04.blend) and
the v2 body (Models/v2body.blend), side by side with the same camera: one picture each, shaded and wireframe, and a posed .blend copy per rig
and pose to turn round in Blender.
   python3 anim_scripts/devlog/compare_basic_poses.py [out folder (default previews/pose_compare)]
Environment: V2_BLEND (another v2 file, such as one with a new head), POSES (a JSON file of shots, each [name, az, label, {extra shot
settings: thigh, shin, lift, both, bend, keys, bone, at, scale, el}]; an empty label draws none), LABELS ("Before,After" in place of
"Old body,V2 body")."""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')); HERE = os.path.dirname(os.path.abspath(__file__))
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'
POSES = [('knee', 90, 'Knee bend'), ('sides', 0, 'Arms by the sides'), ('elbow', 70, 'Elbow bend'), ('lift', 0, 'Arm lifted upwards')]
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'previews/pose_compare'); os.makedirs(out, exist_ok=True)
if os.environ.get('POSES'): POSES = [tuple(p) for p in json.load(open(os.environ['POSES']))]
tmp = tempfile.mkdtemp(); shots = [dict(dict(name=n, pose=n.split('_')[0], az=az, el=8), **(p[3] if len(p) > 3 else {})) for p in POSES for n, az in [p[:2]]]
RIGS = {'old': ('Models/unused/pawnHumanRig_v1_body_2026-12-04.blend', os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')),
        'v2': (os.environ.get('V2_BLEND', 'Models/v2body.blend'), os.path.join(ROOT, 'Models/unused/chibi_v2/clips_v2.npz'))}
def render(tag, shots):
    j = os.path.join(tmp, tag + '.json'); json.dump(shots, open(j, 'w'))
    o = subprocess.run([BL, '-b', os.path.join(ROOT, RIGS[tag][0]), '--python', os.path.join(HERE, 'render_basic_poses.py'), '--', j, tmp, tag, RIGS[tag][1], os.path.join(out, 'blend')], capture_output=True, text=True)
    assert 'RENDERED' in o.stdout, o.stdout[-3000:] + o.stderr[-2000:]
render('old', shots); fit = json.load(open(os.path.join(tmp, 'old_frames.json')))
render('v2', [dict(s, **fit[s['name']]) for s in shots])
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def text(d, xy, s, n, fill=(255, 255, 255)): d.text(xy, s, font=ImageFont.truetype(FB, n), fill=fill, stroke_width=max(2, n // 9), stroke_fill=(30, 22, 18))
def cell(path, w, h):
    im = Image.open(path).convert('RGBA'); ring = im.getchannel('A').filter(ImageFilter.MaxFilter(7)); bg = Image.new('RGBA', im.size); g = ImageDraw.Draw(bg)
    for y in range(im.size[1]): t = y / im.size[1]; g.line([(0, y), (im.size[0], y)], fill=(int(214 - 30 * t), int(226 - 26 * t), int(236 - 20 * t), 255))
    bg.paste(Image.new('RGBA', im.size, (28, 20, 16, 255)), (0, 0), ring); bg.alpha_composite(im); return bg.convert('RGB').resize((w, h), Image.LANCZOS)
W, H, GAP = 600, 733, 6
for wire in (False, True):
    s = '_wire' if wire else ''; ims = []
    for n, _, lab, *_ in POSES:
        im = Image.new('RGB', (2 * W + GAP, H), (24, 18, 15)); d = ImageDraw.Draw(im)
        for i, (tag, l) in enumerate(zip(('old', 'v2'), os.environ.get('LABELS', 'Old body,V2 body').split(','))):
            im.paste(cell(os.path.join(tmp, '%s_%s%s.png' % (tag, n, s)), W, H), (i * (W + GAP), 0)); text(d, (i * (W + GAP) + 18, 14), l, 34)
        if lab: n_ = 30 if len(lab) > 2 else 56; text(d, (18, H - 24 - n_), lab, n_, (255, 236, 150))   # a short tag (M, F) bigger
        im.save(os.path.join(out, 'pair_%s%s.png' % (n, s))); ims.append(im)
    pw, ph = ims[0].size; rows = (len(ims) + 1) // 2; sheet = Image.new('RGB', (2 * pw + 2 * GAP, rows * ph + (rows - 1) * 2 * GAP), (24, 18, 15))
    for i, im in enumerate(ims): sheet.paste(im, ((i % 2) * (pw + 2 * GAP), (i // 2) * (ph + 2 * GAP)))
    sheet.save(os.path.join(out, 'sheet%s.png' % s)); print('saved', os.path.join(out, 'sheet%s.png' % s))
