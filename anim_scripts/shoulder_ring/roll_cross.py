"""The other way to close the circle: the ring takes half the roll from B - 360 up to A, and crosses straight from the
one end's share to the other's between A and B (degrees, the left arm's way round; a gap arms hardly use), rather than
fading to nothing. Same figures as roll_blade.py, and the failing poses' leftover twist.  python roll_cross.py"""
from roll_blade import *
def cross(r, A, B, k=.5, soft=True):
    w = np.where(r < B - 360, r + 360, r); w = np.where(w > B, w - 360, w)      # B - 360 .. B
    t = np.clip((w - A) / (B - A), 0, 1); t = t * t * (3 - 2 * t) if soft else t
    return np.where(w <= A, k * w, k * A + (k * (B - 360) - k * A) * t)
POSES = {'A f150': -164, 'A f170': 166, 'B f150': -179, 'B f170': 156, 'B butt': -169}
if __name__ == '__main__':
    out = []
    for A in (20, 30, 40, 50, 60, 70, 80):
        for B in (140, 150, 160, 170, 180):
            for soft in (True, False):
                f = []
                for k, v in SETS.items():
                    m15 = left = 0
                    for r, a, turn in v:
                        s = cross(r, A, B, soft=soft); d = np.abs((np.diff(s) + 180) % 360 - 180) * same; m15 = max(m15, d[turn < 15].max()); m40 = d[turn < 40].max(); left += int((np.abs((r - s + 180) % 360 - 180) > 120).sum())
                    f.append((m15, m40, left))
                tw = {n: abs((x - float(cross(np.array([float(x)]), A, B, soft=soft)[0]) + 180) % 360 - 180) for n, x in POSES.items()}
                out.append((max(x[0] for x in f), A, B, soft, f, tw))
    print('smoothest first, with every failing pose under 115 of leftover twist: worst share turn (arm under 15), A, B, smooth or straight | each set: turn <15, left arm/right last <40, frames over 120 | poses')
    for o in sorted([o for o in out if max(o[5].values()) < 115], key=lambda o: o[0])[:14]:
        print('%5.0f  A %d B %d %-8s | ' % (o[0], o[1], o[2], 'smooth' if o[3] else 'straight') + '  '.join('%3.0f %3.0f %3d' % x for x in o[4]) + ' | ' + ' '.join('%s %.0f' % (n, x) for n, x in o[5].items()))
    print('and smoothest whatever the poses:')
    for o in sorted(out, key=lambda o: o[0])[:4]: print('%5.0f  A %d B %d %-8s | ' % (o[0], o[1], o[2], 'smooth' if o[3] else 'straight') + '  '.join('%3.0f %3.0f %3d' % x for x in o[4]) + ' | ' + ' '.join('%s %.0f' % (n, x) for n, x in o[5].items()))
