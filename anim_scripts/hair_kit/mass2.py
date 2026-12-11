"""The low-poly mass (mass.py) with the night of 2026-12-09's additions, each behind a switch so mass.py's output stays
the "before" (dev_notes/hair.md, the kit's "Night of 2026-12-09/10" part).

    python3 anim_scripts/hair_kit/mass2.py <build folder> <out folder> <style> [...]
    MASS2_OFF=fit,...   turns additions off (names below); unset, trim, bake, cheek and flow are off (tried, worse or
                        unfinished); MASS2_OFF='' turns every one on

Additions:
- backfix: the back sprite read the right way round (kit.BACK_FIXED; asymmetric styles' backs were swapped).
- bound: the lock plan's sides bounded by the front and back sprites (plan2.py; one-sided styles).
- under: an under-layer just inside the mass so no slit shows the scalp (under.py).
- fit: the finished mesh stretched so its silhouette in each sprite matches the art's outline (fit.py).
- arttails: tails, drills and braids from the art's hair the mesh doesn't cover (arttails.py).
- cheek: from the eyes to the chin nothing in front of the side sprite's front edge (fit.fit_cheek).
- below: under the chin, each row's span of hanging hair moved and scaled onto the art's (fit.fit_below).
- spikes: points standing up and out where the art's outline over the head peaks past the mesh (spikes.py).
- bake: the art's shading and colours baked onto the strips, a texture tile each (bake.py).
- wind: every face wound to agree with its normals (tubes were shaded as back faces).
- flow: the strips' paths round the head bent along the art's inner lines (flow.py).
- comb: each strip's upper lines drawn again along the art's lines, from its notch back to its source (comb.py).
- parting: where the hair parts found by parting.py (lines from the main mass's top edge, under knots and bows;
  77% right on the mod styles marked by eye against mass.Source's 46%: partscore.py).
- trim: faces every view that sees them says have no hair taken out (fit.trim; Mohawk's sides).
"""
import json, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K
if 'backfix' not in set(filter(None, os.environ.get('MASS2_OFF', 'trim,bake,cheek,flow').split(','))):
    K.BACK_FIXED = True   # the back sprite read as HairBuilder does (kit.BACK_FIXED)
import mass as M
import fit as FIT
import score as S
import arttails as AT
import plan2 as P2
import under as U
import spikes as SP
import bake as BK
import flow as FL
import comb as CB
import parting as PT

PLAIN_TRACE = M.trace

OFF = set(filter(None, os.environ.get('MASS2_OFF', 'trim,bake,cheek,flow').split(',')))


def on(name):
    return name not in OFF


def make(src, dst, style, head, tex, fr):
    hull = os.path.join(src, style + '.full.txt')
    if not os.path.exists(hull):
        print('MASS2 %s: no hull' % style)
        return
    hv, hf, keys = K.read_hair(hull)
    spp = os.path.join(src, 'sprites', style)
    sp = K.Sprites(spp, fr) if os.path.exists(spp + '_south.rgba') else None
    if sp is not None and on('bound'):
        sp.ring_bound = P2.ring_bound(sp, fr)
    kit = K.Kit(head, hv, hf, sp)
    kit.cap(False)
    plan = sp.lock_plan(head) if sp else []
    if not plan:
        print('MASS2 %s: no plan from the art' % style)
        return
    kit.lock_spines()
    found, cen, area, d_head = K.find_pieces(kit)
    if found:
        gone = np.zeros(len(hf), bool)
        for _, piece, _, _ in found:
            gone[piece] = True
        cover = kit.cap_r[3]
        kit.htri = hv[hf[~gone]]
        kit.cap(False, cover)
    source = PT.find(head, sp, fr) if on('parting') else M.Source(head, sp, fr)
    if on('flow') and sp is not None:
        FL.install(sp, fr, head)   # strips' paths follow the art's inner lines (flow.py)
    else:
        M.trace = PLAIN_TRACE
    mass = M.Mass(kit, source)
    # Each strip's vertices and faces, for the bake.
    strips = []
    plain_add = kit.add
    def add(v, n, uv, f):
        strips.append((len(kit.verts), len(v), len(kit.faces), len(f)))
        plain_add(v, n, uv, f)
    kit.add = add
    mass.build(plan)
    kit.add = plain_add
    if on('comb') and sp is not None:
        strip_parts = [q for q in kit.parts if q['part'] == 'strip']
        CB.comb(kit, FL.FIELD if on('flow') else FL.Field(sp, fr, head), fr,
                [(a, n_, p['across']) for (a, n_, _, _), p in zip(strips, strip_parts)])
    kit.htri = hv[hf]
    if on('under'):
        line = None
        if source.kind == 'part':
            # Under the parting, front to back, always (its two sides lean away from it: a slit).
            line = [M.unit(source.front * (1 - t) + source.back * t) for t in np.linspace(0, 1, 16)]
        U.build(kit, line)
    if not on('under'):   # the under-layer covers the top too: no coarse cap with it
        saved = kit.cap_r
        kit.cap(True, None, grid=M.CAP_GRID, inset=M.CAP_INSET)
        kit.cap_r = saved
    K.TAIL_LOCKS, K.RING_STEP = M.TAIL_LOCKS, M.TAIL_RING_STEP
    K.tails(kit, found, cen, area, d_head)
    if on('arttails') and sp is not None:
        AT.build(kit, fr, S.art(spp), np.array(kit.verts), np.array(kit.faces))
    if on('fit'):
        art = S.art(spp)
        V0 = np.array(kit.verts)
        V1 = FIT.fit(fr, head, V0, np.array(kit.faces), art)
        # Normals: as the stretch moves them (inverse of each place's stretch, roughly per axis).
        s = np.where(np.abs(V0 - head.c) > 1e-4, (V1 - head.c) / np.where(np.abs(V0 - head.c) > 1e-4, V0 - head.c, 1), 1.0)
        s = np.clip(s, 0.5, 2.0)
        N = np.array(kit.norms) / s
        N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
        kit.verts = [tuple(p) for p in V1]
        kit.norms = [tuple(n) for n in N]
    if on('cheek') and sp is not None:
        kit.verts = [tuple(p) for p in FIT.fit_cheek(fr, head, np.array(kit.verts), np.array(kit.faces), S.art(spp))]
    if on('below') and sp is not None:
        kit.verts = [tuple(p) for p in FIT.fit_below(fr, head, np.array(kit.verts), np.array(kit.faces), S.art(spp))]
    if on('spikes') and sp is not None:
        SP.build(kit, fr, S.art(spp))
    if on('trim'):
        art = S.art(spp)
        keepf = FIT.trim(fr, head, np.array(kit.verts), np.array(kit.faces), art)
        compact(kit, keepf)
    if on('wind'):
        wind(kit)
    out = os.path.join(dst, style)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img = tex
    if on('bake') and sp is not None:
        img, n = BK.bake(kit, fr, spp, tex, strips)
    K.write(out + '.txt', kit, hv, keys, style)
    Image.fromarray(img, 'RGBA').save(out + '.png')
    json.dump({'style': style, 'source': source.kind, 'part_x': source.part_x, 'seam': getattr(source, 'seam', False),
               'off': sorted(OFF), 'parts': kit.parts,
               # Each strip's vertices (first, count, lines across), for pictures of its paths (paths.py).
               'strips': [[a, n, p['across']] for (a, n, _, _), p in zip(strips, [q for q in kit.parts if q['part'] == 'strip'])]}, open(out + '.kit.json', 'w'), indent=1, default=float)
    print('MASS2 %s: %s, %d triangles' % (style, source.kind, len(kit.faces)))


def wind(kit):
    """Every face wound to agree with its vertices' normals (the game and Blender shade a face seen from its back as
    a back face: tails' tubes came out dark)."""
    V = np.array(kit.verts)
    N = np.array(kit.norms)
    F = np.array(kit.faces)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    flip = (fn * N[F].sum(1)).sum(1) < 0
    F[flip] = F[flip][:, [0, 2, 1]]
    kit.faces = [tuple(int(x) for x in f) for f in F]


def compact(kit, keepf):
    """Only the faces keepf says, and the vertices they use."""
    F = np.array(kit.faces)[keepf]
    used = np.unique(F.ravel())
    remap = -np.ones(len(kit.verts), int)
    remap[used] = np.arange(len(used))
    kit.verts = [kit.verts[i] for i in used]
    kit.norms = [kit.norms[i] for i in used]
    kit.uvs = [kit.uvs[i] for i in used]
    kit.faces = [tuple(int(x) for x in remap[f]) for f in F]


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    src, dst, styles = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(dst, exist_ok=True)
    fr = K.read_frame(os.path.join(src, 'frame.txt'))
    head = K.Head(fr)
    tex = K.texture()
    for style in styles:
        try:
            make(src, dst, style, head, tex, fr)
        except Exception as e:
            import traceback
            print('MASS2 %s failed: %s' % (style, e))
            traceback.print_exc()


if __name__ == '__main__':
    main()
