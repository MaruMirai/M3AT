"""Renders chosen clip frames on the chibi and the stylized body side by side (clip_renders.py's Blender side), from
two camera turns, into one sheet: to look at what measure.py flags.

  python3 render_worst.py <posable .blend> <out .png> clip:frame [clip:frame ...] [--turn DEG ...]

Each row is one clip frame: chibi then stylized from the front three-quarter (25 degrees), then both from TURN2
(default 115: the side and back, where the hands and the neck's top show)."""
import os, sys, json, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
_argv = sys.argv; sys.argv = sys.argv[:1]
import clip_renders
sys.argv = _argv

def main():
    args = sys.argv[1:]; turn2 = 115.0
    if '--turn' in args: i = args.index('--turn'); turn2 = float(args[i + 1]); del args[i:i + 2]
    blend, out = os.path.abspath(args[0]), os.path.abspath(args[1]); picks = [a.rsplit(':', 1) for a in args[2:]]
    work = out + '_frames'; os.makedirs(work, exist_ok=True)
    job = {}
    for c, f in picks: job.setdefault(c, []).append(int(f))
    ps = []
    for k, deg in enumerate((25.0, turn2)):
        j = os.path.join(work, 'job%d.json' % k); json.dump(list(job.items()), open(j, 'w'))
        d = os.path.join(work, 't%d' % k); os.makedirs(d, exist_ok=True)
        # clip_renders turns its camera by 25 degrees; patch it by its own source for the second turn
        src = open(os.path.join(HERE, 'clip_renders.py')).read().replace('turn = math.radians(25)', 'turn = math.radians(%g)' % deg)
        sp = os.path.join(work, 'cr%d.py' % k); open(sp, 'w').write(src.replace("HERE = os.path.dirname(os.path.abspath(__file__))", "HERE = %r" % HERE))
        ps.append(subprocess.Popen([clip_renders.BL, '-b', blend, '--python', sp, '--', j, d], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
    for p in ps:
        o = p.communicate()[0]
        if 'RENDERED' not in o: print(o[-3000:])
        if os.environ.get('STYLE_IK_DEBUG'): print(''.join(l + '\n' for l in o.splitlines() if l.startswith('HEADK')))   # arm_ik.py's face weights
    from PIL import Image, ImageDraw, ImageFont
    try: font = ImageFont.truetype('DejaVuSans.ttf', 20)
    except OSError: font = ImageFont.load_default()
    W, H = 280, 360
    sheet = Image.new('RGB', (W * 4 + 260, H * len(picks)), (40, 40, 40)); dr = ImageDraw.Draw(sheet)
    for row, (c, f) in enumerate(picks):
        dr.text((8, row * H + H // 2 - 20), '%s\nframe %s' % (c, f), fill=(230, 230, 230), font=font)
        for k in (0, 1):
            for side in (0, 1):
                im = Image.open(os.path.join(work, 't%d' % k, '%s__%03d_%d.png' % (c, int(f), side))).convert('RGB').resize((W, H))
                sheet.paste(im, (260 + (k * 2 + side) * W, row * H))
    sheet.save(out); print('sheet', out)

if __name__ == '__main__':
    main()
