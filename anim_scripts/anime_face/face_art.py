"""A procedural anime face, drawn from a handful of numbers per pawn: the offline prototype of a
face shader (dev_notes/anime_faces.md, "A procedural face").

Everything is a distance or a smooth step worked out per point, as a fragment shader would, so
it is sharp at any zoom, needs no texture, and blinks, glances and expressions are the numbers
moving. paint(u, v, p) takes face-frame places (numpy arrays) and returns RGBA.

The face frame: units of IPD (the distance between the iris centres), from the eyes' middle; u
to the viewer's right, v up. The recipe and the default proportions come from the study of nine
VRChat avatars' faces (same notes): chin about 1 IPD under the eyes, mouth 0.66, nose 0.33,
brows 0.4 over; iris 0.30-0.43 wide, 0.40-0.48 tall; iris painted as a dark top band over a
gradient that lightens downward, a darker rim, a tall pupil, one big soft highlight on the
light's side, a small sparkle and a bright crescent at the bottom.
"""
import numpy as np
import colorsys

# ---------------------------------------------------------------------------------------------
# Parameters

DEFAULT = dict(
    # eye placement and opening (IPD)
    eye_v=0.0,            # eye line height
    eye_sep=1.0,          # distance between the eye centres (1 = the frame's unit)
    open_w=0.56,          # opening width, inner corner to outer corner
    open_h=0.44,          # opening height at its tallest
    tilt=4.0,             # degrees, outer corner up (tsurime) when positive, down (tareme) when negative
    upper_peak=0.42,      # where along the upper lid (0 inner, 1 outer) it is highest
    lower_peak=0.55,
    lower_share=0.32,     # how much of the opening's height lies under the corner line
    upper_pow=1.0,        # the upper lid's fullness: under 1 boxier (a flat lash bar), over 1 more pointed
    lower_pow=1.0,
    inner_drop=0.03,      # the inner corner sits this much lower than the corner line (a tear duct dip)
    # iris (IPD) and its look
    iris_w=0.36, iris_h=0.44,
    iris_up=0.03,         # the iris centre above the opening's middle (anime irises tuck under the upper lid)
    pupil_w=0.30, pupil_h=0.52,  # of the iris's radii
    iris_rgb=(0.20, 0.45, 0.85),
    highlight_side=-1.0,  # the light's side on screen (-1 left, +1 right): both eyes' highlights the same side
    highlight=1.0, sparkle=1.0, glow=1.0,
    # lids and lashes
    lash_rgb=(0.12, 0.08, 0.10),
    lash_w=0.045,         # upper lash line thickness at the middle (IPD)
    lash_outer=1.9,       # thickness at the outer end, times lash_w
    wing=0.10,            # length of the outer flick past the corner (IPD), 0 none
    wing_up=0.45,         # the flick's rise per length
    spikes=3,             # lash points at the outer end
    lower_lash=0.45,      # strength of the lower lash line (0 none)
    crease=0.6,           # strength of the double-lid crease line
    sclera_shadow=0.55,   # the upper lid's shadow on the white
    # brows
    brow_v=0.40, brow_len=0.50, brow_w=0.035, brow_arch=0.05, brow_tilt=-4.0, brow_in=0.18,
    brow_rgb=(0.25, 0.16, 0.12),
    # mouth and nose (IPD)
    mouth_v=-0.66, mouth_w=0.20, smile=0.25, mouth_open=0.0, mouth_rgb=(0.62, 0.28, 0.27),
    nose_v=-0.33, nose=0.6,
    # cheeks
    blush=0.6, blush_rgb=(0.95, 0.45, 0.45), hatch=1.0,
    skin_rgb=(1.0, 0.86, 0.78),
    # expression state (0..1): animated
    blink=0.0, happy_eyes=0.0, angry=0.0, sad=0.0, surprise=0.0,
    gaze_u=0.0, gaze_v=0.0,   # the irises' shift, in their own widths
)


def merged(p):
    q = dict(DEFAULT); q.update(p or {}); return q

# ---------------------------------------------------------------------------------------------
# Small helpers (each would be a line of GLSL)

def ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def cover(d, aa):
    """Coverage of a shape from its signed distance (negative inside); aa = half a pixel."""
    return np.clip(0.5 - d / (2 * aa), 0, 1)

def over(dst, rgb, a):
    a = a[..., None]; dst[..., :3] = dst[..., :3] * (1 - a) + np.asarray(rgb) * a

def mix(a, b, t):
    return np.asarray(a) * (1 - t) + np.asarray(b) * t

def shade(rgb, k):
    h, l, s = colorsys.rgb_to_hls(*rgb); return colorsys.hls_to_rgb(h, max(0, min(1, l * k)), s)

def bump(t, peak):
    """0 at both ends, 1 at t = peak, smooth: sin(pi t^k) with t^k = 1/2 at the peak."""
    k = np.log(0.5) / np.log(peak)
    tt = np.clip(t, 0, 1)
    return np.sin(np.pi * tt ** k)

# ---------------------------------------------------------------------------------------------
# The eye

def eye_shape(p):
    """The opening as functions of t (0 inner corner, 1 outer): returns (x0, x1, cy, up(t), lo(t))
    in the eye's own frame: x outward from the eye centre, y up, before the tilt."""
    w, h = p["open_w"], p["open_h"]
    blink, happy, surprise, angry, sad = p["blink"], p["happy_eyes"], p["surprise"], p["angry"], p["sad"]
    w = w * (1 + 0.06 * surprise)
    h = h * (1 + 0.25 * surprise)
    x0, x1 = -w / 2, w / 2
    hu = h * (1 - p["lower_share"]); hl = h * p["lower_share"]

    def up(t):
        t = np.clip(t, 0, 1)
        base = -p["inner_drop"] * (1 - t)
        open_ = hu * bump(t, p["upper_peak"]) ** p["upper_pow"]
        # angry: the inner end of the upper lid comes down; sad: the outer end comes down
        open_ = open_ * (1 - 0.45 * angry * (1 - t) ** 1.5) * (1 - 0.35 * sad * t ** 1.5)
        closed = -hl * 0.15 * bump(t, 0.5)  # a closed lid rests a little under the corner line
        open_ = mix(open_, hu * 0.55 * bump(t, 0.5) + 1e-3, happy)  # happy: down onto the lower lid's arch
        return base + mix(open_, closed, blink)

    def lo(t):
        t = np.clip(t, 0, 1)
        base = -p["inner_drop"] * (1 - t)
        down = -hl * bump(t, p["lower_peak"]) ** p["lower_pow"]
        # happy eyes: the lower lid rises into an arch
        down = mix(down, hu * 0.55 * bump(t, 0.5), happy)
        return base + mix(down, -hl * 0.15 * bump(t, 0.5) - 1e-3, blink)
    return x0, x1, up, lo


def paint_eye(rgba, eu, ev, side, p, aa):
    """Draw one eye. eu, ev: the frame's places less this eye's centre (eu outward)."""
    a = np.radians(p["tilt"] * (1 - 0.5 * p["happy_eyes"]))
    x = eu * np.cos(a) + ev * np.sin(a)
    y = -eu * np.sin(a) + ev * np.cos(a)
    x0, x1, up, lo = eye_shape(p)
    t = (x - x0) / (x1 - x0)
    yu, yl = up(t), lo(t)
    # distance to the opening (vertical, eased at the corners so the ends round)
    d_open = np.maximum(y - yu, yl - y)
    d_ends = np.maximum(x0 - x, x - x1)
    d_open = np.maximum(d_open, d_ends)
    inside = cover(d_open, aa)
    hgt = np.maximum(yu - yl, 1e-4)
    shut = p["blink"] > 0.92 or (p["happy_eyes"] > 0.85)

    if not shut:
        # the white, with the upper lid's shadow on it
        depth = np.clip((yu - y) / hgt, 0, 1)
        sc = mix((0.70, 0.74, 0.86), (1.0, 1.0, 1.0), ss(0.0, 0.45, depth)[..., None] * 1.0)
        sc = mix((1.0, 1.0, 1.0), sc, p["sclera_shadow"])
        a_ = inside[..., None]; rgba[..., :3] = rgba[..., :3] * (1 - a_) + sc * a_

        # the iris: an ellipse, clipped by the opening
        rw = p["iris_w"] / 2 * (1 - 0.18 * p["surprise"]); rh = p["iris_h"] / 2 * (1 - 0.18 * p["surprise"])
        cx = p["gaze_u"] * side * rw * 0.8
        cy = (p["open_h"] * (1 - p["lower_share"]) - p["open_h"]) / 2 + p["open_h"] * p["lower_share"] * 0 + p["iris_up"] + p["gaze_v"] * rh * 0.5
        cy = (up(0.5) + lo(0.5)) / 2 if p["blink"] < 0.5 else cy
        cy = cy + p["iris_up"] if p["blink"] < 0.5 else cy
        # back in the untilted eye frame for the iris so it stays upright
        ix = eu - cx; iy = ev - cy
        xn, yn = ix / rw, iy / rh
        r = np.sqrt(xn ** 2 + yn ** 2)
        base = np.asarray(p["iris_rgb"])
        dark = np.asarray(shade(tuple(base), 0.35)); light = np.asarray(shade(tuple(base), 1.55))
        glowc = np.asarray(shade(tuple(base), 1.9)); rim = np.asarray(shade(tuple(base), 0.22))
        col = mix(dark, base, ss(0.55, -0.25, yn)[..., None])           # dark top band
        col = mix(col, light, ss(-0.15, -0.85, yn)[..., None] * 0.85)    # lighter toward the bottom
        # the bright crescent low in the iris
        cres = ss(0.40, 0.55, r) * ss(0.92, 0.78, r) * ss(-0.15, -0.55, yn) * p["glow"]
        col = mix(col, glowc, cres[..., None] * 0.9)
        # faint inner ring and the rim
        ring = ss(0.05, 0.0, np.abs(r - 0.62)) * 0.25
        col = mix(col, dark, ring[..., None])
        col = mix(col, rim, ss(0.84, 0.95, r)[..., None])
        # the pupil: tall, a little above the middle
        pw, ph = p["pupil_w"] * (1 - 0.3 * p["surprise"]), p["pupil_h"] * (1 - 0.2 * p["surprise"])
        pr = np.sqrt((xn / pw) ** 2 + ((yn - 0.05) / ph) ** 2)
        col = mix(col, rim * 0.6, cover(pr - 1, aa / (rw * pw))[..., None] * 0.92)
        a_iris = cover((r - 1) * min(rw, rh), aa) * inside
        over(rgba, (0, 0, 0), np.zeros_like(a_iris))
        rgba[..., :3] = rgba[..., :3] * (1 - a_iris[..., None]) + col * a_iris[..., None]
        # the upper lid's shadow over the iris too
        lidsh = ss(0.38, 0.0, np.clip((yu - y) / hgt, 0, 1)) * inside * 0.45 * p["sclera_shadow"]
        rgba[..., :3] *= (1 - lidsh[..., None] * 0.6)
        # highlights: the big soft one on the light's side, a small sparkle opposite and low
        hs = p["highlight_side"]
        hx, hy = (ix - hs * 0.42 * rw) / (0.36 * rw), (iy - 0.42 * rh) / (0.26 * rh)
        hl_ = cover(np.sqrt(hx ** 2 + hy ** 2) - 1, aa / (0.3 * rw)) * inside * p["highlight"]
        over(rgba, (1, 1, 1), hl_ * 0.95)
        sx, sy = (ix + hs * 0.38 * rw) / (0.12 * rw), (iy + 0.30 * rh) / (0.12 * rw)
        sp = cover(np.sqrt(sx ** 2 + sy ** 2) - 1, aa / (0.12 * rw)) * inside * p["sparkle"]
        over(rgba, (1, 1, 1), sp * 0.9)

    # the upper lash line: thicker outward, then a flick past the outer corner
    lc = np.asarray(p["lash_rgb"])
    thick = p["lash_w"] * mix(0.55, p["lash_outer"], ss(0.15, 1.0, t))
    if shut:
        thick = p["lash_w"] * 0.9 * (0.5 + 0.5 * bump(t, 0.5))
    in_span = cover(np.maximum(x0 - x, x - x1), aa)
    d_up = np.maximum(yu - y - thick * 0.25, y - (yu + thick * 0.75))
    lash = cover(d_up, aa) * in_span
    # round the inner end
    lash *= ss(-0.02, 0.06, t)
    # the wing: past the outer corner, rising and thinning
    if p["wing"] > 0 and not shut:
        s = (x - x1) / p["wing"]
        ywing = up(np.ones_like(x)) + p["wing_up"] * (x - x1) + thick * 0.2
        wthick = p["lash_w"] * p["lash_outer"] * np.clip(1 - s, 0, 1) ** 1.2
        dw = np.abs(y - ywing) - wthick * 0.5
        w_ = cover(dw, aa) * (s > 0) * (s < 1)
        lash = np.maximum(lash, w_)
    # lash points at the outer end, standing up off the line
    for k in range(int(p["spikes"])):
        tt = 0.62 + 0.13 * k
        if tt > 1.02: break
        bx = x0 + (x1 - x0) * tt; by = up(np.array(tt)) + thick.mean() * 0.0 + p["lash_w"] * 0.6
        L = p["lash_w"] * (1.3 + 0.4 * k)
        dx, dy = x - bx, y - by
        ang = np.radians(35 + 18 * k)
        along = dx * np.cos(ang) + dy * np.sin(ang)
        across = -dx * np.sin(ang) + dy * np.cos(ang)
        wd = p["lash_w"] * 0.45 * np.clip(1 - along / L, 0, 1)
        sp_ = cover(np.abs(across) - wd, aa) * (along > -p["lash_w"] * 0.3) * (along < L)
        if not shut:
            lash = np.maximum(lash, sp_)
    over(rgba, lc, lash)
    # the double-lid crease, a faint line over the middle
    if p["crease"] > 0 and p["blink"] < 0.6:
        yc = yu + p["open_h"] * 0.22 + p["lash_w"]
        dcr = np.abs(y - yc) - p["lash_w"] * 0.18
        cr = cover(dcr, aa) * ss(0.25, 0.45, t) * ss(0.92, 0.72, t) * p["crease"] * (1 - p["blink"]) * (1 - p["happy_eyes"])
        over(rgba, mix(p["skin_rgb"], p["lash_rgb"], 0.45), cr * 0.45)
    # the lower lash line: thin, mostly the outer half
    if p["lower_lash"] > 0 and not shut:
        dlo = np.abs(y - (yl - p["lash_w"] * 0.15)) - p["lash_w"] * 0.22
        ll = cover(dlo, aa) * ss(0.35, 0.8, t) * ss(1.02, 0.92, t) * p["lower_lash"]
        over(rgba, lc, ll)
    return rgba


def paint(u, v, p=None, aa=0.004):
    """RGBA for the face frame places u, v (arrays). aa: half a pixel in IPD, for the edges."""
    p = merged(p)
    rgba = np.zeros(u.shape + (4,), np.float32)
    rgba[..., :3] = p["skin_rgb"]; rgba[..., 3] = 1
    skin = np.asarray(p["skin_rgb"])
    # cheeks: soft ovals with a few hatch strokes
    for side in (-1, 1):
        bu, bv = (u - side * 0.62) / 0.26, (v + 0.40) / 0.12
        r = np.sqrt(bu ** 2 + bv ** 2)
        b = ss(1.0, 0.2, r) * p["blush"]
        over(rgba, p["blush_rgb"], b * 0.45)
        if p["hatch"] > 0:
            hd = ((u - side * 0.62) * 1.0 + (v + 0.40) * 1.6 * side)
            stripes = np.abs(((hd / 0.045) % 1.0) - 0.5) * 0.045 - 0.006
            hm = cover(stripes, aa) * ss(0.85, 0.45, r) * (np.abs(bv) < 0.55) * p["hatch"] * p["blush"]
            over(rgba, shade(tuple(p["blush_rgb"]), 0.8), hm * 0.5)
    # nose: a small soft mark
    nd = np.sqrt(((u) / 0.020) ** 2 + ((v - p["nose_v"]) / 0.012) ** 2)
    over(rgba, shade(tuple(skin), 0.75), ss(1.0, 0.3, nd) * p["nose"] * 0.8)
    # mouth
    mw = p["mouth_w"] * (1 + 0.25 * p["smile"]) * (1 - 0.2 * p["surprise"])
    mx = u / (mw / 2)
    curve = -p["smile"] * 0.05 * (1 - mx ** 2) + p["angry"] * 0.03 * (1 - mx ** 2) + p["sad"] * 0.035 * (1 - mx ** 2)
    my = v - p["mouth_v"] - curve
    opn = p["mouth_open"]
    if p["surprise"] > 0.3:
        ro = np.sqrt((u / (0.05 + 0.02 * p["surprise"])) ** 2 + ((v - p["mouth_v"] + 0.01) / (0.06 * p["surprise"])) ** 2)
        inside = cover((ro - 1) * 0.05, aa)
        over(rgba, (0.50, 0.16, 0.18), inside)
        over(rgba, shade(p["mouth_rgb"], 0.7), cover(np.abs(ro - 1) * 0.05 - 0.004, aa))
    elif opn > 0.02:
        oh = 0.09 * opn
        # an open anime mouth: flat top, rounded bottom (a "D" turned down)
        top = 0.0; bot = -oh * np.clip(1 - np.abs(mx) ** 2.2, 0, 1)
        dm = np.maximum(np.maximum(my - top, bot - my), np.abs(mx) - 1) * min(mw / 2, 1)
        inside = cover(dm, aa)
        over(rgba, (0.55, 0.17, 0.19), inside)
        tongue = cover(np.sqrt((mx / 0.6) ** 2 + ((my - bot + 0.0) / (oh * 0.6 + 1e-4)) ** 2) - 1, aa / (mw * 0.3)) * inside
        over(rgba, (0.88, 0.45, 0.45), tongue * 0.9)
        over(rgba, shade(p["mouth_rgb"], 0.7), cover(np.abs(dm) - 0.004, aa))
    else:
        dline = np.abs(my) - 0.006 * (1 - 0.6 * np.abs(mx) ** 2)
        over(rgba, p["mouth_rgb"], cover(np.maximum(dline, np.abs(mx) - 1) * 1.0, aa) * 0.95)
    # eyes
    for side in (-1, 1):
        cxe = side * p["eye_sep"] / 2
        eu = (u - cxe) * side
        ev = v - p["eye_v"]
        paint_eye(rgba, eu, ev, side, p, aa)
    # brows: a curved stroke, thick at the inner end, tapering out
    for side in (-1, 1):
        bx0 = side * (p["eye_sep"] / 2 - p["brow_len"] / 2 + p["brow_in"] * 0.0)
        eu = (u - side * p["eye_sep"] / 2) * side + 0.03
        tilt = p["brow_tilt"] + 18 * p["angry"] - 24 * p["sad"]
        lift = p["brow_v"] + 0.10 * p["surprise"] - 0.04 * p["angry"] + 0.03 * p["sad"]
        a = np.radians(tilt)
        bx = eu * np.cos(a) - (v - lift) * np.sin(a)
        by = eu * np.sin(a) + (v - lift) * np.cos(a)
        t = (bx + p["brow_len"] / 2) / p["brow_len"]
        tc = np.clip(t, 0, 1)
        yc = p["brow_arch"] * (1 - (2 * tc - 1) ** 2) * (1 - 0.6 * p["angry"])
        if p["sad"] > 0: yc = yc + p["sad"] * 0.05 * (1 - tc) ** 2
        w = p["brow_w"] * mix(1.0, 0.35, ss(0.2, 1.0, t))
        db = np.maximum(np.abs(by - yc) - w / 2, np.maximum(-t, t - 1) * p["brow_len"])
        over(rgba, p["brow_rgb"], cover(db, aa))
    return rgba


def flat_preview(p=None, size=360, span=2.6, centre_v=-0.25):
    """The face frame drawn flat, span IPD across, supersampled twice."""
    n = size * 2
    g = (np.arange(n) + 0.5) / n
    u = (g - 0.5) * span
    v = centre_v + (0.5 - g) * span
    U, V = np.meshgrid(u, v)
    img = paint(U, V, p, aa=span / n)
    img = img.reshape(size, 2, size, 2, 4).mean((1, 3))
    return (np.clip(img[..., :3], 0, 1) * 255).astype(np.uint8)
