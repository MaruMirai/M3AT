import re,sys
def load(fn):
    d={}
    for l in open(fn):
        m=re.match(r'- ([A-Za-z_0-9]+)( aiming)?: slab (\w+)',l)
        if not m or m.group(2): continue
        vg=re.search(r"drafted-stance fists at \(([^)]*)\) and \(([^)]*)\)",l)
        of=re.search(r'other fist on the sprite at \(([^)]*)\), ([-0-9.]+) off',l)
        sh=re.search(r'other hand kept on it by ([^|;]*)',l)
        d[m.group(1)]=(vg.group(1) if vg else '-', of.group(1) if of else '-', (sh.group(1).strip()[:22] if sh else ''))
    return d
a=load(sys.argv[1]); b=load(sys.argv[2])
for k in a:
    if k in b: print("%-30s main %-13s -> %-13s | off %-13s -> %-13s %s"%(k,a[k][0],b[k][0],a[k][1],b[k][1],b[k][2]))
