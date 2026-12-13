"""knob.py SHOT.png Y: the slider knob's place along its track, 0 (left end) .. 1 (right end), for the
row whose number box is at window y Y (the knob sits ~22 px below). Track ends measured on sample A:
x 2221.5 (a 0..100 slider at 0) to 2448.5 (at 100); -1..1 sliders checked against it. Prints -1 if no knob is found."""
import sys, numpy as np
from PIL import Image
y = int(sys.argv[2])
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(int)[y + 8:y + 38, 2195:2480]
blue = (a[..., 2] - a[..., 0]) > 80
xs = np.where(blue.any(0))[0]
print(-1 if len(xs) == 0 else round(((xs.min() + xs.max()) / 2 + 2195 - 2221.5) / 227, 4))
