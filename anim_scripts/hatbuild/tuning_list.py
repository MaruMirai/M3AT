"""Lists the hat-layer apparel (with a worn sprite) of the Workshop mods whose names match `want`, as overhead.tsv in the
current folder: folder id, mod name, defName, label, layers, wornGraphicPath, stands_for garments (- none), the match
stand_ins.py gives (reads ../standins.txt: `python3 anim_scripts/stand_ins.py > standins.txt` one folder up). Edit
`want` (or give a regex over the mods' names as the first argument) for another mod. Step 5 of dev_notes/apparel.md's "Tuning another mod"."""
import sys, os, glob, re
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts')
import stand_ins as S
W = S.WORKSHOP
want = re.compile(sys.argv[1] if len(sys.argv) > 1 else r'ratkin|wolfein|miho|milira|kiiro|maru race|cane aternitigno|war dogs|grimworld', re.I)
cur = {}
for line in open('../standins.txt'):
    p = line.split()
    if len(p) >= 2: cur[p[0]] = p[2] if p[1] == 'own' else p[1]
named = {}
for f in glob.glob(os.path.join(S.CHIBI, 'garment_*.txt')):
    for line in open(f):
        if line.startswith('stands_for'):
            for x in line.split()[1:]: named.setdefault(x, []).append(os.path.basename(f)[8:-4])
for m in sorted(glob.glob(W + '/*')):
    a = os.path.join(m, 'About', 'About.xml')
    if not os.path.exists(a): continue
    t = open(a, encoding='utf-8', errors='ignore').read()
    nm = re.search(r'<name>(.*?)</name>', t, re.S); nm = nm.group(1).strip() if nm else '?'
    if not want.search(nm) or re.search(r'facial|FA\b', nm, re.I): continue
    defs = S.read_defs(S.mod_folders(m))
    for n, d in sorted(defs.items()):
        if 'Overhead' not in d['layers'] or not d['worn']: continue
        print('\t'.join([os.path.basename(m), nm[:40], n, d['label'], ' '.join(d['layers']), d['worn'], '+'.join(named.get(n, [])) or '-', cur.get(n, '?')]))
