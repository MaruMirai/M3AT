"""lin.py: linearity exports. For chosen sliders (panel index), export at extra values (half the step, and
the other side of A's value) as lin_<tag>_<value>.vrm, putting each back after. Uses run_sliders' helpers;
logged to exports/lin_log.csv. Then lin_check.py compares them with the main exports."""
import subprocess, csv, os, sys
import run_sliders as R
labs = [x.split("\t") for x in open(R.OUT + "/slider_labels.txt").read().splitlines()]
log = {int(r[0]): r for r in csv.reader(open(R.LOG))}
LL = R.OUT + "/lin_log.csv"
done = {r[1] for r in csv.reader(open(LL))} if os.path.exists(LL) else set()
R.walk_rows = [(int(a), l) for a, l in labs]
JOBS = [(i, f) for i in (0, 42, 71, 77, 86, 30) for f in (0.5, -1.0)] + [(46, 0.5), (46, -1.0)]
for i, f in JOBS:
    r = log[i]; v0, v1 = float(r[2]), float(r[3]); v = round(v0 + f * (v1 - v0), 3)
    tag = f"lin_{r[1]}_{'half' if f == 0.5 else 'other'}"
    if tag in done: continue
    absy, lab = int(labs[i][0]), labs[i][1]; key = R.norm(lab)
    y = R.goto(absy, key)
    if y is None: print("not found", lab); continue
    got = R.sh("./getval.sh", R.BOX_X, y).strip()
    if got != f"{v0:.3f}": print("value not A's", lab, got, v0); sys.exit(2)
    s = subprocess.run(["./setval.sh", str(R.BOX_X), str(y), str(v)], capture_output=True, text=True)
    if s.returncode:
        print("could not set", lab, s.stdout)
        subprocess.run(["./setval.sh", str(R.BOX_X), str(y), f"{v0:.3f}"]); continue
    e = subprocess.run(["./export.sh", tag], capture_output=True, text=True)
    y2 = R.goto(absy, key)
    s2 = subprocess.run(["./setval.sh", str(R.BOX_X), str(y2), f"{v0:.3f}"], capture_output=True, text=True)
    if s2.returncode: print("COULD NOT RESTORE", lab, s2.stdout); sys.exit(2)
    if e.returncode == 0:
        with open(LL, "a", newline="") as fh: csv.writer(fh).writerow([i, tag, v0, v, lab, r[1]])
        print(tag, v0, "->", v, flush=True)
    else: print("export failed", tag, e.stdout)
