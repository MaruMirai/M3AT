"""values.py OUT.tsv: read every face slider's value of the open model. The panel's layout is the same for
every model, so each slider sits at its absolute y from exports/slider_labels.txt (A's walk); each page's
scroll offset is found from the labels OCR does see on it (median), then every slider on the page is read
with ocrbox.py at its place. Only scrolls."""
import sys, time, statistics
import run_sliders as R
known = [(int(a), l) for a, l in (x.split("\t") for x in open(R.OUT + "/slider_labels.txt").read().splitlines())]
R.sh("./scroll.sh", 2330, 900, -300)
vals = {}
for page in range(9):
    R.sh("./scroll.sh", 2330, 900, -300); R.sh("./scroll.sh", 2330, 900, page * 20)
    R.sh("./shot.sh", "_val")
    offs = [a - y for y, l in R.rows() for a, kl in known if R.norm(kl) == R.norm(l) and abs(a - y - page * 1000) < 1200]
    if not offs: continue
    off = statistics.median(offs)
    for i, (a, l) in enumerate(known):
        y = a - off
        if i not in vals and 100 < y < 1700:
            vals[i] = R.sh("python3", "ocrbox.py", "_val.png", 2430, int(y)).strip()
open(sys.argv[1], "w").write("\n".join(f"{a}\t{l}\t{vals.get(i, '')}" for i, (a, l) in enumerate(known)) + "\n")
print(len(vals), "values of", len(known))
