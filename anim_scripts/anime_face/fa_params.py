"""FA lid covers as inspiration: measure a cover texture's eye openings and lash ink and turn
them into face_art.py's numbers, so a pawn keeps the eye style FA picked for it while it is
drawn procedurally (dev_notes/anime_faces.md, "FA styles as parameters").

A cover (normal_cover_south.png) is skin with the openings cut clear and the lashes inked on
their edges. Measured on the screen-left opening, mirrored to the face's frame: x outward.
Units: the two openings' centres' distance (about the IPD: FA centres the irises in them).
"""
import numpy as np, glob, os, json
from PIL import Image

def holes(alpha):
    """Clear pixels not reachable from the border: the eye openings. A numpy flood (dilate the
    outside within the clear pixels until it stops growing)."""
    clear = np.pad(alpha < 0.5, 1, constant_values=True)
    out = np.zeros_like(clear); out[0, :] = out[-1, :] = out[:, 0] = out[:, -1] = True
    while True:
        g = out.copy()
        g[1:] |= out[:-1]; g[:-1] |= out[1:]; g[:, 1:] |= out[:, :-1]; g[:, :-1] |= out[:, 1:]
        g &= clear
        if (g == out).all(): break
        out = g
    return (clear & ~out)[1:-1, 1:-1]

def measure(path):
    im = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32) / 255
    a = im[..., 3]; lum = im[..., :3] @ np.array([0.3, 0.59, 0.11])
    H = holes(a)
    if H.sum() < 10: return None
    W = im.shape[1]
    ys, xs = np.nonzero(H)
    L = xs < W / 2
    if not L.any() or L.all(): return None
    cl = np.array([xs[L].mean(), ys[L].mean()]); cr = np.array([xs[~L].mean(), ys[~L].mean()])
    sep = cr[0] - cl[0]
    # the screen-left opening; its outer corner is at the left
    hx, hy = xs[L], ys[L]
    x_out, x_in = hx.min(), hx.max()
    y_out = hy[hx == x_out].mean(); y_in = hy[hx == x_in].mean()
    width = x_in - x_out + 1
    cols = np.arange(x_out, x_in + 1)
    top = np.array([hy[hx == c].min() if (hx == c).any() else np.nan for c in cols])
    bot = np.array([hy[hx == c].max() if (hx == c).any() else np.nan for c in cols])
    corner = y_in + (y_out - y_in) * (x_in - cols) / max(x_in - x_out, 1)   # corner line, per column
    height = np.nanmax(bot - top) + 1
    t_of = (x_in - cols) / max(x_in - x_out, 1)                               # 0 inner, 1 outer
    up_peak = float(t_of[np.nanargmin(top - corner)])
    lo_share = float(np.nanmax(bot - corner) / height)
    # fullness: how much of its box each lid fills (a half sine fills 0.64; a flat bar nearer 1)
    upd = np.clip(corner - top, 0, None); lod = np.clip(bot - corner, 0, None)
    up_full = float(np.nanmean(upd) / max(np.nanmax(upd), 1)); lo_full = float(np.nanmean(lod) / max(np.nanmax(lod), 1))
    tilt = float(np.degrees(np.arctan2(y_in - y_out, x_in - x_out)))           # outer corner higher: positive
    # ink: dark, solid cover pixels
    ink = (a > 0.5) & (lum < 0.35)
    def ink_above(c, y0):
        n = 0; y = int(y0) - 1
        while y >= 0 and not ink[y, c] and n < 3: y -= 1; n += 1  # skip a soft rim
        k = 0
        while y >= 0 and ink[y, c]: k += 1; y -= 1
        return k
    def ink_below(c, y0):
        y = int(y0) + 1; n = 0
        while y < ink.shape[0] and not ink[y, c] and n < 3: y += 1; n += 1
        k = 0
        while y < ink.shape[0] and ink[y, c]: k += 1; y += 1
        return k
    mid_c = cols[np.argmin(np.abs(t_of - 0.5))]; out_c = cols[np.argmin(np.abs(t_of - 0.85))]
    lash_mid = ink_above(mid_c, top[cols == mid_c][0])
    lash_out = ink_above(out_c, top[cols == out_c][0])
    lower = np.mean([ink_below(c, b) > 0 for c, b, t in zip(cols, bot, t_of) if t > 0.3 and not np.isnan(b)])
    # the wing: ink reaching past the outer corner, at or above the corner's height
    wing = 0
    for c in range(int(x_out) - 1, max(int(x_out) - int(sep * 0.4), 0), -1):
        band = ink[max(int(y_out - sep * 0.25), 0):int(y_out + 2), c]
        if band.any(): wing = x_out - c
        else: break
    return dict(file=path, sep_px=float(sep), open_w=width / sep, open_h=height / sep, tilt=tilt,
                upper_peak=up_peak, lower_share=lo_share, lash_w=max(lash_mid, 1) / sep,
                lash_outer=max(lash_out, 1) / max(lash_mid, 1), wing=wing / sep, lower_lash=float(lower),
                up_full=up_full, lo_full=lo_full, eye_v_px=float((cl[1] + cr[1]) / 2), size=im.shape[0])

def to_params(m, base_open=None):
    """face_art.py parameters from a measurement, kept inside the ranges the painter handles."""
    c = lambda x, lo, hi: float(min(max(x, lo), hi))
    return dict(open_w=c(m["open_w"], 0.35, 0.75), open_h=c(m["open_h"], 0.15, 0.6), tilt=c(m["tilt"], -15, 20),
                upper_peak=c(m["upper_peak"], 0.25, 0.7), lower_share=c(m["lower_share"], 0.1, 0.75),
                lash_w=c(m["lash_w"], 0.015, 0.09), lash_outer=c(m["lash_outer"], 0.8, 3.0),
                wing=c(m["wing"], 0, 0.2), lower_lash=c(m["lower_lash"], 0, 1), spikes=2 if m["lash_outer"] > 1.5 else 0,
                upper_pow=c(full_to_pow(m.get("up_full", 0.64)), 0.25, 2.5), lower_pow=c(full_to_pow(m.get("lo_full", 0.64)), 0.25, 2.5))

def full_to_pow(f):
    """The exponent k for which sin(pi t)^k fills f of its box (k = 1 fills 0.64), by a fit:
    0.25 -> 0.86, 0.5 -> 0.76, 1 -> 0.64, 2 -> 0.50."""
    ks = np.array([0.1, 0.25, 0.5, 1, 1.5, 2, 3]); fs = np.array([np.mean(np.sin(np.pi * np.linspace(0, 1, 2001)) ** k) for k in ks])
    return float(np.interp(f, fs[::-1], ks[::-1]))

if __name__ == "__main__":
    W = os.path.expanduser("~/.local/share/Steam/steamapps/workshop/content/294100/")
    files = sorted(glob.glob(W + "2581693737/Textures/Things/Pawn/FA-Experimentals/Lids/*/*/normal_cover_south.png") +
                   glob.glob(W + "3268178647/Textures/Things/Pawn/FA-Experimentals/Lids/*/normal_cover_south.png") +
                   glob.glob(W + "3268178647/Textures/Things/Pawn/FA-Experimentals/Lids/*/*/normal_cover_south.png"))
    res = [m for m in (measure(f) for f in files) if m]
    json.dump(res, open("../../previews/anime_faces_2026-12-12/inv/fa_lids.json", "w"), indent=1)
    print(len(files), "covers,", len(res), "measured")
    import statistics as st
    for k in ("open_w", "open_h", "tilt", "upper_peak", "lower_share", "lash_w", "lash_outer", "wing", "lower_lash"):
        v = [r[k] for r in res]
        print(f"{k:12s} median {st.median(v):7.3f}  range {min(v):7.3f} .. {max(v):7.3f}")
