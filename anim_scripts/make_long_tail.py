"""A longer, thicker cat tail for a race (Maru Race's snow-leopard tail), made from the chibi's cat tail.

    python3 anim_scripts/make_long_tail.py "<mod>/Models/chibi" [name] [--long L] [--thick T] [--curl degrees] [--view out.png] [--texture]

Reads <chibi folder>/tail_cat.txt (export_cat.py's cat tail: v, tail joint, tw weight and f lines) and writes tail_<name>.txt
(default name maru) beside it, which SkinnedFigure reads as a pawn's own tail (WalkFigures.RaceTailFile, the same way a
content pack's tail comes in). Each segment of the joint chain is made LONG times as long and turned up and back about the
figure's side axis, more toward the tip (CURL degrees in all, as the square of the share down the tail), so the longer tail
curls up off the ground rather than lying on it; each vertex keeps its place along its segment and its offset from it,
grown THICK times (THICK_ROOT at the root, where it must still sit on the skin), the offset turned with the segment. The
weights and faces are kept, so it is skinned and sprung as the cat tail is. --view writes a side and back picture.

--texture also gives it a snow leopard's markings, as Maru's 2D tail has them (open grey rings and dots on pale fur), as the
leg fur's race coat paints them (make_fur_texture.py's maru_coat): texture places round the tail and along it (TUBE_W by
TUBE_H, the seam on the side toward the legs, its vertices split there, their weights copied), the marks scattered over the
tail's surface in 3D (no seam shows) and smeared along the fur toward the tip into flicks, outward only so the rings stay
open, and the hair's strand grain along it; written as tail_<name>.png, white where it is plain (the game multiplies it by
the race's part colour, WalkFigures.PartColourOf), and named by the file's texture line.

Model space: one unit a cell, +Y up, x the figure's side; the tail runs back and down toward -Z as export_cat.py writes it."""
import math
import os
import sys

import numpy as np

import animal_parts

LONG = 1.3          # each segment's length, times the cat tail's
THICK = 1.55        # the tail's girth from about a third of the way down, times the cat tail's
THICK_ROOT = 1.2    # and at the root
CURL = 75.0         # degrees the chain is turned up in all by the tip


TUBE_W, TUBE_H = 256, 1024       # the image: round the tail by along it
RING_R = (0.026, 0.017)          # cells: a rosette's radius at the root and at the tip
RING_W = 0.32                    # its ring's width, a share of its radius
SPACING = 2.4                    # rosettes this many radii apart at least
DOTS = 1.2                       # dots per rosette
DOT_R = 0.4                      # a dot's radius, a share of a rosette's there
MARKS_FROM = 0.06                # no marks on the first share of the tail (the root, under the hips' fur)
BASE = np.array((1.0, 1.0, 1.0))         # the fur (times the part colour)
RING = np.array((0.80, 0.81, 0.84))      # a ring and a dot
INNER = 0.95                     # a rosette's middle
SMEAR_LONG = 0.022               # cells: the longest flick (toward the tip), as the leg coat's
SMEAR_ACROSS = 0.006             # cells: a strand's width
SMEAR_BACK = 0.35                # the flicks the other way, a share of the length
SMEAR_STEPS = 10
SMEAR_IN = 0.2                   # the share of a flick a rim is dragged inward
GRAIN = 0.07                     # the strand grain's brightening or darkening


def smooth_edge(x, soft):
    t = np.clip((x + soft) / (2 * soft), 0, 1)
    return t * t * (3 - 2 * t)


def hash3(i, seed):
    h = (i[:, 0] * 73856093) ^ (i[:, 1] * 19349663) ^ (i[:, 2] * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float64) / 0x7FFFFF - 1.0


def cones(q, seed):
    """make_fur_texture.py's tongues: jittered cones, 0 to 1, pointed peaks (q in lattice units)."""
    i = np.floor(q).astype(np.int64)
    out = np.zeros(len(q))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = i + np.array((dx, dy, dz))
                at = c + 0.5 + 0.45 * np.stack((hash3(c, seed), hash3(c, seed + 1), hash3(c, seed + 2)), axis=1)
                d = np.linalg.norm(q - at, axis=1)
                out = np.maximum(out, (0.55 + 0.45 * hash3(c, seed + 3)) * np.clip(1 - d / 0.95, 0, 1))
    return out


def on_chain(p, joints):
    """Each place's share along the chain (0 root .. 1 tip), the way of the segment it is on and its offset from it."""
    seg = joints[1:] - joints[:-1]
    lengths = np.linalg.norm(seg, axis=1)
    starts = np.concatenate(([0.0], np.cumsum(lengths)))
    best = np.full(len(p), np.inf)
    share = np.zeros(len(p))
    way = np.zeros_like(p)
    off = np.zeros_like(p)
    for k in range(len(seg)):
        t = np.clip((p - joints[k]) @ seg[k] / lengths[k] ** 2, 0, 1)
        q = joints[k] + t[:, None] * seg[k]
        d = np.sum((p - q) ** 2, axis=1)
        take = d < best
        best[take] = d[take]
        share[take] = (starts[k] + t[take] * lengths[k]) / starts[-1]
        way[take] = seg[k] / lengths[k]
        off[take] = (p - q)[take]
    return share, way, off


def tube(vs, joints, faces, tw):
    """Texture places round the tail (u: 0 .. 1 from the seam, on the side toward the legs, +z) and along it (v: 0 root ..
    1 tip), the seam's vertices split: returns the vertices, their places, the faces and the weight lines, renumbered."""
    share, way, off = on_chain(vs, joints)
    side = np.array((1.0, 0, 0))
    up = np.cross(way, side)   # in the chain's plane, square to it: +z where the tail hangs down
    ang = np.arctan2(off @ side, -np.sum(off * up, axis=1))   # 0 at -up (away from the legs), the seam at +up
    u = (ang + np.pi) / (2 * np.pi)
    out_v, out_uv, out_tw, faces2 = list(vs), [(u[i], share[i]) for i in range(len(vs))], dict(tw), []
    twin = {}
    for f in faces:
        us = [u[i] for i in f]
        if max(us) - min(us) > 0.5:
            g = []
            for i in f:
                if u[i] < 0.5:
                    if i not in twin:
                        twin[i] = len(out_v)
                        out_v.append(vs[i])
                        out_uv.append((u[i] + 1.0, share[i]))
                        out_tw[twin[i]] = tw[i]
                    g.append(twin[i])
                else:
                    g.append(i)
            faces2.append(g)
        else:
            faces2.append(list(f))
    return np.array(out_v), np.array(out_uv), faces2, out_tw, len(twin)


def paint(vs, uv, faces, joints, seed=11):
    rng = np.random.default_rng(seed)
    corners = vs[np.array(faces)]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2
    picks = rng.choice(len(faces), size=4000, p=area / area.sum())
    r1, r2 = rng.random(4000), rng.random(4000)
    s1 = np.sqrt(r1)
    pts = corners[picks, 0] * (1 - s1)[:, None] + corners[picks, 1] * (s1 * (1 - r2))[:, None] + corners[picks, 2] * (s1 * r2)[:, None]
    share_p, _, _ = on_chain(pts, joints)
    radius_p = RING_R[0] + (RING_R[1] - RING_R[0]) * share_p
    rosettes, dots = [], []
    for k in rng.permutation(4000):
        if share_p[k] < MARKS_FROM:
            continue
        if all(np.linalg.norm(pts[k] - r[0]) > SPACING * max(radius_p[k], r[1]) for r in rosettes):
            rosettes.append((pts[k], radius_p[k]))
    for k in rng.permutation(4000):
        r = radius_p[k] * DOT_R
        if len(dots) >= len(rosettes) * DOTS or share_p[k] < MARKS_FROM:
            continue
        if all(np.linalg.norm(pts[k] - o[0]) > o[1] * 1.25 + r for o in rosettes) and all(np.linalg.norm(pts[k] - o[0]) > 2.5 * (o[1] + r) for o in dots):
            dots.append((pts[k], r))
    marks = rosettes + dots
    centres = np.array([m[0] for m in marks])
    radii = np.array([m[1] for m in marks])[None, :]
    is_dot = np.array([False] * len(rosettes) + [True] * len(dots))[None, :]
    print('TEXTURE %d rosettes, %d dots' % (len(rosettes), len(dots)))

    def marks_at(q):
        d = np.linalg.norm(q[:, None, :] - centres[None, :, :], axis=2)
        ring = smooth_edge(RING_W * radii / 2 - np.abs(d - radii * (1 - RING_W / 2)), radii * 0.12)
        dot = smooth_edge(radii - d, radii * 0.25)
        inner = np.where(is_dot, 0, smooth_edge(radii * (1 - RING_W) - d, radii * 0.15))
        return np.where(is_dot, dot, ring), inner, d

    img = np.ones((TUBE_H, TUBE_W, 3))
    steps = np.linspace(-SMEAR_BACK, 1, SMEAR_STEPS)
    for f in faces:
        q = uv[f] * np.array((TUBE_W, TUBE_H)) - 0.5
        lo = np.floor(q.min(0)).astype(int)
        hi = np.ceil(q.max(0)).astype(int)
        xs, ys = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(max(lo[1], 0), min(hi[1], TUBE_H - 1) + 1))
        pix = np.stack((xs.ravel(), ys.ravel()), axis=1).astype(float)
        e1, e2 = q[1] - q[0], q[2] - q[0]
        det = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(det) < 1e-9 or len(pix) == 0:
            continue
        rel = pix - q[0]
        b = (rel[:, 0] * e2[1] - rel[:, 1] * e2[0]) / det
        c = (e1[0] * rel[:, 1] - e1[1] * rel[:, 0]) / det
        a = 1 - b - c
        inside = (a >= -0.02) & (b >= -0.02) & (c >= -0.02)
        if not inside.any():
            continue
        w = np.stack((a, b, c), axis=1)[inside]
        p = w @ vs[f]
        share, way, _ = on_chain(p, joints)
        along = np.sum(p * way, axis=1)[:, None]
        flick = SMEAR_LONG * (0.2 + 0.8 * cones((p - along * way) / SMEAR_ACROSS, 61) ** 0.8)
        _, _, d_here = marks_at(p)
        best = np.zeros(len(p))
        inner = np.zeros(len(p))
        for s_ in steps:
            reach = flick * s_
            m, i, d_there = marks_at(p - way * reach[:, None])
            outward = (d_here >= d_there - 1e-6) | (np.abs(reach) < SMEAR_IN * SMEAR_LONG)[:, None]
            taper = (1 - abs(s_) / (SMEAR_BACK if s_ < 0 else 1)) ** 0.5 if s_ != 0 else 1.0
            best = np.maximum(best, (m * outward).max(1) * taper)
            if s_ == 0:
                inner = i.max(1)
        colour = BASE * (1 - (1 - INNER) * inner)[:, None]
        colour = colour + (RING - colour) * best[:, None]
        px = pix[inside].astype(int)
        gx = px[:, 0] % TUBE_W
        gy = px[:, 1]
        grain = hash3(np.stack((gx // 2, gy // 24, np.zeros_like(gx)), axis=1).astype(np.int64), 7) * 0.6 \
            + hash3(np.stack((gx, gy // 10, np.ones_like(gx)), axis=1).astype(np.int64), 9) * 0.4
        img[gy, gx] = np.clip(colour * (1 + GRAIN * grain)[:, None], 0, 1)
    return img


def read(path):
    head, vs, joints, other = [], [], [], []
    with open(path) as f:
        for line in f:
            q = line.split()
            if not q:
                continue
            if q[0] == 'v':
                vs.append([float(x) for x in q[1:4]])
            elif q[0] == 'tail':
                joints.append([float(x) for x in q[2:5]])
            elif q[0] == '#':
                head.append(line.rstrip('\n'))
            else:
                other.append(line.rstrip('\n'))
    return head, np.array(vs), np.array(joints), other


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array(((1, 0, 0), (0, c, -s), (0, s, c)))


def remake(vs, joints, long=LONG, thick=THICK, thick_root=THICK_ROOT, curl=CURL):
    seg = joints[1:] - joints[:-1]
    n = len(seg)
    lengths = np.linalg.norm(seg, axis=1)
    total = lengths.sum()
    # Which way is "up and back" for a turn about x: the tail runs toward -z and down, so a turn that takes (0, -1, 0)
    # toward (0, 0, -1) (back) and on up. rot_x(+a) takes -y toward... check by the sign that lifts the tip.
    down_to_back = 1.0 if (rot_x(0.3) @ np.array((0, -1.0, 0)))[2] < 0 else -1.0
    starts = np.concatenate(([0.0], np.cumsum(lengths)))[:-1]
    turns = [rot_x(down_to_back * math.radians(curl) * ((starts[k] + lengths[k] / 2) / total) ** 2) for k in range(n)]
    new_joints = [joints[0]]
    for k in range(n):
        new_joints.append(new_joints[-1] + turns[k] @ (seg[k] * long))
    new_joints = np.array(new_joints)
    out = np.zeros_like(vs)
    for i, v in enumerate(vs):
        best, bk, bt = None, 0, 0.0
        for k in range(n):
            t = np.dot(v - joints[k], seg[k]) / (lengths[k] ** 2)
            tc = np.clip(t, 0, 1)
            d = np.linalg.norm(v - (joints[k] + tc * seg[k]))
            if best is None or d < best:
                best, bk, bt = d, k, t
        k, t = bk, bt
        if 0 < k < n - 1:
            t = np.clip(t, 0, 1)
        on = joints[k] + t * seg[k]
        off = v - on
        share = (starts[k] + np.clip(t, 0, 1) * lengths[k]) / total
        grow = thick_root + (thick - thick_root) * min(1.0, share / 0.33)
        out[i] = new_joints[k] + turns[k] @ (t * seg[k] * long) + turns[k] @ (off * grow)
    return out, new_joints


def write(path, head, vs, joints, other, note):
    with open(path, 'w') as f:
        f.write('# M3AT: %s (anim_scripts/make_long_tail.py, from tail_cat.txt).\n' % note)
        for v in vs:
            f.write('v %.5f %.5f %.5f\n' % tuple(v))
        for j, p in enumerate(joints):
            f.write('tail %d %.5f %.5f %.5f\n' % ((j,) + tuple(p)))
        f.write('\n'.join(other) + '\n')


def view(path, before, after, jb, ja):
    from PIL import Image, ImageDraw
    w, h = 900, 500
    im = Image.new('RGB', (w, h), (235, 235, 235))
    d = ImageDraw.Draw(im)
    for panel, (ax0, ax1, label) in enumerate(((2, 1, 'side (z, y)'), (0, 1, 'back (x, y)'))):
        ox = panel * w // 2
        allp = np.concatenate((before, after))
        lo0, hi0 = allp[:, ax0].min(), allp[:, ax0].max()
        scale = min((w // 2 - 40) / max(hi0 - lo0, 1e-6), (h - 60) / max(allp[:, ax1].max(), 1e-6))

        def at(p):
            return (ox + 20 + (p[ax0] - lo0) * scale, h - 30 - p[ax1] * scale)
        d.line((ox, h - 30, ox + w // 2, h - 30), fill=(120, 90, 60), width=2)   # the ground
        for pts, col in ((before, (160, 160, 160)), (after, (40, 90, 170))):
            for p in pts:
                x, y = at(p)
                d.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=col)
        for js, col in ((jb, (120, 120, 120)), (ja, (200, 40, 40))):
            d.line([at(p) for p in js], fill=col, width=2)
        d.text((ox + 10, 10), label, fill=(0, 0, 0))
    im.save(path)


def main(a):
    if not a or a[0].startswith('-'):
        sys.exit(__doc__)
    folder = a[0]
    name = a[1] if len(a) > 1 and not a[1].startswith('--') else 'maru'

    def opt(flag, default):
        return float(a[a.index(flag) + 1]) if flag in a else default
    long, thick, curl = opt('--long', LONG), opt('--thick', THICK), opt('--curl', CURL)
    if '--force' not in a and animal_parts.made_in_blend(os.path.join(folder, 'tail_%s.txt' % name)):
        raise SystemExit('KEPT tail_%s.txt: written from the .blend (edit it there, or --force)' % name)
    head, vs, joints, other = read(os.path.join(folder, 'tail_cat.txt'))
    out, new_joints = remake(vs, joints, long, thick, THICK_ROOT, curl)
    path = os.path.join(folder, 'tail_%s.txt' % name)
    note = 'the cat tail %.2f times as long, %.2f as thick, curled %.0f degrees, for %s' % (long, thick, curl, name)
    if '--texture' in a:
        faces = [[int(x) for x in l.split()[1:4]] for l in other if l.startswith('f ')]
        tw = {int(l.split()[1]): ' '.join(l.split()[2:]) for l in other if l.startswith('tw ')}
        rest = [l for l in other if not l.startswith('f ') and not l.startswith('tw ')]
        vs2, uv, faces2, tw2, split = tube(out, new_joints, faces, tw)
        img = paint(vs2, uv, faces2, new_joints)
        from PIL import Image
        Image.fromarray((img[::-1] * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, 'tail_%s.png' % name))
        lines = ['texture tail_%s.png' % name] + ['t %.6f %.6f' % tuple(q) for q in uv] + rest \
            + ['tw %d %s' % (i, tw2[i]) for i in range(len(vs2))] + ['f %d %d %d' % tuple(f) for f in faces2]
        write(path, head, vs2, new_joints, lines, note + ', textured (tail_%s.png)' % name)
        print('TEXTURE tail_%s.png %dx%d, %d seam vertices split' % (name, TUBE_W, TUBE_H, split))
        out = vs2
    else:
        write(path, head, out, new_joints, other, note)
    print('TAIL %s: %d vertices, joints from %.3f to %.3f up (was %.3f), lowest vertex %.3f' % (
        path, len(out), new_joints[0][1], new_joints[-1][1], joints[-1][1], out[:, 1].min()))
    if '--view' in a:
        view(a[a.index('--view') + 1], vs, out, joints, new_joints)


main(sys.argv[1:])
