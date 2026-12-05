"""The A/B picture for Maru: the bones alone in three raises (plain, A, B), seen square on, with the real angle at the
arm's joint, over the same poses' skin (the hold3 files).  python3 explain.py"""
from sweep import *
import sheet as S
from PIL import Image, ImageDraw, ImageFont
bones = clips()[4]; b = Body(os.path.join(RD, 'ring70.npz')); names, R = both(b, bones); pick = ['side 90', 'side 170', 'forward 120']; ids = [names.index(n) for n in pick]; R = R[ids]
F = lambda n: ImageFont.load_default(n); W, H, K = 420, 360, 34.0
files = [('No lift', 'plain', 'v2body_shoulder_rhythm_hold3_B.blend:0'), ('A: the arm hangs from the collarbone', 'A', 'v2body_shoulder_rhythm_hold3_A.blend'), ('B: the arm hangs from the blade', 'B', 'v2body_shoulder_rhythm_hold3_B.blend')]
tmp = os.path.join(OUTP, '_skin.png'); V = [(n, run(*(lambda f: (f.split(':')[0], R, bones))(f), on=0 if ':' in f else 1), b.T) for n, v, f in files]
S.VIEW['x'] = ('shoulder.L', 9.0, [(0, 1, 0), (-1, 0, 0)])
S.sheet(tmp, [(pick[i], 'x', i) for i in range(3)], V, lambda k, i: np.array([1.8, 0, 18.6]), None, 420); sk = Image.open(tmp); os.remove(tmp)
im = Image.new('RGB', (3 * W + 40, 60 + 3 * (H + 440)), 'white'); D = ImageDraw.Draw(im)
for c, (n, v, f) in enumerate(files): D.text((20 + c * W + 8, 16), n, fill=(20, 20, 20), font=F(20))
for r, pn in enumerate(pick):
    side = pn.startswith('forward'); y0 = 60 + r * (H + 440)
    for c, (n, v, f) in enumerate(files):
        p, inf = pose(b, R, bones, v); I = inf['L']; x0 = 20 + c * W; ox, oy = x0 + (110 if not side else 250), y0 + 225
        pr = lambda q: (ox + K * ((q[0] - 1.2) if not side else (q[1])), oy - K * (q[2] - 18.3))
        line = lambda A, B_, col, w: D.line([pr(A), pr(B_)], fill=col, width=w)
        D.rectangle([x0 + 2, y0, x0 + W - 4, y0 + H - 4], outline=(210, 210, 210))
        ch, ct = p.x['shoulder.L'][r], p.at('shoulder.L', b.tail['shoulder.L'])[r]; J = I['joint'][r]; piv = p.x['blade.L'][r]
        q = qmat(p.q[('blade.L' if v == 'B' else 'shoulder.L')][r][None])[0]; dn = q @ down0('L'); d = I['d'][r]
        line(np.array([0, 0.1, 16.0]), np.array([0, 0.1, 19.6]), (190, 190, 190), 10)
        bd = qmat(p.q['blade.L'][r][None])[0] @ down0('L')
        line(ch, ct, (50, 110, 200), 9); line(piv, piv + 1.9 * bd, (60, 160, 90), 9)   # the collar bone; the blade
        line(J, J + 3.0 * d, (220, 120, 40), 9); line(J, J + 2.2 * dn, (150, 150, 150), 2)
        x, y = pr(J); D.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(200, 40, 40))
        g = I['gh'][r]; col = (190, 30, 30) if g > 111 else (20, 120, 50)
        D.text((x0 + 10, y0 + 6), '%s%s' % (pn, ' (from the side)' if side else ' (from the front)'), fill=(60, 60, 60), font=F(16))
        D.text((x0 + 10, y0 + 28), 'real angle at the joint: %.0f' % g, fill=col, font=F(20))
        D.text((x0 + 10, y0 + H - 34), 'collarbone %.0f, blade %.0f + %.0f swing, joint rises %.2f' % (I['cu'][r], I['bu'][r], I['last'][r], J[2] - b.head['upper_arm.L'][2]), fill=(60, 60, 60), font=F(14))
        w = 846; h = 422; box = (c * w + (420 if side else 0), 22 + r * h, c * w + (840 if side else 420), 22 + r * h + 420)
        im.paste(sk.crop(box).resize((W - 6, W - 6)), (x0 + 2, y0 + H))
D.text((20, 40), 'blue: collarbone    green: shoulder blade    orange: upper arm    red: the arm\'s joint    thin grey: where the angle is measured from', fill=(60, 60, 60), font=F(14))
im.save(os.path.join(OUTP, 'a_or_b.png')); print(im.size)
