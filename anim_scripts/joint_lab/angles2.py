import math, collections, numpy as np
f=open("/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/chibi/anim.txt")
bones=[]; clip=None; frame={}; out=collections.defaultdict(list)
chains={'elbow':[('upper_arm','forearm','hand')],'knee':[('thigh','shin','foot')]}
def done(fr,c):
    for j,ch in chains.items():
        for a,b,cc in ch:
            for s in '.L','.R':
                try: A,B,C=[np.array(fr[n+s]) for n in (a,b,cc)]
                except KeyError: return
                u=B-A; v=C-B
                ang=math.degrees(math.acos(np.clip(u@v/np.linalg.norm(u)/np.linalg.norm(v),-1,1)))
                out[j].append((ang,c))
nb=0
for line in f:
    p=line.split()
    if not p: continue
    if p[0]=='bone': bones.append(p[1]); nb=len(bones)
    elif p[0]=='clip': clip=p[1]; idx=0; fr={}
    elif p[0]=='k':
        fr[bones[idx%nb]]=tuple(map(float,p[5:8])); idx+=1
        if idx%nb==0: done(fr,clip); fr={}
# rest bend
for j,v in out.items():
    a=np.array([x for x,_ in v]); n=len(a)
    print(j,'samples',n,'p10 %.0f p50 %.0f p75 %.0f p90 %.0f p99 %.0f max %.0f'%tuple(np.percentile(a,[10,50,75,90,99,100])))
    print('  share over 60: %.0f%%, over 90: %.0f%%, over 120: %.0f%%, over 140: %.0f%%'%tuple(100*(a>t).mean() for t in (60,90,120,140)))
    m=collections.defaultdict(float)
    for x,c in v: m[c.split('~')[0]]=max(m[c.split('~')[0]],x)
    print('  deepest', sorted(m.items(),key=lambda t:-t[1])[:12])
