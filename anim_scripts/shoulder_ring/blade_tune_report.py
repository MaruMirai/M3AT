"""Least widths and the cap's move against the chest from blade_tune.py's files.
  python blade_tune_report.py <npz> [npz ...]"""
import sys
from hold2 import *
n=body('v2_after_hold.npz'); P=np.load(os.path.join(SD,'hold.npz'))['P']; ring=[int(np.linalg.norm(n.V-p,axis=1).argmin()) for p in P]
b=body(); el=[int(np.linalg.norm(n.V-b.V[i],axis=1).argmin()) for i in ELBOW_OF]; s=set(ring)|set(el); F=[t for t in n.T.tolist() if set(t)<=s]
arm,fr,up=frame(b); J=b.head[AX]
def wid(X,M):
    o=[]
    for x,m in zip(X,M):
        Y=(x-m[:3,3])@m[:3,:3]-J; h=Y@arm; Q=np.stack([Y@fr,Y@up],1); w=[]
        for c in np.arange(1.0,2.51,.25):
            p=[Q[t[a]]*(1-f)+Q[t[e]]*f for t in F for a,e in((0,1),(1,2),(2,0)) if (h[t[a]]-c)*(h[t[e]]-c)<0 for f in[(h[t[a]]-c)/(h[t[a]]-h[t[e]])]]
            w.append(hull_width(np.array(p)) if len(p)>5 else np.nan)
        o.append(w)
    o=np.array(o); return 100*np.nanmin(o/o[0],1)
for v in sys.argv[1:]:
    d=np.load(v); N=[str(x) for x in d['names']]; sh=['side 90','side 170','forward 90, least roll','forward 120, least roll','forward 90','forward 150','forward 170','across 90 (60 past forward)','melee_down_butt_heavy@10','duck_L@18']
    print(v,sh)
    for k in ('now','30-80','20-70','t1 .7'):
        X=d['X_'+k]; w=wid(X,d['M']); cap=[]
        for x,m in zip(X,d['C']): cap.append(np.linalg.norm((x[ring[3:]]-m[:3,3])@m[:3,:3]-n.V[ring[3:]],axis=1).mean())
        print('  %-6s width '%k+' '.join('%4.0f'%w[N.index(x)] for x in sh)+' | cap against the chest, forward 90 / across / side 90: %.2f %.2f %.2f'%tuple(cap[N.index(x)] for x in('forward 90, least roll','across 90 (60 past forward)','side 90')))
