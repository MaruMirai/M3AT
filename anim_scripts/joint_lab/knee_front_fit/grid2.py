import sys; sys.path.insert(0,'/tmp/claude-1000/-home-t-Programs-rimworld-M3AT/d67cb6a9-1f86-4650-ab39-1761c49ee9a4/scratchpad/knee')
from fitw import *
bi=[B(n) for n in ['thigh.L','knee_half.L','shin.L']]
A=[376,377,378]; Bv=[441,442,443]
res=[]
for a in np.arange(0,1.01,0.1):
    row=[]
    for b in np.arange(0,1.01,0.1):
        W=W0.copy(); W[A]=0; W[np.ix_(A,bi)]=(1-a,a,0); W[Bv]=0; W[np.ix_(Bv,bi)]=(0,1-b,b)
        c=cost(W); row.append(c)
    res.append(row); print('A half %.1f:'%a,' '.join('%.4f'%c for c in row),flush=True)
