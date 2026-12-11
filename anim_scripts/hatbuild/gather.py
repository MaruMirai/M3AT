"""Hat sprites for the harness from any installed Workshop mod, active or not: each defName's wornGraphicPath found in
its mod's texture folders (LoadFolders.xml's) or its packed Assets.zip, written as hair_sprites.py writes them.
    python3 anim_scripts/hatbuild/gather.py <out folder> <overhead.tsv> <defName> [...]
The tsv is previews/hat_tuning_2026-12-10/overhead.tsv's form: workshop id, mod, defName, label, layer, worn path."""
import glob, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import hair_sprites as H

out, tsv, names = sys.argv[1], sys.argv[2], sys.argv[3:]
rows = {}
for line in open(tsv):
    t = line.rstrip('\n').split('\t')
    rows[t[2]] = t
os.makedirs(out, exist_ok=True)
for n in names:
    mod, _, _, _, _, worn = rows[n][:6]
    root = os.path.join(H.WORKSHOP, mod)
    folders = H.load_folders(root) if hasattr(H, 'load_folders') else [root]
    found = {}
    for v in ('south', 'east', 'north', 'west'):
        got = None
        for f in folders:
            p = os.path.join(f, 'Textures', worn + '_' + v + '.png')
            if os.path.exists(p):
                got = (H.Image.open(p), p)
                break
        if got is None:
            for z in glob.glob(os.path.join(root, '**', 'Assets.zip'), recursive=True):
                r = H.from_zip(z, worn + '_' + v)
                if r:
                    got = r
                    break
        found[v] = got
    if found['east'] is None and found['west'] is not None:
        east, mirror = found['west'], True
    else:
        east, mirror = found['east'], False
    if found['south'] is None:
        print('MISSING', n, worn)
        continue
    for v, item, flip in (('south', found['south'], False), ('east', east, mirror), ('north', found['north'], False)):
        px = H.sample(item[0], flip) if item else np.zeros((H.SIZE, H.SIZE, 4), np.uint8)
        open(os.path.join(out, n + '_' + v + '.rgba'), 'wb').write(px.tobytes())
    if found['east'] is not None and found['west'] is not None:
        open(os.path.join(out, n + '_west.rgba'), 'wb').write(H.sample(found['west'][0], False).tobytes())
    print('OK', n)
