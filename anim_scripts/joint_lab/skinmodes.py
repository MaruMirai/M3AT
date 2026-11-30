"""Linear blend, dual-quaternion and optimised-centre-of-rotation (Le and Hodgins 2016) skinning of one joint, where
every vertex blends two rigid poses: still (upper arm and the rest) and the forearm chain turned about the hinge."""
import numpy as np
from jointlab import rotmat, tri_samples, nearest, winding, volume

def blend_angle(w, deg):
    """The angle a normalised blend of the identity and a turn of deg (weight w) turns by, for quaternion blends
    (dual quaternions, and the rotation part of CoR): tan(a/2) = w sin(t/2) / ((1-w) + w cos(t/2))."""
    t = np.radians(deg) / 2
    return 2 * np.arctan2(w * np.sin(t), (1 - w) + w * np.cos(t))

def rot_about(axis, angles, P, C):
    """Each point P[i] turned by angles[i] (radians) about the axis through C[i] (or a single C)."""
    a = axis / np.linalg.norm(axis); out = np.empty_like(P)
    D = P - C
    c = np.cos(angles)[:, None]; s = np.sin(angles)[:, None]
    out = D * c + np.cross(a, D) * s + np.outer(D @ a, a) * (1 - c)
    return out + C

def pose_lbs(j, V, W, deg):
    return j.pose(V, W, deg)

def pose_dq(j, V, W, deg):
    # blending the identity with a turn about an axis through J: a rigid turn about that same axis, by the blend angle
    return rot_about(j.axis, blend_angle(j.wl(W), deg), V, j.J)

def cor_centres(V, T, W, sigma=0.1):
    """Le and Hodgins' centre of rotation per vertex: the area-weighted mean of triangle centres, each weighted by how
    alike its (mean) bone weights are to the vertex's."""
    Wn = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    Wt = Wn[T].mean(1); C = V[T].mean(1)
    A = 0.5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
    out = V.copy()
    used = np.where(Wn.max(1) < 0.999)[0]           # a vertex on one bone only turns about anything rigidly
    for i in used:
        wp = Wn[i]
        nz = np.where(wp > 1e-4)[0]
        sub = Wt[:, nz]; wpn = wp[nz]
        s = np.zeros(len(T))
        for a in range(len(nz)):
            for b in range(a + 1, len(nz)):
                x = wpn[a] * sub[:, b] - wpn[b] * sub[:, a]
                s += wpn[a] * wpn[b] * sub[:, a] * sub[:, b] * np.exp(-x * x / sigma ** 2)
        m = s * A
        if m.sum() > 1e-12: out[i] = (m[:, None] * C).sum(0) / m.sum()
    return out

def pose_cor(j, V, W, deg, centres):
    # rotation: the quaternion blend; translation: where linear skinning puts the centre, less the centre turned
    ang = blend_angle(j.wl(W), deg)
    Pc = j.pose(centres, W, deg)                    # linear skinning of the centres (same weights per vertex)
    D = V - centres
    a = j.axis / np.linalg.norm(j.axis); c = np.cos(ang)[:, None]; s = np.sin(ang)[:, None]
    RD = D * c + np.cross(a, D) * s + np.outer(D @ a, a) * (1 - c)
    return Pc + RD
