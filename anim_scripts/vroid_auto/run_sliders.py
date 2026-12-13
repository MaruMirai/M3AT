"""Export one VRM per face slider of the open VRoid model: each slider found in the parameter
panel, set one unit away from its value (up if it's under 0.5, else down), exported, put back.
Resumable: progress in sliders_log.csv (index, label, before, after, file). run_sliders.py [limit]"""
import subprocess, os, re, sys, csv, time
H = os.path.dirname(os.path.abspath(__file__)); os.chdir(H)
OUT = "/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports"
LOG = os.path.join(OUT, "sliders_log.csv")
BOX_X = 2430
def sh(*a): return subprocess.run([str(x) for x in a], capture_output=True, text=True).stdout
def rows():
    sh("./shot.sh", "_scan")
    out = []
    for line in sh("python3", "rows.py", "_scan.png").splitlines():
        y, label, val = (line.split("\t") + ["", ""])[:3]
        label = label.strip()
        if re.search(r"[A-Za-z]{3}", label) and re.search(r"\d", val) and 80 < int(y) < 1720:
            out.append((int(y), label))
    return out
def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower().replace("¥", "y"))
def done_set():
    if not os.path.exists(LOG): return set(), 0
    r = list(csv.reader(open(LOG)))
    return {x[1] for x in r}, len(r)
walk_rows = []
NOTCH = 50   # pixels one wheel notch scrolls the panel (measured)
def walk():
    """Walk the whole panel once: every slider's (absolute y, label), absolute y being its place
    with the panel scrolled to the top. Pages are tied together by the rows they share."""
    sh("./scroll.sh", 2330, 900, -300)
    offset = 0; seq = []; prev = None
    for page in range(60):
        cur = rows()
        if prev is not None:
            shifts = sorted(py - cy for cy, cl in cur for py, pl in prev if norm(pl) == norm(cl) and 0 <= py - cy <= 20 * NOTCH + 5)
            shift = shifts[len(shifts) // 2] if shifts else 20 * NOTCH
            if shift == 0: break
            offset += shift
        for y, l in cur: seq.append((offset + y, l))
        prev = cur
        sh("./scroll.sh", 2330, 900, 20); time.sleep(0.3)
    seq.sort(); out = []
    for a, l in seq:
        if out and abs(out[-1][0] - a) < 25: continue
        out.append((a, l))
    return out
def goto(abs_y, key):
    """Scroll so the row at abs_y is on screen; return its screen y, checked by its label."""
    k = max(0, (abs_y - 400) // NOTCH)
    sh("./scroll.sh", 2330, 900, -300); sh("./scroll.sh", 2330, 900, k)
    want = abs_y - k * NOTCH
    best = None; hits = []
    for y, l in rows():
        n = norm(l)
        # OCR clips long labels differently from page to page: a long enough prefix counts as the same label
        same = n == key or (min(len(n), len(key)) >= 12 and (n.startswith(key) or key.startswith(n)))
        if same: hits.append(y)
        if same and (best is None or abs(y - want) < abs(best - want)): best = y
    # near the panel's end it can't scroll as far as asked, so the row sits lower than reckoned: a label
    # seen only once on screen is taken wherever it is; a repeated one (Nose Size) must be where reckoned
    if len(hits) == 1 and not any(norm(l) == key for a, l in walk_rows if abs(a - abs_y) > 25): return hits[0]
    return best if best is not None and abs(best - want) < 40 else None
if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 999
    rowsall = walk()
    walk_rows = rowsall
    labels = [l for a, l in rowsall]
    open(os.path.join(OUT, "slider_labels.txt"), "w").write("\n".join(f"{a}\t{l}" for a, l in rowsall))
    print(len(labels), "sliders:", labels)
    done, n = done_set()
    keys = [norm(l) for l in labels]
    for i, ((absy, lab), key) in enumerate(zip(rowsall, keys)):
        tag = f"{i:03d}_{key}"
        if tag in done: continue
        if limit <= 0: break
        y = goto(absy, key)
        if y is None: print("not found", lab); continue
        v0s = sh("./getval.sh", BOX_X, y)
        try: v0 = float(v0s)
        except ValueError: print("unreadable value", lab, v0s); continue
        v1 = round(v0 + 1 if v0 < 0.5 else v0 - 1, 3)
        k0 = float(sh("python3", "knob.py", "_get.png", y) or -1)
        r = subprocess.run(["./setval.sh", str(BOX_X), str(y), str(v1)], capture_output=True, text=True)
        if not r.returncode and k0 >= 0:
            # a slider with a wide range (0..100) barely moves for one unit: step it 40 towards its middle
            k1 = float(sh("python3", "knob.py", "_chk.png", y) or -1)
            per = abs(k1 - k0) / abs(v1 - v0) if k1 >= 0 else 0
            # (one unit of a 0..100 slider moves its knob ~1 px, too coarse to measure the range by: take 0..100)
            if per < 0.1:
                step = 40
                v1 = round(v0 + (step if v0 < 50 else -step), 3)
                print(f"{lab}: wide range ({per:.4f} of the track a unit), step {step}", flush=True)
                r = subprocess.run(["./setval.sh", str(BOX_X), str(y), str(v1)], capture_output=True, text=True)
        if r.returncode:
            print("could not set", lab, r.stdout, flush=True)
            r2 = subprocess.run(["./setval.sh", str(BOX_X), str(y), f"{v0:.3f}"], capture_output=True, text=True)
            if r2.returncode: print("COULD NOT RESTORE", lab, v0, r2.stdout); sys.exit(2)
            limit -= 1; continue
        r = subprocess.run(["./export.sh", tag], capture_output=True, text=True)
        ok = r.returncode == 0
        y2 = goto(absy, key)
        r2 = subprocess.run(["./setval.sh", str(BOX_X), str(y2), f"{v0:.3f}"], capture_output=True, text=True)
        if r2.returncode: print("COULD NOT RESTORE", lab, v0, r2.stdout); sys.exit(2)
        if ok:
            with open(LOG, "a", newline="") as f: csv.writer(f).writerow([i, tag, v0, v1, tag + ".vrm", lab])
            print(f"{tag}: {v0} -> {v1} exported", flush=True)
        else: print("export failed", lab, r.stdout)
        limit -= 1
