"""Finding where the hair parts, from the front sprite (dev_notes/hair.md, the kit's "Partings", 2026-12-10). Replaces
mass.Source's finder in mass2.py (its `parting` switch); checked against partings marked by eye (partscore.py,
partings_truth.tsv).

What the art draws a parting as, just under the top of the hair: a line darker than either side (thin, or a wider grey
wedge) starting at the hair's top edge and running down, near upright; or a notch in the top edge where the edge either
side is smooth (in spiky art the notches are between spikes). The top edge is the **main mass's**: the art is split at
its ink (the outline, a knot's tie, a headband's edge) and the piece over the head's top kept, so a top knot, bun or
bow standing on the head is not taken for the top of the hair (AFU F81's parting is under its knot).

    find(H, sp, fr) -> mass.Source (a parting, or a whorl)
    python3 anim_scripts/hair_kit/parting.py <build folder> <out.png> <style> [...]   # what it sees, drawn
"""
import math, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K
import mass as M

INK = 75              # lightness under which a pixel is ink (the art's outline, ties, band edges)
START = 8             # pixels under the main mass's top edge a parting's line must start within
RUN = 16              # pixels a line must run down
DRIFT = 0.5           # pixels sideways a row a line may wander on average (a lock line in a fringe slants)
DARKER = 14           # lightness levels a line is darker than both sides
WIDTHS = (2, 3, 5)    # pixels either side the sides are read at (thin lines to wedges)
DIP = 6               # pixels a notch in the top edge must dip
JAG = 2.0             # mean pixels the top edge may jag either side of a notch (more: spiky art, notches aren't partings)
REACH = 0.45          # share of the head's half width either side of its middle a parting is looked for in
END_LEAST, END_MOST = 20, 55   # rows under the head's top row a parting's line ends within (at the forehead's
                      # hairline; a line running on down is a lock's edge, one stopping short a stroke in spiky art)
LINE_FRONT = 14       # rows down a line its front end (at the forehead) is read at
MAIN_SHARE = 0.3      # pieces with this share of the biggest's pixels over the head's top are the main mass too
WIDE = 0.6            # share of the head's width the main mass's top band must span (a head of hair, not a tuft)


def components(mask):
    """Labels of mask's 4-connected pieces (0 none)."""
    lab = np.zeros(mask.shape, np.int32)
    n = 0
    H, W = mask.shape
    for y0, x0 in zip(*np.nonzero(mask)):
        if lab[y0, x0]:
            continue
        n += 1
        stack = [(y0, x0)]
        lab[y0, x0] = n
        while stack:
            y, x = stack.pop()
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and not lab[yy, xx]:
                    lab[yy, xx] = n
                    stack.append((yy, xx))
    return lab


def main_mass(sp, fr, view=0):
    """The front sprite's hair over the head's top, split from what stands on it at the ink: a mask, or None."""
    m = sp.m[view]
    if m is None or sp.rgb[view] is None:
        return None
    lum = sp.rgb[view].mean(-1)
    inner = m & (lum >= INK)
    lab = components(inner)
    x0, x1, y0 = fr['box'][0], fr['box'][1], fr['box'][2]
    mid = (x0 + x1) // 2
    # The piece with the most pixels in a box over the head's top (its top row to 20 px under it, middle half).
    win = lab[y0:y0 + 20, int(mid - (x1 - x0) / 4):int(mid + (x1 - x0) / 4)]
    ids, counts = np.unique(win[win > 0], return_counts=True)
    if len(ids) == 0:
        return None
    keep = ids[counts >= MAIN_SHARE * counts.max()]    # an inked parting splits the mass in two: both halves
    return np.isin(lab, keep)


class Finding:
    """What find saw (for pictures): the main mass, its top edge, each column's line run and notch depth."""
    pass


def evidence(sp, fr):
    f = Finding()
    mm = main_mass(sp, fr)
    f.main = mm
    if mm is None:
        return f
    lum = sp.rgb[0].mean(-1)
    m = sp.m[0]
    top = np.array([np.nonzero(mm[:, c])[0][0] if mm[:, c].any() else 999 for c in range(256)])
    # Columns over the head with none of the main mass (an inked parting between its halves) take their neighbours'.
    have = np.nonzero(top < 999)[0]
    if len(have) > 1:
        for c in range(have[0], have[-1] + 1):
            if top[c] == 999:
                top[c] = int(np.interp(c, have, top[have]))
    f.top = top
    x0, x1 = fr['box'][0], fr['box'][1]
    mid, half = (x0 + x1) / 2, (x1 - x0) / 2
    f.cols = range(int(mid - REACH * half), int(mid + REACH * half) + 1)
    f.run = np.zeros(256)
    f.last = {}          # column -> the row its line ends at
    f.ends = {}          # column -> (column at the line's top, column where it ends): its slant
    f.dip = np.zeros(256)
    f.wide = False
    tt = top[x0:x1 + 1]
    if (tt < 999).sum() == 0:
        return f
    t0 = int(tt.min())
    f.wide = max(mm[r].sum() for r in range(t0, min(t0 + 25, 256))) >= WIDE * (x1 - x0)

    def ridge(r, c):
        if not (6 <= c < 250 and 0 <= r < 256 and m[r, c]):
            return False
        for w in WIDTHS:
            if m[r, c - w] and m[r, c + w] and lum[r, c] < min(lum[r, c - w], lum[r, c + w]) - DARKER:
                return True
        return False

    for c0 in f.cols:
        if top[c0] > 250:
            continue
        # A line from the top edge down: started within START rows (it may start in the outline's ink), followed a
        # pixel either way a row.
        best = 0
        for r0 in range(top[c0] - 2, top[c0] + START):
            if not ridge(r0, c0):
                continue
            c, misses, n, r = c0, 0, 0, r0
            path = []
            while r < 255 and misses <= 2:
                hit = [cc for cc in (c, c - 1, c + 1) if ridge(r, cc)]
                if hit:
                    c = hit[0]
                    n += 1
                    misses = 0
                    path.append(c)
                else:
                    misses += 1
                r += 1
            ends_at = r - 3 - fr['box'][2]
            if n >= RUN and abs(c - c0) <= DRIFT * n and END_LEAST <= ends_at <= END_MOST:
                best = max(best, n)
                # Its front end: where it runs to within LINE_FRONT rows (a parting seen from the front runs down
                # from the crown to the forehead; a long line may go on as a lock's edge).
                f.ends[c0] = (c0, path[min(len(path), LINE_FRONT) - 1])
                f.last[c0] = r - 3       # the row it ends at
            break
        f.run[c0] = best
        # A notch in the top edge, the edge either side about level and smooth.
        for w in (5, 9, 14):
            a, b = top[c0 - w], top[c0 + w]
            if max(a, b) > 250 or abs(a - b) > 3:
                continue
            d = top[c0] - max(a, b)
            if d < DIP:
                continue
            side = np.r_[top[c0 - w - 12:c0 - w], top[c0 + w + 1:c0 + w + 13]].astype(float)
            if len(side) < 10 or (side > 250).any():
                continue
            jag = np.abs(np.diff(side)).mean()
            if jag <= JAG:
                f.dip[c0] = max(f.dip[c0], d)
    f.peak = np.zeros(256)
    f.score = f.run / RUN + np.clip(f.dip, 0, 8) / DIP
    return f


def find(H, sp, fr):
    """mass.Source for a style: a parting where the evidence is strongest (score 1 or more), else a whorl."""
    src = M.Source(H, None, fr)          # a whorl
    if sp is None:
        return src
    f = evidence(sp, fr)
    if f.main is None or not f.wide:
        return src
    cols = np.array(list(f.cols))
    sc = f.score[cols]
    if sc.max() < 1:
        return src
    best = int(cols[np.argmax(sc)])
    back, front = f.ends.get(best, (best, best))
    make_part(src, front, sp, fr, back)
    return src


def make_part(src, col, sp, fr, back_col=None):
    """Make src a parting at the front sprite's column col (its front end; back_col: where the front sprite sees it
    toward the crown, so a slanting parting slants), as mass.Source makes the ones it finds."""
    H = src.H
    x = fr['cx'] - (col - fr['midX']) * fr['sx']
    xn = float(np.clip((x - H.c[0]) / H.r[0], -0.8, 0.8))
    xb = xn * 0.4
    if back_col is not None:
        xb = float(np.clip((fr['cx'] - (back_col - fr['midX']) * fr['sx'] - H.c[0]) / H.r[0], -0.8, 0.8))
    src.kind = 'part'
    src.part_x = x
    src.front = M.unit([xn * math.cos(M.PART_FRONT), math.cos(M.PART_FRONT), math.sin(M.PART_FRONT)])
    brun, _ = M.ridge_columns(sp, 2, fr)
    seam = brun is not None and brun[118:138].max() >= M.SEAM_RUN
    back = M.SEAM_BACK if seam else M.PART_BACK
    src.seam = bool(seam)
    src.back = M.unit([xb * math.cos(back), math.cos(back), -math.sin(back)])


TRUTH = {}
_t = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'partings_truth.tsv')
if os.path.exists(_t):
    TRUTH = dict(l.split() for l in open(_t) if l.strip() and not l.startswith('#'))


def picture(build, out, styles):
    from PIL import Image, ImageDraw
    fr = K.read_frame(os.path.join(build, 'frame.txt'))
    H = K.Head(fr)
    Z = 3
    tiles = []
    for st in styles:
        sp = K.Sprites(os.path.join(build, 'sprites', st), fr)
        f = evidence(sp, fr)
        src = find(H, sp, fr)
        al = sp.m[0][..., None]
        rgb = sp.rgb[0] * al + np.array([120, 140, 170]) * (1 - al)
        if f.main is not None:
            rgb = np.where(f.main[..., None], rgb * 0.75 + np.array([60, 255, 60]) * 0.25, rgb)
        im = Image.fromarray(rgb.astype(np.uint8)).crop((78, 30, 178, 130)).resize((300, 300), Image.NEAREST)
        d = ImageDraw.Draw(im)
        if f.main is not None:
            for c in f.cols:
                if f.run[c] or f.dip[c]:
                    d.line([((c - 78) * Z, 0), ((c - 78) * Z, 8 + 2 * f.run[c] + 3 * f.dip[c])], fill=(255, 140, 0))
        if src.kind == 'part':
            c = fr['midX'] + (fr['cx'] - src.part_x) / fr['sx']
            d.line([((c - 78) * Z, 0), ((c - 78) * Z, 300)], fill=(255, 0, 0), width=2)
        want = TRUTH.get(st)
        if want not in (None, 'N'):
            c = float(want)
            d.line([((c - 78) * Z, 270), ((c - 78) * Z, 300)], fill=(0, 255, 255), width=3)
        d.text((2, 288), st.split('__')[-1][:20], fill=(0, 0, 0))
        tiles.append(np.pad(np.asarray(im), ((1, 1), (1, 1), (0, 0))))
    while len(tiles) % 6:
        tiles.append(np.zeros_like(tiles[0]))
    Image.fromarray(np.concatenate([np.concatenate(tiles[i:i + 6], 1) for i in range(0, len(tiles), 6)], 0)).save(out)


if __name__ == '__main__':
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    picture(sys.argv[1], sys.argv[2], sys.argv[3:])
