"""Carries a rebuilt garment's new shape into the installed (textured) .glb of it, keeping everything else.

The installed coats carry an image on UVs of their own and seams split for it (more vertices than the build), so a rebuild
can't simply be copied over them. When a builder change only moves vertices (same vertices, same order, as a fix to
make_duster.py's skirt does), each installed vertex is matched by place to the old build's, and takes the new build's
place, normal and body-key offsets. UVs, image, weights, triangles and everything else in the file stay as they were.

  python3 anim_scripts/loop_garments/carry_shape.py <old build folder> <new build folder> <installed folder> <out folder> <garment ...>

Stops if an installed vertex is further than MATCH from every old-build vertex, or the builds' vertex counts differ.
Numpy only (glb_edit's reading and writing)."""
import os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from glb_edit import Prim, read_glb, write

MATCH = 1e-3   # rig units: an installed vertex this near an old-build vertex is that vertex (they agree to about 1e-5)


def prim_of(path):
    j, binary = read_glb(path)
    assert len(j['meshes']) == 1 and len(j['meshes'][0]['primitives']) == 1, path + ': one mesh of one primitive expected'
    return j, binary, Prim(j, binary, 0, j['meshes'][0]['primitives'][0])


def main(old_dir, new_dir, inst_dir, out_dir, names):
    os.makedirs(out_dir, exist_ok=True)
    for name in names:
        _, _, old = prim_of(os.path.join(old_dir, name + '.glb'))
        _, _, new = prim_of(os.path.join(new_dir, name + '.glb'))
        j, binary, inst = prim_of(os.path.join(inst_dir, name + '.glb'))
        po, pn, pi = old.attrs['POSITION'], new.attrs['POSITION'], inst.attrs['POSITION']
        if len(po) != len(pn):
            sys.exit('%s: the builds have %d and %d vertices: not a move only' % (name, len(po), len(pn)))
        d = np.linalg.norm(pi[:, None, :] - po[None, :, :], axis=2)
        idx = d.argmin(1)
        worst = d[np.arange(len(pi)), idx].max()
        if worst > MATCH:
            sys.exit('%s: an installed vertex is %.4f from every old-build vertex' % (name, worst))
        inst.attrs['POSITION'] = pn[idx].copy()
        if 'NORMAL' in inst.attrs and 'NORMAL' in new.attrs:
            inst.attrs['NORMAL'] = new.attrs['NORMAL'][idx].copy()
        by_name = {n: t for n, t in zip(new.names, new.targets)}
        keys = 0
        for k, (tn, tg) in enumerate(zip(inst.names, inst.targets)):
            if tn in by_name:
                for attr in tg:
                    if attr in by_name[tn]:
                        tg[attr] = by_name[tn][attr][idx].copy()
                keys += 1
            else:
                print('  %s: key %s not in the new build: left as it was' % (name, tn))
        moved = np.linalg.norm(pn[idx] - pi, axis=1)
        write(j, binary, inst, os.path.join(out_dir, name + '.glb'))
        print('%-10s %d vertices (match within %.6f), %d moved over 0.001 (most %.3f), %d keys carried'
              % (name, len(pi), worst, (moved > 1e-3).sum(), moved.max(), keys))


if __name__ == '__main__':
    if len(sys.argv) < 6:
        sys.exit(__doc__)
    main(*sys.argv[1:5], sys.argv[5:])
