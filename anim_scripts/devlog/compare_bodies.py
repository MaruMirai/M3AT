"""Devlog pictures: the game's body until 2026-12-04 (Models/unused/pawnHumanRig_v1_body_2026-12-04.blend) beside the v2 body (Models/v2body.blend) in the same
clip frames and the same camera, one picture per pose and a sheet of them all, shaded and with the wireframe.
   python3 anim_scripts/devlog/compare_bodies.py [out folder (default previews/devlog_v2_articulation)] [pose names...]
Environment, to compare other files: OLD_BLEND, OLD_CLIPS (a clips.npz; default Models/unused/shoulder_lift_data/clips.npz), V2_BLEND,
V2_ANIM (an anim.txt, cached in a temporary folder, or a clips.npz), POSES (a JSON file of [name, clip, frame, az, label] lists; an empty label draws none) and LABELS ("Before,After" in place of "Old body,V2 body").
The 2026-12-05 devlog (previews/devlog_2026-12-05/) used OLD_CLIPS = cache_anim.py of Models/unused/chibi_v1_2026-12-04/anim.txt (the old
body's own last bake), V2_BLEND=Models/unused/v2body_noneckhead_2026-12-05.blend (the new head) and V2_ANIM = the installed anim.txt."""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
BL = '/home/t/Programs/blender-5.2.3-linux-x64/blender'; HERE = os.path.dirname(os.path.abspath(__file__))
# name, clip, frame (the clip's hardest bend), camera turn round the figure (degrees, 0 = front, + = from its left), what it shows
POSES = [
    ('wave', 'wave', 13, -30, 'Waving'),
    ('hat', 'dress_head', 20, 30, 'Putting on a hat'),
    ('smash', 'melee_1h', 10, 40, 'Swinging overhead'),
    ('read', 'read', 75, 65, 'Reading'),
    ('crouch', 'work_crouch', 26, 70, 'Crouching'),
    ('floor', 'work_research_floor', 44, 35, 'Sitting on the floor'),
    ('eat', 'eat_sit', 15, 50, 'Seated, eating'),
    ('climb', 'pool_climb', 31, 80, 'Knees folded tight'),
]
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'previews/devlog_v2_articulation'); os.makedirs(out, exist_ok=True)
if os.environ.get('POSES'): POSES = [tuple(p) for p in json.load(open(os.environ['POSES']))]
want = sys.argv[2:]; poses = [p for p in POSES if not want or p[0] in want]
tmp = tempfile.mkdtemp(); shots = [dict(dict(name=p[0], clip=p[1], frame=p[2], az=p[3], el=8), **(p[5] if len(p) > 5 else {})) for p in poses]
# A pose's sixth field (a dict) adds to its shot: keys ({body shape key: value}) and clip_v2 (the clip the v2 body plays in
# its place, as the men's idle_m for the idle).
def render(blend, tag, shots, clips=None):
    j = os.path.join(tmp, tag + '.json'); json.dump(shots, open(j, 'w'))
    o = subprocess.run([BL, '-b', os.path.join(ROOT, blend), '--python', os.path.join(HERE, 'render_pose_compare.py'), '--', j, tmp, tag] + ([clips] if clips else []), capture_output=True, text=True)
    assert 'RENDERED' in o.stdout, o.stdout[-3000:] + o.stderr[-2000:]
render(os.environ.get('OLD_BLEND', 'Models/unused/pawnHumanRig_v1_body_2026-12-04.blend'), 'old', shots, os.environ.get('OLD_CLIPS'))
fit = json.load(open(os.path.join(tmp, 'old_frames.json')))   # the v2 body gets the current body's camera exactly
# v2 plays its own bake of the clips (walk.py on its skeleton, ./export_v2.sh), as the game would
V2A = os.path.join(ROOT, os.environ.get('V2_ANIM', 'Models/unused/chibi_v2/anim.txt'))
if V2A.endswith('.npz'): V2C = V2A
else:
    V2C = os.path.join(tmp, 'clips_v2.npz') if 'V2_ANIM' in os.environ else os.path.join(ROOT, 'Models/unused/chibi_v2/clips_v2.npz')
    if not os.path.exists(V2C) or os.path.getmtime(V2C) < os.path.getmtime(V2A):
        subprocess.run([sys.executable, os.path.join(HERE, 'cache_anim.py'), V2A, V2C], check=True)
render(os.environ.get('V2_BLEND', 'Models/v2body.blend'), 'v2', [dict(s, **fit[s['name']], clip=s.get('clip_v2', s['clip'])) for s in shots], V2C)

FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def font(n): return ImageFont.truetype(FB, n)
def text(d, xy, s, n, fill=(255, 255, 255)):
    d.text(xy, s, font=font(n), fill=fill, stroke_width=max(2, n // 9), stroke_fill=(30, 22, 18))
def cell(path, w, h):
    """The render on a soft background with a dark outline drawn round its silhouette, as the game draws figures."""
    im = Image.open(path).convert('RGBA'); a = im.getchannel('A')
    ring = a.filter(ImageFilter.MaxFilter(7)); bg = Image.new('RGBA', im.size)
    g = ImageDraw.Draw(bg)
    for y in range(im.size[1]):   # a gentle top-to-bottom gradient
        t = y / im.size[1]; g.line([(0, y), (im.size[0], y)], fill=(int(214 - 30 * t), int(226 - 26 * t), int(236 - 20 * t), 255))
    bg.paste(Image.new('RGBA', im.size, (28, 20, 16, 255)), (0, 0), ring); bg.alpha_composite(im)
    return bg.convert('RGB').resize((w, h), Image.LANCZOS)
W, H, GAP = 600, 733, 6
def pair(name, label, wire):
    s = '_wire' if wire else ''; im = Image.new('RGB', (2 * W + GAP, H), (24, 18, 15)); d = ImageDraw.Draw(im)
    for i, (tag, lab) in enumerate(zip(('old', 'v2'), os.environ.get('LABELS', 'Old body,V2 body').split(','))):
        im.paste(cell(os.path.join(tmp, '%s_%s%s.png' % (tag, name, s)), W, H), (i * (W + GAP), 0))
        text(d, (i * (W + GAP) + 18, 14), lab, 34)
    if label: n_ = 30 if len(label) > 2 else 56; text(d, (18, H - 24 - n_), label, n_, (255, 236, 150))   # a short tag (M, F) bigger
    return im
for wire in (False, True):
    ims = [pair(p[0], p[4], wire) for p in poses]; s = '_wire' if wire else ''
    for (n, *_), im in zip(poses, ims): im.save(os.path.join(out, 'pair_%s%s.png' % (n, s)))
    cols = 2; rows = (len(ims) + cols - 1) // cols; pw, ph = ims[0].size
    sheet = Image.new('RGB', (cols * pw + (cols - 1) * GAP * 2, rows * ph + (rows - 1) * GAP * 2), (24, 18, 15))
    for i, im in enumerate(ims): sheet.paste(im, ((i % cols) * (pw + GAP * 2), (i // cols) * (ph + GAP * 2)))
    sheet.save(os.path.join(out, 'sheet%s.png' % s)); print('saved', os.path.join(out, 'sheet%s.png' % s), sheet.size)
