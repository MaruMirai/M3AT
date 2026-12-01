"""Makes the ears, tails and horns of other mods' genes (AFU Cosmetic Gene Expanded's so far), which Source/TunedGenes.cs
draws in place of parts built from their pictures.

    python3 anim_scripts/make_gene_parts.py "<mod>/Models/chibi" [file stem ...] [--out folder] [--view picture.png] [--force]

A few bases, each a function (sheet_ear, tube, horn), with every variant a set of settings (EARS, TAILS, HORNS below)
written as a file of its own: shape keys would move the mesh but not the joints the springs turn (dev_notes/body.md).
The files are in the forms the game already reads:
  gene_<name>_ears.txt   export_cat.py's ears (v, f, ear, ew, inner), and `plain` for bare skin (no strand grain, no fluff)
  gene_<name>_tail.txt   export_cat.py's tail (v, f, tail, tw, inner, plain), and `t`/`texture` for one with an image
  horns_<name>.txt       make_horns.py's horns (v, f, horn, root)
A file written from the .blend (its first line names export_cat.py) is left alone unless --force is given, so this never
throws hand edits away (anim_scripts/import_race_parts.py puts the ears and tails into a .blend). Placed from the head in
skin.txt and the cat tail's root in tail.txt, so run it again after the body changes. --view draws each part on the plain
body, from the front, side and back, without the game (there is no hair in it). numpy, and PIL for --view and the images.

Lengths are cells in the game's model space (x the figure's side, y up, z forward). Settings give (out, up, forward) for
an ear or a horn, out being away from the figure's middle, so one setting makes both sides. A pair that differ (one ear
folded) name a setting each: right and left are the figure's own.
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fluffy_tail   # noqa: E402  (its tufts)
import make_horns         # noqa: E402  (its ray_hits and file form)
import make_race_parts as race   # noqa: E402  (read_skin, surface_along, catmull, chain_weights, Mesh)

unit = race.unit

# Ears: `at` the root, as (degrees round from the head's top toward its side, degrees toward its front); `line` the middle
# line from the root; `face` the way the ear's inside faces; `width` the half width at shares along it, as (share, outer
# edge, inner edge); `teeth` (from, to, how far out, how far on) pulls every other rim vertex of the outer (and, with
# `both`, inner) edge out and toward the tip, for shaggy fur or a fin's spines.
RABBIT_LINE = [(0, 0, 0), (0.025, 0.11, -0.005), (0.055, 0.24, -0.01), (0.075, 0.36, 0.0)]
RABBIT_WIDTH = [(0, 0.034, 0.034), (0.2, 0.056, 0.050), (0.5, 0.080, 0.068), (0.72, 0.074, 0.064), (0.9, 0.038, 0.034), (1, 0, 0)]
# The rabbit ears' variants are shape keys on one mesh, so they share its rows, columns and bones (12 rows, 3 to a bone,
# so each joint has a row through it).
UPRIGHT = dict(at=(24, 4), line=RABBIT_LINE, face=(0.3, 0, 1), width=RABBIT_WIDTH, cup=0.022, thick=0.02, rows=12, cols=4, bones=4)
LOVELY_UP = dict(UPRIGHT, at=(27, 4), line=[(0, 0, 0), (0.06, 0.10, 0), (0.12, 0.20, 0.005), (0.175, 0.30, 0.015)],
                 width=[(0, 0.026, 0.026), (0.3, 0.038, 0.034), (0.55, 0.043, 0.038), (0.8, 0.030, 0.028), (1, 0, 0)])
LOVELY_FOLD = dict(UPRIGHT, at=(27, 4), face=(0.35, 0.15, 1), cup=0.014,
                   line=[(0, 0, 0), (0.045, 0.10, 0.005), (0.095, 0.165, 0.02), (0.155, 0.155, 0.045), (0.195, 0.085, 0.065), (0.215, 0.0, 0.075)],
                   width=[(0, 0.028, 0.028), (0.3, 0.046, 0.040), (0.55, 0.050, 0.042), (0.78, 0.040, 0.034), (1, 0, 0)])
DEER = dict(at=(58, -6), line=[(0, 0, 0), (0.07, 0.022, -0.005), (0.15, 0.030, -0.01), (0.235, 0.012, -0.012)],
            face=(0.15, -0.25, 1), width=[(0, 0.022, 0.022), (0.25, 0.046, 0.044), (0.5, 0.056, 0.052), (0.75, 0.040, 0.038), (1, 0, 0)],
            cup=0.026, thick=0.018, rows=8, cols=4, bones=3)
GOBLIN = dict(at=(96, -10), line=[(0, 0, 0), (0.07, 0.045, -0.01), (0.15, 0.10, -0.03), (0.235, 0.185, -0.055)],
              face=(0.2, -0.15, 1), width=[(0, 0.044, 0.044), (0.2, 0.046, 0.046), (0.45, 0.034, 0.036), (0.75, 0.018, 0.018), (1, 0, 0)],
              cup=0.018, thick=0.022, rows=8, cols=4, bones=3)
FIN = dict(at=(92, -8), line=[(0, 0, 0), (0.055, 0.06, -0.015), (0.095, 0.15, -0.035), (0.125, 0.25, -0.06)],
           face=(0.45, 0, 1), width=[(0, 0.036, 0.026), (0.25, 0.040, 0.026), (0.6, 0.026, 0.018), (1, 0, 0)],
           teeth=(0.08, 0.8, 0.044, 0.016), cup=0.010, thick=0.012, rows=9, cols=4, bones=3)

# An entry's `keys` are its variants: each a spec of its own (both, or right and left) with the same rows, columns and bones,
# written as a shape key (`key`/`d` lines, as export_cat.py writes the cat ears' kiiro and maru), which the game applies
# in full for "<file>#<key>" (Source/CatEars.cs, RaceEars) and Blender shows as a key on the mesh.
EARS = {
    'gene_rabbit_ears': dict(title='rabbit ears, tall and upright, with their variants as keys', both=UPRIGHT, keys={
        'shaggy': dict(both=dict(UPRIGHT, teeth=(0.05, 0.75, 0.030, 0.034),
                                 width=[(0, 0.034, 0.034), (0.2, 0.060, 0.048), (0.5, 0.076, 0.062), (0.75, 0.066, 0.054), (0.92, 0.030, 0.026), (1, 0, 0)])),
        'dwarf': dict(both=dict(UPRIGHT, at=(25, 4), line=[(0, 0, 0), (0.012, 0.06, 0), (0.025, 0.125, 0), (0.035, 0.185, 0.005)],
                                width=[(0, 0.038, 0.036), (0.3, 0.056, 0.046), (0.6, 0.060, 0.050), (0.85, 0.048, 0.042), (0.95, 0.030, 0.026), (1, 0, 0)])),
        'lean': dict(both=LOVELY_UP),
        'fold': dict(both=LOVELY_FOLD),
        'fold_right': dict(right=LOVELY_FOLD, left=LOVELY_UP),
        'fold_left': dict(right=LOVELY_UP, left=LOVELY_FOLD),
    }),
    'gene_deer_ears': dict(title='deer ears, with the little deer\'s as a key', both=DEER, keys={
        'small': dict(both=dict(DEER, at=(54, -4), line=[(0, 0, 0), (0.05, 0.028, -0.004), (0.10, 0.044, -0.008), (0.15, 0.048, -0.01)],
                                width=[(0, 0.026, 0.026), (0.3, 0.046, 0.044), (0.6, 0.050, 0.048), (0.85, 0.042, 0.040), (0.95, 0.028, 0.026), (1, 0, 0)])),
    }),
    'gene_goblin_ears': dict(title='long goblin ears', plain=True, both=GOBLIN),
    'gene_merfolk_ears': dict(title="merfolk's fin ears", plain=True, both=FIN),
}

# Tails: `path` from the cat tail's root as (side, up, forward), `radius` the thickness at shares along it, and what is
# added: `tufts` (make_fluffy_tail's settings), `spikes`, `spade`, `scales` (an image). `tip` the share past which the
# vertices are the tip (inner), which the game may colour apart.
POM = dict(path=[(0, 0.012, 0.01), (0, 0.006, -0.05), (0, 0.006, -0.11), (0, 0.012, -0.155)], bones=3, sides=9, rings=7)
LIZARD_RADIUS = [(0, 0.086), (0.12, 0.094), (0.35, 0.080), (0.65, 0.055), (0.88, 0.034), (1, 0)]
LONG_PATH = [(0, 0.02, 0.05), (0, -0.05, -0.06), (0, -0.19, -0.16), (0, -0.33, -0.26), (0.01, -0.44, -0.38), (0.02, -0.48, -0.52),
             (0.02, -0.46, -0.65), (0.01, -0.39, -0.74)]
LONG_RADIUS = [(0, 0.070), (0.1, 0.084), (0.3, 0.076), (0.6, 0.050), (0.85, 0.024), (1, 0)]

TAILS = {
    'gene_rabbit_tail': dict(POM, title="a rabbit's shaggy round tail", radius='ball', ball=0.074,
                             tufts=dict(GAP=0.036, LENGTH=0.044, HALF_WIDTH=0.020, LIFT=26.0, ROOT_BARE=0.2)),
    'gene_rabbit_small_tail': dict(POM, title="a rabbit's small round tail", radius='ball', ball=0.066, lumps=0.09),
    'gene_deer_tail': dict(title="a deer's short tail, flicked up", bones=3, sides=8, rings=8,
                           path=[(0, 0.01, 0.015), (0, 0.0, -0.05), (0, 0.015, -0.115), (0, 0.06, -0.18)],
                           radius=[(0, 0.030), (0.3, 0.046), (0.6, 0.038), (1, 0)],
                           tufts=dict(GAP=0.036, LENGTH=0.046, HALF_WIDTH=0.018, LIFT=14.0, ROOT_BARE=0.3)),
    'gene_lion_tail': dict(title="a lion's tail, thin with a tuft at the end", bones=9, sides=7, rings=20, path='cat', tip=0.80,
                           radius=[(0, 0.026), (0.1, 0.022), (0.5, 0.017), (0.78, 0.016), (0.80, 0.020), (0.86, 0.046), (0.91, 0.048), (1, 0)],
                           tufts=dict(GAP=0.026, LENGTH=0.044, HALF_WIDTH=0.016, LIFT=16.0, ROOT_BARE=0.82, TIP_LONGER=0.2)),
    'gene_devil_tail': dict(title="a thin devil's tail with a spade", plain=True, bones=9, sides=6, rings=18,
                            path=[(0, 0.0, 0.0), (0, -0.07, -0.09), (0, -0.20, -0.16), (0, -0.33, -0.21), (0, -0.40, -0.31), (0, -0.37, -0.42), (0, -0.28, -0.49)],
                            radius=[(0, 0.020), (0.2, 0.016), (1, 0.011)], spade=dict(long=0.13, half=0.066, thick=0.016, barb=0.035)),
    'gene_pig_tail': dict(title="a pig's curly tail", plain=True, bones=2, sides=6, rings=24, joints='axis',
                          path='helix', helix=dict(turns=1.6, radius=0.036, long=0.10, lead=0.035),
                          radius=[(0, 0.016), (0.6, 0.013), (0.95, 0.008), (1, 0.003)]),
    'gene_lizard_tail': dict(title="a lizard's thick smooth tail", plain=True, bones=7, sides=10, rings=14,
                             path=[(0, 0.03, 0.06), (0, -0.04, -0.06), (0, -0.16, -0.18), (0, -0.26, -0.31), (0, -0.32, -0.45), (0, -0.33, -0.55)],
                             radius=LIZARD_RADIUS),
    'gene_lizard_spiked_tail': dict(title="a lizard's tail with spikes along it", plain=True, bones=9, sides=10, rings=18,
                                    path=LONG_PATH, radius=LONG_RADIUS, spikes=dict(count=10, tall=0.066, half=0.026, start=0.10, end=0.86)),
    'gene_snake_tail': dict(title="a snake's tail, scaled", plain=True, bones=9, sides=10, rings=18, path=LONG_PATH,
                            radius=LONG_RADIUS, scales=True),
}

# Only made when named: drafts no gene is drawn as yet. The fluffy fox's huge curled brush (AFU_BA_FluffyFoxTail is drawn
# as Miho's tail, Maru's choice).
DRAFTS = {
    'gene_fox_fluffy_tail': dict(title="a huge curled fox's brush", bones=9, sides=10, rings=18, lumps=0.08,
                                 path=[(0, 0.0, 0.0), (0, -0.03, -0.10), (0, 0.03, -0.24), (0, 0.17, -0.40), (0, 0.38, -0.50), (0, 0.54, -0.46),
                                       (0, 0.58, -0.34), (0, 0.49, -0.26)],
                                 radius=[(0, 0.034), (0.15, 0.065), (0.4, 0.125), (0.65, 0.145), (0.85, 0.095), (1, 0)],
                                 tufts=dict(GAP=0.075, LENGTH=0.085, HALF_WIDTH=0.036, LIFT=14.0, ROOT_BARE=0.12)),
}

# Horns: `at` as an ear's; `line` the middle line from the skin; `radius` at shares along it; `more` further lines from
# places along the first (the share, then a line from there and its radius), for tines.
def arc(points, thick):
    return dict(line=points, radius=thick)


CLAW = [(0, 0.032), (0.35, 0.029), (0.75, 0.016), (1, 0)]
THICK = [(0, 0.040), (0.15, 0.044), (0.5, 0.034), (0.8, 0.018), (1, 0)]
SPIKED = [dict(at=(27, 20), **arc([(0, 0, 0), (0.035, 0.09, -0.005), (0.035, 0.18, -0.02), (0.0, 0.265, -0.05)], CLAW)),
          dict(at=(43, 16), **arc([(0, 0, 0), (0.045, 0.06, 0), (0.06, 0.12, -0.01), (0.048, 0.175, -0.025)], [(0, 0.024), (0.5, 0.019), (1, 0)]))]
HORNS = {
    'spiked': dict(title='spiked claws on both sides', both=SPIKED),
    'spiked_right': dict(title='spiked claws on the right', right=SPIKED, left=[]),
    # The demon horns' shapes are keys on one mesh (`keys` as the ears'), so all have the same rings.
    'demon': dict(title='demon horns curving up, with their other shapes as keys', both=[
        dict(at=(33, 24), rings=12, **arc([(0, 0, 0), (0.065, 0.055, 0.015), (0.095, 0.14, 0.01), (0.07, 0.225, -0.01)], THICK))], keys={
        'back': dict(both=[dict(at=(30, 24), rings=12, **arc(
            [(0, 0, 0), (0.035, 0.075, 0.0), (0.055, 0.115, -0.075), (0.065, 0.11, -0.165), (0.07, 0.135, -0.25)], THICK))]),
        'ram': dict(both=[dict(at=(44, 10), rings=12, **arc(
            [(0, 0, 0), (0.06, 0.06, -0.015), (0.10, 0.055, -0.085), (0.12, -0.02, -0.125), (0.135, -0.09, -0.085), (0.15, -0.10, -0.01), (0.165, -0.055, 0.035)],
            [(0, 0.044), (0.3, 0.044), (0.65, 0.033), (0.88, 0.018), (1, 0)]))]),
        'sickle': dict(both=[dict(at=(30, 24), rings=12, **arc(
            [(0, 0, 0), (0.02, 0.075, 0.005), (0.065, 0.14, 0.0), (0.135, 0.165, -0.01), (0.21, 0.145, -0.02)], [(0, 0.034), (0.4, 0.030), (0.75, 0.017), (1, 0)]))]),
        'young': dict(both=[dict(at=(33, 24), rings=12, **arc(
            [(0, 0, 0), (0.03, 0.045, 0.008), (0.036, 0.09, 0.004), (0.02, 0.125, 0)], [(0, 0.038), (0.4, 0.036), (1, 0)]))]),
    }),
    'antlers': dict(title="a deer's antlers", both=[
        dict(at=(30, 8), **arc([(0, 0, 0), (0.075, 0.075, -0.01), (0.135, 0.17, -0.015), (0.125, 0.28, -0.01), (0.095, 0.36, 0.0)],
                               [(0, 0.026), (0.4, 0.021), (0.8, 0.013), (1, 0)]),
             more=[(0.30, [(0, 0, 0), (0.005, 0.045, 0.03), (-0.015, 0.095, 0.045)], [(0, 0.015), (0.5, 0.012), (1, 0)]),
                   (0.52, [(0, 0, 0), (0.05, 0.045, 0.0), (0.07, 0.11, 0.005)], [(0, 0.015), (0.5, 0.012), (1, 0)]),
                   (0.72, [(0, 0, 0), (0.045, 0.045, 0.0), (0.06, 0.10, 0.005)], [(0, 0.013), (0.5, 0.010), (1, 0)])])]),
    'antlers_small': dict(title="a little deer's rounded antlers", both=[
        dict(at=(30, 8), **arc([(0, 0, 0), (0.035, 0.06, 0), (0.055, 0.115, 0), (0.05, 0.16, 0)], [(0, 0.024), (0.7, 0.025), (0.92, 0.019), (1, 0)]),
             more=[(0.5, [(0, 0, 0), (0.045, 0.02, 0.0), (0.085, 0.05, 0)], [(0, 0.020), (0.65, 0.022), (0.92, 0.016), (1, 0)])])]),
}
HORN_SIDES, HORN_RINGS, HORN_SINK = 7, 8, 0.03


def line_at(points, count):
    """A smooth line through the points, as count + 1 places evenly along it."""
    pts = [np.array(p, float) for p in points]
    fine = np.array([race.catmull(pts, k / 300) for k in range(301)])
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))]
    want = np.linspace(0, run[-1], count + 1)
    return np.stack([np.interp(want, run, fine[:, k]) for k in range(3)], axis=1)


def frames(line, first):
    """The way along at each place and a side carried along the line without twisting, from a first side."""
    out, side = [], np.array(first, float)
    for k in range(len(line)):
        way = unit(line[min(k + 1, len(line) - 1)] - line[max(k - 1, 0)])
        side = side - way * (side @ way)
        if np.linalg.norm(side) < 1e-4:
            side = np.cross(way, [0.3, 0.5, 0.8])
        side = unit(side)
        out.append((way, side, np.cross(way, side)))
    return out


def root_on_head(at, verts, tris, centre):
    """The place on the right of the head, and the way out to it, for an `at` setting."""
    a, f = math.radians(at[0]), math.radians(at[1])
    way = unit(np.array([math.sin(a) * math.cos(f), math.cos(a) * math.cos(f), math.sin(f)]))
    hits = make_horns.ray_hits(centre, way, verts, tris)
    if len(hits) == 0:
        raise SystemExit('no skin at %s' % (at,))
    return centre + way * hits.max(), way


# Ears ---------------------------------------------------------------------------------------------------------------

def sheet_ear(m, s, sx, name, head, plain=False):
    """One ear as a cupped sheet with a back, meeting at the rim, along its line; its whole front is the inside (inner).
    Made as the right one and mirrored for the left (sx -1). Returns its joints."""
    root, way = root_on_head(s['at'], *head)
    start = root - way * 0.012
    rows, cols, bones = s['rows'], s['cols'], s['bones']
    line = start + line_at(s['line'], rows)
    face = unit(np.array(s['face'], float))
    flip = np.array([sx, 1.0, 1.0])
    shares = [w[0] for w in s['width']]
    teeth = s.get('teeth')
    grid, across_at, face_at = {}, [], []
    for i in range(rows + 1):
        v = i / rows
        along = unit(line[min(i + 1, rows)] - line[max(i - 1, 0)])
        front = unit(face - along * (face @ along))
        across = np.cross(along, front)          # away from the head, on the right
        across_at.append(across)
        face_at.append(front)
        outer, inner = (np.interp(v, shares, [w[k] for w in s['width']]) for k in (1, 2))
        ws = [(name, b, w) for b, w in race.chain_weights(v, bones)]
        if outer < 1e-6:
            k = m.add(line[i] * flip, ws, True)
            for j in range(cols + 1):
                grid[i, j, 0] = grid[i, j, 1] = k
            continue
        for j in range(cols + 1):
            u = -1 + 2 * j / cols
            spread = u * (outer if u > 0 else inner)
            push = np.zeros(3)
            if teeth and i % 2 == 1 and teeth[0] <= v <= teeth[1] and (j == cols or (j == 0 and s.get('both'))):
                # Uneven, biggest low down on the outer edge, so it reads as locks of fur or spines and not as a saw.
                big = (1.35 - 0.8 * v) * (1.0 if i % 4 == 1 else 0.6) * (1.0 if j else 0.6)
                push = (across * (teeth[2] * (1 if j else -1)) + along * teeth[3]) * big
            dish = -s['cup'] * (1 - u * u) * math.sin(math.pi * min(1.0, v + 0.12)) ** 0.7 if v < 0.88 else -s['cup'] * 0.4 * (1 - u * u)
            place = line[i] + across * spread + front * dish + push
            # Bare skin's inside leaves out the rim, which the back shares, or the back's edge would take the lining's colour.
            grid[i, j, 0] = m.add(place * flip, ws, not plain or j not in (0, cols))
            if j in (0, cols):
                grid[i, j, 1] = grid[i, j, 0]
            else:
                grid[i, j, 1] = m.add((place - front * s['thick'] * (1 - u * u) * (1 - 0.5 * v)) * flip, ws)
    for i in range(rows):
        for j in range(cols):
            for back in (0, 1):
                a, b, c, d = grid[i, j, back], grid[i, j + 1, back], grid[i + 1, j + 1, back], grid[i + 1, j, back]
                out = (face_at[i] if not back else -face_at[i]) * flip
                m.tri(a, b, c, out)
                m.tri(a, c, d, out)
    for j in range(cols):      # the open root, in the head
        a, b, c, d = grid[0, j, 0], grid[0, j + 1, 0], grid[0, j + 1, 1], grid[0, j, 1]
        down = (line[0] - line[1]) * flip
        m.tri(a, b, c, down)
        m.tri(a, c, d, down)
    return (start + line_at(s['line'], bones)) * flip


def ear_pair(spec, head, plain):
    m = race.Mesh()
    joints = {}
    bones = [spec.get('both', spec.get(k))['bones'] for k in (('both',) if 'both' in spec else ('right', 'left'))]
    if len(set(bones)) > 1:
        raise SystemExit('the two ears have different numbers of bones')
    for sx, name, side in ((-1, 'L', 'left'), (1, 'R', 'right')):
        joints[name] = sheet_ear(m, spec['both'] if 'both' in spec else spec[side], sx, name, head, plain)
    return m, joints


def key_lines(f, name, base, keyed):
    """A shape key as export_cat.py writes one: its name, then each vertex it moves."""
    base, keyed = np.asarray(base), np.asarray(keyed)
    if base.shape != keyed.shape:
        raise SystemExit('key %s: %d vertices, not the base\'s %d (its rows, columns and bones must be the same)' % (name, len(keyed), len(base)))
    f.write('key %s\n' % name)
    for i, d in enumerate(keyed - base):
        if np.linalg.norm(d) > 1e-6:
            f.write('d %d %.5f %.5f %.5f\n' % ((i,) + tuple(d)))


def write_ears(path, spec, head):
    m, joints = ear_pair(spec, head, spec.get('plain', False))
    with open(path, 'w') as f:
        f.write("# M3AT: %s, made by anim_scripts/make_gene_parts.py (in the form of export_cat.py's ears).\n" % spec['title'])
        if spec.get('plain'):
            f.write('plain\n')
        for p in m.v:
            f.write('v %.5f %.5f %.5f\n' % tuple(p))
        for t in m.f:
            f.write('f %d %d %d\n' % tuple(t))
        for name in ('L', 'R'):
            for b, p in enumerate(joints[name]):
                f.write('ear %s %d %.5f %.5f %.5f\n' % ((name, b) + tuple(p)))
        for i, ws in enumerate(m.w):
            f.write('ew %d %s\n' % (i, ' '.join('%s %d %.5f' % w for w in ws)))
        f.write('inner %s\n' % ' '.join(str(i) for i in sorted(m.inner)))
        for key, kspec in spec.get('keys', {}).items():
            key_lines(f, key, m.v, ear_pair(kspec, head, spec.get('plain', False))[0].v)
    print('EARS %s: %d vertices, %d triangles%s' % (os.path.basename(path), len(m.v), len(m.f),
                                                  ', keys ' + ', '.join(spec['keys']) if spec.get('keys') else ''))
    return np.array(m.v), np.array(m.f)


# Tubes: tails and horns ---------------------------------------------------------------------------------------------

def tube(m, line, radius, sides, weights, lumps=0.0, seam=False, seed=7, inner=None, first=(1.0, 0.0, 0.0)):
    """A capped tube along a line, its vertices' weights(share) and inner(share). seam: the first side's vertices are
    there twice (the underside, for a texture). Returns each ring's vertices and their (round, along) places."""
    rng = np.random.default_rng(seed)
    n = len(line) - 1
    rings, places = [], {}
    fr = frames(line, first)
    for i in range(n + 1):
        t = i / n
        r = radius(t)
        way, a, b = fr[i]
        tip = inner is not None and inner(t)
        count = sides + (1 if seam else 0)
        if r < 1e-6:
            k = m.add(line[i], weights(t), tip)
            places[k] = (0.5, t)
            rings.append([k] * count)
            continue
        ids = []
        lump = [1 + lumps * (rng.random() * 2 - 1) for _ in range(sides)]
        for j in range(count):
            ang = 2 * math.pi * j / sides
            k = m.add(line[i] + (a * math.cos(ang) + b * math.sin(ang)) * r * lump[j % sides], weights(t), tip)
            places[k] = (j / sides, t)
            ids.append(k)
        rings.append(ids)
    count = len(rings[0])
    for i in range(n):
        mid = (line[i] + line[i + 1]) / 2
        for j in range(count if not seam else count - 1):
            a, b = rings[i][j], rings[i][(j + 1) % count]
            c, d = rings[i + 1][(j + 1) % count], rings[i + 1][j]
            out = (m.v[a] + m.v[b] + m.v[c] + m.v[d]) / 4 - mid
            m.tri(a, b, c, out)
            m.tri(a, c, d, out)
    for end, way in ((0, line[0] - line[1]), (n, line[n] - line[n - 1])):
        if len(set(rings[end])) < 3:
            continue
        t = end / n
        cap = m.add(line[end] + unit(way) * radius(t) * 0.3, weights(t), inner is not None and inner(t))
        places[cap] = (0.5, t)
        for j in range(count if not seam else count - 1):
            m.tri(cap, rings[end][j], rings[end][(j + 1) % count], unit(way))
    return rings, places


def helix(s):
    """A pig's tail: a short lead back, then turns round an axis going back, tightening to the tip."""
    pts = [(0.0, 0.0, 0.01)]
    for k in range(41):
        t = k / 40
        a = 2 * math.pi * s['turns'] * t
        r = s['radius'] * (1 - 0.35 * t)
        pts.append((r * math.sin(a), r * (1 - math.cos(a)) - 0.01, -s['lead'] - s['long'] * t))
    return pts


def write_tail(path, spec, root, folder):
    rings, sides, bones = spec['rings'], spec['sides'], spec['bones']
    if spec['path'] == 'cat':
        _, _, joints, _ = make_fluffy_tail.read(os.path.join(folder, 'tail.txt'))
        line = line_at(joints, rings)
    else:
        line = root + line_at(helix(spec['helix']) if spec['path'] == 'helix' else spec['path'], rings)
    if spec['radius'] == 'ball':
        ball = spec['ball']

        def radius(t):
            return 0.0 if t >= 1 else max(ball * math.sqrt(max(0.0, 1 - (2 * t - 1) ** 2)), 0.03 * (1 - t))
    else:
        def radius(t):
            return race.radius_at(spec['radius'], t)
    m = race.Mesh()
    tip = spec.get('tip')
    scaled = spec.get('scales', False)
    if spec.get('joints') == 'axis':
        joints = np.array([line[0] + (line[-1] - line[0]) * k / bones for k in range(bones + 1)])
    else:
        joints = line_at(list(line), bones)
    ids, places = tube(m, line, radius, sides, lambda t: race.chain_weights(t, bones), spec.get('lumps', 0.0), scaled,
                       inner=None if tip is None else (lambda t: t >= tip),
                       first=(1.0, 0.0, 0.0) if not scaled else (0.0, -1.0, 0.0))
    fr = frames(line, (1.0, 0.0, 0.0))
    if 'spade' in spec:
        sp = spec['spade']
        end, (way, side, other) = line[-1], fr[-1]
        w = race.chain_weights(1.0, bones)
        barbs = [m.add(end + side * sp['half'] * k - way * sp['barb'], w) for k in (-1, 1)]
        notch = [m.add(end + side * 0.010 * k, w) for k in (-1, 1)]
        point = m.add(end + way * sp['long'] * 0.8, w)
        for k in (-1, 1):
            mid = m.add(end + way * sp['long'] * 0.2 + other * sp['thick'] * k, w)
            for a, b in ((barbs[0], point), (point, barbs[1]), (barbs[1], notch[1]), (notch[1], notch[0]), (notch[0], barbs[0])):
                m.tri(mid, a, b, other * k)
    if 'spikes' in spec:
        sp = spec['spikes']
        for k in range(sp['count']):
            t = sp['start'] + (sp['end'] - sp['start']) * k / (sp['count'] - 1)
            at = np.array([np.interp(t, np.linspace(0, 1, rings + 1), line[:, c]) for c in range(3)])
            way = fr[int(round(t * rings))][0]
            up = unit(np.array([0.0, 1.0, 0.0]) - way * way[1])      # off the top, as the tail turns
            across = np.cross(way, up)
            size = 1 - 0.5 * t
            base, w = at + up * (radius(t) - 0.010), race.chain_weights(t, bones)
            corners = [base - way * sp['half'] * 1.2 * size, base + across * sp['half'] * 0.7 * size,
                       base + way * sp['half'] * 1.2 * size, base - across * sp['half'] * 0.7 * size]
            c = [m.add(p, w, True) for p in corners]
            top = m.add(base + up * (sp['tall'] * size + 0.010) + way * 0.022 * size, w, True)
            for j in range(4):
                a, b = c[j], c[(j + 1) % 4]
                m.tri(a, b, top, (m.v[a] + m.v[b]) / 2 - base + up * 0.004)
    verts, tris, weights = np.array(m.v), [list(t) for t in m.f], list(m.w)
    inner = set(m.inner)
    if 'tufts' in spec:
        mk = make_fluffy_tail
        want = dict(THIN=1.0, ROOT_LEAST=0.0, TIP_BARE=0.97, TIP_LONGER=0.3)
        want.update(spec['tufts'])
        saved = {k: getattr(mk, k) for k in want}
        try:
            for k, x in want.items():
                setattr(mk, k, x)
            before = len(verts)
            verts, tris, weights, count = mk.build(verts, np.array(tris), joints, weights)
        finally:
            for k, x in saved.items():
                setattr(mk, k, x)
        if tip is not None:
            inner |= set(range(before, len(verts)))      # every tuft of such a tail is on its tip
    texture = None
    if scaled:
        texture = os.path.basename(path)[:-4] + '.png'
        snake_scales(os.path.join(os.path.dirname(path), texture))
    with open(path, 'w') as f:
        f.write("# M3AT: %s, made by anim_scripts/make_gene_parts.py (in the form of export_cat.py's tail).\n" % spec['title'])
        if spec.get('plain'):
            f.write('plain\n')
        if texture:
            f.write('texture %s\n' % texture)
        for p in verts:
            f.write('v %.5f %.5f %.5f\n' % tuple(p))
        if texture:
            for k in range(len(verts)):
                f.write('t %.5f %.5f\n' % places[k])
        for t in tris:
            f.write('f %d %d %d\n' % tuple(t))
        for b, p in enumerate(joints):
            f.write('tail %d %.5f %.5f %.5f\n' % ((b,) + tuple(p)))
        for i, ws in enumerate(weights):
            f.write('tw %d %s\n' % (i, ' '.join('%d %.5f' % tuple(w) for w in ws)))
        if inner:
            f.write('inner %s\n' % ' '.join(str(i) for i in sorted(inner)))
    print('TAIL %s: %d vertices, %d triangles' % (os.path.basename(path), len(verts), len(tris)))
    return verts, np.array(tris)


def snake_scales(path):
    """The snake's markings: darker rounded blotches in rows round the tail, smaller toward its tip, on white (the game
    multiplies it by the skin's colour). Round the tail by along it; the seam is on the underside, left pale as a belly."""
    from PIL import Image
    w, h = 256, 1024
    y, x = np.mgrid[0:h, 0:w]
    u, v = (x + 0.5) / w, 1 - (y + 0.5) / h      # v 0 at the root
    rows, cols = 22, 7
    shade = np.ones((h, w))
    row = np.floor(v * rows)
    for dr in (-1, 0, 1):
        r = row + dr
        shift = (r % 2) * 0.5
        cell = np.floor(u * cols - shift + 0.5)
        mid_u = (cell + shift) / cols
        mid_v = (r + 0.5) / rows
        wobble = np.sin(r * 12.9 + (cell % cols) * 78.2) * 43758.5453
        wobble = wobble - np.floor(wobble)
        size = 0.30 + 0.12 * wobble
        d = np.hypot((u - mid_u) * cols / 1.15, (v - mid_v) * rows / 1.5)
        shade = np.minimum(shade, 1 - 0.34 * np.clip((size + 0.05 - d) / 0.08, 0, 1))
    belly = np.clip((np.abs(u - 0.5) - 0.34) / 0.08, 0, 1)
    shade = shade + (1 - shade) * belly
    rgb = np.stack([shade, 1 - (1 - shade) * 1.08, 1 - (1 - shade) * 1.12], axis=2)
    a = np.dstack([rgb, np.ones((h, w))])
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGBA').save(path)


def horn_parts(spec, head):
    parts = []
    for sx, side in ((1, 'right'), (-1, 'left')):
        for s in spec['both'] if 'both' in spec else spec[side]:
            m = race.Mesh()
            flip = np.array([sx, 1.0, 1.0])
            root, way = root_on_head(s['at'], *head)
            line = np.vstack([root - way * HORN_SINK, root + line_at(s['line'], s.get('rings', HORN_RINGS))])
            run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
            run = run / run[-1]

            def radius(t, line=line, run=run, s=s):      # by the share along, from the skin
                at = np.interp(t, np.linspace(0, 1, len(line)), run)
                return race.radius_at(s['radius'], max(0.0, (at - run[1]) / (1 - run[1])))
            rings, _ = tube(m, line * flip, radius, HORN_SIDES, lambda t: [(0, 1.0)])
            dark = sorted(set(k for r in rings[:2] for k in r))
            for share, points, thick in s.get('more', ()):
                base = np.array([np.interp(share, run, line[:, c]) for c in range(3)])
                tine = base + line_at(points, 5)
                tube(m, tine * flip, lambda t, thick=thick: race.radius_at(thick, t), 5, lambda t: [(0, 1.0)])
            parts.append((root * flip, None, np.array(m.v), m.f, dark))
    return parts


def write_horns(path, spec, head):
    parts = horn_parts(spec, head)
    make_horns.write_horns(path, spec['title'], parts)
    text = open(path).read().split('\n', 1)
    with open(path, 'w') as f:
        f.write('# M3AT: %s, made by anim_scripts/make_gene_parts.py (in the form of make_horns.py\'s).\n%s' % (spec['title'], text[1]))
        base = np.concatenate([p[2] for p in parts])
        for key, kspec in spec.get('keys', {}).items():
            key_lines(f, key, base, np.concatenate([p[2] for p in horn_parts(kspec, head)]))
    verts = np.concatenate([p[2] for p in parts])
    tris, first = [], 0
    for p in parts:
        tris += [(first + a, first + b, first + c) for a, b, c in p[3]]
        first += len(p[2])
    print('HORNS %s: %d vertices, %d triangles%s' % (os.path.basename(path), len(verts), len(tris),
                                                   ', keys ' + ', '.join(spec['keys']) if spec.get('keys') else ''))
    return verts, np.array(tris)


# A picture without the game -----------------------------------------------------------------------------------------

def draw(meshes, yaw, low, high, size=(260, 300)):
    """Flat shaded meshes ((vertices, triangles, colour) each) from a way round, nearest in front."""
    a = math.radians(yaw)
    right, toward = np.array([math.cos(a), 0, -math.sin(a)]), np.array([math.sin(a), 0, math.cos(a)])
    w, h = size
    img, deep = np.full((h, w, 3), 0.80), np.full((h, w), -1e9)
    scale = h / (high - low)
    light = unit(right * -0.4 + np.array([0, 0.7, 0]) + toward * 0.7)
    for verts, tris, colour in meshes:
        px = verts @ right * scale + w / 2
        py = (high - verts[:, 1]) * scale
        pz = verts @ toward
        n = np.cross(verts[tris[:, 1]] - verts[tris[:, 0]], verts[tris[:, 2]] - verts[tris[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        for t, nn in zip(tris, n):
            x, y, z = px[t], py[t], pz[t]
            x0, x1 = max(int(x.min()), 0), min(int(x.max()) + 2, w)
            y0, y1 = max(int(y.min()), 0), min(int(y.max()) + 2, h)
            area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
            if x0 >= x1 or y0 >= y1 or abs(area) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            b = ((gx - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (gy - y[0])) / area
            c = ((x[1] - x[0]) * (gy - y[0]) - (gx - x[0]) * (y[1] - y[0])) / area
            z_at = z[0] + b * (z[1] - z[0]) + c * (z[2] - z[0])
            hit = (b >= 0) & (c >= 0) & (b + c <= 1) & (z_at > deep[y0:y1, x0:x1])
            facing = nn if nn @ toward > 0 else -nn
            deep[y0:y1, x0:x1][hit] = z_at[hit]
            img[y0:y1, x0:x1][hit] = np.array(colour) * (0.45 + 0.55 * max(0.0, facing @ light))
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)


def keys_in(path):
    """A file's shape keys: {name: {vertex: move}}."""
    keys, now = {}, None
    for line in open(path):
        p = line.split()
        if p and p[0] == 'key':
            now = keys[p[1]] = {}
        elif p and p[0] == 'd' and now is not None:
            now[int(p[1])] = np.array([float(x) for x in p[2:5]])
    return keys


def view(path, made, body):
    from PIL import Image, ImageDraw
    cols = 3
    sheet = Image.new('RGB', (cols * 800, ((len(made) + cols - 1) // cols) * 330), (30, 30, 34))
    pen = ImageDraw.Draw(sheet)
    for k, (name, verts, tris) in enumerate(made):
        x, y = (k % cols) * 800, (k // cols) * 330
        tail = name.split('#')[0].endswith('_tail')
        low, high = (-0.05, 1.4) if tail else (0.75, 1.75)
        for j, yaw in enumerate((0, 90, 180) if not tail else (135, 90, 180)):
            meshes = [(body[0], body[1], (0.93, 0.78, 0.68)), (verts, tris, (0.50, 0.33, 0.22))]
            sheet.paste(Image.fromarray(draw(meshes, yaw, low, high)), (x + j * 264, y + 24))
        pen.text((x + 6, y + 6), name, fill=(255, 255, 255))
    sheet.save(path)
    print('VIEW ' + path)


def main():
    args = sys.argv[1:]
    given = {}
    for name in ('--out', '--view'):
        if name in args:
            k = args.index(name)
            given[name] = args[k + 1]
            del args[k:k + 2]
    force = '--force' in args
    args = [a for a in args if a != '--force']
    if not args:
        raise SystemExit(__doc__)
    folder, wanted = args[0], set(args[1:])
    out = given.get('--out', folder)
    body = make_horns.read_head(os.path.join(folder, 'skin.txt'))
    root = race.tail_root(os.path.join(folder, 'tail.txt'))
    # The head alone for the roots: a line out from its middle can't end on a raised arm or the body.
    head_verts, _ = race.read_skin(os.path.join(folder, 'skin.txt'))
    low = head_verts.min(axis=0)[1]
    head = (body[0], body[1][(body[0][body[1]][:, :, 1] >= low - 1e-6).all(axis=1)], body[2])
    made = []
    known = set(EARS) | set(TAILS) | set(DRAFTS) | set('horns_' + n for n in HORNS)
    if wanted - known:
        raise SystemExit('no part ' + ', '.join(sorted(wanted - known)))
    for name in list(EARS) + list(TAILS) + list(DRAFTS) + ['horns_' + n for n in HORNS]:
        if name not in (wanted or known - set(DRAFTS)):
            continue
        path = os.path.join(out, name + '.txt')
        if not force and os.path.exists(path) and '(anim_scripts/export_cat.py)' in open(path).readline():
            print('KEPT %s: written from the .blend (edit it there, or --force)' % name)
            continue
        if name in EARS:
            v, f = write_ears(path, EARS[name], head)
        elif name in TAILS or name in DRAFTS:
            v, f = write_tail(path, TAILS.get(name) or DRAFTS[name], root, folder)
        else:
            v, f = write_horns(path, HORNS[name[6:]], head)
        made.append((name, v, f))
        for key, moves in keys_in(path).items():   # each key in full, for --view
            kv = np.array(v, float)
            for i, d in moves.items():
                kv[i] += d
            made.append((name + '#' + key, kv, f))
    if '--view' in given:
        view(given['--view'], made, body)


if __name__ == '__main__':
    main()
