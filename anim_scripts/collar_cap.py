"""The cap on a clip's own collar-bone turn (the shoulder bone against the chest, spine.003), shared by walk.apply_pose
(every clip baked and every pose the preview shows) and the joint-limits prototype (clip_limits/limits.py). numpy only,
no Blender, so both can import it. dev_notes/clips.md, "Joint limits pass".

The turn is split into elevation (up and down), protraction (forward and back, from the collarbone's rest way, in the
chest's frame) and twist about the collarbone, and each is hard-capped: eased in from COLLAR_EASE of its limit and never
past it. Imported clips (Meshy's inspect.glb and groundkneel.glb above all) hunched the shoulders forward 30-58 degrees
and pulled them down 20-24 for whole clips, and the v2 rig's shoulder lift only ever adds to a clip's collar turn as the
arm rises, never takes it back, so its limit on the arm left that shrug alone. The clip's share is kept under a real
collarbone's whole range (up 35-45, down 5-10, forward 15-25, back 15-30), as the v2 rig adds its own lift on top."""
import numpy as np

# Degrees from rest, each way.
COLLAR_LIMITS = dict(up=25.0, down=8.0, forward=18.0, back=15.0, twist=15.0)
COLLAR_EASE = 0.6


def unit(v): return v / np.linalg.norm(v, axis=-1, keepdims=True)


def axang(ax, a):
    """The turn by a radians about ax, as a 3x3."""
    ax = unit(np.asarray(ax, float)); x, y, z = ax; c, s = np.cos(a), np.sin(a); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def swing(u, v):
    """The least turn taking direction u onto v."""
    u, v = unit(np.asarray(u, float)), unit(np.asarray(v, float)); ax = np.cross(u, v); s = np.linalg.norm(ax); c = u @ v
    if s < 1e-9:
        if c > 0: return np.eye(3)
        p = np.cross(u, [1, 0, 0]) if abs(u[0]) < 0.9 else np.cross(u, [0, 1, 0]); return axang(p, np.pi)
    return axang(ax, np.arctan2(s, c))


def soft(x, s, m):
    """x unchanged up to s, then eased toward m (never past it)."""
    return x if x <= s else s + (m - s) * np.tanh((x - s) / (m - s))


def wrap(a): return (a + 180) % 360 - 180


def capped(x, lo, hi):
    """x eased in from COLLAR_EASE of each limit, never past lo (negative side) or hi."""
    if x >= 0: return soft(x, COLLAR_EASE * hi, hi)
    return -soft(-x, COLLAR_EASE * lo, lo)


def parts(Q, d0, s):
    """The collar's turn Q (3x3, in the chest's rest frame: chest turn transposed times shoulder turn) as elevation,
    protraction and twist (degrees), against the collarbone's rest way d0 (Blender space: +z up, -y forward; side s 'L'
    or 'R', +x the left)."""
    sg = 1 if s == 'L' else -1; d0 = unit(np.asarray(d0, float)); d = Q @ d0
    el0, az0 = np.arcsin(np.clip(d0[2], -1, 1)), np.arctan2(-d0[1], sg * d0[0])
    el, az = np.arcsin(np.clip(d[2], -1, 1)) - el0, wrap(np.degrees(np.arctan2(-d[1], sg * d[0]) - az0))
    T = swing(d0, d).T @ Q
    w = np.sqrt(max(0, 1 + np.trace(T))) / 2; v = np.array([T[2, 1] - T[1, 2], T[0, 2] - T[2, 0], T[1, 0] - T[0, 1]]) / (4 * max(w, 1e-9))
    tw = np.degrees(2 * np.arctan2(v @ d0, w))
    return np.degrees(el), az, tw * sg


def collar_cap(Q, d0, s, limits=None):
    """Q capped per way (see the top). Returns the new turn, in the same frame."""
    L = limits or COLLAR_LIMITS; sg = 1 if s == 'L' else -1; d0 = unit(np.asarray(d0, float))
    el, az, tw = parts(Q, d0, s)
    el0, az0 = np.arcsin(np.clip(d0[2], -1, 1)), np.arctan2(-d0[1], sg * d0[0])
    el2 = np.radians(capped(el, L['down'], L['up'])) + el0; az2 = np.radians(capped(az, L['back'], L['forward'])) + az0
    tw2 = capped(tw, L['twist'], L['twist']) * sg
    d2 = np.array([sg * np.cos(el2) * np.cos(az2), -np.cos(el2) * np.sin(az2), np.sin(el2)])
    return swing(d0, d2) @ axang(d0, np.radians(tw2))
