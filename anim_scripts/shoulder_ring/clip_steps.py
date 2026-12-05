"""One clip's biggest frame-to-frame moves of the skin near each shoulder, in several files side by side, with how far
the arm turned (found the work_axe pop).  python clip_steps.py <clip> <file.blend> [file.blend ...]"""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../shoulder_rhythm'))
from blade import *
import subprocess,tempfile
BL='/home/t/Programs/blender-5.2.3-linux-x64/blender'; U=os.path.join(ROOT,'Models/unused/')
def run(f,R,bones,on):
    i,o=tempfile.mktemp(suffix='.npz'),tempfile.mktemp(suffix='.npz'); np.savez(i,R=R,bones=np.array(bones))
    r=subprocess.run([BL,'-b',f,'--python',os.path.join(ROOT,'anim_scripts/shoulder_rhythm/pose_frames.py'),'--',i,o,str(on)],capture_output=True,text=True); assert 'DUMPED' in r.stdout; return np.load(o)['X']
RC,ci,fi,cn,cb=clips(); idx=np.where(ci==cn.index(sys.argv[1]))[0]; R=RC[idx].astype(float); f=fi[idx]
b=Body(os.path.join(RD,'ring70.npz'))
fs={os.path.basename(v):os.path.abspath(v) for v in sys.argv[2:]}
X={k:run(v,R,cb,1) for k,v in fs.items()}
p=Pose(b,R,cb)
for s in 'LR':
    near=np.linalg.norm(b.V-b.head['upper_arm.'+s],axis=1)<2.2
    rel=qmul(qconj(p.q['shoulder.'+s]),p.q['upper_arm.'+s]); a=unit(b.head['forearm.'+s]-b.head['upper_arm.'+s]); sw,tw=twist(rel,a)
    roll=(np.degrees(2*np.arctan2(tw[:,1:]@a,tw[:,0]))+180)%360-180; ang=angle(sw); turn=angle(qmul(qconj(rel[:-1]),rel[1:]))
    st={k:np.linalg.norm(np.diff(x[:,near],axis=0),axis=2).max(1) for k,x in X.items()}
    print('arm',s,'(swing and roll against `shoulder`, before any blade turn)')
    for i in sorted(set(int(j) for k in st for j in np.argsort(-st[k])[:3])):
        print('  frame %d>%d arm turned %3.0f swing %3.0f>%3.0f roll %4.0f>%4.0f | '%(f[i],f[i+1],turn[i],ang[i],ang[i+1],roll[i],roll[i+1])+'  '.join('%s %.2f'%(k,st[k][i]) for k in st))
