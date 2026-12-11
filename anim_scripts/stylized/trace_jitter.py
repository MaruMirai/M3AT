"""How jumpy the stylized arm is in a clips autotest run: for each style_trace_<clip>.txt (M3AT_STYLE_TRACE=1), the drawn
right elbow's frame-to-frame steps and second differences (cells, repeated frames dropped), and its highest point above the
head's joint.   python3 trace_jitter.py <autotest run folder>"""
import re, sys, glob, os, math
R = sys.argv[1]
for f in sorted(glob.glob(os.path.join(R, 'style_trace_*.txt'))):
    E = []
    for l in open(f):
        m = re.search(r'elbow \((\S+), (\S+), (\S+)\)', l)
        if m: E.append(tuple(float(x) for x in m.groups()))
    # drop repeated frames (paused draws)
    E2 = [e for i, e in enumerate(E) if i == 0 or e != E[i-1]]
    d = [math.dist(E2[i], E2[i-1]) for i in range(1, len(E2))]
    acc = [math.dist((E2[i+1][0]-2*E2[i][0]+E2[i-1][0], E2[i+1][1]-2*E2[i][1]+E2[i-1][1], E2[i+1][2]-2*E2[i][2]+E2[i-1][2]), (0,0,0)) for i in range(1, len(E2)-1)]
    top = max(e[1] for e in E2)
    print('%-28s frames %4d  max step %.3f  steps>0.03: %3d  max jerk %.3f  jerks>0.02: %3d  highest elbow %.3f' % (
        os.path.basename(f)[12:-4], len(E2), max(d), sum(x > 0.03 for x in d), max(acc), sum(a > 0.02 for a in acc), top))
