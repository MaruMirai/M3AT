"""The poses shown and put in the .blend: the left arm raised out to the side and forward to 90, 120, 150 and 170
degrees (the arm straight, the hand in line), across the body and back, both arms up, then clip frames with raised arms
(each clip's frame with an arm highest). World turns over anim.txt's bones -> shoulder_lift_data/demo_poses.npz."""
from lift import *
import sys
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts/night_weights'))
from animread import read
_, abones, aparents, _ = read(want=['idle'])
b = body(); R, ci, fi, names, bones = clips(); assert bones == abones
X, Y, Z = np.eye(3)
kids = {s: [i for i, n in enumerate(bones) if n.endswith('.' + s) and n.split('.')[0] in ('upper_arm', 'forearm', 'hand', 'thumb')] for s in 'LR'}
def arm_pose(turn):
    """turn: {side: world turn of the whole straight arm}."""
    Rp = np.repeat(np.eye(3)[None], len(bones), 0)
    for s, T in turn.items():
        for i in kids[s]: Rp[i] = T
    return Rp
def to(a, d):
    a = unit(np.asarray(a, float)); d = unit(np.asarray(d, float)); c = np.cross(a, d)
    return axm(c, np.degrees(np.arctan2(np.linalg.norm(c), a @ d)))
armL = unit(b.head['forearm.L'] - b.head['upper_arm.L']); armR = unit(b.head['forearm.R'] - b.head['upper_arm.R'])
downL = to(armL, [0, 0, -1]); downR = to(armR, [0, 0, -1])
P, N = [], []
P.append(arm_pose({})); N.append('rest')
for a in (90, 120, 150, 170): P.append(arm_pose({'L': axm(Y, -a) @ downL})); N.append('side %d' % a)
for a in (90, 120, 150, 170): P.append(arm_pose({'L': axm(X, -a) @ downL})); N.append('forward %d' % a)
# Raised forward by the shortest turn from rest. The ones above hang the arm first and swing it up in front, which ends
# with it rolled 148 to 176 degrees against the collar bone (past 150): that twists the skin whatever the collar does.
for a in (90, 120, 150, 170):
    r = np.radians(a); P.append(arm_pose({'L': to(armL, [0, -np.sin(r), -np.cos(r)])})); N.append('forward %d, least roll' % a)
P.append(arm_pose({'L': axm(Z, -60) @ axm(X, -90) @ downL})); N.append('across 90 (60 past forward)')
P.append(arm_pose({'L': axm(X, 60) @ downL})); N.append('back 60')
P.append(arm_pose({'L': axm(Y, -170) @ downL, 'R': axm(Y, 170) @ downR})); N.append('both up 170')
CL = ['jump~3', 'wave', 'work_drum', 'dress_over', 'pool_climb', 'throw_R', 'snowball', 'aim_Gun_SmokeLauncher', 'fire_bow', 'melee_down_butt_heavy', 'duck_L', 'work_harp_sit']
for c in CL:
    m = np.where(ci == names.index(c))[0]; Rk = R[m].astype(float)
    e = np.maximum(elevation(arm_dir(b, Rk, bones, 'L')), elevation(arm_dir(b, Rk, bones, 'R'))); j = int(np.argmax(e))
    P.append(Rk[j]); N.append('%s@%d' % (c, fi[m[j]]))
np.savez(os.path.join(SD, 'demo_poses.npz'), R=np.array(P), names=np.array(N), bones=np.array(bones), ntest=16)
print(N)
