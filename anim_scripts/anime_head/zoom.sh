#!/bin/bash
# Close-ups of each named head's eye, laid out under its sheet: zoom.sh <tag> ...
cd "$(dirname "$0")"; D=$(realpath ../../previews/anime_faces_2026-12-12/heads)
for t in "$@"; do
  /home/t/Programs/blender-5.2.3-linux-x64/blender -b $D/$t.blend -P closeup.py -- $D/zoom_$t "" >/dev/null 2>&1 &
done; wait
python3 - "$D" "$@" <<'PY'
import sys
from PIL import Image
D = sys.argv[1]
for t in sys.argv[2:]:
    a = Image.open(f"{D}/sheet_{t}.png").convert("RGB") if __import__("os").path.exists(f"{D}/sheet_{t}.png") else None
    b = [Image.open(f"{D}/zoom_{t}_{v}.png").convert("RGB").resize((420, 420)) for v in ("front", "above")]
    W = a.width if a else 840; H = (a.height if a else 0) + 420
    S = Image.new("RGB", (W, H))
    if a: S.paste(a, (0, 0))
    S.paste(b[0], (0, H - 420)); S.paste(b[1], (420, H - 420)); S.save(f"{D}/sheetz_{t}.png")
PY
