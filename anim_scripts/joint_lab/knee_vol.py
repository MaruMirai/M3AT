"""Knee volumes with the feet's inner cap faces left out (they make the body unclosed, so the signed volume moved with the foot)."""
import numpy as np, sys
src=open('knee_fan.py').read()
src=src.replace("CAP = 1.5\nDUMP = sys.argv[1]","CAP = 1.5\nDUMP = 'v2cb.npz'").replace("FIT_MID = 'mid' in sys.argv[2:]","FIT_MID = True")
exec(src[:src.index('now = []')])
caps=[set(range(405,414))]; M=V0*[-1,1,1]; tw=lambda i:int(np.argmin(np.linalg.norm(V0-M[i],axis=1))); caps.append({tw(i) for i in caps[0]})
Tc=np.array([t for t in T if not any(set(t)<=c for c in caps)])
To=np.array([t for t in d['T'] if not any(set(t)<=c for c in caps)])
sv=lambda P,TT,o=0: np.einsum('ij,ij->i',P[TT[:,0]]-o,np.cross(P[TT[:,1]]-o,P[TT[:,2]]-o)).sum()/6
print('closed now: origin-free?', round(sv(V1,Tc),3), round(sv(V1,Tc,np.array([0,5,5])),3))
for name,fp in (('fan, mid-shin as now','knee_fan_nomid.npz'),('fan, mid-shin all shin','knee_fan.npz')):
    f=np.load(fp); V=f['V']; W=f['W']
    row=[]
    for g in (45,90,120,145,160):
        P0=j.pose(V1,W1,g); P=pose(V,W,g)
        row.append('%d: now %+.2f%% fan %+.2f%%'%(g,100*(sv(P0,Tc)/sv(V1,Tc)-1),100*(sv(P,Tc)/sv(V,Tc)-1)))
    print(name+':  '+' | '.join(row))
