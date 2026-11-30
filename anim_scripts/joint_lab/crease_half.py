"""Both helper bones with plain linear skinning: the crease pair on the pushed half-turn bone, and the two rings' backs
k on a half-turn bone (no push), the rest of A on the upper arm and of B on the forearm."""
src=open('crease_cap.py').read(); exec(src[:src.index("built={}")])
CAP=1.0
def pose_half(V,W,deg,k,r,cap=CAP):
    P=pose_push(V,W,deg,formula(r,deg,cap),'lbs')
    Rh=rotmat(j.axis,deg/2); R=rotmat(j.axis,deg)
    for i in AM: P[i]=k*(Rh@(V[i]-j.J)+j.J)+(1-k)*V[i]
    for i in BM: P[i]=k*(Rh@(V[i]-j.J)+j.J)+(1-k)*(R@(V[i]-j.J)+j.J)
    return P
def meas(V,P,deg):
    I=j.ideal(deg); S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); q=P[Tn[ti]]; N=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]); N/=np.linalg.norm(N,axis=1)[:,None]+1e-12
    m=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S)
    return .5*(nearest(S[m],I).mean()+nearest(I,S[m]).mean()),(winding(P,T,S[m]+.01*N[m])>.75).mean(),100*(volume(P,T)/volume(V,T)-1),widths(V,P,deg)
best=None
for sA,sB in ((-.11,.20),(-.2,.3),(-.3,.4)):
    V,W=build([-.19,sA,sB,.39,.43,.44]); r=((V[AC]-j.J)@j.inner).mean()
    for k in (1,.85,.7):
        tot=0; out=[]
        for deg,fr in ((30,.15),(60,.3),(90,.3),(120,.2),(145,.05)):
            P=pose_half(V,W,deg,k,r); e,b,v,w=meas(V,P,deg); tot+=fr*(e+b)
            if deg>=90: out.append('%d err %.3f bur %2.0f%% vol %+.2f%% turned %d w %s'%(deg,e,100*b,v,flips(V,W,P,deg),' '.join('%3.0f'%(100*a) for a in w)))
        print('backs %+.2f/%+.2f k %.2f score %.4f\n   '%(sA,sB,k,tot)+'\n   '.join(out),flush=True)
        if best is None or tot<best[0]: best=(tot,sA,sB,k)
print('BEST',best)
print('for comparison, same score:')
V1,W1=build([-.19,-.11,.20,.39,.43,.44]); r1=((V1[AC]-j.J)@j.inner).mean()
for nm,fn in (('linear',lambda g:j.pose(V1,W1,g)),('linear+push',lambda g:pose_push(V1,W1,g,formula(r1,g,CAP),'lbs')),('dq',lambda g:pose_dq(j,V1,W1,g)),('dq+push',lambda g:pose_push(V1,W1,g,formula(r1,g,CAP),'dq'))):
    t=0
    for deg,fr in ((30,.15),(60,.3),(90,.3),(120,.2),(145,.05)):
        e,b,v,w=meas(V1,fn(deg),deg); t+=fr*(e+b)
    print('  %-12s %.4f'%(nm,t))
_,sA,sB,k=best; V2,W2=build([-.19,sA,sB,.39,.43,.44]); r2=((V2[AC]-j.J)@j.inner).mean()
np.savez('crease_best.npz',V=V2,W=W2,T=T,x=np.array([-.19,sA,sB,.39,.43,.44]),k=k,r=r2,cap=CAP,J=j.J,n=j.n_cut,inner=j.inner,axis=j.axis)
cases=[lambda g:j.pose(V0,W0,g),lambda g:j.pose(V1,W1,g),lambda g:pose_push(V1,W1,g,formula(r1,g,CAP),'dq'),lambda g:pose_half(V2,W2,g,k,r2)]
Ts_=[d['T'],T,T,T]; rows=[]
for deg in (0,45,90,120,145):
    row=[]
    for side in (1,-1):
      for c,TT in zip(cases,Ts_):
        P=c(deg); Tz=TT[(np.linalg.norm(P[TT].mean(1)-j.J,axis=1)<3.2)&(V0[TT].mean(1)[:,0]>2.6)]
        ax=j.axis*side; y=-j.du; xx=np.cross(y,ax); xx/=np.linalg.norm(xx); y=np.cross(ax,xx); Rm=np.array([xx,y,ax]); cc=Rm@j.J; h=2.2
        row.append(zr.render(P,Tz,Rm,box=(cc[0]-h,cc[0]+h,cc[1]-h,cc[1]+h),width=230,edges=False))
    rows.append(zr.row(row))
im=Image.new('RGB',(max(q.width for q in rows),sum(q.height+6 for q in rows)),'white'); yy=0
for q in rows: im.paste(q,(0,yy)); yy+=q.height+6
im.save('crease_half.png')
