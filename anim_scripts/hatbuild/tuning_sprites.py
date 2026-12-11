"""Writes each overhead.tsv item's south, east and north worn sprites as sprites/<defName>_<view>.png (from the mod's
Textures folders or its Assets.zip), for tuning_sheet.py. Run in the folder holding overhead.tsv."""
# Writes each listed headgear's south/east/north sprites as PNG into sprites/<defName>_<view>.png
import sys, os, glob
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import hair_sprites as H, stand_ins as S
os.makedirs('sprites', exist_ok=True)
W = S.WORKSHOP
miss = []
for line in open('overhead.tsv'):
    mod, _, name, label, layers, worn, *_ = line.rstrip('\n').split('\t')
    root = os.path.join(W, mod)
    folders = S.mod_folders(root)
    zips = [z for f in folders for z in glob.glob(os.path.join(f, 'Assets.zip'))] + glob.glob(os.path.join(root, '**', 'Assets.zip'), recursive=True)
    for v in ('south', 'east', 'north'):
        out = 'sprites/%s_%s.png' % (name, v)
        if os.path.exists(out): continue
        got = None
        for f in folders:
            p = os.path.join(f, 'Textures', worn + '_' + v + '.png')
            if os.path.exists(p): got = H.Image.open(p); break
        if got is None:
            for z in zips:
                r = H.from_zip(z, worn + '_' + v)
                if r: got = r[0]; break
        if got is None and v == 'east':
            for f in folders:
                p = os.path.join(f, 'Textures', worn + '_west.png')
                if os.path.exists(p): got = H.Image.open(p).transpose(0); break
        if got is None:
            miss.append(name + '_' + v); continue
        got.convert('RGBA').save(out)
print('missing', len(miss), miss[:20])
