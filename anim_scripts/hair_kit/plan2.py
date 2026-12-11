"""Bounds on the lock plan (kit.Sprites.lock_plan) from the front and back sprites, for mass2.py's "bound": the side
sprites say how low the hair hangs round the sides, but a game's west sprite is its east one mirrored, so a style
long on one side only (Scrapper, AFU M10, M30) was planned long on both. A lock at angle phi round the head shows in
the front sprite (or the back one, behind the ears) at the column its place round the head falls in; it hangs no
lower than the lowest hair that sprite draws in that column (BOUND_SLACK pixels more), and where that column has no
hair at all there is no lock.
"""
import math
import numpy as np

import kit as K

BOUND_SLACK = 3       # pixels
BOUND_IN = 14         # pixels in toward the middle a lock's column may be looked for in


def ring_bound(sp, fr):
    def bound(ring, H):
        ring = ring.copy()
        lowest = {}
        for view in (0, 2):
            m = sp.m[view]
            if m is None:
                continue
            lo = np.full(256, -1.0)
            for c in range(256):
                r = np.nonzero(m[:, c])[0]
                if len(r):
                    lo[c] = r.max()
            lowest[view] = lo
        if not lowest:
            return ring
        for i in range(360):
            if ring[i] < 0:
                continue
            phi = math.radians(i - 180)
            # As lock_plan maps a column to an angle (both sprites: x = middle + radius * sin(phi)).
            x = H.c[0] + H.r[0] * K.PLAN_OUT * math.sin(phi)
            front = math.cos(phi) >= 0
            view = 0 if front else 2
            if view not in lowest:
                continue
            if view == 0:
                c = fr['midX'] + (fr['cx'] - x) / fr['sx']
            else:
                c = 255 - (fr['midX'] + (fr['cx'] - x) / fr['sx'])
            c = int(round(c))
            if not 0 <= c < 256:
                continue
            # The lowest hair within a couple of columns (the outline's slope), or the nearest column with hair up to
            # BOUND_IN pixels in toward the middle (a lock at the side stands just outside a slim style's front outline).
            mid = int(round(fr['midX']))
            step = 1 if c < mid else -1
            lo = -1.0
            for k in range(BOUND_IN + 1):
                cc = c + step * k
                if not 0 <= cc < 256:
                    break
                lo = lowest[view][max(0, cc - 2):cc + 3].max()
                if lo >= 0:
                    break
            if lo < 0:
                ring[i] = -1.0
            else:
                ring[i] = min(ring[i], lo + BOUND_SLACK)
        return ring
    return bound
