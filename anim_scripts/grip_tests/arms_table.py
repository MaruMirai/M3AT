import re,sys
def f(x): return float(x.replace('-+','-').replace('+-','-'))
rows=[]
for l in open(sys.argv[1]):
    m=re.match(r'- ([A-Za-z_0-9]+)( aiming)?: slab (\w+).*arms: R elbow (\S+) up (\S+) out, wrist (\S+) up; L elbow (\S+) up (\S+) out, wrist (\S+) up',l)
    if m:
        n,aim,slab=m.group(1),m.group(2),m.group(3)
        v=[f(x) for x in m.groups()[3:]]
        rows.append((n+(' aim' if aim else ''),slab,*v))
for r in sorted(rows,key=lambda r:-max(r[2],r[5])):
    print("%-38s %-5s R el %+.3f up %+.3f out wr %+.3f | L el %+.3f up %+.3f out wr %+.3f"%r)
