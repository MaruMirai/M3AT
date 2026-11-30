import math, collections, numpy as np
f=open("/home/t/Programs/rimworld/M3AT/M3AT: Maru's 3D Animated Toons/Models/chibi/anim.txt")
def qmul(a,b):
    w1,x1,y1,z1=a; w2,x2,y2,z2=b
    return np.array([w1*w2-x1*x2-y1*y2-z1*z2, w1*x2+x1*w2+y1*z2-z1*y2, w1*y2-x1*z2+y1*w2+z1*x2, w1*z2+x1*y2-y1*x2+z1*w2])
def qinv(q): return np.array([q[0],-q[1],-q[2],-q[3]])
bones=[]; heads={}
pairs={'elbow':('upper_arm.L','forearm.L'),'knee':('thigh.L','shin.L')}
res=collections.defaultdict(list); nb=0; fr={}
for line in f:
    p=line.split()
    if not p: continue
    if p[0]=='bone': bones.append(p[1]); heads[p[1]]=np.array(list(map(float,p[2:5]))); nb=len(bones)
    elif p[0]=='clip': idx=0; fr={}
    elif p[0]=='k':
        fr[bones[idx%nb]]=np.array(list(map(float,p[1:5]))); idx+=1
        if idx%nb==0:
            for j,(a,b) in pairs.items():
                r=qmul(qinv(fr[a]),fr[b]); r=r if r[0]>=0 else -r
                ang=2*math.degrees(math.acos(min(1,r[0])))
                if ang>40: res[j].append((ang, r[1:]/np.linalg.norm(r[1:])))
for j,(a,b) in pairs.items():
    # bone dir in game space at rest
    child={'elbow':'hand.L','knee':'foot.L'}[j]
    d=heads[child]-heads[b]; d/=np.linalg.norm(d)
    u=heads[b]-heads[a]; u/=np.linalg.norm(u)
    ax=np.array([x for _,x in res[j]]); angs=np.array([g for g,_ in res[j]])
    m=ax.mean(0); m/=np.linalg.norm(m)
    print(j,'n',len(ax),'mean axis (game space)',m.round(3),'spread deg p50 %.0f p90 %.0f'%tuple(np.percentile(np.degrees(np.arccos(np.clip(ax@m,-1,1))),[50,90])))
    print('   axis . lower bone dir (twist share) p50 %.2f'%np.median(np.abs(ax@d)), ' lower dir',d.round(3),' upper dir',u.round(3))
    # swing vs twist decomposition
    tw=np.degrees(2*np.arcsin(np.clip(np.abs(ax@d)*np.sin(np.radians(angs)/2),0,1)))
    print('   twist about lower bone p50 %.0f p90 %.0f deg'%tuple(np.percentile(tw,[50,90])))
print('--- swing axes, Blender space (x=-gx, y=gz, z=gy)')
def rot(q,v):
    qv=np.array([0,*v]); return qmul(qmul(q,qv),qinv(q))[1:]
f.seek(0); bones=[]; nb=0
sw=collections.defaultdict(list)
for line in f:
    p=line.split()
    if not p: continue
    if p[0]=='bone': bones.append(p[1]); nb=len(bones)
    elif p[0]=='clip': idx=0; fr={}
    elif p[0]=='k':
        fr[bones[idx%nb]]=np.array(list(map(float,p[1:5]))); idx+=1
        if idx%nb==0:
            for j,(a,b) in pairs.items():
                child={'elbow':'hand.L','knee':'foot.L'}[j]
                d=heads[child]-heads[b]; d/=np.linalg.norm(d)
                r=qmul(qinv(fr[a]),fr[b]); rd=rot(r,d)
                c=np.cross(d,rd); s=np.linalg.norm(c)
                ang=math.degrees(math.atan2(s,d@rd))
                if ang>40: sw[j].append(c/s)
for j in sw:
    ax=np.array(sw[j]); m=ax.mean(0); m/=np.linalg.norm(m)
    sp=np.degrees(np.arccos(np.clip(ax@m,-1,1)))
    print(j,'swing axis blender',np.array([-m[0],m[2],m[1]]).round(3),'spread p50 %.0f p90 %.0f'%tuple(np.percentile(sp,[50,90])))
print('--- bend direction (posed lower dir minus rest, at 70-110 deg swing), Blender space')
f.seek(0); bones=[]; nb=0; mv=collections.defaultdict(list)
for line in f:
    p=line.split()
    if not p: continue
    if p[0]=='bone': bones.append(p[1]); nb=len(bones)
    elif p[0]=='clip': idx=0; fr={}
    elif p[0]=='k':
        fr[bones[idx%nb]]=np.array(list(map(float,p[1:5]))); idx+=1
        if idx%nb==0:
            for j,(a,b) in pairs.items():
                child={'elbow':'hand.L','knee':'foot.L'}[j]
                d=heads[child]-heads[b]; d/=np.linalg.norm(d)
                rd=rot(qmul(qinv(fr[a]),fr[b]),d)
                ang=math.degrees(math.acos(np.clip(d@rd,-1,1)))
                if 70<ang<110: mv[j].append(rd)
for j in mv:
    m=np.mean(mv[j],0); print(j,'rest dir',None,'posed mean dir blender',np.array([-m[0],m[2],m[1]]).round(3))
