"""A beard patch of its own: the head's triangles from above the cheekbones down round the jaw to the ears, laid out
round the head (u by angle about the head's upright axis, v by height, the same scale both ways), and the flat beard's
coverage read into it from the front-projected texture HairBuilder.FlatFace writes (any 3D point has a place on it, past
the face patch too). Then painted (paint_beard.paint_cover).
python3 wrap.py <out folder> <name=in.flat.png> ...   writes <out>/wrap_mesh.json, <out>/<name>.png (+ _cover.png)"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paint_beard as pb

SKIN_FILE = pb.SKIN_FILE
N = pb.N
TOP_ABOVE_EYES = float(os.environ.get('TOP', '0.04'))     # cells above the eye line the patch reaches (sideburns join the hair)
EAR_BACK = float(os.environ.get('EAR_BACK', '-0.03'))            # cells: nothing behind this depth (z, +z the front) from the head's middle
SIDE_TOP = float(os.environ.get('SIDE_TOP', '0.10'))   # cells higher the patch reaches toward the ears (sideburns)
SPAN_DEG = 230.0           # the layout's width, degrees round the head


def read():
    v, w, f, fv, keys, key = [], [], [], [], {}, None
    centre = head = None
    for line in open(SKIN_FILE):
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            v.append(tuple(map(float, t[1:4])))
        elif t[0] == "w":
            w.append({int(t[i]): float(t[i + 1]) for i in range(1, len(t), 2)})
        elif t[0] == "f":
            f.append(tuple(map(int, t[1:4])))
        elif t[0] == "fv":
            fv.append((int(t[1]), float(t[2]), float(t[3])))
        elif t[0] == "centre":
            centre = tuple(map(float, t[1:4]))
        elif t[0] == "head":
            head = int(t[1])
        elif t[0] == "key":
            key = t[1]
            keys[key] = set()
        elif t[0] == "d" and key:
            # Only vertices the key moves well: No_Human_Ears nudges the cheeks round the ears too.
            if math.dist((0, 0, 0), tuple(map(float, t[2:5]))) > 0.01:
                keys[key].add(int(t[1]))
    return np.array(v), w, f, fv, centre, head, keys


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    v, w, f, fv, centre, head, keys = read()
    c = np.array(centre)
    # The face patch's texture places are a front projection: fit u = a x + b, v = c y + d on its vertices (rest
    # places, not lifted), then shift v by FaceRaise as the patch reads the texture.
    idx = np.array([p[0] for p in fv])
    U = np.array([p[1] for p in fv])
    V = np.array([p[2] for p in fv]) - pb.FACE_RAISE
    ax, bx = np.polyfit(v[idx, 0], U, 1)
    ay, by = np.polyfit(v[idx, 1], V, 1)
    print("front projection: u = %.4f x + %.4f, v = %.4f y + %.4f" % (ax, bx, ay, by))
    eye_y = ((1 - pb.EYE_ROW / N) - by) / ay
    ears = keys.get("No_Human_Ears", set())
    # Triangles: every corner mostly the head's, below the eye line (plus a little), in front of EAR_BACK, no ear.
    keep = []
    for t in f:
        ok = True
        for i in t:
            p = v[i]
            if w[i].get(head, 0) < 0.5 or p[1] > eye_y + TOP_ABOVE_EYES + SIDE_TOP * pb.smoothstep(0.075, 0.13, abs(p[0] - c[0])) or p[2] < c[2] + EAR_BACK or i in ears:
                ok = False
                break
        if ok:
            keep.append(t)
    used = sorted({i for t in keep for i in t})
    at = {i: k for k, i in enumerate(used)}
    P = v[used]
    # Layout: angle about the upright axis through the head's middle (0 at the front, + to the figure's left, -x),
    # times the head's mean radius, so u and v are the same scale (cells), then fitted into the square.
    ang = np.arctan2(-(P[:, 0] - c[0]), P[:, 2] - c[2])
    rad = np.mean(np.hypot(P[:, 0] - c[0], P[:, 2] - c[2]))
    su = ang * rad
    sv = P[:, 1]
    width = math.radians(SPAN_DEG) * rad
    scale = 1.0 / width
    y_mid = (sv.min() + sv.max()) / 2
    uv = np.stack([0.5 + su * scale, 0.5 + (sv - y_mid) * scale], axis=1)
    print("patch: %d triangles, %d vertices, uv %.3f..%.3f x %.3f..%.3f, radius %.3f" % (
        len(keep), len(used), uv[:, 0].min(), uv[:, 0].max(), uv[:, 1].min(), uv[:, 1].max(), rad))
    tris = [tuple(at[i] for i in t) for t in keep]
    json.dump({"v": P.tolist(), "f": tris, "uv": uv.tolist(), "src": used}, open(os.path.join(out, "wrap_mesh.json"), "w"))
    # Each texel's 3D point (barycentric over the triangles in the layout), and with it its place on the front texture.
    pos = np.zeros((N, N, 3))
    inside = np.zeros((N, N))
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    for a, b, d in tris:
        A, B, C = (uv[k] * [N, -N] + [0, N] for k in (a, b, d))   # texel (col, row from the top)
        x0, x1 = int(max(0, min(A[0], B[0], C[0]) - 1)), int(min(N - 1, max(A[0], B[0], C[0]) + 1))
        y0, y1 = int(max(0, min(A[1], B[1], C[1]) - 1)), int(min(N - 1, max(A[1], B[1], C[1]) + 1))
        if x1 < x0 or y1 < y0:
            continue
        X = xx[y0:y1 + 1, x0:x1 + 1] + 0.5
        Y = yy[y0:y1 + 1, x0:x1 + 1] + 0.5
        den = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
        if abs(den) < 1e-12:
            continue
        l1 = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / den
        l2 = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / den
        l3 = 1 - l1 - l2
        m = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        p3 = l1[..., None] * P[a] + l2[..., None] * P[b] + l3[..., None] * P[d]
        sub = pos[y0:y1 + 1, x0:x1 + 1]
        sub[m] = p3[m]
        inside[y0:y1 + 1, x0:x1 + 1][m] = 1
    # Mouth and the face's middle in the layout: the front's middle column, the mouth's height.
    mouth_y = ((1 - pb.MOUTH_ROW / N) - by) / ay
    mouth_row = (0.5 - (mouth_y - y_mid) * scale) * N
    mid_col = 0.5 * N
    for spec in sys.argv[2:]:
        name, src = spec.split("=", 1)
        a = np.asarray(Image.open(src).convert("RGBA"), dtype=np.float64) / 255
        fu = ax * pos[..., 0] + bx
        fvv = ay * pos[..., 1] + by
        col = np.clip(fu * a.shape[1], 0, a.shape[1] - 1).astype(int)
        row = np.clip((1 - fvv) * a.shape[0], 0, a.shape[0] - 1).astype(int)
        cover = a[row, col, 3] * inside
        Image.fromarray((np.clip(cover, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out, name + "_cover.png"))
        img = pb.paint_cover(cover, inside, mid_col, mouth_row, scale / abs(ax))
        Image.fromarray((img * 255).astype(np.uint8), "RGBA").save(os.path.join(out, name + ".png"))
        print("PAINTED", name)


main()
