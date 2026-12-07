"""Where each hand holds a weapon, found on its IsoRim 3D model (not its sprite: sprite slabs keep GripFinder and the
holds Maru set). Spots are (u, v) on the art, 0..1 across and up, as Source/WeaponAnchors.cs reads them; the palm rule
(OnPalm) already decides how deep, so only the place on the art's face is found here.

The model is rebuilt as solid parts first (model_parts.py: IsoRim leaves the underside off most boxes), then seen
along z over the art square. Everything is measured in hand sizes: a spot that is a share of the art means a fist of
the same size closes round a pistol's grip and a rocket launcher's, so the weapon's drawn scale (figure units per
weapon cell) turns the hand's size into weapon cells.

    python3 model_detect.py [grip_review.json] [--sheet out.png] [--json out.json]

scores against the posed spots (weapon_anchors.txt's model rows, from Maru's stances) in cells and says whether each
spot is on the model. The posed spots were made against the art, and the box models only roughly follow it, so a
posed spot off the model is not a target.

Rules (by the weapon's kind, from the gripsheet):
  guns: the holding hand on the rearmost part hanging under the body (the pistol grip), a fist's half below the body;
        no hanging part, the body's rear underside. The other hand: a long gun's in the middle of the receiver between
        what hangs under it (the magazine) and the barrel (receiver_middle), else just ahead of the frontmost hanging
        part round the bar there; on the underside where it is too fat to close round; a handgun's cupping the foot of
        the grip.
  melee: along the weapon's long axis, the handle is the thin run at the end away from the heavy part (blade or head),
        up to where it widens (the guard or head). Holding hand near the head end of the handle, the other hand
        (two-handed) a fist further toward the butt; a spear the other way round (the stance thrusts).
  bows: the holding hand round the riser at the bow's middle.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model_parts import parts_of, raster   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANCHORS = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'Models', 'weapon_anchors.txt')
N = 128

# The hand, figure units (the figure is 1.25 tall): how much of a bar a closed fist covers, and the fattest bar (in-plane
# depth and thickness both) it closes round.
FIST = 0.035
GRASP = 0.065
# Hands side by side on one bar are this far apart, figure units (Maru's two-handed stances, all 1.8 fists).
SPAN = 0.063
# A long gun's other hand along its length from the rear (Maru's stances on the game's guns: 0.52 .. 0.77, median 0.67).
FORE = 0.66
# The holding hand's fist this far below the body on a pistol grip, fists (the stances: about one).
GRIP_DROP = 1.0
# A part going on from the receiver's front is its barrel if it is less high than this share of the receiver.
RECEIVER_THIN = 0.75


def read_scales(path=ANCHORS):
    out = {}
    if os.path.exists(path):
        for line in open(path):
            s = line.split()
            if len(s) == 5 and s[2] == 'scale' and s[1] == 'model':
                out[s[0]] = float(s[3])
    return out


class View:
    """The model seen along z over the art square, in weapon cells (x right, y up, pixel centres)."""

    def __init__(self, entry, scale):
        self.parts = parts_of(entry)
        self.ds = np.array(entry['drawSize'], float)
        self.lo, self.hi, self.top = raster(self.parts, N)
        self.solid = self.lo <= self.hi
        self.thick = np.where(self.solid, self.hi - self.lo, 0.0)
        self.px = self.ds / N                      # a pixel's size, cells (x, y)
        self.fist = FIST / scale                   # in weapon cells
        self.grasp = GRASP / scale
        self.span = SPAN / scale
        # each part's box on the art, cells: x0, x1, y0, y1 (y up), and its thickness
        self.boxes = []
        for p in self.parts:
            self.boxes.append(dict(x0=(p.lo[0] + 0.5) * self.ds[0], x1=(p.hi[0] + 0.5) * self.ds[0],
                                   y0=(p.lo[1] + 0.5) * self.ds[1], y1=(p.hi[1] + 0.5) * self.ds[1],
                                   t=p.hi[2] - p.lo[2], col=p.col))

    def cell(self, i, j):
        return np.array([(i + 0.5) * self.px[0], (j + 0.5) * self.px[1]])

    def uv(self, p):
        return [float(p[0] / self.ds[0]), float(p[1] / self.ds[1])]

    def ij(self, p):
        return (int(np.clip(p[0] / self.px[0], 0, N - 1)), int(np.clip(p[1] / self.px[1], 0, N - 1)))

    def on(self, p, slack=0.0):
        """Whether p (cells) is within slack cells of the solid."""
        jj, ii = np.nonzero(self.solid)
        if len(jj) == 0:
            return False
        c = np.stack([(ii + 0.5) * self.px[0], (jj + 0.5) * self.px[1]], 1)
        return bool(np.sqrt(((c - p) ** 2).sum(1)).min() <= slack + 0.71 * self.px.max())

    def run_at(self, i, j):
        """The solid run up and down column i through row j: (bottom, top) rows, or None."""
        if not self.solid[j, i]:
            return None
        a = j
        while a > 0 and self.solid[a - 1, i]:
            a -= 1
        b = j
        while b < N - 1 and self.solid[b + 1, i]:
            b += 1
        return a, b


def gun(v, kind, typ):
    B = v.boxes
    if not B:
        return None, None, 'no faces'
    gx0, gx1 = min(b['x0'] for b in B), max(b['x1'] for b in B)
    L = gx1 - gx0
    tol = 0.25 * v.fist
    body = [b for b in B if b['x1'] - b['x0'] >= b['y1'] - b['y0']]
    hanging = []
    for k, b in enumerate(B):
        w, h = b['x1'] - b['x0'], b['y1'] - b['y0']
        if h < 0.8 * w or h < 0.5 * v.fist:
            continue
        above = [a for a in body if a is not b and a['x0'] < b['x1'] and a['x1'] > b['x0'] and a['y0'] >= b['y1'] - tol - 0.5 * h
                 and a['y0'] > b['y0'] + 0.5 * v.fist and (a['x1'] - a['x0']) > w]
        if above:
            hanging.append((k, b, max(a['y0'] for a in above)))
    # the grip: rearmost hanging part in the gun's rear two thirds that a hand closes round (else any there)
    rear = [hb for hb in hanging if (hb[1]['x0'] + hb[1]['x1']) * 0.5 < gx0 + 0.7 * L]
    fits = [hb for hb in rear if hb[1]['x1'] - hb[1]['x0'] <= v.grasp and hb[1]['t'] <= v.grasp * 1.3]
    pick = sorted(fits or rear, key=lambda hb: hb[1]['x0'])
    how = []
    if pick:
        k, g, under = pick[0]
        y = min(g['y1'], under) - GRIP_DROP * v.fist
        y = max(y, g['y0'] + 0.3 * v.fist)
        # the middle of that part's run across at that height (slanted grips)
        i0, j = v.ij((g['x0'], y))
        i1, _ = v.ij((g['x1'], y))
        cols = [i for i in range(i0, i1 + 1) if v.top[j, i] == k] or [i for i in range(i0, i1 + 1) if v.solid[j, i]]
        x = (np.mean(cols) + 0.5) * v.px[0] if cols else (g['x0'] + g['x1']) * 0.5
        main = np.array([x, y])
        how.append('grip')
    else:
        g = None
        back = min(B, key=lambda b: b['x0'])
        main = np.array([back['x0'] + 0.8 * v.fist, (back['y0'] + back['y1']) * 0.5])
        how.append('no grip: body rear')
    # For the other hand held upright (the preview's "On a foregrip or magazine"): the nearest part hanging under the
    # body ahead of the grip that a hand closes round, a magazine or a fore grip, held as the grip is (GRIP_DROP below
    # the body, at its middle across there); v.fore, None where there is none.
    v.fore = None
    if g is not None:
        ahead = [hb for hb in hanging if hb[1] is not g and hb[1]['x0'] >= g['x1'] - tol and (hb[1]['x0'] + hb[1]['x1']) * 0.5 < gx0 + 0.85 * L
                 and hb[1]['x1'] - hb[1]['x0'] <= v.grasp * 1.3 and hb[1]['t'] <= v.grasp * 1.5 and hb[1]['y1'] - hb[1]['y0'] >= 0.8 * v.fist]
        if ahead:
            k2, f2, under2 = min(ahead, key=lambda hb: hb[1]['x0'])
            y2 = max(min(f2['y1'], under2) - GRIP_DROP * v.fist, f2['y0'] + 0.3 * v.fist)
            v.fore = np.array([(f2['x0'] + f2['x1']) * 0.5, y2])
            # how far ahead of the grip it starts, in fists: a magazine starts just in front of the grip (trigger
            # guard), a fore grip well along the gun (the preview's Automatic hold: MAGAZINE_GAP)
            v.fore_gap = (f2['x0'] - g['x1']) / v.fist
            v.fore_span = (f2['x0'], f2['x1'])
    if typ == 'handgun' or kind == 'heavy':
        if kind == 'heavy':
            return main, None, ', '.join(how)   # the heavy stance holds it by its own handles
        if g is None:
            return main, None, ', '.join(how)
        off = np.array([main[0], g['y0'] + 0.35 * v.fist])
        how.append('off cups grip')
        return main, off, ', '.join(how)
    # the other hand: ahead of the hanging parts (magazine) in the gun's front, past the grip
    gripx = g['x1'] if g is not None else main[0] + 0.5 * v.fist
    x = receiver_middle(v, B, g, tol, gx1)
    if x is not None:
        how.append('off mid receiver')
    else:
        front = [hb[1]['x1'] for hb in hanging if hb[1]['x0'] >= gripx - tol and hb[1]['x0'] < gx0 + 0.75 * L
                 and hb[1]['x1'] - hb[1]['x0'] > 0.3 * v.fist]
        x = max([gx0 + FORE * L] + [f + 0.9 * v.fist for f in front])
    x = min(x, gx1 - 0.6 * v.fist)
    if x <= main[0] + v.fist:
        x = main[0] + 1.5 * v.fist
    i, _ = v.ij((x, 0))
    rows = np.nonzero(v.solid[:, i])[0]
    if len(rows) == 0:
        return main, None, ', '.join(how + ['off: nothing ahead'])
    j0 = rows[0]
    a, b = v.run_at(i, j0)
    h = (b - a + 1) * v.px[1]
    t = v.thick[a:b + 1, i].max()
    if h <= v.grasp and t <= v.grasp * 1.3:
        off = np.array([x, (a + b + 1) * 0.5 * v.px[1]])
        how.append('off round bar')
    else:
        # too fat to close round: the fingers round its lower edge, the palm on its side
        off = np.array([x, a * v.px[1] + 0.5 * v.fist])
        how.append('off under body')
    return main, off, ', '.join(how)


def receiver_middle(v, B, g, tol, gx1):
    """A long gun's other hand along it (cells): the middle of the receiver's stretch between whatever hangs under it
    (trigger guard, magazine) and the barrel (Maru, 2026-12-07: "in the middle of the section between the magazine and
    the barrel"; the old rule put it at the receiver's front end, beside the barrel). The receiver is the body part
    over the grip; the barrel what goes on from its front end, thinner (under RECEIVER_THIN of its height). None where
    there's no such stretch a fist long (a launcher's tube the whole length, a magazine reaching the barrel)."""
    if g is None:
        return None
    gm = 0.5 * (g['x0'] + g['x1'])
    over = [b for b in B if b is not g and b['x0'] <= gm <= b['x1'] and b['x1'] - b['x0'] >= b['y1'] - b['y0'] and b['y0'] >= g['y0']]
    if not over:
        return None
    rec = max(over, key=lambda b: b['x1'] - b['x0'])
    barrel = rec['x1']
    ahead = [b for b in B if b is not rec and rec['x1'] - tol <= b['x0'] <= rec['x1'] + v.fist]
    if gx1 - barrel < v.fist or not ahead:
        return None
    if max(b['y1'] for b in ahead) - min(b['y0'] for b in ahead) >= RECEIVER_THIN * (rec['y1'] - rec['y0']):
        return None
    # from behind everything hanging under the receiver ahead of the grip
    start = g['x1']
    for b in B:
        if b is not g and b is not rec and b['x1'] > g['x1'] and b['x0'] < barrel and b['y0'] < rec['y0'] - tol:
            start = max(start, b['x1'])
    if barrel - start < v.fist:
        return None
    return 0.5 * (start + barrel)


def axis_profile(v):
    """The solid's long axis (PCA) and, per step along it, the cross run (perpendicular extent) and thickness."""
    jj, ii = np.nonzero(v.solid)
    P = np.stack([(ii + 0.5) * v.px[0], (jj + 0.5) * v.px[1]], 1)
    c = P.mean(0)
    w, V = np.linalg.eigh(np.cov((P - c).T))
    ax = V[:, 1]
    if abs(ax[0]) >= abs(ax[1]):
        ax = ax * np.sign(ax[0])
    else:
        ax = ax * np.sign(ax[1])
    perp = np.array([-ax[1], ax[0]])
    s = (P - c) @ ax
    q = (P - c) @ perp
    th = v.thick[jj, ii]
    step = v.px.min()
    k = np.floor((s - s.min()) / step).astype(int)
    n = k.max() + 1
    lo = np.full(n, np.inf)
    hi = np.full(n, -np.inf)
    tk = np.zeros(n)
    np.minimum.at(lo, k, q)
    np.maximum.at(hi, k, q)
    np.maximum.at(tk, k, th)
    # the main run's middle per step (handles drawn off the centre line)
    mid = np.zeros(n)
    cnt = np.zeros(n)
    np.add.at(mid, k, q)
    np.add.at(cnt, k, 1)
    mid = np.where(cnt > 0, mid / np.maximum(cnt, 1), 0)
    cross = np.where(np.isfinite(hi), hi - lo + step, 0)
    return dict(c=c, ax=ax, perp=perp, s0=s.min(), step=step, cross=cross, thick=tk, mid=mid, lo=lo, hi=hi)


def melee(v, typ, stance):
    if not v.solid.any():
        return None, None, 'no faces'
    pr = axis_profile(v)
    cross, thick, step = pr['cross'], pr['thick'], pr['step']
    n = len(cross)
    size = np.maximum(cross, thick)
    # The game draws every weapon's art level, blade or head to the right, and the model is fitted to it front to the
    # art's front, so the butt is the end toward -x.
    butt_first = pr['ax'][0] >= 0
    order = list(range(n)) if butt_first else list(range(n - 1, -1, -1))
    # The handle: runs of steps a hand closes round, split where the size jumps (a guard, a collar); the first from the
    # butt at least a hand long that starts in the rear 60% (so a pommel or butt cap before it is passed over, and a
    # sword's blade, as long and thin, after its guard is not taken).
    filled = [k for k in order if cross[k] > 0]
    runs, cur = [], []
    for k in filled:
        sz = size[k]
        if sz > v.grasp * 1.3:
            if cur:
                runs.append(cur)
            cur = []
            continue
        if cur:
            ref = np.median([size[q] for q in cur])
            if sz > max(1.6 * ref, ref + 0.4 * v.fist) or ref > max(1.6 * sz, sz + 0.4 * v.fist):
                runs.append(cur)
                cur = []
        cur.append(k)
    if cur:
        runs.append(cur)
    long_ = [r for r in runs if len(r) * step >= 0.95 * v.span and filled.index(r[0]) < 0.6 * len(filled)]
    best = long_[0] if long_ else max(runs or [filled], key=len)
    start, end = best[0], best[-1]
    lo_k, hi_k = min(start, end), max(start, end)
    hlen = (hi_k - lo_k + 1) * step
    towards = 1 if butt_first else -1      # from butt to head along k

    def at(sk):
        sk = int(np.clip(round(sk), lo_k, hi_k))
        s = pr['s0'] + (sk + 0.5) * step
        q = (pr['lo'][sk] + pr['hi'][sk]) * 0.5 if np.isfinite(pr['lo'][sk]) else 0.0
        return pr['c'] + pr['ax'] * s + pr['perp'] * q

    head_end = hi_k if butt_first else lo_k
    butt_end = lo_k if butt_first else hi_k
    f = v.fist / step
    sp = v.span / step
    L = n                                  # the weapon's length, steps
    room = hi_k - lo_k                     # the handle's, steps
    two = typ == 'melee_2h'
    spear = 'spear' in (stance or '').lower()
    how = 'handle %.1f hands' % (hlen / v.span)
    # from the butt end of the handle, steps; the weapon's own butt (n's end) is lo_k's side's end of the whole
    whole0 = 0 if butt_first else n - 1
    from_butt = abs(butt_end - whole0)
    if spear:
        # the stance thrusts: the holding hand back, the other forward (Maru's: a quarter and 0.44 of its length)
        main = at(butt_end + towards * (0.25 * L - from_butt))
        off = at(butt_end + towards * (0.44 * L - from_butt))
        return main, off, how + ', spear'
    if two:
        # long hafts (hammers, axes, staves) are held about 0.3 of their length up; a sword by its guard
        m = min(0.30 * L - from_butt, room - 0.5 * sp)
        m = max(m, min(sp + 0.3 * f, room))
        return at(butt_end + towards * m), at(butt_end + towards * max(m - sp, 0.3 * f)), how
    m = min(0.2 * L - from_butt, room - 0.5 * sp)
    return at(butt_end + towards * max(m, min(0.5 * f, room))), None, how


def bow(v):
    if not v.solid.any():
        return None, None, 'no faces'
    pr = axis_profile(v)
    n = len(pr['cross'])
    k = n // 2
    s = pr['s0'] + (k + 0.5) * pr['step']
    p = pr['c'] + pr['ax'] * s
    # across the bow there: the riser is the widest run (the string a thin line)
    i, j = v.ij(p)
    best = None
    if abs(pr['ax'][1]) > abs(pr['ax'][0]):
        runs, a = [], None
        for x in range(N):
            if v.solid[j, x] and a is None:
                a = x
            if (not v.solid[j, x] or x == N - 1) and a is not None:
                runs.append((a, x - 1 if not v.solid[j, x] else x))
                a = None
        if runs:
            r = max(runs, key=lambda r: (r[1] - r[0]) * (v.thick[j, r[0]:r[1] + 1].max()))
            best = np.array([(r[0] + r[1] + 1) * 0.5 * v.px[0], p[1]])
    return (best if best is not None else p), None, 'bow middle'


def detect(entry, scale):
    v = View(entry, scale)
    v.fore = None
    kind, typ = entry.get('kind'), entry.get('type')
    if typ == 'grenade' or entry.get('thrown'):
        return None, None, 'thrown', v
    if kind == 'melee':
        m, o, how = melee(v, typ, entry.get('stance'))
    elif kind == 'bow':
        m, o, how = bow(v)
    else:
        m, o, how = gun(v, kind, typ)
    return m, o, how, v


def main():
    args = [a for a in sys.argv[1:]]
    sheet = out_json = None
    if '--sheet' in args:
        sheet = args[args.index('--sheet') + 1]
        del args[args.index('--sheet'):args.index('--sheet') + 2]
    spots_out = None
    if '--spots' in args:
        spots_out = args[args.index('--spots') + 1]
        del args[args.index('--spots'):args.index('--spots') + 2]
    if '--json' in args:
        out_json = args[args.index('--json') + 1]
        del args[args.index('--json'):args.index('--json') + 2]
    src = args[0] if args else os.path.join(ROOT, 'autotest-latest', 'grip_review.json')
    entries = [e for e in json.load(open(src)) if e['variant'] == 'model' and not e.get('thrown') and e.get('type') != 'grenade']
    scales = read_scales()
    rows, found = [], {}
    for e in entries:
        scale = e.get('scale') or scales.get(e['def'], 0.6)
        m, o, how, v = detect(e, scale)
        found[e['def']] = dict(main=v.uv(m) if m is not None else None, off=v.uv(o) if o is not None else None, how=how)
        r = [e['def'], e['type'], how]
        for spot, p in (('main', m), ('off', o)):
            truth = e['posed'][spot]
            d = np.linalg.norm(np.array(truth) * v.ds - p) if truth and p is not None else None
            r.append((d, v.on(p, 0.15 * v.fist) if p is not None else None, truth is not None, p is not None))
        rows.append((r, e, v, m, o))
    print('%-32s %-9s %8s %4s %8s %4s  %s' % ('weapon', 'type', 'main', 'on', 'off', 'on', 'how'))
    dm, do = [], []
    for r, e, v, m, o in rows:
        cells = []
        for (d, on, has, got) in r[3:]:
            cells.append('%8s %4s' % ('%.3f' % d if d is not None else ('miss' if has and not got else ('extra' if got else '-')),
                                      {True: 'yes', False: 'NO', None: ''}[on]))
        print('%-32s %-9s %s %s  %s' % (r[0], r[1], cells[0], cells[1], r[2]))
        if r[3][0] is not None:
            dm.append(r[3][0] / v.fist)
        if r[4][0] is not None:
            do.append(r[4][0] / v.fist)
    print('from the posed spots, in fists (%.3f figure units): main median %.2f worst %.2f (%d); off median %.2f worst %.2f (%d)'
          % (FIST, np.median(dm), max(dm), len(dm), np.median(do), max(do), len(do)))
    print('on the model: main %d of %d, off %d of %d' % (sum(1 for r in rows if r[0][3][1]), sum(1 for r in rows if r[0][3][3]),
                                                       sum(1 for r in rows if r[0][4][1]), sum(1 for r in rows if r[0][4][3])))
    if out_json:
        json.dump(found, open(out_json, 'w'), indent=1)
    if spots_out:
        # The shipped table the game reads (Source/HandContact.cs, ForeSpotOf): '<defName> model <main|off|fore> <u> <v>'.
        with open(spots_out, 'w') as f:
            f.write('# M3AT: spots found on IsoRim\'s 3D weapon models by anim_scripts/grip_detect/model_detect.py --spots (places\n'
                    '# on the art, 0..1 across and up). The game reads the fore lines (a fore grip or magazine, for the other hand held\n'
                    '# upright: the grip tool\'s "On a foregrip"); main and off are kept for reference. Written, not edited by hand.\n')
            for r, e, v, m, o in rows:
                for spot, pnt in (('main', m), ('off', o), ('fore', getattr(v, 'fore', None))):
                    if pnt is not None:
                        u = v.uv(pnt)
                        f.write('%s model %s %.4f %.4f\n' % (e['def'], spot, u[0], u[1]))
    if sheet:
        draw(rows, sheet)


def draw(rows, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    cols = 6
    nr = (len(rows) + cols - 1) // cols
    fig, axs = plt.subplots(nr, cols, figsize=(cols * 3.2, nr * 3.4))
    for ax, (r, e, v, m, o) in zip(axs.flat, rows):
        img = np.ones((N, N, 3)) * 0.15
        for k, p in enumerate(v.parts):
            img[v.top == k] = p.col / 255 * 0.6 + 0.25
        ax.imshow(img, origin='lower', extent=(0, 1, 0, 1))
        for s, c in (('main', 'r'), ('off', 'b')):
            t = e['posed'][s]
            if t:
                ax.plot(t[0], t[1], 'o', mfc='none', mec=c, ms=9, mew=1.5, alpha=0.6)
        for p, c in ((m, 'r'), (o, 'b')):
            if p is not None:
                u = v.uv(p)
                ax.plot(u[0], u[1], 'x', color=c, ms=9, mew=2.5)
                ax.plot(u[0], u[1], 'x', color='w', ms=5, mew=1)
        # a fist's length, for scale
        ax.plot([0.03, 0.03 + v.fist / v.ds[0]], [0.03, 0.03], 'y-', lw=3)
        ax.set_title('%s %s\n%s' % (e['def'].replace('MeleeWeapon_', 'M_').replace('Gun_', 'G_'), e['type'], r[2][:40]), fontsize=8)
        ax.set_xticks([])
        ax.set_yticks([])
    for ax in axs.flat[len(rows):]:
        ax.axis('off')
    plt.tight_layout()
    plt.savefig(path, dpi=70)


if __name__ == '__main__':
    main()
