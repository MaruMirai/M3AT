"""The procedural face (face_art.py) painted on our own heads, as a shader would: deferred, from
each pixel's place on the head, in the face frame FA's patch uses (export_frames.py: the eye
line FACE_EYES head heights over the chin; FA's south eyes 61/512 of a 3-head-height texture
apart, so IPD = 0.357 head heights). Front projection, like the current face patch."""
import numpy as np, study, ours, face_art as fa

FACE_EYES = 0.31
IPD_H = 61 / 512 * 3.0     # FA's iris spacing on our patch, in head heights

def frame(h):
    """(eye-line centre, IPD) on one of our heads."""
    v = np.unique(h.tri); P = h.co[v]
    c = (P.min(0) + P.max(0)) / 2
    front = P[(np.abs(P[:, 0]) < 0.3) & (P[:, 1] < c[1])]
    chin = front[:, 2].min(); top = P[:, 2].max(); H = top - chin
    return np.array([0.0, 0.0, chin + FACE_EYES * H]), IPD_H * H

def draw(h, params, yaw=0, pitch=0, size=320, smooth=True, light=(0.35, -0.55, 0.75), ss=2, zoom=1.0, tilt_frame=0.0):
    v = np.unique(h.tri); P = h.co[v]; lo, hi = P.min(0), P.max(0)
    centre = (lo + hi) / 2; span = (hi - lo).max() * 1.08 / zoom
    if zoom > 1:
        e, ipd = frame(h); centre = np.array([0, centre[1], e[2] - 0.2 * ipd])
    n = size * ss
    pos, nrm, mask = study.gbuffer(h, h.co, yaw, pitch, n, centre, span, smooth)
    e, ipd = frame(h)
    # face frame: front projection (optionally tipped back by tilt_frame degrees about x, so the
    # features are drawn for a camera that looks down)
    tf = np.radians(tilt_frame)
    rel = pos - e
    u = rel[..., 0] / ipd
    v_ = (rel[..., 2] * np.cos(tf) + rel[..., 1] * np.sin(tf)) / ipd
    facing = -nrm[..., 1]  # the face looks down -Y
    pp = dict(params)
    aa = span / n / ipd * 1.0
    rgba = fa.paint(u, v_, pp, aa=aa)
    skin = np.asarray(fa.merged(pp)["skin_rgb"])
    # the features only on the front of the head
    w = np.clip((facing - 0.15) / 0.25, 0, 1)[..., None]
    col = rgba[..., :3] * w + skin * (1 - w)
    # two-tone cel light, as the game's figures
    L = np.asarray(light) / np.linalg.norm(light)
    lam = (nrm * L).sum(-1)
    tone = np.where(lam > 0.05, 1.0, 0.80)[..., None]
    img = np.where(mask[..., None], col * tone, np.array([0.35, 0.38, 0.42]))
    img = img.reshape(size, ss, size, ss, 3).mean((1, 3))
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)
