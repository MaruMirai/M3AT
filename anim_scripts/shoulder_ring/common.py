"""The shoulder's outer ring (2026-12-01): shared poses and the flesh targets. Run with a Python with numpy, scipy and
Pillow. The body is dumped by articulation/dump.py; data in Models/unused/shoulder_ring_data/. Units: the body's own
(about 0.042 cells). The figure faces -y, its left is +x."""
import os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, 'anim_scripts/articulation'), os.path.join(ROOT, 'anim_scripts/night_weights')]
from lab import *
SD = os.path.join(ROOT, 'Models/unused/shoulder_ring_data'); PREV = os.path.join(ROOT, 'previews/shoulder_ring')
ARMHOLE = list(range(26, 34))                                    # 26 front-low, 27 armpit, 28 back-low, 29 back, 30-32 top, 33 front
FAN = [438, 437, 433, 436, 431, 415, 435, 411, 432, 434]         # the old fan, front-low to back-low
ELBOW = list(range(295, 303))                                    # 295 over 26 ... 302 over 33
def body(f='v2_before.npz'): return Body(os.path.join(SD, f))
def poses(b):
    """Shoulder poses (world turns of upper_arm.L): mostly forward, with the down, side, back and roll ones the fan did well."""
    base = [n for n in b.bones if not is_helper(n)]
    par = {n: (b.bones[b.parent[b.bi[n]]] if b.parent[b.bi[n]] >= 0 else None) for n in base}
    X, Y, Z = np.eye(3); arm = b.head['forearm.L'] - b.head['upper_arm.L']; arm /= np.linalg.norm(arm)
    def to(d):
        d = np.asarray(d, float); d = d / np.linalg.norm(d); c = np.cross(arm, d)
        return axm(c, np.degrees(np.arctan2(np.linalg.norm(c), arm @ d)))
    def el(fwd, out=0.25):   # raised forward by fwd degrees from hanging, the shortest way from rest (no added roll)
        r = np.radians(fwd); return to([out, -np.sin(r), -np.cos(r)])
    P = [('rest', np.eye(3)), ('down', to([0.12, 0, -1])), ('forward 30', el(30)), ('forward 60', el(60)), ('forward 90', el(90)),
         ('forward 120', el(120)), ('across', to([-0.65, -0.75, -0.1])), ('across low', to([-0.3, -0.75, -0.6])),
         ('forward out 45', to([0.7, -0.7, -0.3])), ('side 90', to([1, 0, 0])), ('side 140', axm(Y, -50) @ to([1, 0, 0])),
         ('back 40', axm(X, 40) @ to([0.12, 0, -1])), ('roll 60 down', to([0.12, 0, -1]) @ axm(arm, 60))]
    Rs = []
    for _, T in P:
        R = {}
        for n in base: R[n] = (R[par[n]] if par[n] else np.eye(3)) @ (T if n == 'upper_arm.L' else np.eye(3))
        Rs.append([R[n] for n in base])
    return [n for n, _ in P], np.array(Rs), base
