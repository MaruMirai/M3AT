"""Per clip of one or more clips autotest runs (M3AT_STYLE_TRACE=1): the drawn right elbow's jitter (as trace_jitter.py:
steps and second differences, cells, repeated frames dropped) and how much the style's arm IK acted on the right hand
(the most weight, the share of poses weighted over 0.5, the most face weight, and how far the aim moved the wrist up or
down at most, cells). Writes JSON with --json <file>.

  python3 survey_stats.py <run folder> [...] [--json out.json]"""
import re, sys, glob, os, math, json
args = sys.argv[1:]; out = None
if '--json' in args:
    i = args.index('--json'); out = args[i + 1]; del args[i:i + 2]
rows = {}
for R in args:
    for f in sorted(glob.glob(os.path.join(R, 'style_trace_*.txt'))):
        clip = os.path.basename(f)[12:-4]
        E, W, F, M = [], [], [], []
        for l in open(f):
            m = re.search(r'elbow \((\S+), (\S+), (\S+)\)', l)
            if m: E.append(tuple(float(x) for x in m.groups())); continue
            m = re.search(r'R face (\S+) gap (\S+) w (\S+) .*style (\S+) aimed (\S+)', l)
            if m:
                fa, g, w, s, a = (float(x) for x in m.groups()); W.append(w); F.append(fa); M.append(abs(a - s))
        E2 = [e for i, e in enumerate(E) if i == 0 or e != E[i - 1]]
        if len(E2) < 3: continue
        d = [math.dist(E2[i], E2[i - 1]) for i in range(1, len(E2))]
        acc = [math.dist(tuple(E2[i + 1][k] - 2 * E2[i][k] + E2[i - 1][k] for k in range(3)), (0, 0, 0)) for i in range(1, len(E2) - 1)]
        rows[clip] = dict(frames=len(E2), max_step=max(d), steps=sum(x > 0.03 for x in d), max_jerk=max(acc),
                          jerks=sum(a > 0.02 for a in acc), top=max(e[1] for e in E2), wmax=max(W or [0]),
                          wshare=sum(w > 0.5 for w in W) / max(len(W), 1), face=max(F or [0]), moved=max(M or [0]))
for c, r in rows.items():
    print('%-28s fr %4d step %.3f (%3d) jerk %.3f (%3d) top %6.3f | w %.2f share %.2f face %.2f moved %.3f' % (
        c, r['frames'], r['max_step'], r['steps'], r['max_jerk'], r['jerks'], r['top'], r['wmax'], r['wshare'], r['face'], r['moved']))
if out: json.dump(rows, open(out, 'w'), indent=1)
