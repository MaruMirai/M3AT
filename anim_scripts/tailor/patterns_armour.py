"""The tailor's hard armour (2026-12-05, Maru: more of the checklist, Models/unused/tailor/checklist.md): plate armour
drawn as plates on the body's own charts, as the flak jacket's are. The plate armour's mesh is one closed skin over
the whole body (no openings, no parts of its own: its folds are only the low-poly faceting), so every plate is placed
by the rig: the trunk by its arc (round from the front middle) and height, each arm and leg by its own chart (along
the limb, round it). Plates are drawn lowest first, so each overlaps the one below as real lames do; mail shows in
the gaps a real harness leaves (armpits, the inside of the elbows, behind the knees, the sides under the straps).

The game's sprite (Things/Pawn/Humanlike/Apparel/PlateArmor) has a breastplate with a gorget, round pauldrons, lames
down the belly and a back with a strip down the spine; this follows it.
"""
import math

import numpy as np

from cloth import rounded_rect, rounded_polygon_sd, line, smooth, bump, angle_gap, ink, noise2, noise3, BASE
from patterns import design, cast_shadow, double_line
from patterns_more import arc, hard_plate, lames, buckle


def mail(c, f, u, v, m, ring=0.2):
    """Riveted mail in the gaps: rows of small rings, each row offset by half a ring, the rings' holes dark and their
    tops lit, darker overall (it sits under the plates)."""
    row = np.floor(v / (ring * 0.8))
    uu = np.mod(u / ring + 0.5 * row, 1.0) - 0.5
    vv = np.mod(v / (ring * 0.8), 1.0) - 0.5
    rr = np.hypot(uu, vv * 0.8)
    c.g = np.where(m > 0.5, BASE * 0.78, c.g)
    c.shade(m * 0.55 * smooth((0.18 - rr) / 0.06))              # the hole in each ring
    c.light(m * 0.30 * smooth((0.06 - np.abs(rr - 0.32)) / 0.05) * (vv < 0))   # the ring's lit top
    c.shade(m * 0.25 * smooth((rr - 0.46) / 0.05))              # between the rings


def polish(c, f, m, seed=0):
    """Polished steel over a plate: a broad soft sheen where the surface faces half up and toward the viewer, faint
    hammer marks."""
    up = f.n[:, 2]
    c.light(m * 0.10 * np.exp(-((up - 0.35) / 0.3) ** 2))
    c.shade(m * 0.08 * np.clip(-up - 0.2, 0, 1))
    c.g *= 1 + m * 0.035 * (noise3(f.p + seed, 0.35) - 0.5)


def strap(c, u, v, u0, u1, v0, m, half=0.17, buckle_at=None):
    """A leather strap across a gap from u0 to u1 at height v0, inked and stitched, with a buckle at buckle_at."""
    sd = np.maximum(np.abs(v - v0) - half, np.maximum(u0 - u, u - u1))
    mm = m * (np.abs(v - v0) < half + 0.3)
    cast_shadow(c, sd, mm, 0.05, 0.25)
    c.g = np.where((sd < 0) & (mm > 0.5), BASE * 0.62, c.g)
    c.shade(mm * (sd < 0) * 0.06 * (noise2(u, v, 0.15, 0.05, 61) - 0.5))
    ink(c, sd, mm, width=0.016)
    c.stitches(np.abs(v - v0) - half + 0.06, u, 0.0, mask=mm * (sd < 0), dash=0.14)
    if buckle_at is not None:
        buckle(c, u - buckle_at, v - v0, mm, w=0.42, h=0.4)


def ridge(c, d, m, width=0.12):
    """A raised crease down a plate (the breastplate's medial ridge): lit on one side, shaded on the other."""
    c.light(m * 0.22 * smooth((width - np.abs(d)) / 0.05) * (d > 0))
    c.shade(m * 0.16 * smooth((width - np.abs(d)) / 0.05) * (d < 0))
    ink(c, d, m, width=0.008, tone=0.5)


# --- The mesh's own plates (2026-12-06, Maru: keep the plates Meshy's image has: the pauldrons, the knee cops, the
# skirt's bottom). The plate armour's mesh models its plates as raised shells, each ending in a ledge whose faces look
# down (the skirt's hem, the knee cop's lower edge), so those are found from the mesh rather than set from the rig.

def face_up(f):
    """Each texel's flat face normal's upward part (-1 a face looking straight down: a plate's underside)."""
    if 'face_up' not in f._cache:
        g = f.tx.g
        P, T = g.pos, g.tri
        n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        f._cache['face_up'] = n[f.tx.tri, 2]
    return f._cache['face_up']


def skirt_hem(f, lo=9.5, hi=12.4, out=2.0, step=6):
    """The skirt's hem height at each texel's angle round the trunk: in each step-degree slice, the top of the
    faces looking down at hip height on the outer shell (out units from the spine's line, so not the crotch's), the
    slices between filled in round the trunk. About 11.1 at the front and sides, 11.45 behind, 12.0 over the front
    notch, which the faulds' lames then arch over as Meshy's do."""
    z, phi, r = f.trunk()
    m = (face_up(f) < -0.4) & (f.arm_weight() < 0.5) & (z > lo) & (z < hi) & (r > out)
    mids, tops = [], []
    for a0 in range(-180, 180, step):
        k = m & (phi >= a0) & (phi < a0 + step)
        if k.sum() > 5:
            mids.append(a0 + step / 2)
            tops.append(np.percentile(z[k], 97))
    mids, tops = np.array(mids), np.array(tops)
    mids = np.concatenate([mids - 360, mids, mids + 360])
    tops = np.tile(tops, 3)
    # A light smoothing (three slices) so a lame's edge doesn't step from slice to slice.
    sm = np.convolve(tops, np.ones(3) / 3, mode='same')
    return np.interp(phi, mids, sm)


# The pauldron's square, set diamond-wise over the shoulder as Meshy's is: corners by the neck (2.26, -0.3, 19.9),
# down the arm (5.51, 0.36, 18.37), low on the chest (3.19, -2.13, 16.41) and on the back (3.43, 2.61, 16.49) (the
# figure's left; measured on Meshy's image). Seen from PAULDRON_O, round an axis tilted PAULDRON_TILT degrees out from
# straight up, the inner and outer corners are about 40 degrees off the axis, the chest and back ones about 103.
PAULDRON_O = np.array([3.5, 0.25, 17.0])
PAULDRON_TILT = 16.0
PAULDRON_REACH = (40.0, 104.0)      # degrees off the axis: towards the inner and outer corners, towards the tips


def pauldron_chart(f):
    """For each texel on its own side: (a, b) in degrees, a the angle off the pauldron's axis towards the arm (+) or
    the neck (-), b towards the front (+) or the back (-), as an azimuthal chart round the shoulder."""
    sx = f.side
    O = PAULDRON_O * np.stack([sx, np.ones_like(sx), np.ones_like(sx)], 1)
    q = f.p - O
    tl = math.radians(PAULDRON_TILT)
    ax = np.stack([sx * math.sin(tl), np.zeros_like(sx), np.full_like(sx, math.cos(tl))], 1)
    e1 = np.stack([sx * math.cos(tl), np.zeros_like(sx), np.full_like(sx, -math.sin(tl))], 1)   # out along the arm
    along = (q * ax).sum(1)
    s1 = (q * e1).sum(1)
    s2 = -q[:, 1]                                                                                # the front
    th = np.degrees(np.arctan2(np.hypot(s1, s2), along))
    al = np.arctan2(s2, s1)
    return th * np.cos(al), th * np.sin(al)



@design('plateArmor')
def plate_armour(f, c, ops):
    """A full harness of plate: gorget, breastplate with a medial ridge and a pointed waist, backplate with a spine
    strip, faulds and culet in lames down to the skirt's own hem, pauldrons set diamond-wise over the shoulders with
    two lames below, rerebraces, couters with fan wings, vambraces strapped on, gauntlet lames over the hands, cuisses
    round the thigh with a V top in front, big poleyns over the mesh's knee shells, greaves hinged at the side,
    sabatons in lames. Mail in the armpits and behind the knees, leather straps with buckles where front and back
    plates meet at the sides. The pauldrons, the skirt's hem and the knee cops follow the mesh's own raised plates
    (Maru 2026-12-06), the rest the rig."""
    x, y, z = f.p.T
    aw, lw = f.arm_weight(), f.leg_weight()
    u, zz, phi = arc(f)
    hem = skirt_hem(f)
    up = face_up(f)
    on_arm = aw > 0.5
    # The skirt's underside: the faces looking down just under its hem, out from the legs.
    r_tr = f.trunk()[2]
    under = (~on_arm) & (up < -0.65) & (zz < hem + 0.08) & (zz > hem - 2.2) & (r_tr > 2.0) & (zz > 9.3)
    on_leg = (zz < hem) & ~under & ~on_arm          # all below the hem, the seat and crotch too (plated)
    trunk = (~on_arm & ~on_leg) * 1.0
    side = np.abs(phi)
    # Mail beneath everything; plates are drawn over it.
    # (Laid in each limb's own chart, round it and along it: laid by height, it stretched along the level hand.)
    ta, pha, ra_ = f.arm()
    tg, phg, rg = f.leg()
    mu = np.where(on_arm, np.radians(pha) * np.maximum(ra_, 0.4), np.where(on_leg, np.radians(phg) * np.maximum(rg, 0.4), u))
    mv = np.where(on_arm, ta, np.where(on_leg, -tg, z))
    mail(c, f, mu, mv, np.ones(len(z)))

    # --- The trunk.
    neck_lo = 19.25          # the gorget's lowest edge at the front
    waist = 14.45            # the breastplate's waist (its point dips lower at the middle)
    hip = 12.15              # the faulds' lowest edge
    # Faulds (front) and culet (back): three lames round the trunk from the waist down to the skirt's own hem (the
    # mesh's ledge), drawn first. The height is stretched slice by slice so the lowest lame ends on the hem wherever
    # it is, arching up over the front notch.
    HEM_REF = 11.2
    zf = HEM_REF + (zz - hem) * (waist + 0.1 - HEM_REF) / np.maximum(waist + 0.1 - hem, 0.5)
    depth = (waist + 0.1 - HEM_REF) / 2.64
    fauld_tops = [HEM_REF + depth + k * depth * 0.82 for k in (2, 1, 0)]
    # Under the faulds (the inside of the front notch's arch) is the next plate's steel, shaded, not mail.
    c.g = np.where((trunk > 0.5) & (zz < waist), BASE * 0.78, c.g)
    lames(c, f, u, zf, -40, 40, fauld_tops, depth, trunk * (zz < waist + 0.4) * ~under, r=0.1, seed=5,
          rivet_at=(-3.4, -1.2, 1.2, 3.4))
    # The skirt's underside: the inside of the lowest lame, dark steel, lit a little at the rim.
    c.g = np.where(under, BASE * 0.72, c.g)
    c.light(under * 0.25 * smooth(1 - (hem - zz) / 0.12))
    # The breastplate: front, to the sides (phi 82), from the gorget down to a point at the waist.
    U = math.radians(82) * 2.6
    point = waist - 0.35 * np.clip(1 - np.abs(u) / 1.6, 0, 1)
    sd_b = np.maximum(np.maximum(np.abs(u) - U, zz - 21.0), point - zz)          # up under the gorget
    # Armholes: the plate's top corners cut away in a curve under each arm.
    arm_cut = np.hypot((np.abs(u) - U - 0.2) / 1.6, (zz - 18.9) / 1.5) - 1.0
    sd_b = np.maximum(sd_b, np.where(zz < 17.9, -arm_cut * 0.9, -1.0))     # only in the armpit, not up the shoulder
    front = trunk * (side < 95)
    hard_plate(c, f, sd_b, front, zz, (neck_lo + waist) / 2, (neck_lo - waist) / 2, wear_seed=11,
               rivets=[(u - ru, zz - (waist + 0.25)) for ru in (-2.6, -1.4, 1.4, 2.6)])
    polish(c, f, front * (sd_b < -0.12), seed=1)
    # Meshy's plackart: a pointed arch rising from low at each side to the medial ridge under the gorget, the lower
    # plate lapped over the breastplate along it.
    arch = 18.15 - 1.9 * np.clip(np.abs(u) / 3.1, 0, 1.4) ** 1.15
    sd_pl = np.maximum(sd_b, zz - arch)
    hard_plate(c, f, sd_pl, front * (zz < arch + 0.5), zz, (arch + waist) / 2, 1.5, wear_seed=12)
    ridge(c, u, front * (sd_b < -0.1))
    # The backplate, its own lames below the shoulder blades, and the spine strip over them.
    ub = np.where(u > 0, u - math.pi * 2.6, u + math.pi * 2.6)       # round from the back middle
    sd_k = np.maximum(np.maximum(np.abs(ub) - math.radians(80) * 2.6, zz - 21.0), waist - 0.1 - zz)
    sd_k = np.maximum(sd_k, np.where(zz < 17.9, -(np.hypot((np.abs(ub) - U - 0.2) / 1.6, (zz - 18.9) / 1.5) - 1.0) * 0.9,
                                     -1.0))
    back = trunk * (side > 85)
    hard_plate(c, f, sd_k, back, zz, (neck_lo + waist) / 2, (neck_lo - waist) / 2, wear_seed=21)
    polish(c, f, back * (sd_k < -0.12), seed=2)
    strip = rounded_rect(ub, zz, -0.42, 0.42, waist - 0.05, neck_lo - 0.2, 0.12)
    lames(c, f, ub, zz, -0.42, 0.42, [neck_lo - 0.2 - k * 0.75 for k in range(7)], 0.82, back * (strip < 0.3), r=0.1,
          seed=31)
    # The sides: leather straps over the mail between the plates, a buckle on each.
    gap = trunk * (side > 75) * (side < 105)
    for sx in (1, -1):
        sg = gap * (phi * sx > 0)
        a = np.radians(np.abs(phi) - 90.0) * 2.6
        for hz in (17.3, 15.4):
            strap(c, a, zz, -0.75, 0.75, hz, sg, buckle_at=0.25)
    # The gorget, as the mesh's own (its folds) and Meshy's: a plate between the pauldrons, wide at the shoulders,
    # its sides slanting in to a flat bottom edge over the chest with two rivets; behind, the same coming to a
    # shallow point over the spine. A rolled lip round the neck.
    gor = trunk * (zz > 17.6)
    sd_gf = rounded_polygon_sd(u, zz, [(-1.6, 18.6), (1.6, 18.6), (3.9, 20.8), (-3.9, 20.8)], 0.12)
    hard_plate(c, f, sd_gf, gor * (side < 90), zz, 19.4, 0.8, wear_seed=41, tone=1.02,
               rivets=[(u - ru, zz - 18.88) for ru in (-0.95, 0.95)])
    sd_gb = rounded_polygon_sd(ub, zz, [(-1.7, 18.7), (0.0, 18.3), (1.7, 18.7), (3.9, 20.8), (-3.9, 20.8)], 0.12)
    hard_plate(c, f, sd_gb, gor * (side >= 90), zz, 19.4, 0.8, wear_seed=42, tone=1.02)
    polish(c, f, gor * (np.minimum(sd_gf, sd_gb) < -0.12), seed=7)
    top = f.p[:, 2].max()
    lip = gor * (zz > top - 0.22)
    c.light(lip * 0.18 * smooth((zz - (top - 0.22)) / 0.06))
    ink(c, zz - (top - 0.22), gor * (np.minimum(sd_gf, sd_gb) < 0), width=0.009, tone=0.5)

    # --- The arms.
    under_arm = lambda ph_, t_: (np.abs(angle_gap(ph_, -90.0)) < 50) & (t_ < 2.5)
    t, ph, r = f.arm()
    ua = np.linalg.norm(f.rig.tail('upper_arm.L') - f.rig.head('upper_arm.L'))
    fa = np.linalg.norm(f.rig.tail('forearm.L') - f.rig.head('forearm.L'))
    arm = on_arm * 1.0
    reach = np.maximum(r, 0.4)
    top_b = np.radians(angle_gap(ph, 90.0)) * reach         # round from the top of the arm
    back_b = np.radians(angle_gap(ph, 180.0)) * reach       # round from the elbow's point (the back)
    under = np.abs(angle_gap(ph, -90.0)) < 40
    # Rerebrace: a tube down the upper arm from under the pauldron, open underneath only in the armpit (mail there).
    sd = np.maximum(np.maximum(t - (ua - 0.55), 0.2 - t), np.where(under & (t < 1.0), 1.0, -1.0))
    hard_plate(c, f, sd, arm, t * -1, -(ua * 0.5 + 0.2), ua * 0.5, wear_seed=51)
    # Vambrace: the forearm, a strap with a buckle round its middle.
    sd = np.maximum(t - (ua + fa - 0.25), ua + 0.55 - t)
    hard_plate(c, f, sd, arm, -t, -(ua + fa * 0.5), fa * 0.5, wear_seed=52)
    ink(c, np.radians(angle_gap(ph, -90.0)) * reach, arm * (sd < 0), width=0.012)      # its hinge line beneath
    strap(c, top_b, t, -9, 9, ua + fa * 0.55, arm * (sd < 0), half=0.13, buckle_at=0.0)
    # Gauntlet: a cuff over the wrist, a plate over the back of the hand to the knuckles, and mail fingers (Maru
    # liked the mail fingers; only their rings were stretched, where the arm's chart squashes at the fingertips'
    # ends and round the hand's folds). The fingers' mail is laid by whichever way each spot faces (the two axes
    # across its face's main direction), so the rings stay round everywhere; knuckle lames bunched into stripes on
    # this stubby hand, so the plate is plain.
    w0 = ua + fa - 0.45
    knuckle = w0 + 1.6
    hand = arm * (t > w0 - 0.2)
    fingers = hand * (t > knuckle - 0.3)
    n_abs = np.abs(f.n)
    face = np.argmax(n_abs, axis=1)
    fu = np.where(face == 0, f.p[:, 1], f.p[:, 0])
    fv = np.where(face == 2, f.p[:, 1], f.p[:, 2])
    mail(c, f, fu, fv, fingers, ring=0.17)
    hard_plate(c, f, np.maximum(w0 - t, t - knuckle), hand, -t, -(w0 + 0.8), 0.8, wear_seed=55)
    polish(c, f, hand * (t > w0 + 0.1) * (t < knuckle - 0.1), seed=8)
    hard_plate(c, f, np.maximum(w0 - t, t - (w0 + 0.5)), hand, -t, -(w0 + 0.25), 0.25, wear_seed=56)
    # Couter: a round cop on the elbow's point with a fan wing on the outside.
    el = arm * (np.abs(t - ua) < 1.2)
    cop = np.hypot((t - ua) / 1.0, back_b / 1.0) - 0.6
    wing = np.hypot((t - ua) / 0.75, (back_b + 0.9) / 0.6) - 1.0
    hard_plate(c, f, np.minimum(cop, wing * 0.6), el, -(t - ua), 0.0, 0.6, wear_seed=57,
               rivets=[(back_b, t - ua)])
    ink(c, np.hypot((t - ua), back_b) - 0.32, el * (cop < 0), width=0.01, tone=0.5)
    # Pauldrons: two lames on the upper arm under it, then the pauldron itself, a square plate set diamond-wise over
    # the shoulder ball as Meshy's (and the mesh's raised shell) is, its rim bevelled, two rivets by each low tip.
    near = (np.abs(x) > 1.2) & (z > 15.0)
    lames(c, f, top_b, -t, -2.6, 2.6, [-2.2, -2.75], 0.75, arm * (t > 1.8) * (t < 3.7) * ~under_arm(ph, t), r=0.18,
          seed=60, rivet_at=(-1.8, 1.8))
    # --- The legs.
    t, ph, r = f.leg()
    tl = np.linalg.norm(f.rig.tail('thigh.L') - f.rig.head('thigh.L'))
    sl = np.linalg.norm(f.rig.tail('shin.L') - f.rig.head('shin.L'))
    leg = on_leg * 1.0
    reach = np.maximum(r, 0.4)
    fb = np.radians(angle_gap(ph, 0.0)) * reach          # round from the front of the leg
    ob = np.radians(angle_gap(ph, 90.0)) * reach         # round from the outer side
    behind = np.abs(angle_gap(ph, 180.0)) < 55
    # Cuisses: a plate round the whole thigh from the skirt's hem (Meshy's go round the back too, under the seat),
    # the front one lapped over it.
    sd = np.maximum(t - (tl - 0.5), -1.5 - t)
    hard_plate(c, f, sd, leg, -t, -(tl * 0.5 + 0.3), tl * 0.4, wear_seed=70)
    # The front's top slants as Meshy's does, high at the outside of the hip and down to the crotch, so the pair
    # make a V under the faulds; above it the back plate's own top shows.
    inner_gap = np.abs(angle_gap(ph, -90.0)) / 180.0                  # 0 the inner side of the thigh, 1 the outer
    v_top = 1.2 + 1.6 * (1 - inner_gap)
    sd = np.maximum(np.maximum(t - (tl - 0.5), v_top - t), np.abs(fb) - 2.4)
    hard_plate(c, f, sd, leg, -t, -(tl * 0.5 + 0.3), tl * 0.4, wear_seed=71)
    polish(c, f, leg * (sd < -0.12), seed=4)
    # Greaves: closed round the shin, hinged on the outside with rivets.
    sd = np.maximum(t - (tl + sl - 0.35), tl - 0.1 - t)      # up under the knee cop, no gap beside it
    hard_plate(c, f, sd, leg, -t, -(tl + sl * 0.5), sl * 0.5, wear_seed=72)
    polish(c, f, leg * (sd < -0.12), seed=5)
    ink(c, ob, leg * (sd < -0.1), width=0.012)
    for k in range(3):
        tt = tl + 1.4 + k * (sl - 2.4) / 2
        for sx in (-0.22, 0.22):
            d = np.hypot(ob - sx, t - tt) - 0.07
            c.g = np.where((d < 0) & (leg > 0.5), BASE * 0.7, c.g)
            ink(c, d, leg, width=0.01)
    # Back of the greave: a seam line where the halves close.
    ink(c, np.radians(angle_gap(ph, 180.0)) * reach, leg * (sd < -0.1) * behind, width=0.01, tone=0.5)
    # Poleyns: the mesh's knee shell (its bulge stands out t 5.0-6.6, its lower edge a ledge looking down at about
    # 6.2-7.0) as one big cop the width of the leg's front, a lame above it, a fan wing on the outside; the ledge
    # beneath it dark as the cop's underside.
    KNEE, KH, KW = 5.85, 1.1, 1.85
    kn = leg * (np.abs(t - KNEE) < 2.0) * ~behind
    lames(c, f, fb, -t, -3.2, 3.2, [-(KNEE - KH + 0.15)], 0.55, kn, r=0.15, seed=73, rivet_at=(-1.5, 1.5))
    cop = np.hypot((t - KNEE) / KH, fb / KW) - 1.0
    wing = np.hypot((t - KNEE) / 0.8, (ob - 0.6) / 0.75) - 1.0
    knee_sd = np.minimum(cop * 1.0, wing * 0.7)
    hard_plate(c, f, knee_sd, kn, -(t - KNEE), 0.0, KH, wear_seed=74,
               rivets=[(fb - sx_, t - (KNEE - KH * 0.55)) for sx_ in (-0.9, 0.9)])
    polish(c, f, kn * (cop < -0.15), seed=6)
    ink(c, np.hypot((t - KNEE) / (KH * 0.5), fb / (KW * 0.5)) - 1.0, kn * (cop < 0), width=0.01, tone=0.5)
    ridge(c, fb, kn * (cop < -0.25), width=0.09)
    kunder = leg * (up < -0.65) * (t > KNEE) * (t < KNEE + KH + 0.6) * ~behind * (knee_sd > 0.02)
    c.g = np.where(kunder > 0.5, BASE * 0.72, c.g)
    # Sabatons, in the foot's own chart (the leg chart's angle round the limb means nothing on the foot, whose bone
    # points forward: its lames came out as stripes down the outside of the foot): along from the ankle, across, and
    # up. One plate over the foot from the greave's edge and a toe cap coming to a shallow point back up the foot
    # with a raised middle line, plain as Meshy's (lames over the instep only showed as a hook on this short foot).
    fo = leg * (t > tl + sl - 0.35)
    ank = np.stack([f.side * f.rig.head('foot.L')[0], np.full(len(z), f.rig.head('foot.L')[1]),
                    np.full(len(z), f.rig.head('foot.L')[2])], 1)
    along = -(f.p[:, 1] - ank[:, 1])
    across = (f.p[:, 0] - ank[:, 0]) * f.side
    hard_plate(c, f, tl + sl - 0.35 - t, fo, -t, -(tl + sl + 0.4), 0.8, wear_seed=78)
    toe = 2.55 + 0.28 * np.abs(across)
    sd_t = toe - along
    hard_plate(c, f, sd_t, fo * (along > 1.5), along, toe + 0.6, 0.6, wear_seed=79)
    polish(c, f, fo * (sd_t < -0.12), seed=9)
    ink(c, across, fo * (sd_t < -0.15) * (f.n[:, 2] > 0.1), width=0.009, tone=0.5)
    # Mail behind the knees (over the plates drawn there by the closed greave's top).
    bk = leg * behind * (np.abs(t - tl) < 0.55)
    mail(c, f, ob, t, bk)
    # (No mail inside the elbows: on this closed, bulky arm it read as a stripe across the plates; Meshy's has none.)

    # The pauldrons, drawn last as they lie over everything round the shoulder.
    pa, pb = pauldron_chart(f)
    ra, rb = PAULDRON_REACH
    dia = (np.abs(pa) / ra + np.abs(pb) / rb - 1.0) * 1.6          # the diamond, in about units of the surface
    # Its edges bow out a little between the corners, as a pad's do (a pure diamond's straight sides read pinched).
    dia -= 0.18 * np.sin(2 * np.arctan2(pb / rb, pa / ra)) ** 2
    pm = near * (dia < 0.3) * 1.0
    pv = z
    cast_shadow(c, dia, pm, 0.2, 0.4)                               # it stands well off what is under it
    hard_plate(c, f, dia, pm, pv, 18.2, 1.8, wear_seed=61, tone=1.04,
               rivets=[(np.radians(pa - 0.0) * 2.2, np.radians(np.abs(pb) - rb * 0.68) * 2.2)])
    polish(c, f, pm * (dia < -0.15), seed=3)
    c.light(pm * 0.22 * (dia < -0.03) * smooth((dia + 0.2) / 0.04))  # a broad rolled rim, lit as Meshy's is
    ink(c, dia + 0.22, pm * (dia < 0), width=0.009, tone=0.5)        # the roll's inner line
