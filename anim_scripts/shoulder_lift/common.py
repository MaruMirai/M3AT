"""Shared by the shoulder lift scripts: the v2 body (dumped from Models/v2body.blend), the clips, and the arm measures.
Blender space: z up, the figure facing -y, its left at +x. Angles in degrees. The arm's direction is read in the chest's
frame (spine.003's turn taken off), so 'up' is up the chest, whatever the trunk does."""
import numpy as np, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts/articulation'))
from lab import *
SD = os.path.join(ROOT, 'Models/unused/shoulder_lift_data')
PREV = os.path.join(ROOT, 'previews/night_2026-12-01/shoulder_lift')
def body(): return Body(os.path.join(SD, 'v2now.npz'))
def clips():
    d = np.load(os.path.join(SD, 'clips.npz')); return d['R'], d['clip'], d['frame'], list(d['names']), list(d['bones'])
def unit(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)

def arm_dir(b, R, bones, s):
    """The upper arm's direction in the chest's frame [P, 3], mirrored for the right side so +x is always outwards."""
    ix = {n: k for k, n in enumerate(bones)}
    a = unit(b.head['forearm.' + s] - b.head['upper_arm.' + s])
    d = np.einsum('pji,pjk,k->pi', R[:, ix['spine.003']], R[:, ix['upper_arm.' + s]], a)
    if s == 'R': d = d * np.array([-1, 1, 1])
    return d
def elevation(d):
    """Degrees from hanging straight down (0) to straight up (180)."""
    return np.degrees(np.arccos(np.clip(-d[..., 2], -1, 1)))
def plane(d):
    """Which way the arm is raised, degrees round the chest seen from above: 0 out to the side, 90 straight forward, 180
    across the body, -90 straight back."""
    return np.degrees(np.arctan2(-d[..., 1], d[..., 0]))
def collar_lift(b, R, bones, s):
    """How far the clip itself has turned the collar bone up and forward, against the chest (degrees, the right mirrored)."""
    ix = {n: k for k, n in enumerate(bones)}
    c0 = unit(b.tail['shoulder.' + s] - b.head['shoulder.' + s])
    c = np.einsum('pji,pjk,k->pi', R[:, ix['spine.003']], R[:, ix['shoulder.' + s]], c0)
    if s == 'R': c = c * np.array([-1, 1, 1]); c0 = c0 * np.array([-1, 1, 1])
    up = np.degrees(np.arcsin(np.clip(c[:, 2], -1, 1)) - np.arcsin(c0[2]))
    fwd = np.degrees(np.arctan2(-c[:, 1], c[:, 0]) - np.arctan2(-c0[1], c0[0]))
    return up, fwd
